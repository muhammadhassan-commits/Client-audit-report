"""Step 9: script integrity. Looks for injected, obfuscated or cloaked code.

An injected script is the most serious thing an audit can find, and the other
collectors are poor at seeing one. 02 and 03 fetch without running scripts.
06_render.py's desktop passes call themselves HeadlessChrome, which a cloaked
script stays quiet for. Its phone pass uses an iPhone name, which such a script
does not stop for, but it keeps no network log. This step uses three sensors,
because each one misses what the others catch.

1. Static scan. Every script the crawled pages serve to a browser is read as
   text: inline scripts, data: URI scripts (Autoptimize and similar plugins
   turn inline scripts into these), and each same-origin .js file once. Each
   one is scored for obfuscation (escaped letters, character codes hidden in
   arithmetic, string tables) and for behaviour (eval, fetch, user-agent and
   bot checks, self-removal, a host name built from the date). Nothing runs.
2. Runtime hosts. These are the hosts PageSpeed's Lighthouse run requested,
   saved by 05_performance.py, minus the site's own hosts, minus every host
   the served pages and scripts name, and minus known vendors. A host that
   appears only at runtime was built by code.
3. Cloaking. The key URLs are fetched three times without following
   redirects: as a phone browser, as Googlebot, and as a phone arriving from
   a Google search. A redirect, a script host or a link host that only one of
   them gets is cloaking.

The scan finds candidates. The auditor confirms each one by decoding it by
parsing, never by running it, and never requests a host name the code
builds. Flagged code is saved under data/flagged_scripts/ as .txt files, so
nothing opens it as a script.

Usage: python3 scripts/09_script_integrity.py example.com [--max-js 60]
Reads:  crawl.jsonl, preflight.json, performance.json (when 05 ran), agents.json
Writes: out/<domain>/data/script_integrity.json, data/flagged_scripts/*.txt
"""
import argparse
import base64
import binascii
import collections
import hashlib
import html as htmllib
import ipaddress
import json
import re
import sys
from datetime import datetime, timezone
from urllib.parse import unquote_to_bytes, urljoin, urlparse

from common import (CHROME_UA, KIT_DIR, Fetcher, detect_challenge, log,
                    load_json, normalize_domain, out_dir, save_json, text_of)

MOBILE_UA = ("Mozilla/5.0 (Linux; Android 10; K) AppleWebKit/537.36 "
             "(KHTML, like Gecko) Chrome/141.0.0.0 Mobile Safari/537.36")
GOOGLEBOT_FALLBACK = ("Mozilla/5.0 (Linux; Android 6.0.1; Nexus 5X Build/MMB29P) "
                      "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/141.0.0.0 Mobile "
                      "Safari/537.36 (compatible; Googlebot/2.1; +http://www.google.com/bot.html)")
SEARCH_REFERRER = "https://www.google.com/"
LEVELS = {None: 0, "review": 1, "high": 2}

# Script and iframe hosts that need no explanation, by registrable domain. An
# unknown host is not proof of anything: it is a host the auditor has to name.
KNOWN_VENDORS = frozenset("""
google.com googleapis.com gstatic.com googletagmanager.com google-analytics.com
googleadservices.com googlesyndication.com doubleclick.net googleoptimize.com
youtube.com youtube-nocookie.com ytimg.com ggpht.com googleusercontent.com recaptcha.net
bing.com clarity.ms microsoft.com msecnd.net azureedge.net live.com
facebook.net facebook.com fbcdn.net instagram.com cdninstagram.com whatsapp.com whatsapp.net
licdn.com linkedin.com twitter.com twimg.com x.com ads-twitter.com tiktok.com tiktokcdn.com
pinimg.com pinterest.com redditstatic.com reddit.com snapchat.com sc-static.net quora.com
cloudflare.com cloudflareinsights.com jsdelivr.net unpkg.com jquery.com bootstrapcdn.com
fontawesome.com typekit.net adobedtm.com cloudfront.net akamaihd.net akamaized.net fastly.net
cookiebot.com cookielaw.org onetrust.com cookieyes.com cdn-cookieyes.com termly.io iubenda.com
osano.com usercentrics.eu consentmanager.net complianz.io
hotjar.com hotjar.io segment.com segment.io mxpnl.com mixpanel.com amplitude.com
heapanalytics.com plausible.io usefathom.com matomo.cloud fullstory.com logrocket.io
lr-ingest.io mouseflow.com luckyorange.com luckyorange.net crazyegg.com smartlook.com
newrelic.com nr-data.net sentry-cdn.com sentry.io datadoghq-browser-agent.com optimizely.com
visualwebsiteoptimizer.com vwo.com yandex.ru yandex.net baidu.com
hs-scripts.com hsforms.net hsforms.com hs-analytics.net hubspot.com hs-banner.com
hscollectedforms.net usemessages.com intercom.io intercomcdn.com drift.com driftt.com
zdassets.com zendesk.com tawk.to crisp.chat tidio.co livechatinc.com freshchat.com
freshworks.com zoho.com zohocdn.com pardot.com marketo.net klaviyo.com chimpstatic.com
list-manage.com mailchimp.com sibautomation.com brevo.com activehosted.com convertkit.com
omappapi.com optinmonster.com elfsight.com trustpilot.com calendly.com typeform.com
jotform.com jotfor.ms addtoany.com sharethis.com
stripe.com stripe.network paypal.com paypalobjects.com braintreegateway.com squareup.com
klarna.com afterpay.com shopify.com bigcommerce.com
wp.com wordpress.com gravatar.com jetpack.com parastorage.com wixstatic.com wix.com
squarespace.com squarespace-cdn.com website-files.com webflow.com hostinger.com
zyrosite.com godaddy.com secureserver.net wpengine.com
vimeo.com vimeocdn.com wistia.com wistia.net mapbox.com openstreetmap.org spotify.com
soundcloud.com hcaptcha.com userway.org accessibe.com acsbapp.com weglot.com
gtranslate.net gtranslate.io criteo.net criteo.com taboola.com outbrain.com adroll.com
quantserve.com amazon-adsystem.com
""".split())

