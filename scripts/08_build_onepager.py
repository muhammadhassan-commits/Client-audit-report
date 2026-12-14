# -*- coding: utf-8 -*-
"""Step 8: a one-page summary to send alongside the full report.

Usage: python3 scripts/08_build_onepager.py example.com
Writes: out/<domain>/report/<domain>-audit-one-pager.html

Everything on the page is read from out/<domain>/findings.json, so the counts,
the severities and the top issues cannot drift from the detailed report. The
page is built to the Wellows design system and is sized to print on one A4
sheet.
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from build_report import (CTA_URL, E, KIT_DIR, OUT_ROOT, font_face_css,  # noqa: E402
                          linkify_short, normalize_domain)

SEV_ORDER = ["Critical", "High", "Medium", "Low"]
SEV_CLASS = {"Critical": "s-critical", "High": "s-high",
             "Medium": "s-medium", "Low": "s-low"}


def counts(fd):
    """Verdict and severity tallies, read from the findings rather than typed."""
    verdict, severity = {}, {s: 0 for s in SEV_ORDER}
    for section in fd["sections"]:
        for check in section["checks"]:
            v = check["verdict"]
            verdict[v] = verdict.get(v, 0) + 1
            if v == "Issue":
                severity[check["severity"]] = severity.get(check["severity"], 0) + 1
    return verdict, severity


def build(domain):
    fd = json.loads((OUT_ROOT / domain / "findings.json").read_text(encoding="utf-8"))
    verdict, severity = counts(fd)
    total = sum(verdict.values())
    issues = verdict.get("Issue", 0)
    by_id = {c["id"]: c for s in fd["sections"] for c in s["checks"]}
    es = fd["executive_summary"]

    # Split on a full stop followed by a space, so an address such as
    # www.example.ai or a figure such as 1.5 does not cut the headline in half.
    parts = (es.get("headline") or "").split(". ")
    head_line = parts[0].rstrip(".") + "." if parts and parts[0] else ""
    head_rest = ". ".join(parts[1:])

    # The coloured bar across the top of the page, in verdict order.
    bands = [("Pass", verdict.get("Pass", 0), "var(--ok-mid)"),
             ("Critical", severity["Critical"], "var(--bad-mid)"),
             ("High", severity["High"], "#BE123C"),
             ("Medium", severity["Medium"], "var(--warn-mid)"),
             ("Low", severity["Low"], "var(--pale)"),
             ("Needs data", verdict.get("Needs client data", 0), "var(--line-stronger)"),
             ("Not tested", verdict.get("Not tested", 0), "var(--line)"),
             ("N/A", verdict.get("Not applicable", 0), "var(--line)")]
    bar = "".join(
        f'<span style="width:{n / total * 100:.3f}%;background:{colour}" '
        f'title="{E(label)}: {n}"></span>'
        for label, n, colour in bands if n)
    keys = "".join(
        f'<span class="key"><i style="background:{colour}"></i>{E(label)} <b>{n}</b></span>'
        for label, n, colour in bands if n)

    rows = []
    for n, item in enumerate(es.get("top_issues", []), 1):
        src = by_id.get(item["id"], {})
        sev = src.get("severity", "")
        who = item.get("who", "")
        rows.append(
            f'<tr><td class="num">{n}</td>'
            f'<td><span class="pill {SEV_CLASS.get(sev, "")}">{E(sev)}</span></td>'
            f'<td><b>{E(item["title"])}</b>'
            f'<span class="fix">{linkify_short(item.get("fix", ""))}</span></td>'
            f'<td class="who">{E(who)}</td>'
            f'<td class="cid">{E(item["id"])}</td></tr>')

    working = "".join(f"<li>{linkify_short(w)}</li>"
                      for w in (fd.get("working_well") or [])[:5])
    need = verdict.get("Needs client data", 0)
    pages = fd.get("method", {}).get("pages_crawled", "")

    html = f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="robots" content="noindex, nofollow, noarchive, nosnippet, noimageindex">
<title>{E(fd.get("client_name", domain))} audit summary</title>
<style>
{font_face_css()}
:root {{
  --brand: #0452F0; --brand-hover: #0452f0cf; --pale: #ABCEF6;
  --blue-fill: #EEF4FF; --blue-surface: #E6EEFE; --deep: #0047AB;
  --ink: #212529; --ink-2: #6C757D;
  --surface: #FFFFFF; --tint: #F4F5F7;
  --line: #E5E7EB; --line-stronger: #CED4DA;
  --ok: #065F46; --ok-bg: #ECFDF5; --ok-line: #A7F3D0; --ok-mid: #10B981;
  --bad: #881337; --bad-bg: #FFF1F2; --bad-line: #FECDD3; --bad-mid: #9F1239;
  --warn: #78350F; --warn-bg: #FFFBEB; --warn-line: #FDE68A; --warn-mid: #F59E0B;
  --font: "Parkinsans", -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
  color-scheme: light;
}}
* {{ box-sizing: border-box; }}
body {{ margin: 0; background: var(--tint); color: var(--ink);
  font-family: var(--font); font-size: 13px; line-height: 1.45;
  -webkit-font-smoothing: antialiased; }}
.sheet {{ max-width: 960px; margin: 24px auto; background: var(--surface);
  border: 1px solid var(--line); border-radius: 12px; padding: 28px 32px; }}
h1, h2, h3 {{ margin: 0; font-weight: 600; color: var(--ink); }}
a {{ color: var(--brand); }}
.top {{ display: flex; align-items: baseline; justify-content: space-between;
  gap: 16px; border-bottom: 1px solid var(--line); padding-bottom: 12px; }}
.mark {{ font-weight: 700; font-size: 17px; letter-spacing: -0.01em; }}
.mark span {{ color: var(--brand); }}
.meta {{ font-size: 12px; color: var(--ink-2); }}
h1 {{ font-size: 22px; line-height: 1.25; margin: 18px 0 0; max-width: 62ch; }}
.lead {{ margin: 8px 0 0; color: var(--ink-2); max-width: 78ch; }}
.score {{ display: flex; align-items: center; gap: 14px; margin: 18px 0 6px; }}
.score b {{ font-size: 30px; font-weight: 700; line-height: 1;
  font-variant-numeric: tabular-nums; }}
.score i {{ font-style: normal; font-size: 12px; color: var(--ink-2); }}
.bar {{ display: flex; height: 10px; border-radius: 9999px; overflow: hidden;
  background: var(--blue-fill); margin-top: 10px; }}
.bar span {{ display: block; }}
.keys {{ display: flex; flex-wrap: wrap; gap: 4px 16px; margin-top: 8px;
  font-size: 11.5px; color: var(--ink-2); }}
.key {{ display: inline-flex; align-items: center; gap: 5px; }}
.key i {{ width: 9px; height: 9px; border-radius: 3px; display: inline-block; }}
.key b {{ color: var(--ink); font-weight: 600; }}
h2 {{ font-size: 13px; letter-spacing: 0.06em; text-transform: uppercase;
  color: var(--brand); margin: 22px 0 8px; }}
table {{ width: 100%; border-collapse: collapse; }}
td {{ padding: 7px 8px 7px 0; border-bottom: 1px solid var(--line);
  vertical-align: top; }}
tr:last-child td {{ border-bottom: 0; }}
.num {{ width: 18px; color: var(--ink-2); font-variant-numeric: tabular-nums; }}
.who {{ width: 128px; color: var(--ink-2); font-size: 12px; }}
.cid {{ width: 42px; text-align: right; color: var(--ink-2); font-size: 12px; }}
.fix {{ display: block; color: var(--ink-2); margin-top: 2px; }}
.pill {{ display: inline-block; padding: 1px 7px; border-radius: 8px;
  font-size: 11px; font-weight: 600; white-space: nowrap; border: 1px solid; }}
.s-critical, .s-high {{ color: var(--bad); background: var(--bad-bg);
  border-color: var(--bad-line); }}
.s-medium {{ color: var(--warn); background: var(--warn-bg);
  border-color: var(--warn-line); }}
.s-low {{ color: var(--ink-2); background: var(--tint); border-color: var(--line); }}
.cols {{ display: grid; grid-template-columns: 1.35fr 1fr; gap: 24px; }}
ul {{ margin: 0; padding-left: 16px; }}
li {{ margin-bottom: 4px; }}
.panel {{ background: var(--blue-fill); border: 1px solid var(--blue-surface);
  border-radius: 12px; padding: 12px 14px; }}
.panel p {{ margin: 0 0 6px; }}
.foot {{ display: flex; align-items: center; justify-content: space-between;
  gap: 16px; margin-top: 22px; border-top: 1px solid var(--line);
  padding-top: 14px; }}
.cta {{ display: inline-block; background: var(--brand); color: #fff;
  text-decoration: none; font-weight: 600; padding: 9px 16px;
  border-radius: 8px; font-size: 13px; }}
.cta:hover {{ background: var(--brand-hover); }}
.cta:focus-visible, a:focus-visible {{ outline: 2px solid var(--brand);
  outline-offset: 2px; }}
.foot .meta {{ max-width: 52ch; }}
@media (max-width: 639px) {{
  .sheet {{ margin: 0; border: 0; border-radius: 0; padding: 20px 16px; }}
  .cols {{ grid-template-columns: 1fr; }}
  .who, .cid {{ display: none; }}
}}
@media print {{
  body {{ background: #fff; font-size: 10.5px; }}
  .sheet {{ margin: 0; max-width: none; border: 0; border-radius: 0; padding: 0; }}
  h1 {{ font-size: 19px; }}
  .score b {{ font-size: 26px; }}
  a {{ color: var(--ink); text-decoration: none; }}
  .cta {{ background: #fff; color: var(--ink); border: 1px solid var(--line); }}
  @page {{ size: A4; margin: 14mm; }}
}}
</style>
</head>
<body>
<main class="sheet">
  <div class="top">
    <div class="mark">Well<span>ows</span></div>
    <div class="meta">Technical SEO, AEO and GEO audit &middot;
      {E(fd.get("client_name", domain))} &middot; {E(fd.get("audit_date", ""))}</div>
  </div>

  <h1>{E(head_line)}</h1>
  <p class="lead">{E(head_rest)}</p>

  <div class="score">
    <b>{verdict.get("Pass", 0)}<i> of {total} checks pass</i></b>
    <i>{issues} issues found across {E(str(pages))} pages audited</i>
  </div>
  <div class="bar">{bar}</div>
  <div class="keys">{keys}</div>

  <h2>Start here: the {len(rows)} things to fix first</h2>
  <table>{"".join(rows)}</table>

  <div class="cols">
    <div>
      <h2>What is already working</h2>
      <ul>{working}</ul>
    </div>
    <div>
      <h2>What we need from you</h2>
      <div class="panel">
        <p><b>{need} checks</b> can only be answered from inside your own
          accounts, such as Search Console, the hosting dashboard and the CDN
          logs.</p>
        <p>The full report names the exact dashboard, filter and figure to look
          for in each case.</p>
      </div>
    </div>
  </div>

  <div class="foot">
    <div class="meta">Every number here is measured and is explained in full in
      the detailed report, which lists all {total} checks with the evidence and
      the exact fix for each.</div>
    <a class="cta" href="{E(CTA_URL)}" target="_blank"
       rel="noopener noreferrer">Book a walkthrough</a>
  </div>
</main>
</body>
</html>
"""
    out = OUT_ROOT / domain / "report" / f"{domain}-audit-one-pager.html"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(html, encoding="utf-8")
    if "—" in html:
        print("ERROR  em dash in the one pager")
    print(f"OK one pager -> {out}")
    print(f"   {verdict.get('Pass', 0)} of {total} pass, {issues} issues, "
          f"{len(rows)} top items, {need} needs client data")
    return out


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit("usage: python3 scripts/08_build_onepager.py example.com")
    build(normalize_domain(sys.argv[1]))
