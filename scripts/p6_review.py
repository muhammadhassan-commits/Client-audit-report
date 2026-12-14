#!/usr/bin/env python3
"""P6 gap review: the deterministic half of the /p6 workflow.

The judging is done by agents: p6-judge-1, the five scenario checks in
framework/p6-scenarios.json (p6-check-coverage, -evidence, -intent, -brand,
-structure), then p6-judge-2, who must answer every failed check. This script
does everything around them, and saves every result the moment it exists, so a
lost connection costs at most the question in flight.

    python scripts/p6_review.py ingest --html <artifact.html>   lift const DATA into the manifest
    python scripts/p6_review.py scrape [--rpm 25]               Firecrawl every URL not yet captured
    python scripts/p6_review.py status                          what is reviewed, what is left
    python scripts/p6_review.py next [N]                        the next N questions to review
    python scripts/p6_review.py pack W8                         write the evidence pack the judges read
    python scripts/p6_review.py record W8 --judge 1 --file F    validate one judge's output and save it
    python scripts/p6_review.py record-check W8 --check brand --file F   validate one scenario check and save it
    python scripts/p6_review.py tables                          rebuild 09, 10 and 11 from every review

Data lives in P6_DIR (default: the folder P6 Analysis in your home folder). The
Firecrawl key comes from FIRECRAWL_API_KEY, in the environment or in .env at
the kit root. Never write the key into a committed file.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parent.parent
P6 = Path(os.environ.get("P6_DIR") or (Path.home() / "P6 Analysis"))
DATA = P6 / "data"
PAGES = P6 / "pages"
REVIEWS = P6 / "reviews_p6"
JUDGES = REVIEWS / "judges"
CHECK_DIR = REVIEWS / "checks"
PACKS = P6 / "packs"
MANIFEST = DATA / "02_inputs_manifest.json"
URL_LIST = DATA / "03_url_list.json"
RULES = ROOT / "framework" / "p6-rules.md"
SCENARIOS = json.loads((ROOT / "framework" / "p6-scenarios.json").read_text(encoding="utf-8"))
CHECKS = tuple(SCENARIOS["checks"])
RESULTS = tuple(SCENARIOS["results"])

SECTIONS = ("missing_sections", "structural_enhancements")
SECTION_TITLE = {"missing_sections": "Missing Sections",
                 "structural_enhancements": "Structural Enhancements"}
VERDICTS = ("Right", "Partly right", "Wrong")
CHANGE_SIZE = {1: "mention", 2: "sub-heading", 3: "one line",
               4: "line/mention", 5: "one sentence", 6: "checklist line"}
BRAND = "Wellows"
REVIEW_META = {
    "ruleset": "framework/p6-rules.md (updated P6 testing rules)",
    "role": "Senior SEO content-gap reviewer. Verifies and corrects provided suggestions only.",
    "reviewer_1": "Applies the P6 rules and produces the section tables.",
    "reviewer_2": "Examines Reviewer 1's analysis suggestion by suggestion, in order, "
                  "applying the same rules independently; upholds or overrides.",
    "agreement_rule": "agree = identical verdict label; disagree = Reviewer 2 override.",
}


# ---------------------------------------------------------------- helpers

def now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def load(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def save(path: Path, obj) -> None:
    """Write atomically: a crash mid-write never leaves a half file behind."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    if isinstance(obj, str):
        tmp.write_text(obj, encoding="utf-8")
    else:
        tmp.write_text(json.dumps(obj, indent=1, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, path)


def page_file(url: str) -> Path:
    return PAGES / (hashlib.sha1(url.encode()).hexdigest()[:16] + ".json")


def domain(url: str) -> str:
    host = urlparse(url).netloc.lower()
    return host[4:] if host.startswith("www.") else host


def qnum(qid: str) -> int:
    return int(re.sub(r"\D", "", qid) or 0)


def questions() -> list[dict]:
    return load(MANIFEST)["questions"]


def question(qid: str) -> dict:
    qid = qid.upper()
    for q in questions():
        if q["id"] == qid:
            return q
    sys.exit(f"ERROR: {qid} is not in {MANIFEST}")


def read_page(url: str) -> dict | None:
    f = page_file(url)
    if not f.exists():
        return None
    p = load(f)
    return p if p.get("status") == "ok" and p.get("markdown") else None


def kb_urls(note: str | None) -> list[str]:
    return re.findall(r"https?://[^\s,;)]+", note or "")


def firecrawl_key() -> str:
    key = os.environ.get("FIRECRAWL_API_KEY", "").strip()
    env = ROOT / ".env"
    if not key and env.exists():
        for line in env.read_text(encoding="utf-8").splitlines():
            if line.strip().startswith("FIRECRAWL_API_KEY="):
                key = line.split("=", 1)[1].strip().strip('"').strip("'")
    if not key:
        sys.exit("ERROR: FIRECRAWL_API_KEY is not set. Add it to .env at the kit root.")
    return key


# ---------------------------------------------------------------- ingest

def cmd_ingest(args) -> None:
    """Lift the artifact's `const DATA = {...}` block into 01, 02 and 03."""
    targets = [DATA / "01_artifact_inputs_raw.json", MANIFEST, URL_LIST]
    if any(t.exists() for t in targets) and not args.force:
        sys.exit("Manifest already exists. Pass --force to rebuild it from the artifact.")
    html = Path(args.html).read_text(encoding="utf-8")
    at = html.find("const DATA")
    if at < 0:
        sys.exit("ERROR: no `const DATA` block in that file.")
    raw, _ = json.JSONDecoder().raw_decode(html[html.index("=", at) + 1:].lstrip())
    save(targets[0], raw)

    out, urls = [], {}
    def add(url, role):
        u = urls.setdefault(url, {"url": url, "roles": [], "file": page_file(url).name,
                                  "domain": domain(url)})
        if role not in u["roles"]:
            u["roles"].append(role)
    for q in raw["questions"]:
        gaps = []
        for g in q.get("gaps", []):
            gaps.append({
                "gap_id": g["label"], "internal_id": g["id"], "category": g["cat"],
                "priority": g.get("priority"), "change_size_code": g.get("type"),
                "change_size": CHANGE_SIZE.get(g.get("type"), f"type {g.get('type')}"),
                "recommendation": g["desc"], "evidence_claim": g.get("evidence"),
                "source_evidence_urls": g.get("sources") or [],
                "cannibalization_url": g.get("cannib"), "kb_note": g.get("kb"),
            })
            for s in g.get("sources") or []:
                add(s, "source")
            if g.get("cannib"):
                add(g["cannib"], "cannibalisation")
            for k in kb_urls(g.get("kb")):
                add(k, "related")
        add(q["page"], "target")
        out.append({"id": q["short"], "key": q["key"], "query": q["question"],
                    "target_page": q["page"], "same_page_question_count": q.get("samePage"),
                    "gap_count": len(gaps), "gaps": gaps})
    save(MANIFEST, {"generated_from": "Wellows Gap Review artifact",
                    "rule_questions": raw.get("ruleQuestions", []), "questions": out})
    save(URL_LIST, list(urls.values()))
    print(f"{len(out)} questions, {sum(q['gap_count'] for q in out)} gaps, {len(urls)} URLs.")


# ---------------------------------------------------------------- scrape

def cmd_scrape(args) -> None:
    """Firecrawl every listed URL that has no good page file yet.

    Each page is written the moment it lands, so rerunning after a dropped
    connection picks up where it stopped. Failures go to 05_unscraped_urls.json.
    """
    import requests

    key = firecrawl_key()
    todo = [u for u in load(URL_LIST) if args.force or read_page(u["url"]) is None]
    gap = 60.0 / max(args.rpm, 1)
    failed = []
    print(f"{len(todo)} URLs to scrape at {args.rpm} per minute.")
    for i, u in enumerate(todo, 1):
        rec = {"url": u["url"], "domain": u["domain"], "roles": u["roles"],
               "scraped_at": now(), "status": "error", "error": None, "title": None,
               "markdown": "", "markdown_chars": 0, "status_code": None}
        for attempt in range(4):
            started = time.time()
            try:
                r = requests.post("https://api.firecrawl.dev/v2/scrape",
                                  headers={"Authorization": f"Bearer {key}"},
                                  json={"url": u["url"], "formats": ["markdown"],
                                        "onlyMainContent": True}, timeout=90)
                if r.status_code == 429:
                    time.sleep(20 * (attempt + 1))
                    continue
                body = r.json()
                data = body.get("data") or {}
                meta = data.get("metadata") or {}
                rec["status_code"] = meta.get("statusCode")
                md = data.get("markdown") or ""
                if body.get("success") and md.strip():
                    rec.update(status="ok", error=None, title=meta.get("title"),
                               markdown=md, markdown_chars=len(md))
                    break
                rec["error"] = body.get("error") or f"HTTP {r.status_code}, empty markdown"
            except Exception as exc:  # network drop, timeout, bad JSON
                rec["error"] = f"{type(exc).__name__}: {exc}"
            time.sleep(max(0.0, gap - (time.time() - started)))
        save(page_file(u["url"]), rec)
        if rec["status"] != "ok":
            failed.append({"url": u["url"], "error": rec["error"]})
        print(f"[{i}/{len(todo)}] {rec['status']:5} {u['url']}")
        time.sleep(gap)
    save(DATA / "05_unscraped_urls.json", failed)
    print(f"Done. {len(todo) - len(failed)} captured, {len(failed)} failed.")


# ---------------------------------------------------------------- status

def checks_missing(qid: str) -> list[str]:
    return [c for c in CHECKS if not (CHECK_DIR / f"{qid}.{c}.json").exists()]


def review_state(qid: str) -> str:
    """todo -> (judge 1 and the panel, in any order) -> panel_done -> done."""
    j1 = (JUDGES / f"{qid}.judge1.json").exists()
    j2 = (JUDGES / f"{qid}.judge2.json").exists()
    if j1 and j2:
        return "done"
    merged = REVIEWS / f"{qid}.json"
    if merged.exists() and not (j1 or j2):
        r = load(merged)  # reviewed before the judges/ folder existed
        rows = [row for s in SECTIONS for row in r[s]["rows"]]
        if rows and all(row.get("reviewer_2") for row in rows):
            return "done"
    if j1 and not checks_missing(qid):
        return "panel_done"
    return "in_progress" if j1 or len(checks_missing(qid)) < len(CHECKS) else "todo"


def pending() -> list[dict]:
    return [q for q in sorted(questions(), key=lambda q: qnum(q["id"]))
            if q["gap_count"] and review_state(q["id"]) != "done"]


def cmd_status(args) -> None:
    qs = [q for q in questions() if q["gap_count"]]
    done = [q for q in qs if review_state(q["id"]) == "done"]
    gaps_done = sum(q["gap_count"] for q in done)
    print(f"Reviewed: {len(done)} of {len(qs)} questions, {gaps_done} of "
          f"{sum(q['gap_count'] for q in qs)} suggestions.")
    for q in qs:
        state = review_state(q["id"])
        if state == "panel_done":
            print(f"{q['id']}: Judge 1 and all checks saved, Judge 2 missing")
        elif state == "in_progress":
            todo = (["judge 1"] if not (JUDGES / f"{q['id']}.judge1.json").exists() else [])
            print(f"{q['id']}: still to run: {', '.join(todo + checks_missing(q['id']))}")
    nxt = pending()[:5]
    print("Next: " + (", ".join(q["id"] for q in nxt) or "nothing, all reviewed"))


def cmd_next(args) -> None:
    print(" ".join(q["id"] for q in pending()[:args.n]))


# ---------------------------------------------------------------- pack

def strip_md(text: str) -> str:
    text = re.sub(r"!\[[^\]]*\]\([^)]*\)", " ", text)          # images
    text = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", text)        # links keep their text
    text = text.replace("\\", "")
    text = re.sub(r"[*_`#>|]+", " ", text)
    text = text.translate(str.maketrans({"\u2019": "'", "\u2018": "'", "\u201c": '"',
                                         "\u201d": '"', "\u00a0": " "}))
    return re.sub(r"\s+", " ", text).strip().lower()


def headings(md: str) -> list[str]:
    return [re.sub(r"^#+\s*", "", ln).strip() for ln in md.splitlines()
            if re.match(r"^#{1,6}\s", ln)]


def page_slug(url: str) -> str:
    return f"{domain(url)}-{hashlib.sha1(url.encode()).hexdigest()[:8]}.md"


def pack_pages(q: dict) -> dict[str, dict]:
    """Every page a judge may need for this question, keyed by URL, with roles."""
    pages: dict[str, dict] = {}
    def add(url, role):
        e = pages.setdefault(url, {"url": url, "roles": [], "page": read_page(url)})
        if role not in e["roles"]:
            e["roles"].append(role)
    add(q["target_page"], "target")
    for g in q["gaps"]:
        for s in g["source_evidence_urls"]:
            add(s, "competitor")
        if g["cannibalization_url"]:
            add(g["cannibalization_url"], "related")
        for k in kb_urls(g["kb_note"]):
            add(k, "related")
    return pages


def cmd_pack(args) -> None:
    q = question(args.qid)
    qid = q["id"]
    base = PACKS / qid
    pages = pack_pages(q)
    target = pages[q["target_page"]]["page"]
    page_type = "blog post" if "/blog/" in q["target_page"] else "business or product page"

    competitors = sorted({domain(u) for u, e in pages.items()
                          if "competitor" in e["roles"] and e["page"]})
    missing = [u for u, e in pages.items() if "competitor" in e["roles"] and not e["page"]]
    related = [u for u, e in pages.items() if "related" in e["roles"]]
    if not target or target["markdown_chars"] < 500:
        step1 = f"NOT READY | Missing: target page content for {q['target_page']}"
    else:
        step1 = (f"READY | Target: {q['target_page']} | Competitors loaded: "
                 f"{', '.join(competitors) or 'none'} | Related pages: "
                 f"{', '.join(u for u in related if pages[u]['page']) or 'none'}")

    out = [f"# Evidence pack {qid}", "",
           f"- Query: \"{q['query']}\"",
           f"- Target page: {q['target_page']} ({page_type}; brand: {BRAND})",
           f"- Rules: {RULES}", "",
           "## Step 1", "", step1, ""]
    if missing:
        out += ["Cited pages that were not provided (could not be scraped). For these, "
                "say the domain was not provided and cannot be verified:", ""]
        out += [f"- {u}" for u in missing] + [""]
    for u in related:
        if not pages[u]["page"]:
            out.append(f"- Related page not provided: {u} (write \"note unverified.\")")
    out.append("")

    for sec in SECTIONS:
        gaps = [g for g in q["gaps"] if g["category"] == sec]
        out += [f"## GAP Analysis: {SECTION_TITLE[sec]} ({len(gaps)})", ""]
        if not gaps:
            out += ["No suggestions in this section.", ""]
        for g in gaps:
            note = []
            if g["kb_note"]:
                note.append(g["kb_note"])
            if g["cannibalization_url"]:
                note.append(f"Cannibalization risk: conflicts with {g['cannibalization_url']}")
            out += [f"### {g['gap_id']}", "",
                    f"- Suggestion: \"{g['recommendation']}\"",
                    f"- Evidence claim: {g['evidence_claim']}",
                    f"- Priority: {g['priority']}. Change size: {g['change_size']}.",
                    f"- Cited sources: " + ", ".join(
                        f"{s} ({'provided' if pages[s]['page'] else 'NOT provided'})"
                        for s in g["source_evidence_urls"]),
                    f"- Notes: {'; '.join(note) or 'none'}", ""]

    out += ["## Pages", "",
            "Full page text is in the files below. Quote only from these files or from the "
            "suggestions above. Grep a file before saying it lacks something.", "",
            "| Role | URL | Title | Chars | File |", "|---|---|---|---|---|"]
    for url, e in pages.items():
        p = e["page"]
        fname = "target.md" if url == q["target_page"] else f"pages/{page_slug(url)}"
        title = (p or {}).get("title") or ""
        out.append(f"| {', '.join(e['roles'])} | {url} | {title.replace('|', '/')} | "
                   f"{(p or {}).get('markdown_chars', 0)} | "
                   f"{fname if p else 'not provided'} |")
        if p:
            save(base / fname, f"<!-- {url} -->\n# {title}\n\n{p['markdown']}")
    out += ["", "## Target page headings", ""]
    out += [f"- \"{h}\"" for h in headings(target["markdown"])] if target else ["none"]
    for url, e in pages.items():
        if url == q["target_page"] or not e["page"]:
            continue
        out += ["", f"## Headings on {domain(url)} ({url})", ""]
        out += [f"- {h}" for h in headings(e["page"]["markdown"])[:60]] or ["- none found"]
    save(base / "index.md", "\n".join(out) + "\n")
    print(f"{base / 'index.md'}\n{step1}")


# ---------------------------------------------------------------- record

QUOTE = re.compile(r"[\"\u201c]([^\"\u201c\u201d]{3,}?)[\"\u201d]")
ID_CODE = re.compile(r"\bW\d+(?:\.\d+)?\b|\b[A-Z]{1,2}\d+\.\d+\b")


def corpus(q: dict) -> str:
    parts = [g["recommendation"] for g in q["gaps"]] + [q["query"]]
    parts += [e["page"]["markdown"] for e in pack_pages(q).values() if e["page"]]
    return strip_md("\n".join(parts))


SEVERITY = {"Right": 0, "Partly right": 1, "Wrong": 2}


def text_problems(gid: str, field: str, val: str, text: str) -> list[str]:
    """The two rules every free-text field obeys: no IDs or codes, verbatim quotes only."""
    errs = []
    if ID_CODE.search(val):
        errs.append(f"{gid}: {field} contains an ID or code "
                    f"({ID_CODE.search(val).group()}); refer to text by quote instead")
    for quote in QUOTE.findall(val):
        if len(quote.split()) >= 3 and strip_md(quote) not in text:
            errs.append(f"{gid}: {field} quotes text that is not in the provided "
                        f"content: \"{quote[:120]}\"")
    return errs


def gaps_in_order(q: dict) -> list[dict]:
    """Missing Sections first, then Structural Enhancements, each in the order given."""
    return [g for sec in SECTIONS for g in q["gaps"] if g["category"] == sec]


def check_panel(q: dict, data: dict, check: str) -> list[str]:
    errs = []
    spec = SCENARIOS["checks"][check]["scenarios"]
    if data.get("question_id", "").upper() != q["id"]:
        errs.append(f"question_id is {data.get('question_id')!r}, expected {q['id']}")
    if data.get("check") != check:
        errs.append(f"check is {data.get('check')!r}, expected {check!r}")
    want = [g["gap_id"] for g in gaps_in_order(q)]
    rows = data.get("rows") or []
    if [r.get("gap_id") for r in rows] != want:
        return errs + [f"rows must be {want} in that order (Missing Sections first), "
                       f"got {[r.get('gap_id') for r in rows]}"]
    text = corpus(q)
    section = {g["gap_id"]: g["category"] for g in q["gaps"]}
    for r in rows:
        gid, got = r["gap_id"], r.get("scenarios") or {}
        if set(got) != set(spec):
            errs.append(f"{gid}: scenarios must be exactly {sorted(spec)}; missing "
                        f"{sorted(set(spec) - set(got))}, unknown {sorted(set(got) - set(spec))}")
            continue
        fails = []
        for name, res in got.items():
            result, note = res.get("result"), (res.get("note") or "").strip()
            if result not in RESULTS:
                errs.append(f"{gid}: {name} result {result!r} is not one of {RESULTS}")
            elif section[gid] not in spec[name]["sections"] and result != "n/a":
                errs.append(f"{gid}: {name} does not apply to {SECTION_TITLE[section[gid]]}; "
                            f"its result must be n/a")
            if result in ("fail", "cannot_verify") and not note:
                errs.append(f"{gid}: {name} is {result} but has no note saying why")
            if result == "fail":
                fails.append(name)
            errs += text_problems(gid, f"{name} note", note, text)
        points = r.get("points_to")
        floor = max((SEVERITY[spec[n]["fail_means"]] for n in fails), default=0)
        if points not in VERDICTS:
            errs.append(f"{gid}: points_to {points!r} is not Right / Partly right / Wrong")
        elif SEVERITY[points] < floor:
            errs.append(f"{gid}: points_to is {points} but the failed scenarios "
                        f"({', '.join(fails)}) mean at least "
                        f"{[k for k, v in SEVERITY.items() if v == floor][0]}")
        elif not fails and points == "Wrong":
            errs.append(f"{gid}: points_to is Wrong but no scenario failed")
        elif not fails and points == "Partly right" and not any(
                v.get("result") == "cannot_verify" for v in got.values()):
            errs.append(f"{gid}: points_to is Partly right with no failed or unverifiable scenario")
        finding = (r.get("finding") or "").strip()
        if points != "Right" and not finding:
            errs.append(f"{gid}: finding is empty; say in 1 to 3 sentences what failed")
        errs += text_problems(gid, "finding", finding, text)
    return errs


def load_panel(qid: str) -> dict[str, dict]:
    return {c: load(CHECK_DIR / f"{qid}.{c}.json") for c in CHECKS
            if (CHECK_DIR / f"{qid}.{c}.json").exists()}


def check_judge(q: dict, data: dict, judge: int, j1: dict | None,
                panel: dict[str, dict] | None = None) -> list[str]:
    errs = []
    if data.get("question_id", "").upper() != q["id"]:
        errs.append(f"question_id is {data.get('question_id')!r}, expected {q['id']}")
    if data.get("status") == "NOT READY":
        if not str(data.get("not_ready", "")).startswith("NOT READY | Missing:"):
            errs.append("NOT READY output needs not_ready = 'NOT READY | Missing: ...'")
        return errs
    text = corpus(q)
    for sec in SECTIONS:
        want = [g["gap_id"] for g in q["gaps"] if g["category"] == sec]
        block = data.get(sec) or {}
        rows = block.get("rows") or []
        got = [r.get("gap_id") for r in rows]
        if got != want:
            errs.append(f"{sec}: rows must be {want} in that order, got {got}")
            continue
        cc = block.get("consistency_check", "")
        if want:
            ok = (cc == "Consistency check: No conflicts." if sec == "missing_sections"
                  else cc == "Consistency check: No conflicts with the Missing Sections review.")
            ok = ok or cc.startswith("Consistency check: Resolved: ") or (
                sec == "structural_enhancements" and cc.startswith("Consistency check: Flag: "))
            if not ok or "\n" in cc:
                errs.append(f"{sec}: consistency_check is not one of the allowed one-line forms: {cc!r}")
        for r in rows:
            gid, v = r["gap_id"], r.get("verdict")
            reason, fix = r.get("reason", "").strip(), r.get("corrected_suggestion", "").strip()
            if v not in VERDICTS:
                errs.append(f"{gid}: verdict {v!r} is not Right / Partly right / Wrong")
            if not reason:
                errs.append(f"{gid}: reason is empty")
            if (v == "Right") != (fix == "\u2014"):
                errs.append(f"{gid}: corrected_suggestion must be \"\u2014\" exactly when, and "
                            f"only when, the verdict is Right")
            for field, val in (("reason", reason), ("corrected_suggestion", fix)):
                errs += text_problems(gid, field, val, text)
            if judge == 2:
                flagged = {c: next(x for x in p["rows"] if x["gap_id"] == gid)["points_to"]
                           for c, p in (panel or {}).items()}
                flagged = {c: pt for c, pt in flagged.items() if pt != "Right"}
                answers = {a.get("check"): a for a in r.get("panel_response") or []}
                if set(answers) != set(flagged):
                    errs.append(f"{gid}: panel_response must answer exactly the checks that "
                                f"flagged this row {sorted(flagged)}, got {sorted(answers)}")
                for c, a in answers.items():
                    if a.get("decision") not in ("accepted", "rejected"):
                        errs.append(f"{gid}: panel_response for {c} needs decision accepted or rejected")
                    if not (a.get("why") or "").strip():
                        errs.append(f"{gid}: panel_response for {c} needs a why")
                    errs += text_problems(gid, f"panel_response {c}", a.get("why") or "", text)
                accepted = [flagged[c] for c, a in answers.items()
                            if c in flagged and a.get("decision") == "accepted"]
                if v in VERDICTS and accepted and SEVERITY[v] < max(SEVERITY[x] for x in accepted):
                    errs.append(f"{gid}: verdict {v} is milder than a check you accepted "
                                f"({max(accepted, key=SEVERITY.get)}); reject that check with "
                                f"evidence or change the verdict")
                act = r.get("review_of_reviewer_1")
                prev = next(x for x in j1[sec]["rows"] if x["gap_id"] == gid)
                if act not in ("upholds", "overrides"):
                    errs.append(f"{gid}: review_of_reviewer_1 must be 'upholds' or 'overrides'")
                elif (act == "upholds") != (v == prev["verdict"]):
                    errs.append(f"{gid}: '{act}' does not match verdicts "
                                f"(Judge 1 {prev['verdict']}, Judge 2 {v})")
                elif not reason.lower().startswith(act[:-1]):
                    errs.append(f"{gid}: reason must open with \"{act[:-1].capitalize()}s.\"")
    return errs


def merge(q: dict) -> dict:
    f1, f2 = JUDGES / f"{q['id']}.judge1.json", JUDGES / f"{q['id']}.judge2.json"
    j1 = load(f1) if f1.exists() else {}
    j2 = load(f2) if f2.exists() else None
    panel = load_panel(q["id"])
    merged = {"question_id": q["id"], "query": q["query"], "target_page": q["target_page"],
              "meta": REVIEW_META, "gap_count": q["gap_count"], "updated_at": now()}
    if j1.get("status") == "NOT READY":
        merged["status"] = j1["not_ready"]
    for sec in SECTIONS:
        rows = []
        for g in (g for g in q["gaps"] if g["category"] == sec):
            pick = lambda j: next((r for r in (j or {}).get(sec, {}).get("rows", [])
                                   if r["gap_id"] == g["gap_id"]), None)
            r1, r2 = pick(j1), pick(j2)
            strip = lambda r, keys: {k: r[k] for k in keys if r and k in r} or None
            row = {"gap_id": g["gap_id"], "suggestion": g["recommendation"],
                   "reviewer_1": strip(r1, ("verdict", "reason", "corrected_suggestion")),
                   "reviewer_2": strip(r2, ("verdict", "reason", "corrected_suggestion",
                                            "review_of_reviewer_1", "panel_response")),
                   "panel": {},
                   "agreement": None}
            for c, p in panel.items():
                pr = next(x for x in p["rows"] if x["gap_id"] == g["gap_id"])
                row["panel"][c] = {
                    "points_to": pr["points_to"], "finding": pr.get("finding"),
                    "failed": [n for n, s in pr["scenarios"].items() if s["result"] == "fail"],
                    "cannot_verify": [n for n, s in pr["scenarios"].items()
                                      if s["result"] == "cannot_verify"],
                    "scenarios": pr["scenarios"]}
            if r1 and r2:
                row["agreement"] = "agree" if r1["verdict"] == r2["verdict"] else "disagree"
            rows.append(row)
        merged[sec] = {"rows": rows,
                       "consistency_check": (j1.get(sec) or {}).get("consistency_check"),
                       "consistency_check_reviewer_2": ((j2 or {}).get(sec) or {}).get(
                           "consistency_check")}
    save(REVIEWS / f"{q['id']}.json", merged)
    return merged


def cmd_record(args) -> None:
    q = question(args.qid)
    data = load(Path(args.file))
    j1 = panel = None
    if args.judge == 2:
        f1 = JUDGES / f"{q['id']}.judge1.json"
        if not f1.exists():
            sys.exit(f"ERROR: record Judge 1 for {q['id']} first.")
        if checks_missing(q["id"]):
            sys.exit(f"ERROR: record every scenario check for {q['id']} first. "
                     f"Missing: {', '.join(checks_missing(q['id']))}")
        j1, panel = load(f1), load_panel(q["id"])
    errs = check_judge(q, data, args.judge, j1, panel)
    if errs:
        print(f"REJECTED: Judge {args.judge} output for {q['id']} has {len(errs)} problem(s). "
              f"Fix them and record again:")
        print("\n".join(f"- {e}" for e in errs))
        sys.exit(1)
    data["recorded_at"] = now()
    save(JUDGES / f"{q['id']}.judge{args.judge}.json", data)
    merge(q)
    print(f"Saved Judge {args.judge} for {q['id']} -> {REVIEWS / (q['id'] + '.json')}")


def cmd_record_check(args) -> None:
    q = question(args.qid)
    data = load(Path(args.file))
    errs = check_panel(q, data, args.check)
    if errs:
        print(f"REJECTED: {args.check} check for {q['id']} has {len(errs)} problem(s). "
              f"Fix them and record again:")
        print("\n".join(f"- {e}" for e in errs))
        sys.exit(1)
    data["recorded_at"] = now()
    save(CHECK_DIR / f"{q['id']}.{args.check}.json", data)
    merge(q)
    flagged = sum(1 for r in data["rows"] if r["points_to"] != "Right")
    print(f"Saved {args.check} check for {q['id']}: {flagged} of {len(data['rows'])} "
          f"suggestions flagged. Still to run: {', '.join(checks_missing(q['id'])) or 'none'}")


# ---------------------------------------------------------------- tables

def cell(text) -> str:
    return str(text or "").replace("|", "/").replace("\r", " ").replace("\n", " ").strip()


def short(text, n) -> str:
    text = cell(text)
    return text if len(text) <= n else text[:n - 1].rstrip() + "\u2026"


def reviewed() -> list[dict]:
    out = []
    for f in sorted(REVIEWS.glob("W*.json"), key=lambda p: qnum(p.stem)):
        r = load(f)
        if review_state(r["question_id"]) == "done":
            out.append(r)
    return out


def cmd_tables(args) -> None:
    revs = reviewed()
    save(DATA / "09_p6_reviews.json", revs)

    md = ["# P6 review tables", "",
          "Ruleset: framework/p6-rules.md. Judge 1 produces the tables; Judge 2 reviews each "
          "suggestion in order and upholds or overrides.", ""]
    for r in revs:
        md += [f"## {r['question_id']}: {r['query']}", "", f"Target page: {r.get('target_page', '')}", ""]
        for sec in SECTIONS:
            rows = r[sec]["rows"]
            if not rows:
                continue
            md += [f"### {SECTION_TITLE[sec]}", ""]
            for who, cc_key in (("reviewer_1", "consistency_check"),
                                ("reviewer_2", "consistency_check_reviewer_2")):
                md += [f"**{'Judge 1' if who == 'reviewer_1' else 'Judge 2'}**", "",
                       "| Suggestion | Verdict | Reason | Corrected suggestion |",
                       "|---|---|---|---|"]
                for row in rows:
                    v = row[who] or {}
                    md.append(f"| \"{cell(row['suggestion'])}\" | {cell(v.get('verdict'))} | "
                              f"{cell(v.get('reason'))} | {cell(v.get('corrected_suggestion'))} |")
                md += ["", cell(r[sec].get(cc_key) or ""), ""]
            if any(row.get("panel") for row in rows):
                md += ["**Scenario checks** (what each check says the verdict should be, the "
                       "scenarios that failed, and Judge 2's answer)", "",
                       "| Suggestion | " + " | ".join(SCENARIOS["checks"][c]["title"] for c in CHECKS)
                       + " |", "|---" * (len(CHECKS) + 1) + "|"]
                for row in rows:
                    answers = {a["check"]: a["decision"]
                               for a in (row["reviewer_2"] or {}).get("panel_response") or []}
                    cells = []
                    for c in CHECKS:
                        p = (row.get("panel") or {}).get(c)
                        if not p:
                            cells.append("not run")
                        elif p["points_to"] == "Right":
                            cells.append("pass" + (f" (cannot verify: {', '.join(p['cannot_verify'])})"
                                                   if p["cannot_verify"] else ""))
                        else:
                            cells.append(f"**{p['points_to']}**: {', '.join(p['failed'] + p['cannot_verify'])}. "
                                         f"{cell(p['finding'])} Judge 2: {answers.get(c, 'no answer')}.")
                    md.append(f"| \"{short(row['suggestion'], 120)}\" | " + " | ".join(cells) + " |")
                md.append("")
    save(DATA / "10_p6_tables.md", "\n".join(md) + "\n")

    rows = [(r, sec, row) for r in revs for sec in SECTIONS for row in r[sec]["rows"]]
    agree = [x for x in rows if x[2]["agreement"] == "agree"]
    disagree = [x for x in rows if x[2]["agreement"] == "disagree"]
    count = lambda who, v: sum(1 for _, _, row in rows if (row[who] or {}).get("verdict") == v)
    qs = [q for q in questions() if q["gap_count"]]
    pct = f"{100 * len(agree) / len(rows):.1f}%" if rows else "n/a"
    md = ["# Judge agreement", "",
          "| Metric | Value |", "|---|---|",
          f"| Questions reviewed | {len(revs)} of {len(qs)} |",
          f"| Suggestions reviewed | {len(rows)} of {sum(q['gap_count'] for q in qs)} |",
          f"| Agree | {len(agree)} ({pct}) |",
          f"| Disagree | {len(disagree)} |"]
    md += [f"| {v}: Judge 1 / Judge 2 | {count('reviewer_1', v)} / {count('reviewer_2', v)} |"
           for v in VERDICTS]
    paneled = [x for x in rows if x[2].get("panel")]
    if paneled:
        hit = lambda x, c: (x[2]["panel"].get(c) or {}).get("points_to") not in (None, "Right")
        md += [f"| Suggestions with the scenario panel | {len(paneled)} |",
               f"| Panel flagged, Judge 1 said Right | "
               f"{sum(1 for x in paneled if x[2]['reviewer_1']['verdict'] == 'Right' and any(hit(x, c) for c in CHECKS))} |"]
    for title, group in (("Where the judges agree", agree), ("Where the judges disagree", disagree)):
        md += ["", f"## {title} ({len(group)})", "",
               "| Question | Query | Section | Suggestion | Judge 1 | Judge 2 | Checks flagged | Judge 2 reason |",
               "|---|---|---|---|---|---|---|---|"]
        for r, sec, row in sorted(group, key=lambda x: (VERDICTS.index(x[2]["reviewer_2"]["verdict"]),
                                                        qnum(x[0]["question_id"]))):
            flags = ", ".join(f"{c} ({p['points_to']})" for c, p in (row.get("panel") or {}).items()
                              if p["points_to"] != "Right") or ("none" if row.get("panel") else "not run")
            md.append(f"| {r['question_id']} | {cell(r['query'])} | {SECTION_TITLE[sec]} | "
                      f"\"{short(row['suggestion'], 160)}\" | **{row['reviewer_1']['verdict']}** | "
                      f"**{row['reviewer_2']['verdict']}** | {flags} | "
                      f"{short(row['reviewer_2']['reason'], 400)} |")

    if paneled:
        md += ["", "## Scenario coverage", "",
               "Every scenario in framework/p6-scenarios.json, tested on every suggestion the "
               "panel ran on. Accepted and rejected count Judge 2's answers to the failures.", "",
               "| Check | Scenario | Pass | Fail | Cannot verify | n/a | Judge 2 accepted | Judge 2 rejected |",
               "|---|---|---|---|---|---|---|---|"]
        for c in CHECKS:
            for name in SCENARIOS["checks"][c]["scenarios"]:
                tally = {k: 0 for k in RESULTS}
                acc = rej = 0
                for _, _, row in paneled:
                    p = row["panel"].get(c)
                    if not p:
                        continue
                    res = p["scenarios"][name]["result"]
                    tally[res] += 1
                    if res == "fail":
                        d = {a["check"]: a["decision"] for a in row["reviewer_2"].get("panel_response") or []}.get(c)
                        acc += d == "accepted"
                        rej += d == "rejected"
                md.append(f"| {c} | {name} | {tally['pass']} | {tally['fail']} | "
                          f"{tally['cannot_verify']} | {tally['n/a']} | {acc} | {rej} |")
    save(DATA / "11_p6_agreement.md", "\n".join(md) + "\n")

    readme = P6 / "README.md"
    if readme.exists():
        text = readme.read_text(encoding="utf-8")
        status = (f"## Status\n\nReviewed under P6 rules: **{len(revs)} of {len(qs)} questions** "
                  f"({len(rows)} of {sum(q['gap_count'] for q in qs)} suggestions), "
                  f"updated {now()}.\nNext: {' '.join(q['id'] for q in pending()[:5]) or 'none'}.\n")
        text = re.sub(r"## Status\n.*", status, text, flags=re.S) if "## Status" in text \
            else text.rstrip() + "\n\n" + status
        save(readme, text)
    print(f"{len(revs)} questions, {len(rows)} suggestions: {len(agree)} agree, "
          f"{len(disagree)} disagree.\n{DATA / '10_p6_tables.md'}\n{DATA / '11_p6_agreement.md'}")


# ---------------------------------------------------------------- main

def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("ingest"); p.add_argument("--html", required=True); p.add_argument("--force", action="store_true")
    p = sub.add_parser("scrape"); p.add_argument("--rpm", type=int, default=25); p.add_argument("--force", action="store_true")
    sub.add_parser("status")
    p = sub.add_parser("next"); p.add_argument("n", nargs="?", type=int, default=1)
    p = sub.add_parser("pack"); p.add_argument("qid")
    p = sub.add_parser("record"); p.add_argument("qid"); p.add_argument("--judge", type=int, choices=(1, 2), required=True); p.add_argument("--file", required=True)
    p = sub.add_parser("record-check"); p.add_argument("qid"); p.add_argument("--check", choices=CHECKS, required=True); p.add_argument("--file", required=True)
    sub.add_parser("tables")
    args = ap.parse_args()
    {"ingest": cmd_ingest, "scrape": cmd_scrape, "status": cmd_status, "next": cmd_next,
     "pack": cmd_pack, "record": cmd_record, "record-check": cmd_record_check,
     "tables": cmd_tables}[args.cmd](args)


if __name__ == "__main__":
    main()
