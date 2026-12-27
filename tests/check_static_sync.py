#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Static consistency — every baked-in number equals assets/data/market-data.json.

    python3 tests/check_static_sync.py

Covers the three language trees (/, /ko/, /ja/) and the JS fallbacks:
  * window.DIVICALC_PAGE / input values / snapshots / ticker cards
  * hub presets, default inputs and the 10-row comparison tables (ko · ja)
  * English $10,000 share counts and "pays roughly $N a year" prose
  * 기준일 — every data date on the page is the market-data asOf / fxAsOf / jpyAsOf
    (ko ISO dates, ja 2026年12月…日, en "Dec 18, 2026"; no "Dec 16–17" ranges)
  * ja FX example is the rounded assumption 160→150 円 = 約6%
  * assets/js/ko-core.js · ja-core.js · page-snowball.js fallbacks

Run after tools/sync_html_from_market_data.py. Exit 0 when everything agrees.
"""

from __future__ import annotations

import json
import re
import sys
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MARKET = json.loads((ROOT / "assets" / "data" / "market-data.json").read_text(encoding="utf-8"))
T = MARKET["tickers"]
ASOF = MARKET["asOf"]
USDKRW = float(MARKET["usdkrw"])
FX_KRW = int(round(USDKRW))
FX_DATE = MARKET.get("fxAsOf") or ASOF
USDJPY = float(MARKET["usdjpy"])
JPY_DATE = MARKET.get("jpyAsOf") or ASOF

KO_TAX = 15.0
JA_TAX_SPECIFIC = 28.284

MONTHS = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")

SLUGS = {
    "schd": "SCHD", "jepi": "JEPI", "jepq": "JEPQ", "vym": "VYM", "vig": "VIG",
    "realty-income": "O", "ko": "KO", "qyld": "QYLD", "spyd": "SPYD", "divo": "DIVO",
    "dgro": "DGRO", "hdv": "HDV", "voo": "VOO", "spyi": "SPYI", "qqqi": "QQQI",
    "main": "MAIN", "arcc": "ARCC", "abbv": "ABBV", "pep": "PEP", "mo": "MO",
}
HUB_PRESETS = {"schd": ("SCHD", 5, 5), "jepi": ("JEPI", 1.5, 3), "voo": ("VOO", 5.5, 6), "o": ("O", 2.5, 3)}

# 계산기가 없는 사이트 정보 신뢰 페이지 — 시세·프리셋 동기화 검사 대상이 아니다.
TRUST = {"about.html", "privacy.html", "terms.html", "disclaimer.html", "contact.html"}

problems: list[str] = []


def fail(page: str, msg: str) -> None:
    problems.append(f"{page}: {msg}")


def rnd(v: float) -> int:
    """JS Math.round / 반올림 (0.5 → 위)."""
    return int(Decimal(v).quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def yld(sym: str) -> float:
    return round(T[sym]["annualDividend"] / T[sym]["price"] * 100, 2)


def en_date(iso: str) -> str:
    y, m, d = iso.split("-")
    return f"{MONTHS[int(m) - 1]} {int(d)}, {y}"


def jp_date(iso: str) -> str:
    y, m, d = iso.split("-")
    return f"{int(y)}年{int(m)}月{int(d)}日"


def gnum(v: float) -> str:
    return f"{v:g}"


def preset_of(html: str) -> dict | None:
    m = re.search(r"window\.DIVICALC_PAGE\s*=\s*(\{.*?\});", html)
    return json.loads(m.group(1)) if m else None


def text_of(html: str, element_id: str) -> str | None:
    m = re.search(r'id="' + re.escape(element_id) + r'"[^>]*>([^<]*)<', html)
    return m.group(1).strip() if m else None


def input_value(html: str, element_id: str) -> str | None:
    m = re.search(r'id="' + re.escape(element_id) + r'"[^>]*\bvalue="([^"]*)"', html)
    return m.group(1) if m else None


def check_tick_cards(name: str, html: str) -> None:
    for m in re.finditer(
        r'<span class="tick-sym">([A-Z.]+)</span><span class="tick-yield">([\d.]+)%</span>', html
    ):
        sym, shown = m.group(1), float(m.group(2))
        if sym in T and abs(shown - yld(sym)) > 0.005:
            fail(name, f"tick card {sym} yield {shown}% != {yld(sym):.2f}%")


def check_ko_dates(name: str, html: str) -> None:
    for d in set(re.findall(r"\b\d{4}-\d{2}-\d{2}\b", html)):
        if d not in (ASOF, FX_DATE):
            fail(name, f"data date {d} != {ASOF} / {FX_DATE}")


def check_ja_dates(name: str, html: str) -> None:
    allowed = {
        jp_date(ASOF), jp_date(JPY_DATE),
        "2024年10月11日",   # SCHD 3:1 split (historical fact)
        "2026年4月29日",    # HDV 5-for-1 split
        "2026年6月16日",    # HDV quarterly → monthly distribution switch
    }
    for d in set(re.findall(r"\d{4}年\d{1,2}月\d{1,2}日", html)):
        if d not in allowed:
            fail(name, f"date {d} != {jp_date(ASOF)}")


# --------------------------------------------------------------------------- EN

def check_en() -> None:
    date_str = en_date(ASOF)
    for slug, sym in SLUGS.items():
        name = f"{slug}-dividend-calculator.html"
        html = (ROOT / name).read_text(encoding="utf-8")
        e = T[sym]
        y = yld(sym)
        p = preset_of(html)
        if not p:
            fail(name, "no window.DIVICALC_PAGE")
            continue
        if abs(float(p["price"]) - e["price"]) > 1e-9:
            fail(name, f"preset price {p['price']} != {e['price']}")
        if abs(float(p["perShare"]) - e["annualDividend"]) > 1e-9:
            fail(name, f"preset perShare {p['perShare']} != {e['annualDividend']}")
        if abs(float(p["yieldPct"]) - y) > 0.005:
            fail(name, f"preset yield {p['yieldPct']} != {y:.2f}")
        if int(p.get("paymentsPerYear") or 0) != int(e["paymentsPerYear"]):
            fail(name, f"preset payments {p.get('paymentsPerYear')} != {e['paymentsPerYear']}")

        iv = input_value(html, "in-yield")
        if iv is None or abs(float(iv) - y) > 0.005:
            fail(name, f"in-yield {iv} != {y:.2f}")
        if text_of(html, "snap-price") != f"${e['price']:,.2f}":
            fail(name, f"snap-price {text_of(html, 'snap-price')} != ${e['price']:,.2f}")
        if text_of(html, "snap-per-share") != f"${e['annualDividend']:,.2f}":
            fail(name, f"snap-per-share {text_of(html, 'snap-per-share')} != ${e['annualDividend']:,.2f}")
        if text_of(html, "snap-yield") != f"{y:.2f}%":
            fail(name, f"snap-yield {text_of(html, 'snap-yield')} != {y:.2f}%")
        if text_of(html, "snap-price-date") != f"close {date_str}":
            fail(name, f"snap-price-date {text_of(html, 'snap-price-date')} != close {date_str}")
        hint = text_of(html, "yield-hint") or ""
        if f"{y:.2f}%" not in hint or f"${e['price']:,.2f}" not in hint or date_str not in hint:
            fail(name, f"yield-hint out of date: {hint[:90]}")

        # $10,000 파생 값 — 보유 주식 수와 연 배당
        shares = 10000 / e["price"]
        gross = 10000 * e["annualDividend"] / e["price"]
        # 표시는 20주 미만이면 소수 한 자리, 이상이면 정수 반올림 (_fmt_shares)
        share_tol = 0.51 if shares >= 20 else max(0.15, shares * 0.01)
        for sm in re.finditer(r"buys about ([\d.]+) shares", html):
            shown = float(sm.group(1))
            if abs(shown - shares) > share_tol:
                fail(name, f"shares {shown} != {shares:.2f}")
        for am in re.finditer(r"pays roughly \$([\d,]+) a year before tax", html):
            shown = int(am.group(1).replace(",", ""))
            if shown != rnd(gross):
                fail(name, f"annual payout ${shown} != ${rnd(gross)}")

        # 남아 있으면 안 되는 날짜 범위 표기
        if re.search(r"Dec \d{1,2}[–-]\d{1,2}, 2026", html):
            fail(name, "leftover Dec date range")
        for bad in ("Dec 15, 2026", "Dec 16, 2026", "Dec 17, 2026"):
            if bad in html:
                fail(name, f"stale date {bad}")

        check_tick_cards(name, html)

    # 허브
    hub = (ROOT / "index.html").read_text(encoding="utf-8")
    for key, (sym, dg, pg) in HUB_PRESETS.items():
        m = re.search(
            r'<button[^>]*data-preset="' + key + r'"[^>]*>\s*<span class="p-name">[^<]*</span>'
            r'<span class="p-meta">([^<]*)</span>',
            hub,
        )
        want = f"{yld(sym):.2f}% yield · {gnum(dg)}% div growth"
        if not m or m.group(1) != want:
            fail("index.html", f"preset {key} meta {m.group(1) if m else None!r} != {want!r}")
    if abs(float(input_value(hub, "in-yield") or 0) - yld("SCHD")) > 0.005:
        fail("index.html", f"in-yield {input_value(hub, 'in-yield')} != SCHD {yld('SCHD'):.2f}")
    if input_value(hub, "in-divgrowth") != gnum(HUB_PRESETS["schd"][1]):
        fail("index.html", f"in-divgrowth {input_value(hub, 'in-divgrowth')}")
    if input_value(hub, "in-pricegrowth") != gnum(HUB_PRESETS["schd"][2]):
        fail("index.html", f"in-pricegrowth {input_value(hub, 'in-pricegrowth')}")
    if f"Trailing yields checked {date_str}" not in hub:
        fail("index.html", f"missing 'Trailing yields checked {date_str}'")
    if f"about {yld('SCHD'):.1f}%" not in hub or f"about {yld('JEPI'):.1f}%" not in hub:
        fail("index.html", "preset explainer paragraph is stale")
    check_tick_cards("index.html", hub)


# --------------------------------------------------------------------------- KO

def check_ko() -> None:
    hub = (ROOT / "ko" / "index.html").read_text(encoding="utf-8")
    check_ko_dates("ko/index.html", hub)
    check_tick_cards("ko/index.html", hub)

    for key, (sym, _, _) in HUB_PRESETS.items():
        m = re.search(
            r'<button[^>]*data-preset="' + key + r'"[^>]*>\s*<span class="p-name">[^<]*</span>'
            r'<span class="p-meta">([^<]*)</span>',
            hub,
        )
        if not m or f"{yld(sym):.2f}% 배당률" not in m.group(1):
            fail("ko/index.html", f"preset {key} meta {m.group(1) if m else None!r}")
    if abs(float(input_value(hub, "in-yield") or 0) - yld("SCHD")) > 0.005:
        fail("ko/index.html", f"in-yield {input_value(hub, 'in-yield')} != {yld('SCHD'):.2f}")
    if input_value(hub, "in-fx") != str(FX_KRW):
        fail("ko/index.html", f"in-fx {input_value(hub, 'in-fx')} != {FX_KRW}")
    if f"환율은 {FX_KRW:,}원" not in hub:
        fail("ko/index.html", "comparison intro exchange rate stale")

    rows = re.findall(
        r'<tr><td><a href="([a-z-]+)">([A-Z]+)</a></td><td>[^<]*</td><td>([\d.]+)%</td><td>[^<]*</td>'
        r'<td>([\d,]+)원</td><td>([\d,]+)원</td></tr>',
        hub,
    )
    if len(rows) != 10:
        fail("ko/index.html", f"comparison table rows {len(rows)} != 10")
    for slug, sym, shown_y, m10, m100 in rows:
        e = T[sym]
        rate = e["annualDividend"] / e["price"]
        want_y = yld(sym)
        want10 = int(round(10_000_000 * rate * (1 - KO_TAX / 100) / 12))
        want100 = int(round(100_000_000 * rate * (1 - KO_TAX / 100) / 12))
        if abs(float(shown_y) - want_y) > 0.005:
            fail("ko/index.html", f"table {sym} yield {shown_y} != {want_y:.2f}")
        if int(m10.replace(",", "")) != want10:
            fail("ko/index.html", f"table {sym} monthly10 {m10} != {want10:,}")
        if int(m100.replace(",", "")) != want100:
            fail("ko/index.html", f"table {sym} monthly100 {m100} != {want100:,}")

    for path in sorted((ROOT / "ko").glob("*.html")):
        if path.name == "index.html" or path.name in TRUST:
            continue
        name = f"ko/{path.name}"
        html = path.read_text(encoding="utf-8")
        check_ko_dates(name, html)
        check_tick_cards(name, html)
        p = preset_of(html)
        if not p:
            fail(name, "no window.DIVICALC_PAGE")
            continue
        sym = p["ticker"]
        e = T[sym]
        y = yld(sym)
        if abs(float(p["yieldPct"]) - y) > 0.005:
            fail(name, f"preset yield {p['yieldPct']} != {y:.2f}")
        if abs(float(p["price"]) - e["price"]) > 1e-9:
            fail(name, f"preset price {p['price']} != {e['price']}")
        if abs(float(p["perShare"]) - e["annualDividend"]) > 1e-9:
            fail(name, f"preset perShare {p['perShare']} != {e['annualDividend']}")
        if int(p.get("fx") or 0) != FX_KRW:
            fail(name, f"preset fx {p.get('fx')} != {FX_KRW}")
        if text_of(html, "snap-price") != f"${e['price']:,.2f}":
            fail(name, f"snap-price {text_of(html, 'snap-price')} != ${e['price']:,.2f}")
        if text_of(html, "snap-yield") != f"{y:.2f}%":
            fail(name, f"snap-yield {text_of(html, 'snap-yield')} != {y:.2f}%")
        if text_of(html, "snap-price-date") != f"{ASOF} 종가":
            fail(name, f"snap-price-date {text_of(html, 'snap-price-date')} != {ASOF} 종가")
        if text_of(html, "snap-fx") != f"{FX_KRW:,}원 / $1":
            fail(name, f"snap-fx {text_of(html, 'snap-fx')}")
        if input_value(html, "in-fx") != str(FX_KRW):
            fail(name, f"in-fx {input_value(html, 'in-fx')} != {FX_KRW}")
        if input_value(html, "in-yield") is None or abs(float(input_value(html, "in-yield")) - y) > 0.005:
            fail(name, f"in-yield {input_value(html, 'in-yield')} != {y:.2f}")
        rate = e["annualDividend"] / e["price"]
        net10 = int(round(10_000_000 * rate * (1 - KO_TAX / 100)))
        # ko_content·실시간 계산기(ko-core.js)는 세후 연 배당을 반올림하기 전 값에서 /12 한다.
        # net10을 먼저 반올림하면 0.5 경계에서 1원이 어긋난다(예: 134,849.68 → 11,237.47 = 11,237).
        month10 = int(round(10_000_000 * rate * (1 - KO_TAX / 100) / 12))
        if f"{net10:,}원" not in html:
            fail(name, f"prose missing net10 {net10:,}원")
        if f"{month10:,}원" not in html:
            fail(name, f"prose missing monthly10 {month10:,}원")

    # JS fallback
    js = (ROOT / "assets" / "js" / "ko-core.js").read_text(encoding="utf-8")
    if not re.search(r"var FX_DEFAULT = " + str(FX_KRW) + r";", js):
        fail("ko-core.js", f"FX_DEFAULT != {FX_KRW}")
    if f'var FX_DATE = "{FX_DATE}";' not in js:
        fail("ko-core.js", f"FX_DATE != {FX_DATE}")


# --------------------------------------------------------------------------- JA

def check_ja() -> None:
    hub = (ROOT / "ja" / "index.html").read_text(encoding="utf-8")
    check_ja_dates("ja/index.html", hub)
    check_tick_cards("ja/index.html", hub)

    for key, (sym, _, _) in HUB_PRESETS.items():
        m = re.search(
            r'<button[^>]*data-preset="' + key + r'"[^>]*>\s*<span class="p-name">[^<]*</span>'
            r'<span class="p-meta">([^<]*)</span>',
            hub,
        )
        if not m or not m.group(1).startswith(f"{yld(sym):.2f}%"):
            fail("ja/index.html", f"preset {key} meta {m.group(1) if m else None!r}")
    if input_value(hub, "in-fx") is None or abs(float(input_value(hub, "in-fx")) - USDJPY) > 0.005:
        fail("ja/index.html", f"in-fx {input_value(hub, 'in-fx')} != {USDJPY}")
    if input_value(hub, "in-yield") is None or abs(float(input_value(hub, "in-yield")) - yld("SCHD")) > 0.005:
        fail("ja/index.html", f"in-yield {input_value(hub, 'in-yield')} != {yld('SCHD'):.2f}")
    if not re.search(r"ドル円レートは" + re.escape(jp_date(JPY_DATE)) + r"時点", hub):
        fail("ja/index.html", f"FX date != {jp_date(JPY_DATE)}")

    rows = re.findall(
        r'<tr><td><a href="([a-z-]+)">([A-Z]+)</a></td><td>[^<]*</td><td>([\d.]+)%</td><td>[^<]*</td>'
        r'<td>([\d,]+)円</td><td>([\d,]+)円</td></tr>',
        hub,
    )
    if len(rows) != 10:
        fail("ja/index.html", f"comparison table rows {len(rows)} != 10")
    keep = 1 - JA_TAX_SPECIFIC / 100
    for slug, sym, shown_y, m1, m10 in rows:
        e = T[sym]
        rate = e["annualDividend"] / e["price"]
        want_y = yld(sym)
        want1 = rnd(1_000_000 * rate * keep / 12)
        want10 = rnd(10_000_000 * rate * keep / 12)
        if abs(float(shown_y) - want_y) > 0.005:
            fail("ja/index.html", f"table {sym} yield {shown_y} != {want_y:.2f}")
        if int(m1.replace(",", "")) != want1:
            fail("ja/index.html", f"table {sym} monthly1 {m1} != {want1:,}")
        if int(m10.replace(",", "")) != want10:
            fail("ja/index.html", f"table {sym} monthly10 {m10} != {want10:,}")

    for path in sorted((ROOT / "ja").glob("*.html")):
        if path.name in TRUST:
            continue
        name = f"ja/{path.name}"
        html = path.read_text(encoding="utf-8")
        check_ja_dates(name, html)
        check_tick_cards(name, html)
        if "160円から150円" not in html or "約6%" not in html or "7%ほど目減り" in html:
            fail(name, "FX example is not the rounded 160→150 (about 6%) wording")
        if path.name == "index.html":
            continue
        p = preset_of(html)
        if not p:
            fail(name, "no window.DIVICALC_PAGE")
            continue
        sym = p["ticker"]
        e = T[sym]
        y = yld(sym)
        if abs(float(p["yieldPct"]) - y) > 0.005:
            fail(name, f"preset yield {p['yieldPct']} != {y:.2f}")
        if abs(float(p["price"]) - e["price"]) > 1e-9:
            fail(name, f"preset price {p['price']} != {e['price']}")
        if abs(float(p["perShare"]) - e["annualDividend"]) > 1e-9:
            fail(name, f"preset perShare {p['perShare']} != {e['annualDividend']}")
        if abs(float(p.get("fx") or 0) - USDJPY) > 0.005:
            fail(name, f"preset fx {p.get('fx')} != {USDJPY}")
        if text_of(html, "snap-price") != f"${e['price']:,.2f}":
            fail(name, f"snap-price {text_of(html, 'snap-price')} != ${e['price']:,.2f}")
        if text_of(html, "snap-yield") != f"{y:.2f}%":
            fail(name, f"snap-yield {text_of(html, 'snap-yield')} != {y:.2f}%")
        if text_of(html, "snap-price-date") != f"{ASOF} 終値":
            fail(name, f"snap-price-date {text_of(html, 'snap-price-date')} != {ASOF} 終値")
        snap_fx = text_of(html, "snap-fx") or ""
        # 表示は ja-core.js の fmtFx（小数2桁固定: 161.80円）に合わせるので、文字列ではなく数値で比べる。
        m_fx = re.match(r"([\d,]+(?:\.\d+)?)円 / \$1", snap_fx)
        if not m_fx or abs(float(m_fx.group(1).replace(",", "")) - USDJPY) > 0.005 or JPY_DATE not in snap_fx:
            fail(name, f"snap-fx {snap_fx!r}")
        if input_value(html, "in-fx") is None or abs(float(input_value(html, "in-fx")) - USDJPY) > 0.005:
            fail(name, f"in-fx {input_value(html, 'in-fx')} != {USDJPY}")
        if input_value(html, "in-yield") is None or abs(float(input_value(html, "in-yield")) - y) > 0.005:
            fail(name, f"in-yield {input_value(html, 'in-yield')} != {y:.2f}")

    js = (ROOT / "assets" / "js" / "ja-core.js").read_text(encoding="utf-8")
    if not re.search(r"var FX_DEFAULT = " + re.escape(f"{USDJPY:g}") + r";", js):
        fail("ja-core.js", f"FX_DEFAULT != {USDJPY:g}")
    if f'var FX_DATE = "{JPY_DATE}";' not in js:
        fail("ja-core.js", f"FX_DATE != {JPY_DATE}")


def check_page_snowball() -> None:
    js = (ROOT / "assets" / "js" / "page-snowball.js").read_text(encoding="utf-8")
    m = re.search(r"var DEFAULTS = \{[\s\S]*?yieldPct: ([\d.]+),\s*divGrowthPct: ([\d.]+),\s*priceGrowthPct: ([\d.]+)", js)
    if not m or abs(float(m.group(1)) - yld("SCHD")) > 0.005 or m.group(2) != gnum(HUB_PRESETS["schd"][1]) or m.group(3) != gnum(HUB_PRESETS["schd"][2]):
        fail("page-snowball.js", f"DEFAULTS {m.groups() if m else None}")
    block = re.search(r"var PRESETS = \{([\s\S]*?)\n  \};", js)
    if not block:
        fail("page-snowball.js", "PRESETS block missing")
        return
    for key, (sym, dg, pg) in HUB_PRESETS.items():
        pm = re.search(
            r"\b" + key + r": \{ yieldPct: ([\d.]+), divGrowthPct: ([\d.]+), priceGrowthPct: ([\d.]+) \}", block.group(1)
        )
        if not pm or abs(float(pm.group(1)) - yld(sym)) > 0.005 or pm.group(2) != gnum(dg) or pm.group(3) != gnum(pg):
            fail("page-snowball.js", f"PRESETS.{key} {pm.groups() if pm else None}")


def main() -> int:
    check_en()
    check_ko()
    check_ja()
    check_page_snowball()
    print(f"static sync check — asOf {ASOF}, USDKRW {MARKET['usdkrw']}, USDJPY {MARKET['usdjpy']}")
    if problems:
        print(f"{len(problems)} problem(s):")
        for p in problems:
            print("  ✗", p)
        return 1
    print("✓ all static numbers and dates match market-data.json")
    return 0


if __name__ == "__main__":
    sys.exit(main())