# Script hosts with a public record of serving malware. Loading one is an Issue
# whatever the code says today.
KNOWN_BAD = {
    "polyfill.io": "served malware to visitors in June 2024 after a change of owner",
    "bootcss.com": "same operator as polyfill.io, named in the June 2024 reports",
    "bootcdn.net": "same operator as polyfill.io, named in the June 2024 reports",
    "staticfile.org": "same operator as polyfill.io, named in the June 2024 reports",
    "staticfile.net": "same operator as polyfill.io, named in the June 2024 reports",
}

# Two-label public suffixes, so example.com.au resolves to example.com.au.
MULTI_SUFFIX = frozenset("""
co.uk org.uk ac.uk gov.uk me.uk ltd.uk plc.uk com.au net.au org.au edu.au gov.au
co.nz org.nz net.nz com.br net.br com.ar com.mx co.za co.in net.in org.in co.jp ne.jp
or.jp co.kr com.cn com.hk com.sg com.my com.ph co.id com.vn com.tr com.pk com.sa
com.eg co.il com.tw com.ng co.ke com.ua com.pl co.th com.qa com.kw com.bh com.om
""".split())

NON_JS_TYPE = re.compile(r"json|template|tmpl|html|importmap|speculationrules|shader|"
                         r"handlebars|mustache|markdown", re.I)
SCRIPT_TAG = re.compile(r"<script\b([^>]*)>(.*?)</script\s*>", re.I | re.S)
IFRAME_TAG = re.compile(r"<iframe\b([^>]*)>", re.I)
ATTR = re.compile(r"""([^\s=/>]+)(?:\s*=\s*(?:"([^"]*)"|'([^']*)'|([^\s>]+)))?""")
URL_HOST = re.compile(r"(?i)\bhttps?://([a-z0-9.-]+\.[a-z]{2,})")
TITLE = re.compile(r"<title[^>]*>(.*?)</title>", re.I | re.S)
ANCHOR_HREF = re.compile(r"<a\b[^>]*\bhref\s*=\s*[\"']?([^\"'\s>]+)", re.I)

# Obfuscation. Each pattern is something a minifier does not produce.
ESCAPED_LETTER = re.compile(r"\\(?:u00|x)(?:4[1-9a-f]|5[0-9a]|6[1-9a-f]|7[0-9a])", re.I)
ARITH = re.compile(r"\(\s*\d{1,10}\s*[-+*^%]\s*\d{1,10}(?:\s*[-+*^%]\s*\d{1,10})*\s*\)")
HEX_ID = re.compile(r"\b_0x[0-9a-f]{4,6}\b", re.I)
ROTATION = re.compile(r"while\s*\(\s*!!\s*\[\s*\]\s*\)|\[\s*'push'\s*\]\s*\(\s*[\w$]+\s*\[\s*'shift'\s*\]")
HEX_NUM = re.compile(r"\b0x[0-9a-f]+\b", re.I)
PACKER = re.compile(r"eval\s*\(\s*function\s*\(\s*p\s*,\s*a\s*,\s*c\s*,\s*k\s*,\s*e\s*,")
COMPUTED = re.compile(r"\b(?:window|navigator|document|Date|Math|Object|JSON|String|Array|location|"
                      r"self|globalThis|top)\s*\[\s*[A-Za-z_$][\w$]*\s*\(")
BLOB = re.compile(r"['\"`][A-Za-z0-9+/]{2000,}={0,2}['\"`]")

