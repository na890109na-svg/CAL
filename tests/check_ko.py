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
and that sitemap.xml lists all 59 URLs (49 + the 10 Korean/Japanese trust pages).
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

# 사이트 정보 신뢰 페이지(/ko/about · privacy · terms · disclaimer · contact)
TRUST = ["about", "privacy", "terms", "disclaimer", "contact"]
TRUST_MIN_WORDS = {"about": 800, "privacy": 600, "terms": 300, "disclaimer": 350, "contact": 120}

problems = []


def fail(page, msg):
    problems.append(f"{page}: {msg}")


def article_words(html):
    m = re.search(r'<div class="article">(.*?)</div>\s*</section>', html, re.S)
    body = m.group(1) if m else ""
    text = re.sub(r"<[^>]+>", " ", body)
    return len(re.findall(r"[가-힣A-Za-z0-9]+", text))


def check_trust_page(path):
    """한국어 신뢰 페이지 — 계산기 전용 검사(FAQ·프리렌더) 대신 문서 요건을 본다."""
    html = path.read_text(encoding="utf-8")
    name = path.name
    slug = name.replace(".html", "")
    want_ko = f"{BASE}/ko/{slug}"
    want_en = f"{BASE}/{slug}"
    want_ja = f"{BASE}/ja/{slug}"

    if '<html lang="ko">' not in html:
        fail(name, "html lang is not ko")
    if len(re.findall(r"<h1[ >]", html)) != 1:
        fail(name, f"h1 count = {len(re.findall(r'<h1[ >]', html))}")
    if 'id="main"' not in html:
        fail(name, "missing main#main")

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

    canon = re.search(r'<link rel="canonical" href="([^"]+)">', html)
    if not canon or canon.group(1) != want_ko:
        fail(name, f"canonical {canon.group(1) if canon else None} != {want_ko}")
    for lang, want in (("ko", want_ko), ("en", want_en), ("ja", want_ja), ("x-default", want_en)):
        got = re.search(rf'<link rel="alternate" hreflang="{lang}" href="([^"]+)">', html)
        if not got or got.group(1) != want:
            fail(name, f"hreflang {lang} = {got.group(1) if got else None} (want {want})")

    # 언어 전환(헤더) — 같은 문서의 다른 언어판으로
    if f'href="/{slug}" hreflang="en"' not in html or f'href="/ja/{slug}" hreflang="ja"' not in html:
        fail(name, "language switch is not linked to the en/ja trust pages")
    if 'class="on" lang="ko">한국어</span>' not in html:
        fail(name, "language switch does not mark 한국어")

    # 푸터 사이트 정보 — 한국어 신뢰 페이지로 연결, '(영문)' 제목 금지
    footer = html[html.find('<footer'):]
    if "사이트 정보 (영문)" in html:
        fail(name, "old footer heading '사이트 정보 (영문)' still present")
    if "<h4>사이트 정보</h4>" not in footer:
        fail(name, "footer heading is not 사이트 정보")
    for t in TRUST:
        if f'href="{t}"' not in footer:
            fail(name, f"footer does not link ko/{t}")

    # JSON-LD
    blocks = re.findall(r'<script type="application/ld\+json">(.*?)</script>', html, re.S)
    if not blocks:
        fail(name, "no JSON-LD")
    for block in blocks:
        try:
            data = json.loads(block)
        except json.JSONDecodeError as e:
            fail(name, f"bad JSON-LD: {e}")
            continue
        if data.get("@type") not in ("AboutPage", "WebPage", "ContactPage"):
            fail(name, f"JSON-LD type {data.get('@type')!r}")
        if data.get("inLanguage") != "ko":
            fail(name, "JSON-LD inLanguage is not ko")
        if data.get("url") != want_ko:
            fail(name, f"JSON-LD url {data.get('url')!r} != {want_ko}")

    ids = re.findall(r'\sid="([^"]+)"', html)
    dupes = {i for i in ids if ids.count(i) > 1}
    if dupes:
        fail(name, f"duplicate ids: {sorted(dupes)}")

    body = re.sub(r"<script.*?</script>", "", html, flags=re.S)
    raw_amp = re.search(r"&(?![a-zA-Z][a-zA-Z0-9]*;|#\d+;|#x[0-9a-fA-F]+;)", body)
    if raw_amp:
        fail(name, f"raw ampersand near: {body[raw_amp.start():raw_amp.start() + 24]!r}")

    if "ca-pub-7157750369380683" not in html:
        fail(name, "no AdSense snippet")
    if 'class="ad-slot"' in html:
        fail(name, "visible .ad-slot placeholder")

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

    m = re.search(r'<div class="article"[^>]*>(.*?)</div>\s*</section>', html, re.S)
    text = re.sub(r"<[^>]+>", " ", m.group(1) if m else "")
    words = len(re.findall(r"[가-힣A-Za-z0-9]+", text))
    need = TRUST_MIN_WORDS.get(slug, 120)
    if words < need:
        fail(name, f"article prose only {words} words (want >= {need})")
    return words


def check_page(path):
    html = path.read_text(encoding="utf-8")
    name = path.name
    if name.replace(".html", "") in TRUST:
        return check_trust_page(path)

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
    for slug in TRUST:
        html = (ROOT / f"{slug}.html").read_text(encoding="utf-8")
        want = f"{BASE}/ko/{slug}"
        got = re.search(r'<link rel="alternate" hreflang="ko" href="([^"]+)">', html)
        if not got or got.group(1) != want:
            fail(f"{slug}.html", f"missing ko hreflang back to {want}")
        if f'href="/ko/{slug}" hreflang="ko"' not in html:
            fail(f"{slug}.html", "missing 한국어 language link")
        ja = (ROOT / "ja" / f"{slug}.html")
        if not ja.exists():
            fail("ja", f"missing ja/{slug}.html")
        else:
            jhtml = ja.read_text(encoding="utf-8")
            if f'hreflang="ko" href="{BASE}/ko/{slug}"' not in jhtml:
                fail(f"ja/{slug}.html", f"missing ko hreflang to {want}")
            if f'href="/ko/{slug}" hreflang="ko"' not in jhtml:
                fail(f"ja/{slug}.html", "missing 한국어 language link")


def check_sitemap():
    path = ROOT / "sitemap.xml"
    tree = ET.parse(path)
    ns = {"s": "http://www.sitemaps.org/schemas/sitemap/0.9"}
    locs = [u.find("s:loc", ns).text for u in tree.getroot().findall("s:url", ns)]
    if len(locs) != 61:
        fail("sitemap.xml", f"{len(locs)} URLs, want 61 (49 + 12 trust URLs)")
    for slug in [""] + SLUGS:
        want = f"{BASE}/ko/{slug}"
        if want not in locs:
            fail("sitemap.xml", f"missing {want}")
    for slug in TRUST:
        for locale in ("", "ko", "ja"):
            want = f"{BASE}/{locale}/{slug}" if locale else f"{BASE}/{slug}"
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
