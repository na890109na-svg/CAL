#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Static checks for the Japanese /ja/ pages.

  python3 tests/check_ja.py

Checks, for every ja/*.html:
  * one <h1>, a <title> under 70 chars, a Japanese meta description
  * canonical + hreflang ja/en (+ ko where a Korean page exists) / x-default
  * valid JSON-LD in Japanese, FAQPage with >= 5 questions
  * no duplicate ids, no raw ampersands
  * every internal link / asset resolves on disk (including /terms, /disclaimer)
  * AdSense snippet with pub-7157750369380683
  * no visible .ad-slot placeholder
  * the Japanese tax model (28.284% / 新NISA) is on every calculator page
  * no 「株式数比例配分方式」 guidance on a US-listed ETF page (that receipt
    method is a domestic-stock rule and does not apply to 外国上場株)
  * at least 1,200 Japanese characters of prose in the article body
  * brand is WebCalcHub in the header/footer/og:site_name, and the old
    DiviCalc name is gone (code identifiers like window.DIVICALC_PAGE stay)
Then checks that each page's English (and Korean) counterpart links back,
and that sitemap.xml lists all 49 URLs.
"""

import json
import re
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
JA = ROOT / "ja"
BASE = "https://webcalchub.com"

sys.path.insert(0, str(ROOT / "tools"))
import ja_content as J  # noqa: E402

SLUGS = [t["slug"] for t in J.TICKERS]
KO_SLUGS = {
    "schd-dividend-calculator", "jepi-dividend-calculator", "jepq-dividend-calculator",
    "realty-income-dividend-calculator", "voo-dividend-calculator", "main-dividend-calculator",
    "ko-dividend-calculator",
}

problems = []


def fail(page, msg):
    problems.append(f"{page}: {msg}")


def article_chars(html):
    m = re.search(r'<div class="article">(.*?)</div>\s*</section>', html, re.S)
    body = m.group(1) if m else ""
    text = re.sub(r"<[^>]+>", "", body)
    return len(re.findall(r"[ぁ-んァ-ヶ一-龠A-Za-z0-9]", text))


def check_page(path):
    html = path.read_text(encoding="utf-8")
    name = path.name

    if '<html lang="ja">' not in html:
        fail(name, "html lang is not ja")
    if len(re.findall(r"<h1[ >]", html)) != 1:
        fail(name, f"h1 count = {len(re.findall(r'<h1[ >]', html))}")

    title = re.search(r"<title>(.*?)</title>", html, re.S)
    if not title:
        fail(name, "no title")
    elif len(title.group(1)) > 70:
        fail(name, f"title too long ({len(title.group(1))})")

    desc = re.search(r'<meta name="description" content="(.*?)">', html)
    if not desc or len(desc.group(1)) < 70:
        fail(name, "description missing or short")
    elif not re.search(r"[ぁ-んァ-ヶ一-龠]", desc.group(1)):
        fail(name, "description not Japanese")

    # brand: WebCalcHub everywhere visible; old name DiviCalc gone
    if "DiviCalc" in html:
        fail(name, "old brand DiviCalc left in page")
    if '<meta property="og:site_name" content="WebCalcHub">' not in html:
        fail(name, "og:site_name is not WebCalcHub")
    if '<a class="brand" href="./" aria-label="WebCalcHub ホーム">' not in html:
        fail(name, "header brand is not WebCalcHub")
    if "<span>WebCalcHub<small>" not in html:
        fail(name, "header wordmark is not WebCalcHub")
    if '<span>© <span data-year>2026</span> WebCalcHub</span>' not in html:
        fail(name, "footer copyright is not WebCalcHub")

    slug = "" if name == "index.html" else name.replace(".html", "")
    want_ja = f"{BASE}/ja/{slug}"
    want_en = f"{BASE}/{slug}"
    canon = re.search(r'<link rel="canonical" href="([^"]+)">', html)
    if not canon or canon.group(1) != want_ja:
        fail(name, f"canonical {canon.group(1) if canon else None} != {want_ja}")

    alternates = {
        m.group(1): m.group(2)
        for m in re.finditer(r'<link rel="alternate" hreflang="([^"]+)" href="([^"]+)">', html)
    }
    if alternates.get("ja") != want_ja:
        fail(name, f"hreflang ja = {alternates.get('ja')} (want {want_ja})")
    if alternates.get("en") != want_en:
        fail(name, f"hreflang en = {alternates.get('en')} (want {want_en})")
    if alternates.get("x-default") != want_en:
        fail(name, f"hreflang x-default = {alternates.get('x-default')}")
    if slug in KO_SLUGS:
        want_ko = f"{BASE}/ko/{slug}"
        if alternates.get("ko") != want_ko:
            fail(name, f"hreflang ko = {alternates.get('ko')} (want {want_ko})")
    elif slug and "ko" in alternates and alternates["ko"] != f"{BASE}/ko/":
        fail(name, f"hreflang ko should point at the hub, got {alternates['ko']}")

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
        else:
            if len(faq[0]["mainEntity"]) < 5:
                fail(name, f"FAQPage has {len(faq[0]['mainEntity'])} questions")
            if faq[0].get("inLanguage") != "ja":
                fail(name, "FAQPage not inLanguage ja")
        app = [g for g in graph if g.get("@type") == "WebApplication"]
        if not app or app[0].get("inLanguage") != "ja":
            fail(name, "WebApplication missing or not ja")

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

    chars = article_chars(html)
    if chars < 1200:
        fail(name, f"article prose only {chars} chars")

    faqs = len(re.findall(r"<details", html))
    if faqs < 5:
        fail(name, f"{faqs} visible FAQ items")

    if slug:
        for needle in ("28.284", "新NISA", "20.315"):
            if needle not in html:
                fail(name, f"missing tax explainer: {needle}")
        if any(stale in html for stale in (
            "「株式数比例配分方式」を選んでおく必要があります",
            "必ず「株式数比例配分方式」を選んでください",
            "株式数比例配分方式（証券口座での受け取り）にしている場合だけ",
        )):
            fail(name, "domestic-stock 株式数比例配分方式 requirement left on a US-listed ETF page")
        if 'id="in-tax"' not in html or 'id="p100-monthly"' not in html or 'id="p1000-monthly"' not in html:
            fail(name, "calculator outputs missing")
        if "100万円" not in html or "1,000万円" not in html:
            fail(name, "100万円 / 1,000万円 cards missing")
    else:
        # ハブの SCHD プリセットは market-data.json の分配金利回りを小数2桁で出す（1桁丸めとの混用禁止）
        _schd = J.load_market()["tickers"]["SCHD"]
        _y = _schd["annualDividend"] / _schd["price"] * 100
        _want = f"{_y:.2f}%"
        if _want not in html:
            fail(name, f"hub SCHD preset does not show {_want}")
        if re.search(r"(?<![\d.])" + re.escape(f"{_y:.1f}") + r"\s*%", html):
            fail(name, f"hub SCHD yield rounded to one decimal (want {_want})")
        if any(stale in html for stale in (
            "「株式数比例配分方式」を選んでおく必要があります",
            "必ず「株式数比例配分方式」を選んでください",
            "株式数比例配分方式（証券口座での受け取り）にしている場合だけ",
        )):
            fail(name, "domestic-stock 株式数比例配分方式 requirement left on the hub")

    return chars


def check_backlinks():
    targets = [("index.html", "", "/ja/")]
    targets += [
        (f"{slug}.html", slug, f"/ja/{slug}") for slug in SLUGS
    ]
    for page, slug, ja_path in targets:
        path = ROOT / page
        html = path.read_text(encoding="utf-8")
        want = f"{BASE}{ja_path}"
        got = re.search(r'<link rel="alternate" hreflang="ja" href="([^"]+)">', html)
        if not got or got.group(1) != want:
            fail(page, f"missing ja hreflang back to {want}")
        if f'href="{ja_path}" hreflang="ja"' not in html:
            fail(page, "missing 日本語 language link")

    for slug in KO_SLUGS:
        path = ROOT / "ko" / f"{slug}.html"
        html = path.read_text(encoding="utf-8")
        if f'hreflang="ja" href="{BASE}/ja/{slug}"' not in html:
            fail(f"ko/{slug}.html", "missing ja hreflang")
        if f'href="/ja/{slug}" hreflang="ja"' not in html:
            fail(f"ko/{slug}.html", "missing 日本語 language link")

    ko_hub = (ROOT / "ko" / "index.html").read_text(encoding="utf-8")
    if f'hreflang="ja" href="{BASE}/ja/"' not in ko_hub:
        fail("ko/index.html", "missing ja hreflang")
    if 'href="/ja/" hreflang="ja"' not in ko_hub:
        fail("ko/index.html", "missing 日本語 language link")


def check_sitemap():
    path = ROOT / "sitemap.xml"
    tree = ET.parse(path)
    ns = {"s": "http://www.sitemaps.org/schemas/sitemap/0.9"}
    locs = [u.find("s:loc", ns).text for u in tree.getroot().findall("s:url", ns)]
    if len(locs) != 49:
        fail("sitemap.xml", f"{len(locs)} URLs, want 49")
    for slug in [""] + SLUGS:
        want = f"{BASE}/ja/{slug}"
        if want not in locs:
            fail("sitemap.xml", f"missing {want}")


def check_brand_assets():
    fav = (ROOT / "assets" / "img" / "favicon.svg").read_text(encoding="utf-8")
    if 'aria-label="DiviCalc"' in fav:
        fail("favicon.svg", "old brand DiviCalc in aria-label")
    if 'aria-label="WebCalcHub"' not in fav:
        fail("favicon.svg", "aria-label is not WebCalcHub")
    for rel in ("assets/css/style.css", "assets/css/ja.css", "assets/css/ko.css",
                "tools/build_ja.py", "tools/ja_content.py", "tools/build_ko.py"):
        if "DiviCalc" in (ROOT / rel).read_text(encoding="utf-8"):
            fail(rel, "old brand DiviCalc left")
    og = ROOT / "assets" / "img" / "og-cover.png"
    if not og.exists() or og.stat().st_size < 100_000:
        fail("og-cover.png", "missing or suspiciously small")


def main():
    chars = {}
    for path in sorted(JA.glob("*.html")):
        chars[path.name] = check_page(path)
    check_backlinks()
    check_sitemap()
    check_brand_assets()

    print("Japanese page checks")
    print("=" * 56)
    for name, c in chars.items():
        print(f"  {name:<45} {c:>5} chars")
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