# Behaviour.
EVAL = re.compile(r"(?<![\w$.])eval\s*\(|,\s*eval\s*\)\s*\(|\[\s*['\"]eval['\"]\s*\]")
FUNC = re.compile(r"(?<![\w$.])(?:new\s+)?Function\s*\(([^)]{0,80})")
STR_TIMER = re.compile(r"\bset(?:Timeout|Interval)\s*\(\s*['\"]")
WRITE_DECODED = re.compile(r"document\.write(?:ln)?\s*\(\s*(?:unescape|atob|decodeURIComponent|"
                           r"String\.fromCharCode)")
NETWORK = re.compile(r"(?<![\w$.])fetch\s*\(|\bXMLHttpRequest\b|\bsendBeacon\b|\bWebSocket\s*\(|"
                     r"\.open\s*\(\s*['\"]POST")
READS_UA = re.compile(r"navigator\s*\.\s*userAgent|navigator\s*\[|\bwebdriver\b|userAgentData")
SELF_REMOVAL = re.compile(r"currentScript[\s\S]{0,200}?(?:\.remove\s*\(|removeChild)")
FNV = re.compile(r"\b(?:2166136261|16777619|0x811c9dc5|0x0?1000193)\b", re.I)
BASE36 = re.compile(r"toString\s*\(\s*36\s*\)")
DATE_FN = re.compile(r"getUTC|Date\.now|new\s+Date")
TLD_LITERAL = re.compile(r"['\"`]\.(com|net|org|top|xyz|info|site|online|shop|live|click|icu|"
                         r"ru|cn|cc|pw)['\"`]")
REFERRER = re.compile(r"document\.referrer")
NAV_ASSIGN = re.compile(r"location\s*(?:\.\s*(?:href\s*=(?!=)|replace\s*\(|assign\s*\()|=(?!=))")
SEARCH_ENGINE = re.compile(r"google|bing|yahoo|duckduckgo|yandex|baidu", re.I)
MINER = re.compile(r"coinhive|coin-hive|cryptonight|cryptoloot|webminepool|minero\.cc|stratum\+tcp", re.I)
CARD = re.compile(r"cc_?num|card_?number|cardnumber|\bcvv\b|\bcvc\b|cc-?exp", re.I)
EXFIL_ENCODE = re.compile(r"\bbtoa\s*\(|encodeURIComponent|JSON\.stringify")
LITERAL = re.compile(r"\"(?:[^\"\\\n]|\\.){8,800}\"|'(?:[^'\\\n]|\\.){8,800}'|/(?:[^/\\\n]|\\.){8,800}/[gimsuy]*")
BOT_TOKENS = ("bot", "crawl", "spider", "slurp", "headless", "lighthouse", "pagespeed", "googleother",
              "mediapartners", "yandex", "baidu", "chatgpt", "gptbot", "anthropic", "claude",
              "perplexity", "facebookexternalhit", "whatsapp", "ia_archiver", "sogou", "phantom",
              "selenium", "puppeteer", "playwright", "webdriver", "semrush", "ahrefs")

OBFUSCATION = ("escaped_letters", "arithmetic_literals", "hex_identifiers", "string_array_rotation",
               "hex_numbers", "packer", "computed_globals", "encoded_blob", "bang_arrays")
RUNS_CODE = ("dynamic_eval", "function_constructor", "string_timer", "write_decoded")


# ---------------------------------------------------------------- hosts

def reg_domain(host):
    host = (host or "").lower().strip(".")
    if is_ip(host):
        return host
    parts = host.split(".")
    if len(parts) >= 3 and ".".join(parts[-2:]) in MULTI_SUFFIX:
        return ".".join(parts[-3:])
    return ".".join(parts[-2:])


def is_ip(host):
    try:
        ipaddress.ip_address((host or "").strip("[]"))
        return True
    except ValueError:
        return False


def is_site(host, site_reg):
    return bool(host) and reg_domain(host) == site_reg


def random_looking(host):
    """A registrable label like 3kcc1kbd6ke: letters and digits that keep
    switching, or a long run with no vowels. Generated domains look like this."""
    label = reg_domain(host).split(".")[0]
    if len(label) < 6 or is_ip(host):
        return False
    flips = sum(1 for a, b in zip(label, label[1:])
                if a.isalnum() and b.isalnum() and a.isdigit() != b.isdigit())
    letters = re.sub(r"[^a-z]", "", label)
    return (flips >= 3
            or (len(letters) >= 8 and not re.search(r"[aeiouy]", letters))
            or bool(re.search(r"[bcdfghjklmnpqrstvwxz]{6,}", letters)))


def _lev(a, b):
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb)))
        prev = cur
    return prev[-1]


