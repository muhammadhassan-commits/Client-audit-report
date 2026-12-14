# -*- coding: utf-8 -*-
"""Extra slides for the client deck: the dashboard, the criticality list and
the JavaScript on/off page views.

These live beside 07_build_deck.py rather than inside it because they are the
parts that mirror the HTML report's opening dashboard, and keeping them in one
file makes it obvious which numbers have to agree with it.
"""
import collections
import math
import re

from PIL import Image
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import PP_ALIGN
from pptx.util import Emu, Inches, Pt

from common import OUT_ROOT, load_json


# OOXML stores a pie's start and end angle in 60000ths of a degree, and
# python-pptx divides a raw adjustment by 100000 before handing it over, so one
# degree arrives as 0.6. The preset default bears this out: adj2 is 16200000
# raw, which is 162.0 normalised and 270 degrees on screen. Setting degrees
# directly draws nonsense wedges, which is exactly what the first build did.
DEG = 0.6


def _ring(slide, cx, cy, d, segments, line_color, hole_fill):
    """A donut drawn as pie wedges with a filled hole, so it needs no images."""
    total = sum(v for _, v, _ in segments) or 1
    start = 0.0
    for _name, value, color in segments:
        if value <= 0:
            continue
        sweep = 360.0 * value / total
        sh = slide.shapes.add_shape(MSO_SHAPE.PIE, int(cx - d / 2), int(cy - d / 2),
                                    int(d), int(d))
        # Angles run clockwise from 3 o'clock, so shift by -90 to start at the top.
        sh.adjustments[0] = ((start - 90) % 360) * DEG
        sh.adjustments[1] = ((start + sweep - 90) % 360) * DEG
        sh.fill.solid()
        sh.fill.fore_color.rgb = color
        sh.line.color.rgb = hole_fill
        sh.line.width = Pt(1.0)
        sh.shadow.inherit = False
        start += sweep
    hole = slide.shapes.add_shape(MSO_SHAPE.OVAL, int(cx - d * 0.33), int(cy - d * 0.33),
                                  int(d * 0.66), int(d * 0.66))
    hole.fill.solid()
    hole.fill.fore_color.rgb = hole_fill
    hole.line.color.rgb = hole_fill
    hole.shadow.inherit = False


