#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
webcalchub — 한국어·일본어 신뢰 페이지 10개를 만든다.

    python3 tools/build_trust_pages.py

  ko/about.html · ko/privacy.html · ko/terms.html · ko/disclaimer.html · ko/contact.html
  ja/about.html · ja/privacy.html · ja/terms.html · ja/disclaimer.html · ja/contact.html

본문은 tools/trust_ko.py · tools/trust_ja.py 에 있고, 여기서는 헤더·푸터(계산기
페이지와 같은 build_ko.footer() · build_ja.footer())·head·JSON-LD 를 조립해 쓴다.
sitemap.xml 에 빠진 신뢰 페이지 URL 을 추가한다(여러 번 돌려도 결과가 같다).
"""

import json
import re
import sys
from pathlib import Path

TOOLS = Path(__file__).resolve().parent
sys.path.insert(0, str(TOOLS))

import trust_ko  # noqa: E402
import trust_ja  # noqa: E402
import build_ko  # noqa: E402
import build_ja  # noqa: E402

ROOT = TOOLS.parent
BASE = "https://webcalchub.com"
ADSENSE = "ca-pub-7157750369380683"
SLUGS = ["about", "privacy", "terms", "disclaimer", "contact"]
LAST_MOD = "2026-12-23"

BRAND_SVG = (
    '<svg viewBox="0 0 24 24" fill="none"><path d="M4 19V13M9.5 19V8M15 19v-4.5M20.5 19V5" '
    'stroke="#7fe0b0" stroke-width="2.4" stroke-linecap="round"/></svg>'
)


def _esc_attr(s: str) -> str:
    return s.replace("&", "&amp;").replace('"', "&quot;")


def _ld(slug, p, lang):
    url = f"{BASE}/{lang}/{slug}"
    data = {
        "@context": "https://schema.org",
        "@type": p["ld_type"],
        "url": url,
        "name": p["ld_name"],
        "description": p["ld_desc"],
        "inLanguage": lang,
        "isPartOf": {"@type": "WebSite", "url": f"{BASE}/", "name": "WebCalcHub"},
    }
    return json.dumps(data, ensure_ascii=False, indent=2)


def head_ko(slug, p):
    ko = f"{BASE}/ko/{slug}"
    en = f"{BASE}/{slug}"
    ja = f"{BASE}/ja/{slug}"
    return f"""<!DOCTYPE html>
<html lang="ko">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{p['title']}</title>
<meta name="description" content="{_esc_attr(p['desc'])}">
<link rel="canonical" href="{ko}">
<link rel="alternate" hreflang="ko" href="{ko}">
<link rel="alternate" hreflang="en" href="{en}">
<link rel="alternate" hreflang="ja" href="{ja}">
<link rel="alternate" hreflang="x-default" href="{en}">
<meta name="robots" content="index, follow">
<meta name="theme-color" content="#0a1e33">
<meta property="og:type" content="website">
<meta property="og:site_name" content="WebCalcHub">
<meta property="og:locale" content="ko_KR">
<meta property="og:locale:alternate" content="en_US">
<meta property="og:locale:alternate" content="ja_JP">
<meta property="og:title" content="{_esc_attr(p['og_title'])}">
<meta property="og:description" content="{_esc_attr(p['og_desc'])}">
<meta property="og:url" content="{ko}">
<meta property="og:image" content="{BASE}/assets/img/og-cover.png">
<meta name="twitter:card" content="summary_large_image">
<meta name="twitter:title" content="{_esc_attr(p['og_title'])}">
<meta name="twitter:description" content="{_esc_attr(p['og_desc'])}">
<link rel="icon" href="../assets/img/favicon.svg" type="image/svg+xml">
<link rel="stylesheet" href="../assets/css/style.css">
<link rel="stylesheet" href="../assets/css/ko.css">
<script type="application/ld+json">
{_ld(slug, p, "ko")}
</script>
<!-- Google AdSense -->
<script async src="https://pagead2.googlesyndication.com/pagead/js/adsbygoogle.js?client={ADSENSE}" crossorigin="anonymous"></script>
</head>
<body>
<a class="skip-link" href="#main">본문으로 바로 가기</a>