def looks_like_vendor(host):
    """A known vendor's domain with one or two letters changed, the way card
    skimmers name their collection hosts."""
    rd = reg_domain(host)
    if rd in KNOWN_VENDORS or is_ip(host):
        return None
    for v in KNOWN_VENDORS:
        if len(v) >= 8 and abs(len(v) - len(rd)) <= 2 and 0 < _lev(rd, v) <= 2:
            return v
    return None


def host_info(host):
    rd = reg_domain(host)
    return {"known_vendor": rd in KNOWN_VENDORS,
            "known_bad": KNOWN_BAD.get(rd),
            "random_looking": random_looking(host),
            "looks_like": looks_like_vendor(host),
            "ip_address": is_ip(host)}


# ---------------------------------------------------------------- scanning

def _bot_list(code):
    best = []
    for m in LITERAL.finditer(code):
        s = m.group(0).lower()
        hit = [t for t in BOT_TOKENS if t in s]
        if len(hit) >= 3 and len(hit) > len(best):
            best = hit
    return best


def _signals(code):
    sig = {}
    kb = max(len(code) / 1024, 0.001)

    n = len(ESCAPED_LETTER.findall(code))
    if n >= 8 and n / kb >= 0.5:
        sig["escaped_letters"] = f"{n} letters written as \\u or \\x escape codes, which hides words like eval from a text search"
    n = len(ARITH.findall(code))
    if n >= 30 and n / kb >= 2:
        sig["arithmetic_literals"] = f"{n} numbers written as small sums such as (43+5), the way hidden character codes are stored"
    n = len(HEX_ID.findall(code))
    if n >= 10:
        sig["hex_identifiers"] = f"{n} names of the form _0x1a2b, the javascript-obfuscator pattern"
    if ROTATION.search(code):
        sig["string_array_rotation"] = "the rotating string array that javascript-obfuscator emits"
    n = len(HEX_NUM.findall(code))
    if n >= 100 and n / kb >= 15:
        sig["hex_numbers"] = f"{n} hexadecimal numbers, {n / kb:.0f} per KB"
    if PACKER.search(code):
        sig["packer"] = "packed with the eval(function(p,a,c,k,e,...)) packer"
    n = len(COMPUTED.findall(code))
    if n >= 3 and n / kb >= 0.3:
        sig["computed_globals"] = f"{n} browser objects read through computed names such as window[f(...)], which hides what the code reads"
    m = BLOB.search(code)
    if m:
        sig["encoded_blob"] = f"an encoded string of {len(m.group(0)) - 2} characters"
    n = code.count("![]")
    if n >= 30:
        sig["bang_arrays"] = f"{n} ![] expressions, a JSFuck-style encoding"

    if EVAL.search(code):
        sig["dynamic_eval"] = "runs text as code with eval"
    args = [a for a in FUNC.findall(code) if a.strip() and "return this" not in a]
    if args:
        sig["function_constructor"] = "builds code with the Function constructor"
    if STR_TIMER.search(code):
        sig["string_timer"] = "passes code as a string to setTimeout or setInterval"
    if WRITE_DECODED.search(code):
        sig["write_decoded"] = "writes decoded text into the page with document.write"
    net = NETWORK.search(code)
    if net:
        sig["network"] = "makes network requests (fetch, XMLHttpRequest, sendBeacon or WebSocket)"
    if READS_UA.search(code):
        sig["reads_user_agent"] = "reads the browser's user agent or its automation flag"
    bots = _bot_list(code)
    if bots:
        sig["bot_list"] = "carries a list of bot names: " + ", ".join(bots[:12])
    if SELF_REMOVAL.search(code):
        sig["self_removal"] = "removes its own script element after it runs"
    if FNV.search(code):
        sig["fnv_hash"] = "contains the FNV-1a hash constants"
    tld = TLD_LITERAL.search(code)
    if tld and BASE36.search(code) and DATE_FN.search(code):
        sig["dated_host"] = f"builds a .{tld.group(1)} host name from the date in base 36"
    if REFERRER.search(code) and NAV_ASSIGN.search(code) and SEARCH_ENGINE.search(code):
        sig["referrer_redirect"] = "reads which search engine the visitor came from and changes the page address"
    if MINER.search(code):
        sig["miner"] = "names a browser cryptocurrency miner"
    if CARD.search(code) and net and EXFIL_ENCODE.search(code):
        sig["card_fields"] = "reads payment card fields and sends data out"
    return sig


def _level(sig, kind):
    obf = any(k in sig for k in OBFUSCATION)
    runs = any(k in sig for k in RUNS_CODE)
    net = "network" in sig
    profiling = "reads_user_agent" in sig or "bot_list" in sig
    if obf and (runs or (net and (profiling or "self_removal" in sig))):
        return "high"
    if "miner" in sig or "referrer_redirect" in sig:
        return "high"
    if obf:
        return "review"
    # Large libraries legitimately combine eval, XHR and user-agent sniffing,
    # so these weaker patterns count only in code the page carries inline.
    if kind != "file" and ((runs and net and profiling) or ("self_removal" in sig and net)
                           or "dated_host" in sig or "card_fields" in sig):
        return "review"
    return None


