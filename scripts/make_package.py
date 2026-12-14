"""Build the Wellows Site Audit Kit as one zip to hand to a colleague.

Usage: python scripts/make_package.py [--out dist]

It packs the kit as it is on disk now, including changes not yet committed,
into dist/Wellows-Site-Audit-Kit-<date>.zip. Only the kit's own files go in:
never .env (keys), out/ (client audits), .certs/, caches or git history.
It stops without writing the zip if a file it would include holds something
that looks like a key, the packager's own email, or a path into the
packager's own user folder.
"""
import argparse
import datetime
import hashlib
import re
import subprocess
import sys
import zipfile
from pathlib import Path

KIT = Path(__file__).resolve().parent.parent
ROOT_NAME = "wellows-site-audit"

# The kit, by allowlist, so a new private file is never packed by accident.
INCLUDE = [
    "START-HERE.md", "README.md", "CLAUDE.md", "P6-SPEC.md",
    "setup-windows.bat", "setup-mac.command",
    "requirements.txt", "requirements-web.txt", ".env.example",
    ".gitignore", ".gitattributes", "Dockerfile", "render.yaml",
    ".claude/settings.json", ".claude/commands", ".claude/agents",
    "framework", "scripts", "templates", "webapp",
    "out/.gitkeep",
]
SKIP_DIRS = {"__pycache__", ".pytest_cache"}
SKIP_NAMES = {".DS_Store", "Thumbs.db", ".env", "settings.local.json"}
SKIP_SUFFIXES = {".pyc", ".pyo", ".log", ".zip"}

SECRET_PATTERNS = [
    ("a Google API key", re.compile(r"AIza[0-9A-Za-z_\-]{35}")),
    ("a Firecrawl key", re.compile(r"\bfc-[0-9a-f]{32}\b")),
    ("an Anthropic key", re.compile(r"sk-ant-[A-Za-z0-9_\-]{20,}")),
    ("an OpenAI-style key", re.compile(r"\bsk-[A-Za-z0-9]{32,}\b")),
    ("a GitHub token", re.compile(r"\b(?:ghp|gho|ghs|github_pat)_[A-Za-z0-9_]{30,}")),
    ("an AWS access key", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    ("a private key", re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----")),
]


def git(*args):
    try:
        r = subprocess.run(["git", *args], cwd=KIT, capture_output=True, text=True, timeout=30)
    except (OSError, subprocess.TimeoutExpired):
        return ""
    return r.stdout.strip() if r.returncode == 0 else ""


def personal_markers():
    """Strings that would identify the packager: their home folder and email."""
    home = Path.home()
    marks = {str(home), home.as_posix(), str(home).replace("\\", "\\\\")}
    email = git("config", "user.email")
    if email:
        marks.add(email)
    return {m for m in marks if len(m) > 4}


def collect():
    files = []
    for item in INCLUDE:
        p = KIT / item
        if p.is_file():
            files.append(p)
        elif p.is_dir():
            for f in sorted(p.rglob("*")):
                if not f.is_file():
                    continue
                rel_parts = f.relative_to(KIT).parts
                if SKIP_DIRS.intersection(rel_parts) or f.name in SKIP_NAMES or f.suffix in SKIP_SUFFIXES:
                    continue
                files.append(f)
        else:
            sys.exit("ERROR: " + item + " is listed in INCLUDE but is not in the kit folder.")
    return files


def read_text(path):
    data = path.read_bytes()
    if b"\0" in data[:4096]:
        return None
    try:
        return data.decode("utf-8")
    except UnicodeDecodeError:
        return None


def check_private(files):
    marks = personal_markers()
    problems = []
    for f in files:
        text = read_text(f)
        if text is None:
            continue
        rel = f.relative_to(KIT).as_posix()
        for label, rx in SECRET_PATTERNS:
            if rx.search(text):
                problems.append(rel + ": holds " + label)
        for m in marks:
            if m in text:
                problems.append(rel + ": holds your own " + ("email" if "@" in m else "user folder path") +
                                " (" + m + ")")
    return problems


def file_bytes(f):
    data = f.read_bytes()
    # Windows runs .bat files with CRLF; bash fails on a .command file with CRLF.
    if f.suffix == ".bat":
        data = data.replace(b"\r\n", b"\n").replace(b"\n", b"\r\n")
    elif f.suffix in (".command", ".sh"):
        data = data.replace(b"\r\n", b"\n")
    return data


def version_text(files, fingerprint, when):
    lines = ["Wellows Site Audit Kit",
             "Packaged:    " + when.strftime("%Y-%m-%d %H:%M"),
             "Fingerprint: " + fingerprint + " (two packages with the same fingerprint hold the same kit)"]
    commit = git("log", "-1", "--format=%h (%cs) %s")
    if commit:
        dirty = git("status", "--porcelain", "--", *INCLUDE)
        lines.append("Based on:    commit " + commit +
                     (", plus changes not yet committed" if dirty else ""))
    lines.append("Files:       " + str(len(files)))
    lines.append("")
    lines.append("Start with START-HERE.md.")
    return "\n".join(lines) + "\n"


def main():
    ap = argparse.ArgumentParser(description="Pack the kit into one zip, without keys or client data.")
    ap.add_argument("--out", default="dist", help="folder for the zip, relative to the kit (default dist)")
    a = ap.parse_args()

    files = collect()
    problems = check_private(files)
    if problems:
        print("Stopped. These files would share something private:")
        for p in problems:
            print("  " + p)
        print("Remove it from the file (or move the file out of the kit), then run this again.")
        return 1

    h = hashlib.sha256()
    for f in files:
        h.update(f.relative_to(KIT).as_posix().encode())
        h.update(file_bytes(f))
    fingerprint = h.hexdigest()[:12]

    when = datetime.datetime.now()
    out_dir = (KIT / a.out).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    zip_path = out_dir / ("Wellows-Site-Audit-Kit-" + when.strftime("%Y-%m-%d") + ".zip")

    def add(zf, arcname, data, executable=False):
        info = zipfile.ZipInfo(ROOT_NAME + "/" + arcname, date_time=when.timetuple()[:6])
        info.compress_type = zipfile.ZIP_DEFLATED
        info.create_system = 3  # Unix, so a Mac keeps the permissions below
        info.external_attr = ((0o100755 if executable else 0o100644) << 16)
        zf.writestr(info, data)

    with zipfile.ZipFile(zip_path, "w") as zf:
        for f in files:
            rel = f.relative_to(KIT).as_posix()
            add(zf, rel, file_bytes(f), executable=f.suffix in (".command", ".sh"))
        add(zf, "KIT-VERSION.txt", version_text(files, fingerprint, when).encode("utf-8"))

    packed_tops = {i.split("/")[0] for i in INCLUDE if i != "out/.gitkeep"}
    left_out = sorted(p.name + ("/ (empty out/ kept)" if p.name == "out" else "")
                      for p in KIT.iterdir() if p.name not in packed_tops)
    size_kb = zip_path.stat().st_size / 1024
    print("Built " + str(zip_path))
    print("  " + str(len(files) + 1) + " files, " + format(size_kb, ",.0f") + " KB, fingerprint " + fingerprint)
    print("  Left out of the package: " + ", ".join(left_out))
    return 0


if __name__ == "__main__":
    sys.exit(main())