<header class="site-header">
  <div class="container header-inner">
    <a class="brand" href="./" aria-label="WebCalcHub 홈">
      <span class="brand-mark" aria-hidden="true">
        {BRAND_SVG}
      </span>
      <span>WebCalcHub<small>배당금 계산기</small></span>
    </a>
    <div class="lang-switch" aria-label="언어 선택">
      <a href="/{slug}" hreflang="en" lang="en">EN</a>
      <span class="on" lang="ko">한국어</span>
      <a href="/ja/{slug}" hreflang="ja" lang="ja">日本語</a>
    </div>
    <button class="nav-toggle" aria-expanded="false" aria-controls="site-nav" aria-label="메뉴 열기"><span></span></button>
    <nav class="site-nav" id="site-nav" aria-label="주요 메뉴">
      <a href="./">배당금 계산기</a>
      <a href="./#ticker-calculators">인기 10종</a>
      <a href="./#tax">배당소득세</a>
      <a href="about">소개</a>
    </nav>
  </div>
</header>
"""


def head_ja(slug, p):
    ja = f"{BASE}/ja/{slug}"
    en = f"{BASE}/{slug}"
    ko = f"{BASE}/ko/{slug}"
    return f"""<!DOCTYPE html>
<html lang="ja">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{p['title']}</title>
<meta name="description" content="{_esc_attr(p['desc'])}">
<link rel="canonical" href="{ja}">
<link rel="alternate" hreflang="ja" href="{ja}">
<link rel="alternate" hreflang="en" href="{en}">
<link rel="alternate" hreflang="ko" href="{ko}">
<link rel="alternate" hreflang="x-default" href="{en}">
<meta name="robots" content="index, follow">
<meta name="theme-color" content="#0a1e33">
<meta property="og:type" content="website">
<meta property="og:site_name" content="WebCalcHub">
<meta property="og:locale" content="ja_JP">
<meta property="og:locale:alternate" content="en_US">
<meta property="og:locale:alternate" content="ko_KR">
<meta property="og:title" content="{_esc_attr(p['og_title'])}">
<meta property="og:description" content="{_esc_attr(p['og_desc'])}">
<meta property="og:url" content="{ja}">
<meta property="og:image" content="{BASE}/assets/img/og-cover.png">
<meta name="twitter:card" content="summary_large_image">
<meta name="twitter:title" content="{_esc_attr(p['og_title'])}">
<meta name="twitter:description" content="{_esc_attr(p['og_desc'])}">
<link rel="icon" href="../assets/img/favicon.svg" type="image/svg+xml">
<link rel="stylesheet" href="../assets/css/style.css">
<link rel="stylesheet" href="../assets/css/ja.css">
<script type="application/ld+json">
{_ld(slug, p, "ja")}
</script>
<!-- Google AdSense -->
<script async src="https://pagead2.googlesyndication.com/pagead/js/adsbygoogle.js?client={ADSENSE}" crossorigin="anonymous"></script>
</head>
<body>
<a class="skip-link" href="#main">本文へスキップ</a>

<header class="site-header">
  <div class="container header-inner">
    <a class="brand" href="./" aria-label="WebCalcHub ホーム">
      <span class="brand-mark" aria-hidden="true">
        {BRAND_SVG}
      </span>
      <span>WebCalcHub<small>配当金計算ツール</small></span>
    </a>
    <div class="lang-switch" aria-label="言語の切り替え">
      <a href="/{slug}" hreflang="en" lang="en">EN</a>
      <a href="/ko/{slug}" hreflang="ko" lang="ko">한국어</a>
      <span class="on" lang="ja">日本語</span>
    </div>
    <button class="nav-toggle" aria-expanded="false" aria-controls="site-nav" aria-label="メニューを開く"><span></span></button>
    <nav class="site-nav" id="site-nav" aria-label="メインメニュー">
      <a href="./">配当金計算ツール</a>
      <a href="./#ticker-calculators">人気10銘柄</a>
      <a href="./#tax">税金とNISA</a>
      <a href="about">運営者情報</a>
    </nav>
  </div>