def scan(code, kind):
    """Score one script. Big files are also scored on their first and last
    30 KB, because injected code is usually appended or prepended to a real
    library, where the rest of the file would dilute it."""
    windows = [("whole file", code)]
    if len(code) > 60_000:
        windows += [("first 30 KB", code[:30_000]), ("last 30 KB", code[-30_000:])]
    best = None
    for name, part in windows:
        sig = _signals(part)
        lvl = _level(sig, kind)
        if best is None or LEVELS[lvl] > LEVELS[best["level"]]:
            best = {"level": lvl, "signals": [{"signal": k, "detail": v} for k, v in sig.items()],
                    "scored_on": name if kind == "file" else None}
    if not best["scored_on"]:
        best.pop("scored_on")
    return best


# ---------------------------------------------------------------- parsing

def parse_attrs(s):
    out = {}
    for m in ATTR.finditer(s or ""):
        val = next((g for g in m.groups()[1:] if g is not None), "")
        out.setdefault(m.group(1).lower(), val)
    return out


def decode_data_uri(uri):
    head, _, payload = uri.partition(",")
    try:
        if ";base64" in head.lower():
            raw = base64.b64decode(payload + "=" * (-len(payload) % 4))
        else:
            raw = unquote_to_bytes(payload)
    except (ValueError, binascii.Error):
        return None
    return raw.decode("utf-8", "replace")


def page_scripts(text, base):
    low = text.lower()
    html_end, html_start = low.rfind("</html>"), low.find("<html")
    for m in SCRIPT_TAG.finditer(text):
        attrs = parse_attrs(m.group(1))
        if NON_JS_TYPE.search(attrs.get("type") or ""):
            continue
        src = htmllib.unescape(attrs.get("src") or attrs.get("data-rocket-src")
                               or attrs.get("data-litespeed-src") or attrs.get("data-src") or "").strip()
        place = ("after </html>" if html_end != -1 and m.start() > html_end else
                 "before <html>" if html_start != -1 and m.start() < html_start else None)
        keep = {k: (v[:80] if v else True) for k, v in attrs.items()
                if k not in ("src", "data-src", "data-rocket-src", "data-litespeed-src")}
        if src.lower().startswith("data:"):
            code = decode_data_uri(src)
            if code:
                yield {"kind": "data_uri", "code": code, "attrs": keep, "placement": place,
                       "media_type": src.split(",", 1)[0][:60]}
        elif src:
            yield {"kind": "external", "src": urljoin(base, src)}
        elif m.group(2).strip():
            yield {"kind": "inline", "code": m.group(2), "attrs": keep, "placement": place}


def hidden_iframes(text, page, site_reg):
    out = []
    for m in IFRAME_TAG.finditer(text):
        a = parse_attrs(m.group(1))
        src = htmllib.unescape(a.get("src") or a.get("data-src") or "").strip()
        if not src or src.lower().startswith(("about:", "javascript:", "data:", "#")):
            continue
        url = urljoin(page, src)
        host = (urlparse(url).hostname or "").lower()
        if not host or is_site(host, site_reg):
            continue
        info = host_info(host)
        if info["known_vendor"] and not info["known_bad"]:
            continue
        style = re.sub(r"\s+", "", (a.get("style") or "").lower())
        dims = [re.sub(r"[^\d.]", "", a.get(k) or "") for k in ("width", "height")]
        if any(d in ("0", "1") for d in dims) or any(
                x in style for x in ("display:none", "visibility:hidden", "opacity:0", "left:-", "top:-")):
            out.append({"page": page, "src": url, "host": host, **info})
    return out


def _sha(code):
    return hashlib.sha256(code.encode("utf-8", "replace")).hexdigest()


def _excerpt(code, n=160):
    return re.sub(r"[^\x20-\x7e]", " ", code.strip()[:n])


# ---------------------------------------------------------------- sensors

