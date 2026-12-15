"""One-time setup for the Wellows Site Audit Kit on a new computer.

Windows: double-click setup-windows.bat in the kit folder.
Mac:     right-click setup-mac.command and choose Open.
Or run:  python scripts/setup_kit.py

It installs the Python packages, the Chromium browser the rendering checks use,
writes the .env settings file, and checks that this computer can open HTTPS
pages. Running it again is safe: it keeps your .env and only fills what is
missing. Run it again after moving the kit folder.

Options:
  --no-browser   skip the Chromium download (the M checks become Not tested)
  --no-prompt    never ask for the PageSpeed key
"""
import argparse
import importlib
import os
import platform
import shutil
import site
import ssl
import subprocess
import sys
import sysconfig
from pathlib import Path

KIT = Path(__file__).resolve().parent.parent
ENV_FILE = KIT / ".env"
CERT_FILE = KIT / ".certs" / "ca-bundle.pem"
TEST_URL = "https://www.google.com/generate_204"

ENV_TEMPLATE = """\
# Settings for the Wellows Site Audit Kit on this computer.
# Keep this file private: never email it, commit it or paste it into a chat.

# Google PageSpeed Insights key, for the speed checks (K section). Without it
# Google limits how often the kit may ask. To get one, free:
#   console.cloud.google.com > APIs & Services > Library > PageSpeed Insights API
#   > Enable, then Credentials > Create credentials > API key.
# Paste it after the = sign.
PSI_API_KEY=

# Firecrawl key, only for the P6 gap review (/p6).
# firecrawl.dev > Dashboard > API Keys.
FIRECRAWL_API_KEY=
"""


def say(msg=""):
    print(msg, flush=True)


def step(title):
    say("")
    say("=== " + title)


def pip_install(*args):
    cmd = [sys.executable, "-m", "pip", "install", "--disable-pip-version-check", *args]
    ok = subprocess.run(cmd, cwd=KIT).returncode == 0
    refresh_import_path()
    return ok


def refresh_import_path():
    """Let this run import what pip just installed.

    pip falls back to the user folder (--user) when it cannot write to Python's
    own folder. Python adds that folder to the import path only if it existed
    when Python started, so on a first install the later steps could not import
    requests or playwright until setup was run again.
    """
    if site.ENABLE_USER_SITE:
        user_site = site.getusersitepackages()
        if os.path.isdir(user_site) and user_site not in sys.path:
            site.addsitedir(user_site)
    importlib.invalidate_caches()


def externally_managed():
    """True for a Python that refuses pip installs (Homebrew, some Linux)."""
    if sys.prefix != sys.base_prefix:
        return False
    return (Path(sysconfig.get_path("stdlib")) / "EXTERNALLY-MANAGED").exists()


def read_env():
    values = {}
    if ENV_FILE.is_file():
        for line in ENV_FILE.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                key, _, value = line.partition("=")
                values[key.strip()] = value.strip().strip("\"'")
    return values


def set_env(key, value):
    """Set KEY=value in .env, replacing an existing line or adding one."""
    lines = ENV_FILE.read_text(encoding="utf-8").splitlines() if ENV_FILE.is_file() else []
    for i, line in enumerate(lines):
        if line.strip().startswith(key + "="):
            lines[i] = key + "=" + value
            break
    else:
        lines.append(key + "=" + value)
    ENV_FILE.write_text("\n".join(lines) + "\n", encoding="utf-8")


def https_check(verify):
    """Return (ok, reason) for one HTTPS request with the given verify setting."""
    import requests
    try:
        requests.get(TEST_URL, timeout=20, verify=verify)
        return True, ""
    except requests.exceptions.SSLError as e:
        return False, "certificate: " + str(e)[:200]
    except requests.exceptions.RequestException as e:
        return False, "network: " + str(e)[:200]


def system_root_certificates():
    """PEM text of the roots this computer's own browser trusts."""
    pems = []
    if sys.platform == "win32":
        for cert, encoding, trust in ssl.enum_certificates("ROOT"):
            if encoding == "x509_asn" and (trust is True or "1.3.6.1.5.5.7.3.1" in trust):
                pems.append(ssl.DER_cert_to_PEM_cert(cert))
    elif sys.platform == "darwin":
        for keychain in ("/Library/Keychains/System.keychain",
                         "/System/Library/Keychains/SystemRootCertificates.keychain"):
            r = subprocess.run(["security", "find-certificate", "-a", "-p", keychain],
                               capture_output=True, text=True)
            if r.returncode == 0:
                pems.append(r.stdout)
    return pems


