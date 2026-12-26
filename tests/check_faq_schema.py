#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Static check — visible FAQ markup vs FAQPage JSON-LD (en · ko · ja).

    python3 tests/check_faq_schema.py

Google requires the FAQPage structured data to repeat exactly what the page
shows. This walks every HTML page that carries a FAQPage block and compares
the <details> questions/answers in <div class="faq"> with the JSON-LD
mainEntity, after stripping tags and unescaping entities.

The English pages' FAQPage block is regenerated from the visible FAQ by
tools/deep_guides_en.py; the Korean and Japanese pages build both from the
same list (tools/ko_content.py · tools/ja_content.py). Run this after
tools/sync_html_from_market_data.py to make sure the two never drift.
"""

import html as H
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
problems = []


def strip(s: str) -> str:
    s = re.sub(r"</p>\s*<p[^>]*>", " ", s)
    s = re.sub(r"<[^>]+>", "", s)
    return re.sub(r"\s+", " ", H.unescape(s)).strip()


def visible_faq(html: str):
    m = re.search(r'<div class="faq">(.*?)</div>\s*</section>', html, re.S)
    if not m:
        return []
    out = []
    for det in re.findall(r"<details[^>]*>(.*?)</details>", m.group(1), re.S):
        q = re.search(r"<summary>(.*?)</summary>", det, re.S)
        a = re.search(r'<div class="a">(.*?)</div>', det, re.S)
        out.append((strip(q.group(1)) if q else "", strip(a.group(1)) if a else ""))
    return out


def ld_faq(html: str):
    out = []
    for block in re.findall(r'<script type="application/ld\+json">(.*?)</script>', html, re.S):
        try:
            data = json.loads(block)
        except json.JSONDecodeError:
            continue
        for g in data.get("@graph", [data]):
            if isinstance(g, dict) and g.get("@type") == "FAQPage":
                for item in g.get("mainEntity", []):
                    out.append((item.get("name", ""), item.get("acceptedAnswer", {}).get("text", "")))
    return out


def main() -> int:
    pages = sorted(list(ROOT.glob("*.html")) + list((ROOT / "ko").glob("*.html")) + list((ROOT / "ja").glob("*.html")))
    checked = 0
    for path in pages:
        html = path.read_text(encoding="utf-8")
        ld = ld_faq(html)
        if not ld:
            continue
        checked += 1
        vis = visible_faq(html)
        rel = str(path.relative_to(ROOT))
        if len(vis) != len(ld):
            problems.append(f"{rel}: {len(vis)} visible FAQ vs {len(ld)} FAQPage questions")
            continue
        for i, (v, l) in enumerate(zip(vis, ld)):
            if v[0] != l[0]:
                problems.append(f"{rel}: Q{i + 1} text differs: {v[0]!r} != {l[0]!r}")
                break
            if v[1] != l[1]:
                problems.append(f"{rel}: Q{i + 1} answer differs:\n    visible: {v[1][:120]!r}\n    jsonld : {l[1][:120]!r}")
                break
    print(f"FAQ schema check — {checked} page(s) with FAQPage")
    if problems:
        print(f"{len(problems)} problem(s):")
        for p in problems:
            print("  ✗", p)
        return 1
    print("✓ visible FAQ and FAQPage JSON-LD match on every page")
    return 0


if __name__ == "__main__":
    sys.exit(main())