def runtime_section(domain, site_reg, named_regs):
    perf = load_json(domain, "performance.json")
    if not perf:
        return {"available": False,
                "reason": "performance.json is missing: 05_performance.py did not run."}
    hosts, tested, errors = {}, [], []
    for url, strategies in (perf.get("results") or {}).items():
        for strat, res in (strategies or {}).items():
            rt = (res or {}).get("runtime")
            if not rt:
                continue
            tested.append(f"{url} ({strat})")
            unrec = {str(e).lower() for e in rt.get("unrecognized_entities") or []}
            for e in rt.get("console_errors") or []:
                errors.append({**e, "seen_on": f"{url} ({strat})"})
            for host, info in (rt.get("hosts") or {}).items():
                host = (host or "").lower()
                if not host or host.endswith(":") or is_site(host, site_reg):
                    continue
                h = hosts.setdefault(host, {"host": host, "requests": 0, "statuses": set(),
                                            "types": set(), "seen_on": [], "lighthouse_unrecognized": False})
                h["requests"] += info.get("requests") or 0
                h["statuses"].update(s for s in info.get("statuses") or [] if s is not None)
                h["types"].update(t for t in info.get("types") or [] if t)
                h["seen_on"].append(f"{url} ({strat})")
                if host in unrec or reg_domain(host) in unrec:
                    h["lighthouse_unrecognized"] = True
    if not tested:
        return {"available": False,
                "reason": ("performance.json has no runtime section. The PageSpeed runs failed, "
                           "or they predate this field: rerun 05_performance.py.")}
    unknown = []
    for host, h in sorted(hosts.items()):
        info = host_info(host)
        if info["known_vendor"] and not info["known_bad"]:
            continue
        if reg_domain(host) in named_regs and not info["known_bad"]:
            continue
        h.update(info)
        h["statuses"], h["types"] = sorted(h["statuses"]), sorted(h["types"])
        h["named_in_served_code"] = False
        h["console_errors"] = [e for e in errors if host in str(e.get("url") or "")][:5]
        unknown.append(h)
    return {"available": True, "source": "performance.json runtime (PageSpeed Lighthouse runs)",
            "runs": tested, "hosts_requested": len(hosts),
            "runtime_only_unknown_hosts": unknown,
            "console_errors": errors[:20]}


def _profile(rec, url, cache):
    text = text_of(rec) if rec.get("status") else ""
    loc = (rec.get("headers") or {}).get("location")
    loc = urljoin(url, loc) if loc else None
    scripts, flagged = set(), set()
    for s in page_scripts(text, url):
        if s["kind"] == "external":
            scripts.add((urlparse(s["src"]).hostname or "").lower())
            continue
        sha = _sha(s["code"])
        if sha not in cache:
            cache[sha] = scan(s["code"], s["kind"])["level"]
        if cache[sha]:
            flagged.add(sha[:16])
    links = {(urlparse(urljoin(url, htmllib.unescape(h))).hostname or "").lower()
             for h in ANCHOR_HREF.findall(text)}
    site = reg_domain(urlparse(url).hostname)
    title = TITLE.search(text)
    body = re.sub(r"(?is)<(script|style)\b.*?</\1>|<[^>]+>", " ", text)
    return {"status": rec.get("status"), "error": rec.get("error"), "location": loc,
            "location_host": (urlparse(loc).hostname or "").lower() if loc else None,
            "title": re.sub(r"\s+", " ", htmllib.unescape(title.group(1))).strip()[:150] if title else None,
            "words": len(body.split()),
            "script_hosts": sorted(h for h in scripts if h and reg_domain(h) != site),
            "link_hosts": sorted(h for h in links if h and reg_domain(h) != site),
            "flagged_scripts": sorted(flagged)}


def _differences(base, other, label):
    diffs = []
    if base["status"] != other["status"]:
        diffs.append(f"{label} got HTTP {other['status']}; a phone browser got HTTP {base['status']}")
    if other["location_host"] and other["location_host"] != base["location_host"]:
        diffs.append(f"{label} was redirected to {other['location']}")
    for key, what in (("script_hosts", "script hosts"), ("link_hosts", "link hosts"),
                      ("flagged_scripts", "flagged scripts")):
        only_other = sorted(set(other[key]) - set(base[key]))
        only_base = sorted(set(base[key]) - set(other[key]))
        if only_other:
            diffs.append(f"{what} only {label} got: {', '.join(only_other[:10])}")
        if only_base:
            diffs.append(f"{what} a phone browser got and {label} did not: {', '.join(only_base[:10])}")
    if base["title"] != other["title"]:
        diffs.append(f"title for {label}: {other['title']!r}; for a phone browser: {base['title']!r}")
    return diffs