def build_cert_bundle():
    """Write certifi's roots plus this computer's roots to .certs/ca-bundle.pem.

    Antivirus that inspects HTTPS (Kaspersky and similar) signs pages with its own
    root, which this computer trusts and Python does not. Verification stays on.
    """
    import certifi
    extra = system_root_certificates()
    if not extra:
        return False
    CERT_FILE.parent.mkdir(exist_ok=True)
    text = Path(certifi.where()).read_text(encoding="utf-8")
    CERT_FILE.write_text(text.rstrip() + "\n" + "\n".join(extra), encoding="utf-8")
    return True


def node_download_env():
    """Environment for Playwright's Chromium download, which runs in Node.

    Node trusts only its own root certificates, not this computer's. Antivirus
    that inspects HTTPS (Kaspersky and similar) re-signs the download with its
    own root, so the download fails with "self-signed certificate in
    certificate chain" even where Python's checks pass. Giving Node this
    computer's roots as extra certificates fixes that and keeps verification on.
    """
    env = dict(os.environ)
    if not env.get("NODE_EXTRA_CA_CERTS"):
        try:
            if build_cert_bundle():
                env["NODE_EXTRA_CA_CERTS"] = str(CERT_FILE)
        except Exception as e:  # noqa: BLE001 - the plain download may still work
            say("Could not save this computer's certificates for the download: " + str(e)[:200])
    return env


def same_python(path):
    return os.path.normcase(os.path.realpath(path)) == os.path.normcase(os.path.realpath(sys.executable))


def pythons_on_path():
    """The interpreters Claude Code reaches as python3 and python."""
    found = {}
    for name in ("python3", "python"):
        exe = shutil.which(name)
        if not exe:
            continue
        try:
            r = subprocess.run([exe, "-c", "import sys; print(sys.executable)"],
                               capture_output=True, text=True, timeout=30)
        except (OSError, subprocess.TimeoutExpired):
            continue
        if r.returncode == 0 and r.stdout.strip():
            found[name] = r.stdout.strip()
    return found


