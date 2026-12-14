"""Save the Lighthouse audits 05_performance.py asked for but PSI left out.

Some audits (render-blocking-resources, third-party-summary, the image and
cache ones) come back with scoreDisplayMode "notApplicable" or "informative"
and no displayValue, so the `if a in audits` filter in the collector drops
them. A report that cites a render-blocking or third-party number needs the
number in an evidence file, so this writes performance_extra.json beside it.
"""
import json
import os
import sys

import requests

sys.path.insert(0, os.path.dirname(__file__))
from common import OUT_ROOT, normalize_domain  # noqa: E402

API = "https://www.googleapis.com/pagespeedonline/v5/runPagespeed"
WANT = ["render-blocking-resources", "third-party-summary", "modern-image-formats",
        "uses-text-compression", "uses-long-cache-ttl", "legacy-javascript",
        "lcp-lazy-loaded", "duplicated-javascript", "uses-responsive-images",
        "largest-contentful-paint-element", "network-server-latency",
        "uses-rel-preconnect", "font-display", "dom-size"]


def main(domain, urls):
    key = os.environ.get("PSI_API_KEY")
    out = {"api_key_used": bool(key), "results": {}}
    for url in urls:
        params = [("url", url), ("strategy", "mobile"), ("category", "performance")]
        if key:
            params.append(("key", key))
        r = requests.get(API, params=params, timeout=180)
        if r.status_code != 200:
            out["results"][url] = {"error": f"HTTP {r.status_code}"}
            print(url, "HTTP", r.status_code, flush=True)
            continue
        audits = r.json().get("lighthouseResult", {}).get("audits", {})
        rows = {}
        for a in WANT:
            v = audits.get(a)
            if v is None:
                rows[a] = {"absent_from_response": True}
                continue
            items = ((v.get("details") or {}).get("items") or [])[:8]
            rows[a] = {"display": v.get("displayValue"), "score": v.get("score"),
                       "mode": v.get("scoreDisplayMode"), "numeric": v.get("numericValue"),
                       "items": items}
        out["results"][url] = rows
        print(url, "ok", flush=True)
    p = OUT_ROOT / normalize_domain(domain) / "data" / "performance_extra.json"
    p.write_text(json.dumps(out, indent=1), encoding="utf-8")
    print("OK ->", p)


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2:])
