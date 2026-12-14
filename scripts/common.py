"""Shared helpers for the Wellows site audit scripts.

Every script writes its raw evidence under out/<domain>/data/ so that each
finding in the report can be traced back to a saved file.
"""
import json
import os
import re
import sys
import time
from pathlib import Path
from urllib.parse import urlparse

import requests

KIT_DIR = Path(__file__).resolve().parent.parent


def load_dotenv():
    """Read KIT_DIR/.env into the environment if the file is there.

    A real environment variable always wins, so a value set in Render's
    dashboard is never overridden by a file that ended up in the image.
    """
    path = KIT_DIR / ".env"
    if not path.is_file():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        value = value.strip()
        if len(value) > 1 and value[0] == value[-1] and value[0] in "\"'":
            value = value[1:-1]
        if key.strip():
            os.environ.setdefault(key.strip(), value)


load_dotenv()

# Where evidence and reports land. Override with AUDIT_OUT_DIR to point at a
# mounted disk when the kit runs as a service. Unset, it is the repo's out/.
OUT_ROOT = Path(os.environ.get("AUDIT_OUT_DIR") or (KIT_DIR / "out"))
CHROME_UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/141.0.0.0 Safari/537.36"
)
DEFAULT_TIMEOUT = 25
# Polite ceiling for every script. Small hosts on shared Apache often drop a
# client that opens more than a handful of connections, and the whole audit then
# collects timeouts instead of evidence.
#
# Two ways to slow down, and the delay wins when both are set:
#   AUDIT_REQUEST_DELAY=5     seconds to wait between requests
#   AUDIT_MAX_RPS=0.2         the same thing said as a rate
MAX_RPS = float(os.environ.get("AUDIT_MAX_RPS") or 2.0)
REQUEST_DELAY = float(os.environ.get("AUDIT_REQUEST_DELAY") or 0.0)


def request_gap(rps: float = None) -> float:
    """Seconds to leave between requests. A delay set in the environment wins."""
    if REQUEST_DELAY > 0:
        return REQUEST_DELAY
    return 1.0 / (rps or MAX_RPS)

CHALLENGE_MARKERS = [
    "just a moment", "cf-chl", "challenge-platform", "attention required",
    "cf-browser-verification", "captcha", "px-captcha", "_incapsula_",
    "datadome", "access denied", "request unsuccessful", "are you a robot",
    "verify you are human", "ddos protection",
]

# Bot protection increasingly fingerprints the TLS handshake rather than the
# user agent, and Python's handshake does not look like a browser's. A site can
# therefore serve a browser normally and challenge this kit on the same request
# from the same address, which produces an audit full of 403s that say nothing
# about the site. curl_cffi replays a real Chrome handshake, so it is used as a
# fallback the first time a host challenges us, and for that host from then on.
#
# Install with: python -m pip install curl_cffi
try:
    from curl_cffi import requests as _curl_requests
except ImportError:
    _curl_requests = None

IMPERSONATE = os.environ.get("AUDIT_IMPERSONATE") or "chrome"
# Endpoint security that intercepts TLS replaces the certificate chain, and
# curl_cffi carries its own CA store rather than the system one, so it rejects
# what the OS trusts. Verification is on by default and can be turned off for
# such a machine. Any audit run with it off must report the TLS checks as Not
# tested, because the chain was not validated.
CURL_VERIFY = (os.environ.get("AUDIT_TLS_VERIFY") or "1").lower() not in ("0", "false", "no")
# A CA bundle that includes the interception root keeps verification on: the
# same file requests reads from REQUESTS_CA_BUNDLE is handed to curl_cffi.
_CA_BUNDLE = os.environ.get("REQUESTS_CA_BUNDLE") or os.environ.get("SSL_CERT_FILE")
if CURL_VERIFY and _CA_BUNDLE and os.path.exists(_CA_BUNDLE):
    CURL_VERIFY = _CA_BUNDLE


def _looks_challenged(status, headers) -> bool:
    """True when a reply looks like bot protection rather than the real site."""
    h = {k.lower(): v for k, v in (headers or {}).items()}
    if h.get("cf-mitigated"):
        return True
    return status in (403, 429, 503) and (
        "cloudflare" in str(h.get("server", "")).lower()
        or "akamai" in str(h.get("server", "")).lower()
        or bool(h.get("x-datadome") or h.get("x-iinfo"))
    )


def normalize_domain(raw: str) -> str:
    raw = raw.strip()
    if "://" not in raw:
        raw = "https://" + raw
    host = urlparse(raw).hostname or ""
    return host.lower().strip(".")


def out_dir(domain: str) -> Path:
    d = OUT_ROOT / domain / "data"
    d.mkdir(parents=True, exist_ok=True)
    return d


def save_json(domain: str, name: str, obj) -> Path:
    p = out_dir(domain) / name
    p.write_text(json.dumps(obj, indent=2, ensure_ascii=False, default=str), encoding="utf-8")
    return p


def load_json(domain: str, name: str, default=None):
    p = out_dir(domain) / name
    if not p.exists():
        return default
    return json.loads(p.read_text(encoding="utf-8"))