def cloaking_section(f, domain, pages):
    pre = load_json(domain, "preflight.json") or {}
    key = [u for u in dict.fromkeys((pre.get("key_urls") or {}).values()) if u in pages]
    urls = (key or pages)[:5]
    googlebot = GOOGLEBOT_FALLBACK
    try:
        agents = json.loads((KIT_DIR / "framework" / "agents.json").read_text(encoding="utf-8"))
        googlebot = next(a["ua"] for a in agents["agents"] if a.get("name") == "Googlebot")
    except (OSError, ValueError, KeyError, StopIteration):
        pass
    profiles = {"phone_browser": (MOBILE_UA, {}),
                "googlebot": (googlebot, {}),
                "phone_from_google_search": (MOBILE_UA, {"Referer": SEARCH_REFERRER})}
    cache, results, n_diff = {}, [], 0
    for u in urls:
        row = {"url": u, "profiles": {}}
        for name, (ua, headers) in profiles.items():
            f.s.cookies.clear()  # a visitor seen before is often spared
            log(f"cloaking {name} {u}")
            row["profiles"][name] = _profile(f.get(u, ua=ua, allow_redirects=False, headers=headers), u, cache)
        base = row["profiles"]["phone_browser"]
        row["differences"] = (_differences(base, row["profiles"]["googlebot"], "Googlebot")
                              + _differences(base, row["profiles"]["phone_from_google_search"],
                                             "a phone arriving from Google search"))
        n_diff += len(row["differences"])
        results.append(row)
    return {"profiles": {k: {"user_agent": v[0], "headers": v[1]} for k, v in profiles.items()},
            "redirects_followed": False, "urls": urls, "results": results, "differences": n_diff,
            "limitation": ("All three requests come from the auditor's network. A hack that checks "
                           "Google's IP ranges, or that targets one country, does not show here.")}


# ---------------------------------------------------------------- main

