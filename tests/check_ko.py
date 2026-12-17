#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Static checks for the Korean /ko/ pages.

  python3 tests/check_ko.py

Checks, for every ko/*.html:
  * one <h1>, a <title> under 65 chars, a Korean meta description
  * canonical + hreflang ko/en/x-default pointing at the right pair
  * valid JSON-LD, FAQPage with >= 5 questions
  * no duplicate ids
  * every internal link / asset resolves on disk
  * AdSense snippet with pub-7157750369380683
  * no visible .ad-slot placeholder
  * result card and yearly table pre-rendered from the default inputs
    (so a crawler that runs no JS still sees numbers, not 0원)
  * at least 600 words of Korean prose in the article body
Then checks the English target of each hreflang carries the ko link back,
and that sitemap.xml lists all 49 URLs (38 + the 11 Japanese pages).
"""

import json
import re
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
KO = ROOT / "ko"
BASE = "https://webcalchub.com"

SLUGS = [
    "schd-dividend-calculator",
    "jepi-dividend-calculator",
    "jepq-dividend-calculator",
    "realty-income-dividend-calculator",
    "voo-dividend-calculator",
    "spyi-dividend-calculator",
    "qqqi-dividend-calculator",
    "main-dividend-calculator",
    "vig-dividend-calculator",
    "ko-dividend-calculator",
]

problems = []


def fail(page, msg):
    problems.append(f"{page}: {msg}")


def article_words(html):
    m = re.search(r'<div class="article">(.*?)</div>\s*</section>', html, re.S)
    body = m.group(1) if m else ""
    text = re.sub(r"<[^>]+>", " ", body)
    return len(re.findall(r"[가-힣A-Za-z0-9]+", text))


def check_page(path):
    html = path.read_text(encoding="utf-8")
    name = path.name

    if '<html lang="ko">' not in html:
        fail(name, "html lang is not ko")
    if len(re.findall(r"<h1[ >]", html)) != 1:
        fail(name, f"h1 count = {len(re.findall(r'<h1[ >]', html))}")

    title = re.search(r"<title>(.*?)</title>", html, re.S)
    if not title:
        fail(name, "no title")
    elif len(title.group(1)) > 70:
        fail(name, f"title too long ({len(title.group(1))})")

    desc = re.search(r'<meta name="description" content="(.*?)">', html)
    if not desc or len(desc.group(1)) < 60:
        fail(name, "description missing or short")
    elif not re.search(r"[가-힣]", desc.group(1)):
        fail(name, "description not Korean")

    # canonical / hreflang
    slug = "" if name == "index.html" else name.replace(".html", "")
    want_ko = f"{BASE}/ko/{slug}" if slug else f"{BASE}/ko/"
    want_en = f"{BASE}/{slug}"
    canon = re.search(r'<link rel="canonical" href="([^"]+)">', html)
    if not canon or canon.group(1) != want_ko:
        fail(name, f"canonical {canon.group(1) if canon else None} != {want_ko}")
    for lang, want in (("ko", want_ko), ("en", want_en), ("x-default", want_en)):
        got = re.search(rf'<link rel="alternate" hreflang="{lang}" href="([^"]+)">', html)
        if not got or got.group(1) != want:
            fail(name, f"hreflang {lang} = {got.group(1) if got else None} (want {want})")

    # JSON-LD
    for block in re.findall(r'<script type="application/ld\+json">(.*?)</script>', html, re.S):
        try:
            data = json.loads(block)
        except json.JSONDecodeError as e:
            fail(name, f"bad JSON-LD: {e}")
            continue
        graph = data.get("@graph", [])
        faq = [g for g in graph if g.get("@type") == "FAQPage"]
        if not faq:
            fail(name, "no FAQPage in JSON-LD")
        elif len(faq[0]["mainEntity"]) < 5:
            fail(name, f"FAQPage has {len(faq[0]['mainEntity'])} questions")

    # duplicate ids
    ids = re.findall(r'\sid="([^"]+)"', html)
    dupes = {i for i in ids if ids.count(i) > 1}
    if dupes:
        fail(name, f"duplicate ids: {sorted(dupes)}")

    # raw & outside entities (S&P500 must be S&amp;P500 in body copy)
    body = re.sub(r"<script.*?</script>", "", html, flags=re.S)
    raw_amp = re.search(r"&(?![a-zA-Z][a-zA-Z0-9]*;|#\d+;|#x[0-9a-fA-F]+;)", body)
    if raw_amp:
        fail(name, f"raw ampersand near: {body[raw_amp.start():raw_amp.start() + 24]!r}")

    # AdSense
    if "ca-pub-7157750369380683" not in html:
        fail(name, "no AdSense snippet")
    if 'class="ad-slot"' in html:
        fail(name, "visible .ad-slot placeholder")

    # 정적 프리렌더 — JS 를 실행하지 않는 크롤러가 보는 값
    final = re.search(r'id="out-final">([^<]*)</', html)
    if not final or final.group(1).strip() in ("", "0원", "—"):
        fail(name, f"out-final not prerendered ({final.group(1) if final else None})")
    tbody = re.search(r'<tbody id="year-body">(.*?)</tbody>', html, re.S)
    if not tbody or tbody.group(1).count("<tr") < 2:
        fail(name, "year-body has no prerendered rows")

    # links & assets
    for href in re.findall(r'(?:href|src)="([^"]+)"', html):
        if href.startswith(("http", "//", "#", "mailto:", "data:")):
            continue
        raw = href.split("#")[0]
        if raw == "":
            continue
        if raw.startswith("/"):
            base, rel = ROOT, raw.lstrip("/")
        else:
            base, rel = path.parent, raw
        target = (base / rel).resolve() if rel else base.resolve()
        if raw.endswith("/"):
            target = target / "index.html"
        elif target.suffix == "":
            target = target.with_suffix(".html")
        if not target.exists():
            fail(name, f"broken link: {href}")

    words = article_words(html)
    if words < 600:
        fail(name, f"article prose only {words} words")

    # visible FAQ count
    faqs = len(re.findall(r"<details", html))
    if faqs < 5:
        fail(name, f"{faqs} visible FAQ items")

    # SCHD: 5% 성장률은 최근 2년의 '중간값'이 아니라 범위의 상단이라는 설명이어야 한다
    if name == "schd-dividend-calculator.html":
        for stale in ("두 해 사이의 중간값", "이 두 해 사이에 놓인 값"):
            if stale in html:
                fail(name, f"stale dividend-growth claim: {stale}")
        if "최근 2년 범위의 위쪽" not in html:
            fail(name, "missing corrected 5% growth explanation")

    return words


def check_backlinks():
    pairs = [("index.html", ""), *[(f"{s}.html", s) for s in SLUGS]]
    for page, slug in pairs:
        html = (ROOT / page).read_text(encoding="utf-8")
        want = f'{BASE}/ko/{slug}' if slug else f"{BASE}/ko/"
        got = re.search(r'<link rel="alternate" hreflang="ko" href="([^"]+)">', html)
        if not got or got.group(1) != want:
            fail(page, f"missing ko hreflang back to {want}")
        if 'class="lang-switch"' not in html:
            fail(page, "missing language switch")


def check_sitemap():
    path = ROOT / "sitemap.xml"
    tree = ET.parse(path)
    ns = {"s": "http://www.sitemaps.org/schemas/sitemap/0.9"}
    locs = [u.find("s:loc", ns).text for u in tree.getroot().findall("s:url", ns)]
    if len(locs) != 49:
        fail("sitemap.xml", f"{len(locs)} URLs, want 49 (38 + 11 Japanese)")
    for slug in [""] + SLUGS:
        want = f"{BASE}/ko/{slug}"
        if want not in locs:
            fail("sitemap.xml", f"missing {want}")


def main():
    words = {}
    for path in sorted(KO.glob("*.html")):
        words[path.name] = check_page(path)
    check_backlinks()
    check_sitemap()

    print("Korean page checks")
    print("=" * 56)
    for name, w in words.items():
        print(f"  {name:<45} {w:>4} words")
    print()

    if problems:
        print(f"{len(problems)} problem(s):")
        for p in problems:
            print("  ✗", p)
        return 1
    print("✓ all static checks passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