def dashboard_slide(prs, fd, counts, sev, n, helpers):
    """The three rings, the severity bars and the area bars, as in the report."""
    slide_base, textbox, rect, footer, fit = (helpers["slide_base"], helpers["textbox"],
                                              helpers["rect"], helpers["footer"],
                                              helpers["fit"])
    C = helpers["colors"]
    s, top = slide_base(prs, "Overview", "The whole audit on one slide")

    MARGIN, BODY_W = helpers["MARGIN"], helpers["BODY_W"]
    issues = counts.get("Issue", 0)
    judged = counts.get("Pass", 0) + issues
    score = round(100 * counts.get("Pass", 0) / judged) if judged else 0
    band = "Good" if score >= 80 else "Fair" if score >= 50 else "Poor"
    total = sum(counts.values())

    gap = Inches(0.26)
    cw = (BODY_W - 2 * gap) / 3
    card_h = Inches(2.72)
    CH = C["CHART"]

    cards = [
        ("Health score", [("Pass", counts.get("Pass", 0), CH["pass"]),
                          ("Rest", judged - counts.get("Pass", 0), CH["high"])],
         str(score), band,
         f"{counts.get('Pass', 0)} of {judged} checks that could be judged are passing"),
        ("Every check", [("Pass", counts.get("Pass", 0), CH["pass"]),
                         ("Issues", issues, CH["high"]),
                         ("Needs client data", counts.get("Needs client data", 0), CH["need"]),
                         ("Not tested", counts.get("Not tested", 0), CH["nt"]),
                         ("Not applicable", counts.get("Not applicable", 0), CH["low"])],
         str(total), "checks", None),
        ("Crawled URL status", [("2xx responses", helpers["crawled_ok"], CH["pass"])],
         str(helpers["crawled_ok"]), "URLs", None),
    ]
    for i, (head, segs, centre, sub, note) in enumerate(cards):
        x = MARGIN + i * (cw + gap)
        rect(s, x, top, cw, card_h, fill=C["WHITE"], line=C["LINE"], radius=True)
        textbox(s, x, top + Inches(0.12), cw, Inches(0.3), head, size=12.5, bold=True,
                color=C["INK"], align=PP_ALIGN.CENTER)
        # The middle card carries a 5-row legend, so its ring sits left of centre
        # and shrinks to leave room. The other two centre a larger ring.
        legend = (i == 1)
        d = Inches(1.28) if legend else Inches(1.5)
        ring_cx = x + (cw * 0.30 if legend else cw / 2)
        cy = top + Inches(0.5) + d / 2
        _ring(s, ring_cx, cy, d, segs, C["LINE"], C["WHITE"])
        tw = Inches(1.6)
        textbox(s, ring_cx - tw / 2, cy - Inches(0.3), tw, Inches(0.42), centre,
                size=24 if legend else 26, bold=True, color=C["INK"],
                align=PP_ALIGN.CENTER)
        textbox(s, ring_cx - tw / 2, cy + Inches(0.09), tw, Inches(0.26), sub, size=10,
                color=C["MUTED"], align=PP_ALIGN.CENTER)
        if note:
            textbox(s, x + Inches(0.12), top + card_h - Inches(0.6), cw - Inches(0.24),
                    Inches(0.52), note, size=9, color=C["MUTED"], align=PP_ALIGN.CENTER)
        if legend:
            lx = x + cw * 0.56
            lw = cw * 0.40
            ly = top + Inches(0.52)
            for name, value, color in segs:
                dot = s.shapes.add_shape(MSO_SHAPE.OVAL, int(lx), int(ly + Inches(0.055)),
                                         int(Inches(0.1)), int(Inches(0.1)))
                dot.fill.solid()
                dot.fill.fore_color.rgb = color
                dot.line.fill.background()
                dot.shadow.inherit = False
                name_w = lw - Inches(0.6)
                textbox(s, lx + Inches(0.17), ly, name_w, Inches(0.22),
                        name, size=8.5, color=C["MUTED"])
                textbox(s, lx + lw - Inches(0.42), ly, Inches(0.4), Inches(0.22),
                        str(value), size=8.5, bold=True, color=C["INK"],
                        align=PP_ALIGN.RIGHT)
                # "Needs client data" takes two lines in this column; the next
                # row moves down by a line so the two do not run together.
                wraps = (helpers["text_width"](name, 8.5) + helpers["TEXT_INSET"]
                         > name_w)
                ly += Inches(0.3) + (Inches(0.15) if wraps else 0)
        if i == 2:
            textbox(s, x + Inches(0.12), top + card_h - Inches(0.6), cw - Inches(0.24),
                    Inches(0.52), "All crawled pages returned a 2xx success response",
                    size=9, color=C["MUTED"], align=PP_ALIGN.CENTER)

    top += card_h + Inches(0.28)

    # Issues by severity, and where they sit, side by side.
    half = (BODY_W - gap) / 2
    textbox(s, MARGIN, top, half, Inches(0.26), "Issues by severity", size=11.5,
            bold=True, color=C["MUTED"])
    y = top + Inches(0.34)
    track = half - Inches(0.62)
    biggest = max([sev.get(k, 0) for k in ("Critical", "High", "Medium", "Low")] or [1]) or 1
    for name in ("Critical", "High", "Medium", "Low"):
        v = sev.get(name, 0)
        if not v:
            continue
        textbox(s, MARGIN, y, Inches(0.78), Inches(0.24), name, size=10, color=C["INK"])
        rect(s, MARGIN + Inches(0.8), y + Inches(0.05), track - Inches(0.8),
             Inches(0.14), fill=C["LINE"])
        rect(s, MARGIN + Inches(0.8), y + Inches(0.05),
             Emu(int((track - Inches(0.8)) * v / biggest)), Inches(0.14),
             fill=C["SEV"][name])
        textbox(s, MARGIN + track + Inches(0.06), y, Inches(0.5), Inches(0.24), str(v),
                size=10, bold=True, color=C["INK"])
        y += Inches(0.31)

    x2 = MARGIN + half + gap
    textbox(s, x2, top, half, Inches(0.26), "Where the issues are", size=11.5,
            bold=True, color=C["MUTED"])
    y = top + Inches(0.34)
    areas = []
    for sec in fd["sections"]:
        k = sum(1 for c in sec["checks"] if c["verdict"] == "Issue")
        urgent = sum(1 for c in sec["checks"] if c["verdict"] == "Issue"
                     and c.get("severity") in ("Critical", "High"))
        if k:
            areas.append((k, urgent, sec["title"]))
    areas.sort(reverse=True)
    top_areas = areas[:5]
    amax = top_areas[0][0] if top_areas else 1
    track2 = half - Inches(0.62)
    # The area names print in full. The name column grows to the longest name
    # shown, measured in Parkinsans, and the bars take what is left. A fixed
    # 26-character cut printed "Crawlability and indexati…" on a client slide.
    names = [" ".join(t.split()) for _, _, t in top_areas]
    text_width, size_to_fit = helpers["text_width"], helpers["size_to_fit"]
    widest = max((text_width(t, 9.5) for t in names), default=0)
    lab_w = max(Inches(1.9), min(Emu(int(widest + helpers["TEXT_INSET"])), Inches(3.0)))
    lab_size = size_to_fit(names, lab_w, 9.5, 8)
    bar_x = x2 + lab_w + Inches(0.05)
    bar_w = track2 - lab_w - Inches(0.05)
    for (k, urgent, _), title in zip(top_areas, names):
        textbox(s, x2, y, lab_w, Inches(0.24), title, size=lab_size, color=C["INK"])
        rect(s, bar_x, y + Inches(0.05), bar_w, Inches(0.14), fill=C["LINE"])
        rect(s, bar_x, y + Inches(0.05), Emu(int(bar_w * k / amax)), Inches(0.14),
             fill=C["CHART"]["high"] if urgent else C["CHART"]["med"])
        label = f"{k}" + (f"  {urgent} urgent" if urgent else "")
        textbox(s, x2 + track2 + Inches(0.06), y, Inches(0.9), Inches(0.24), label,
                size=9, bold=True, color=C["INK"])
        y += Inches(0.31)

    footer(s, fd["domain"], n)
    return s