class Fetcher:
    """requests.Session with a global rate limit and a uniform result record."""

    def __init__(self, ua: str = CHROME_UA, rps: float = MAX_RPS):
        self.s = requests.Session()
        self.s.headers.update({
            "User-Agent": ua,
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            "Accept-Language": "en-US,en;q=0.9",
        })
        self.min_gap = request_gap(rps)
        self._last = 0.0
        # Hosts that challenged the Python handshake. Once a host is in here it
        # is fetched with the browser handshake, so the retry happens once and
        # not on every request, which matters when the gap is seconds long.
        self._impersonate = set()

    def _wait(self):
        gap = time.monotonic() - self._last
        if gap < self.min_gap:
            time.sleep(self.min_gap - gap)
        self._last = time.monotonic()

    def _curl_get(self, url, ua, allow_redirects, headers, max_bytes, method):
        """Fetch with a real Chrome TLS handshake, in the same record shape."""
        h = dict(self.s.headers)
        h.update(headers or {})
        if ua:
            h["User-Agent"] = ua
        rec = {"url": url, "ua": h.get("User-Agent"), "method": method,
               "transport": "curl_cffi:" + IMPERSONATE}
        t0 = time.monotonic()
        try:
            r = _curl_requests.request(
                method, url, headers=h, timeout=DEFAULT_TIMEOUT,
                allow_redirects=allow_redirects, impersonate=IMPERSONATE,
                verify=CURL_VERIFY)
            body = r.content if method != "HEAD" else b""
            if len(body) > max_bytes:
                body = body[:max_bytes]
                rec["truncated"] = True
            ms = int((time.monotonic() - t0) * 1000)
            rec.update({
                "status": r.status_code,
                "final_url": str(r.url),
                "elapsed_ms": ms,
                "ttfb_ms": ms,
                "headers": {k.lower(): v for k, v in r.headers.items()},
                "history": [{"status": x.status_code, "url": str(x.url),
                             "location": x.headers.get("Location")}
                            for x in getattr(r, "history", []) or []],
                "bytes": len(body),
            })
            rec["_body"] = body
        except Exception as e:  # noqa: BLE001
            rec.update({"status": None, "error": f"{type(e).__name__}: {e}",
                        "elapsed_ms": int((time.monotonic() - t0) * 1000)})
            rec["_body"] = b""
        return rec

    def get(self, url, ua=None, allow_redirects=True, headers=None, max_bytes=15_000_000, method="GET"):
        self._wait()
        host = (urlparse(url).hostname or "").lower()
        if _curl_requests is not None and host in self._impersonate:
            return self._curl_get(url, ua, allow_redirects, headers, max_bytes, method)
        h = dict(headers or {})
        if ua:
            h["User-Agent"] = ua
        rec = {"url": url, "ua": ua or self.s.headers["User-Agent"], "method": method}
        t0 = time.monotonic()
        try:
            r = self.s.request(method, url, allow_redirects=allow_redirects, headers=h,
                               timeout=DEFAULT_TIMEOUT, stream=True)
            body = b""
            if method != "HEAD":
                for chunk in r.iter_content(65536):
                    body += chunk
                    if len(body) > max_bytes:
                        rec["truncated"] = True
                        break
            rec.update({
                "status": r.status_code,
                "final_url": r.url,
                "elapsed_ms": int((time.monotonic() - t0) * 1000),
                "ttfb_ms": int(r.elapsed.total_seconds() * 1000),
                "headers": {k.lower(): v for k, v in r.headers.items()},
                "history": [{"status": h.status_code, "url": h.url,
                             "location": h.headers.get("Location")} for h in r.history],
                "bytes": len(body),
            })
            rec["_body"] = body
        except requests.RequestException as e:
            rec.update({"status": None, "error": f"{type(e).__name__}: {e}",
                        "elapsed_ms": int((time.monotonic() - t0) * 1000)})
            rec["_body"] = b""

        # A challenge here is about our handshake, not about the site. Retry the
        # same request with a browser handshake and keep using it for this host.
        # An SSL failure gets the same retry: on a machine whose endpoint
        # security rewrites certificates, the Python chain check fails against a
        # site that is in fact fine, and curl_cffi reaches it.
        needs_retry = (_looks_challenged(rec.get("status"), rec.get("headers"))
                       or "SSLError" in str(rec.get("error") or ""))
        if _curl_requests is not None and needs_retry:
            retry = self._curl_get(url, ua, allow_redirects, headers, max_bytes, method)
            if retry.get("status") and not _looks_challenged(retry["status"], retry.get("headers")):
                self._impersonate.add(host)
                retry["challenged_python_handshake"] = True
                return retry
        return rec


def text_of(rec) -> str:
    body = rec.get("_body", b"")
    enc = "utf-8"
    ct = rec.get("headers", {}).get("content-type", "")
    m = re.search(r"charset=([\w-]+)", ct)
    if m:
        enc = m.group(1)
    try:
        return body.decode(enc, errors="replace")
    except LookupError:
        return body.decode("utf-8", errors="replace")


def detect_challenge(rec) -> str | None:
    """Return a short reason if the response looks like a bot challenge or block."""
    st = rec.get("status")
    hdr = rec.get("headers", {})
    if hdr.get("cf-mitigated"):
        return f"cf-mitigated: {hdr['cf-mitigated']}"
    if st in (401, 402, 403, 429, 503):
        return f"HTTP {st}"
    if st is None:
        return rec.get("error", "no response")
    head = text_of(rec)[:6000].lower()
    if rec.get("bytes", 0) < 20000:
        for m in CHALLENGE_MARKERS:
            if m in head:
                return f"challenge marker '{m}' in body"
    return None


def strip_body(rec):
    r = dict(rec)
    r.pop("_body", None)
    return r


def base_url(domain: str) -> str:
    return f"https://{domain}"


def log(msg: str):
    print(msg, file=sys.stderr, flush=True)


def env_flag(name: str) -> bool:
    return os.environ.get(name, "").lower() in ("1", "true", "yes")