</header>
"""


def _related(rel):
    cards = "\n".join(
        f"""        <a class="rel-card" href="{href}">
          <h3>{h3}</h3>
          <p>{body}</p>
          <p class="small"><span class="arrow">→</span> {cta}</p>
        </a>"""
        for href, h3, body, cta in rel
    )
    return cards


def main_html(slug, p):
    updated = f'\n      <p class="small muted">{p["updated"]}</p>' if p.get("updated") else ""
    if "aside" in p:
        card = f"""    <div class="calc-layout">
      <section class="card card-pad narrow-card">
        <div class="article" style="max-width:none">
{p['body']}
        </div>
      </section>
{p['aside']}
    </div>"""
    else:
        card = f"""    <section class="card card-pad narrow-card" style="margin-bottom:22px">
      <div class="article" style="max-width:none">
{p['body']}
      </div>
    </section>"""
    return f"""
<main id="main">
  <section class="hero">
    <div class="container">
      <span class="eyebrow">{p['eyebrow']}</span>
      <h1>{p['h1']}</h1>
      <p class="lede">{p['lede']}</p>{updated}
    </div>
  </section>

  <div class="container">
{card}

    <section class="section">
      <div class="rel-grid">
{_related(p['related'])}
      </div>
    </section>
  </div>
</main>

"""


def build_page(slug, p, lang):
    if lang == "ko":
        return (
            head_ko(slug, p)
            + main_html(slug, p)
            + build_ko.footer()
            + '\n<script src="../assets/js/ui.js"></script>\n</body>\n</html>\n'
        )
    return (
        head_ja(slug, p)
        + main_html(slug, p)
        + build_ja.footer()
        + '\n<script src="../assets/js/ui.js"></script>\n</body>\n</html>\n'
    )


def update_sitemap():
    path = ROOT / "sitemap.xml"
    xml = path.read_text(encoding="utf-8")
    added = []
    # 영문·번역본 모두 이번 수정에 lastmod 를 맞춘다
    for lang in ("", "ko/", "ja/"):
        for slug in SLUGS:
            loc = f"{BASE}/{lang}{slug}"
            pattern = re.compile(
                r"(<loc>" + re.escape(loc) + r"</loc>\s*<lastmod>)([^<]+)(</lastmod>)"
            )
            xml = pattern.sub(r"\g<1>" + LAST_MOD + r"\g<3>", xml)
    for lang in ("ko", "ja"):
        for slug in SLUGS:
            loc = f"{BASE}/{lang}/{slug}"
            if f"<loc>{loc}</loc>" in xml:
                continue
            prio = "0.4" if slug == "about" else "0.3"
            entry = f"""  <url>
    <loc>{loc}</loc>
    <lastmod>{LAST_MOD}</lastmod>
    <changefreq>yearly</changefreq>
    <priority>{prio}</priority>
  </url>"""
            xml = xml.replace("</urlset>", entry + "\n</urlset>")
            added.append(loc)
    # 英文の terms · disclaimer は旧 sitemap から抜けていた — contact の直後に入れる
    # (同じ位置に挿すので、逆順に回して terms → disclaimer の並びにする)
    for slug in ("disclaimer", "terms"):
        loc = f"{BASE}/{slug}"
        if f"<loc>{loc}</loc>" in xml:
            continue
        prio = "0.4" if slug == "about" else "0.3"
        entry = f"""  <url>
    <loc>{loc}</loc>
    <lastmod>{LAST_MOD}</lastmod>
    <changefreq>yearly</changefreq>
    <priority>{prio}</priority>
  </url>
"""
        m = re.search(
            r"  <url>\n    <loc>" + re.escape(BASE) + r"/contact</loc>\n.*?  </url>\n", xml, re.S
        )
        if m:
            xml = xml[: m.end()] + entry + xml[m.end():]
            added.append(loc)
    path.write_text(xml, encoding="utf-8")
    print(f"  sitemap.xml → {len(re.findall(r'<loc>', xml))} URLs (+{len(added)})")


def main():
    for slug in SLUGS:
        p = trust_ko.PAGES[slug]
        out = ROOT / "ko" / f"{slug}.html"
        out.write_text(build_page(slug, p, "ko"), encoding="utf-8")
        print(f"  ko/{slug}.html")
    for slug in SLUGS:
        p = trust_ja.PAGES[slug]
        out = ROOT / "ja" / f"{slug}.html"
        out.write_text(build_page(slug, p, "ja"), encoding="utf-8")
        print(f"  ja/{slug}.html")
    update_sitemap()


if __name__ == "__main__":
    main()