def criticality_slides(prs, fd, n, helpers):
    """Every issue grouped by severity, so a reader sees the work in order."""
    slide_base, textbox, rect, footer, fit = (helpers["slide_base"], helpers["textbox"],
                                              helpers["rect"], helpers["footer"],
                                              helpers["fit"])
    C = helpers["colors"]
    MARGIN, BODY_W = helpers["MARGIN"], helpers["BODY_W"]
    H = helpers["H"]

    order = ("Critical", "High", "Medium", "Low")
    rows = []
    for name in order:
        for sec in fd["sections"]:
            for c in sec["checks"]:
                if c["verdict"] == "Issue" and c.get("severity") == name:
                    rows.append((name, c["id"], fit(c["check"], 54)))

    made, i = [], 0
    per = 16
    while i < len(rows):
        chunk = rows[i:i + per]
        part = "" if len(rows) <= per else f" {i // per + 1} of {-(-len(rows) // per)}"
        s, top = slide_base(prs, "What to check, by criticality",
                            f"All {len(rows)} issues in severity order{part}")
        y = top
        col_w = (BODY_W - Inches(0.4)) / 2
        for col, half in enumerate((chunk[:8], chunk[8:])):
            x = MARGIN + col * (col_w + Inches(0.4))
            y = top
            for sev_name, cid, title in half:
                rect(s, x, y + Inches(0.03), Inches(0.86), Inches(0.26),
                     fill=C["SEV"][sev_name], radius=True)
                textbox(s, x, y + Inches(0.055), Inches(0.86), Inches(0.24),
                        sev_name.upper(), size=7.5, bold=True, color=C["WHITE"],
                        align=PP_ALIGN.CENTER)
                textbox(s, x + Inches(0.95), y, Inches(0.5), Inches(0.28), cid,
                        size=10, bold=True, color=C["MUTED"])
                textbox(s, x + Inches(1.45), y, col_w - Inches(1.45), Inches(0.28),
                        title, size=10, color=C["INK"])
                y += Inches(0.33)
        n += 1
        footer(s, fd["domain"], n)
        made.append(s)
        i += per
    return made


def js_slides(prs, fd, domain, n, helpers):
    """The same with and without JavaScript comparison the HTML report shows."""
    slide_base, textbox, footer, fit = (helpers["slide_base"], helpers["textbox"],
                                        helpers["footer"], helpers["fit"])
    place = helpers["_place"]
    C = helpers["colors"]
    MARGIN, BODY_W, H = helpers["MARGIN"], helpers["BODY_W"], helpers["H"]

    shots = OUT_ROOT / domain / "data" / "shots"
    made = []
    if not shots.is_dir():
        return made
    rendered = (load_json(domain, "render.json") or {}).get("pages", {})
    by_slug = {re.sub(r"[^a-z0-9]+", "-", u.lower())[-60:]: u for u in rendered}

    for on in sorted(shots.glob("js-on-*.png")):
        off = shots / on.name.replace("js-on-", "js-off-", 1)
        if not off.is_file():
            continue
        slug = on.stem[len("js-on-"):]
        url = by_slug.get(slug)
        label = url.replace("https://", "").replace("http://", "") if url else domain
        s, top = slide_base(prs, fit(label.rstrip("/") or domain, 70),
                            "With and without JavaScript")

        note = ""
        entry = rendered.get(url) or {}
        jp = entry.get("js_parity") or {}
        pp = entry.get("painted_parity") or {}
        if jp:
            note = (f"With JavaScript off this page keeps "
                    f"{int(jp.get('words_share', 0) * 100)} percent of its words and "
                    f"{int(jp.get('links_share', 0) * 100)} percent of its links in its code.")
            painted = pp.get("words_share")
            if painted is not None and painted < 0.9:
                note += (f" On screen only {int(painted * 100)} percent of the visible words "
                         f"are drawn, because the rest sit in sections a script opens.")
        if note:
            textbox(s, MARGIN, top, BODY_W, Inches(0.42), note, size=11,
                    color=C["MUTED"])
            top += Inches(0.5)

        avail_h = H - top - Inches(0.75)
        col = (BODY_W - Inches(0.3)) / 2
        place(s, on, MARGIN, top, col, avail_h, "JavaScript on")
        place(s, off, MARGIN + col + Inches(0.3), top, col, avail_h, "JavaScript off")
        n += 1
        footer(s, fd["domain"], n)
        made.append(s)
    return made