def main(domain, max_js):
    rows = []
    path = out_dir(domain) / "crawl.jsonl"
    if path.exists():
        rows = [json.loads(ln) for ln in path.read_text(encoding="utf-8").splitlines() if ln.strip()]
    pages = [r["url"] for r in rows if r.get("status") == 200 and "html" in (r.get("content_type") or "")]
    if not pages:
        sys.exit("crawl.jsonl has no 200 HTML pages: run 03_crawl.py first")
    site_reg = reg_domain(domain)
    f = Fetcher()

    uniq, ext_pages, iframes, page_rows, corpus = {}, collections.defaultdict(set), [], [], []
    counts = collections.Counter()
    for u in pages:
        log(f"scripts {u}")
        r = f.get(u)
        why = detect_challenge(r) if r.get("status") != 200 or r.get("bytes", 0) < 20000 else None
        if r.get("status") != 200 or why:
            page_rows.append({"url": u, "status": r.get("status"), "skipped": why or r.get("error")})
            continue
        text = text_of(r)
        base = r.get("final_url") or u
        corpus.append(text)
        here, flagged_here = collections.Counter(), set()
        for s in page_scripts(text, base):
            here[s["kind"]] += 1
            if s["kind"] == "external":
                ext_pages[s["src"]].add(u)
                continue
            if s["kind"] == "data_uri":
                corpus.append(s["code"])
            sha = _sha(s["code"])
            rec = uniq.get(sha)
            if rec is None:
                rec = uniq[sha] = {"sha256": sha[:16], "kind": s["kind"],
                                   "bytes": len(s["code"].encode("utf-8", "replace")),
                                   "attrs": s["attrs"], "placement": s["placement"], "pages": [],
                                   **({"media_type": s["media_type"]} if "media_type" in s else {}),
                                   **scan(s["code"], s["kind"]), "_code": s["code"]}
            if u not in rec["pages"]:
                rec["pages"].append(u)
            if rec["level"]:
                flagged_here.add(rec["sha256"])
        counts.update(here)
        iframes += hidden_iframes(text, u, site_reg)
        page_rows.append({"url": u, "status": 200, "inline": here["inline"], "data_uri": here["data_uri"],
                          "external": here["external"], "flagged": sorted(flagged_here)})

    # Same-origin script files, most widely used first, each fetched once.
    same = sorted((s for s in ext_pages if is_site(urlparse(s).hostname, site_reg)),
                  key=lambda s: (-len(ext_pages[s]), s))
    files_ok, files_failed, file_recs = 0, [], []
    for src in same[:max_js]:
        log(f"script file {src}")
        r = f.get(src, headers={"Accept": "*/*"}, max_bytes=5_000_000)
        ct = (r.get("headers") or {}).get("content-type", "")
        if r.get("status") != 200 or "html" in ct:
            files_failed.append({"url": src, "status": r.get("status"), "content_type": ct or None})
            continue
        files_ok += 1
        code = text_of(r)
        corpus.append(code)
        res = scan(code, "file")
        if res["level"]:
            file_recs.append({"sha256": _sha(code)[:16], "kind": "file", "src": src,
                              "bytes": len(code.encode("utf-8", "replace")),
                              "pages": sorted(ext_pages[src]), **res, "_code": code})

    # Hosts the served code names, so a runtime host found in them is explained.
    blob = "\n".join(corpus)
    named_hosts = {h.lower() for h in URL_HOST.findall(blob)}
    named_hosts |= {(urlparse(s).hostname or "").lower() for s in ext_pages}
    named_regs = {reg_domain(h) for h in named_hosts if h}

    third = collections.defaultdict(set)
    for src, pgs in ext_pages.items():
        h = (urlparse(src).hostname or "").lower()
        if h and not is_site(h, site_reg):
            third[h] |= pgs
    unknown_hosts = []
    for h, pgs in sorted(third.items()):
        info = host_info(h)
        if info["known_vendor"] and not info["known_bad"]:
            continue
        srcs = [s for s in ext_pages if (urlparse(s).hostname or "").lower() == h]
        unknown_hosts.append({"host": h, "pages": len(pgs), "example_src": srcs[0],
                              "insecure": any(s.startswith("http://") for s in srcs), **info})

    # A hidden iframe in the footer is on every page: one row per address.
    merged = {}
    for fr in iframes:
        row = merged.setdefault(fr["src"], {**{k: v for k, v in fr.items() if k != "page"},
                                            "pages": 0, "example_page": fr["page"]})
        row["pages"] += 1
    iframes = list(merged.values())

    # Flagged code is saved for the manual decode, and only flagged code.
    shots = out_dir(domain) / "flagged_scripts"
    shots.mkdir(exist_ok=True)
    # Only this step's own copies: an auditor's <hash>.decoded.txt stays.
    for old in shots.glob("*.txt"):
        if re.fullmatch(r"[0-9a-f]{16}\.txt", old.name):
            old.unlink()
    flagged = [r for r in list(uniq.values()) + file_recs if r["level"]]
    flagged.sort(key=lambda r: (-LEVELS[r["level"]], -len(r["pages"]), -r["bytes"]))
    for r in flagged:
        name = f"{r['sha256']}.txt"
        # Bytes, not text: Windows text mode turns \n into \r\n, and the saved
        # copy would no longer match the hash it is filed under.
        (shots / name).write_bytes(r["_code"].encode("utf-8"))
        r["saved_as"] = f"flagged_scripts/{name}"
        r["excerpt"] = _excerpt(r["_code"])
        r["pages_count"] = len(r["pages"])
        r["site_wide"] = len(r["pages"]) >= max(2, int(0.8 * len(pages)))
    for r in list(uniq.values()) + file_recs:
        r.pop("_code", None)

    runtime = runtime_section(domain, site_reg, named_regs)
    cloaking = cloaking_section(f, domain, [p["url"] for p in page_rows if p.get("status") == 200])

    inline_unique = sum(1 for r in uniq.values() if r["kind"] == "inline")
    data_unique = sum(1 for r in uniq.values() if r["kind"] == "data_uri")
    out = {
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "domain": domain,
        "user_agent": CHROME_UA,
        "method": ("Every script was read as text and nothing was executed. Inline and data: URI "
                   "scripts were scored on every page, and same-origin script files once each. "
                   "A flagged script is a candidate: confirm it by decoding it by parsing, never "
                   "by running it, and never request a host name the code builds."),
        "pages": {"scanned": sum(1 for p in page_rows if p.get("status") == 200),
                  "skipped": [p for p in page_rows if p.get("status") != 200]},
        "inventory": {
            "inline_scripts": counts["inline"], "inline_unique": inline_unique,
            "data_uri_scripts": counts["data_uri"], "data_uri_unique": data_unique,
            "external_script_tags": counts["external"],
            "same_origin_files": {"found": len(same), "scanned": files_ok,
                                  "not_scanned_over_cap": max(0, len(same) - max_js),
                                  "failed": files_failed},
            "third_party_script_hosts": {h: len(p) for h, p in sorted(third.items())},
        },
        "flagged_scripts": flagged,
        "unknown_script_hosts": unknown_hosts,
        "hidden_iframes": iframes,
        "runtime_hosts": runtime,
        "cloaking": cloaking,
        "summary": {
            "high": sum(1 for r in flagged if r["level"] == "high"),
            "review": sum(1 for r in flagged if r["level"] == "review"),
            "unknown_script_hosts": len(unknown_hosts),
            "hidden_iframes": len(iframes),
            "runtime_only_unknown_hosts": (len(runtime["runtime_only_unknown_hosts"])
                                           if runtime.get("available") else None),
            "cloaking_differences": cloaking["differences"],
        },
        "page_rows": page_rows,
    }
    p = save_json(domain, "script_integrity.json", out)
    s = out["summary"]
    log(f"OK script integrity: {out['pages']['scanned']} pages, {counts['inline']} inline "
        f"({inline_unique} unique), {counts['data_uri']} data: ({data_unique} unique), "
        f"{files_ok} same-origin files; flagged high {s['high']}, review {s['review']}; "
        f"runtime-only unknown hosts {s['runtime_only_unknown_hosts']}; "
        f"cloaking differences {s['cloaking_differences']} -> {p}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("domain")
    ap.add_argument("--max-js", type=int, default=60,
                    help="same-origin script files to fetch and scan (default 60)")
    a = ap.parse_args()
    main(normalize_domain(a.domain), a.max_js)