def main():
    ap = argparse.ArgumentParser(description="Set up the Wellows Site Audit Kit on this computer.")
    ap.add_argument("--no-browser", action="store_true", help="skip the Chromium download")
    ap.add_argument("--no-prompt", action="store_true", help="never ask for the PageSpeed key")
    a = ap.parse_args()
    status = {}

    say("Wellows Site Audit Kit: setup")
    say("Kit folder: " + str(KIT))
    say("Python " + platform.python_version() + " at " + sys.executable)
    if sys.version_info < (3, 10):
        sys.exit("\nPython 3.10 or newer is needed. Install it from https://www.python.org/downloads/ "
                 "and run setup again.")
    if externally_managed():
        sys.exit("\nThis Python refuses to install packages (it is managed by Homebrew or the system).\n"
                 "Install Python from https://www.python.org/downloads/ and run setup again.")

    step("1 of 5: Python packages")
    if not pip_install("-r", "requirements.txt"):
        sys.exit("\nSetup stopped: the packages in requirements.txt did not install. "
                 "Read the error above, fix it, and run setup again.")
    status["Python packages"] = "ready"
    # curl_cffi replays a real Chrome handshake, so the kit can still fetch a
    # site that challenges plain scripts. The kit works without it.
    status["Bot-wall fallback (curl_cffi)"] = "ready" if pip_install("curl_cffi") else \
        "not installed: sites that challenge scripts will show as blocked"

    step("2 of 5: Chromium for the rendering checks")
    if a.no_browser:
        status["Rendering checks (Chromium)"] = "skipped: the M checks will be Not tested"
    else:
        ok = pip_install("playwright")
        if ok:
            say("Downloading Chromium. This is a large download and takes a few minutes.")
            ok = subprocess.run([sys.executable, "-m", "playwright", "install", "chromium"],
                                cwd=KIT, env=node_download_env()).returncode == 0
        if ok:
            try:
                from playwright.sync_api import sync_playwright
                with sync_playwright() as p:
                    p.chromium.launch().close()
            except Exception as e:  # noqa: BLE001 - any failure means not usable
                ok = False
                say("Chromium did not start: " + str(e)[:300])
        status["Rendering checks (Chromium)"] = "ready" if ok else \
            "not installed: the M checks will be Not tested. Run setup again to retry."

    step("3 of 5: Settings file (.env)")
    if ENV_FILE.is_file():
        say(".env already exists. Keeping it.")
    else:
        ENV_FILE.write_text(ENV_TEMPLATE, encoding="utf-8")
        say("Created .env")
    if not read_env().get("PSI_API_KEY") and not a.no_prompt and sys.stdin.isatty():
        say("A PageSpeed Insights key makes the speed checks reliable. START-HERE.md says how to get one.")
        try:
            key = input("Paste the key and press Enter, or just press Enter to skip: ").strip()
        except EOFError:
            key = ""
        if key:
            set_env("PSI_API_KEY", key)
            if not key.startswith("AIza"):
                say("Saved, but Google keys usually start with AIza. Check it in .env if speed checks fail.")
    status["PageSpeed key"] = "set" if read_env().get("PSI_API_KEY") else \
        "not set: speed checks can be rate-limited. Add it to .env later."

    step("4 of 5: HTTPS from this computer")
    bundle = read_env().get("REQUESTS_CA_BUNDLE")
    ok, why = https_check(bundle if bundle and Path(bundle).is_file() else True)
    if ok:
        status["HTTPS"] = "works"
    elif why.startswith("certificate"):
        say("Python does not trust this computer's HTTPS certificates. This usually means antivirus "
            "inspects HTTPS. Saving this computer's trusted certificates for the kit.")
        if build_cert_bundle() and https_check(str(CERT_FILE))[0]:
            set_env("REQUESTS_CA_BUNDLE", CERT_FILE.as_posix())
            status["HTTPS"] = "works with this computer's certificates (.certs/ca-bundle.pem, set in .env)"
        else:
            status["HTTPS"] = "FAILED: " + why
    else:
        status["HTTPS"] = "FAILED: " + why
    status["curl"] = "ready" if shutil.which("curl") else \
        "not found: the HTTP/2 and HTTP/3 checks need it"

    step("5 of 5: Final check")
    missing = []
    for module in ("requests", "bs4", "lxml", "pptx", "PIL"):
        try:
            importlib.import_module(module)
        except ImportError:
            missing.append(module)
    for rel in ("CLAUDE.md", "framework/checks.md", "templates/report.html", "templates/fonts/pk-latin.woff2"):
        if not (KIT / rel).is_file():
            missing.append(rel)
    status["Kit files and imports"] = "ready" if not missing else "MISSING: " + ", ".join(missing)

    on_path = pythons_on_path()
    if on_path and not any(same_python(p) for p in on_path.values()):
        name, other = next(iter(on_path.items()))
        status["Python for Claude Code"] = ("WARNING: Claude Code will run '" + name + "', which is " + other +
                                            ". Setup used " + sys.executable + ". Run setup again with: \"" +
                                            other + "\" scripts/setup_kit.py")
    elif on_path:
        status["Python for Claude Code"] = "ready (" + ", ".join(sorted(on_path)) + ")"
    else:
        status["Python for Claude Code"] = "WARNING: neither python3 nor python is on PATH. Reinstall Python " \
                                           "and tick 'Add python.exe to PATH'."

    say("")
    say("=" * 60)
    say("Setup summary")
    say("=" * 60)
    width = max(len(k) for k in status)
    for k, v in status.items():
        say("  " + k.ljust(width) + "  " + v)
    failed = [k for k, v in status.items() if v.startswith(("FAILED", "MISSING"))]
    say("")
    if failed:
        say("Setup is not complete: " + ", ".join(failed) + ". START-HERE.md, section 5, covers each one.")
        return 1
    say("Setup is complete. Next: open this folder in Claude Code and type")
    say("  /audit example.com Client Name")
    return 0


if __name__ == "__main__":
    sys.exit(main())
