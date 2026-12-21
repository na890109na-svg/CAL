#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""webcalchub — 영어 페이지의 기본 프리셋·카드 수치를 market-data.json 과 맞춘다.

영어 티커 페이지는 HTML 안에 계산기 기본값(window.DIVICALC_PAGE + 입력칸 value)과
스냅숏 카드, $10,000 카드, 본문 예시 숫자를 직접 들고 있다. 시세 파일이 매일
갱신되므로, 그 값들이 오래된 채로 남으면 JS 가 켜지기 전 화면과 크롤러에게 보이는
숫자가 시장과 어긋난다. 이 스크립트는

  * window.DIVICALC_PAGE 의 price / perShare / yieldPct / paymentsPerYear
  * 입력칸(in-yield)과 슬라이더
  * 히어로 스냅숏(snap-price / snap-per-share / snap-yield / snap-price-date)
  * 수익률 힌트 문장
  * 20개 페이지의 종목 카드(tick-yield, tick-meta)
  * 본문·표·FAQ 에 박힌 같은 숫자(수익률·주가·주당배당·$10,000 기준 금액·날짜)

를 시세 파일 값으로 바꾼다. 계산 결과 칸은 tools/prerender_en.js 가 따로 채운다.

    python3 tools/sync_presets_en.py            # 적용
    python3 tools/sync_presets_en.py --dry-run  # 무엇이 바뀔지만 출력
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "assets" / "data" / "market-data.json"

SLUGS = {
    "schd": "SCHD", "jepi": "JEPI", "jepq": "JEPQ", "vym": "VYM", "vig": "VIG",
    "realty-income": "O", "ko": "KO", "qyld": "QYLD", "spyd": "SPYD", "divo": "DIVO",
    "dgro": "DGRO", "hdv": "HDV", "voo": "VOO", "spyi": "SPYI", "qqqi": "QQQI",
    "main": "MAIN", "arcc": "ARCC", "abbv": "ABBV", "pep": "PEP", "mo": "MO",
}

MONTHS = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")


def en_date(iso: str) -> str:
    y, m, d = iso.split("-")
    return f"{MONTHS[int(m) - 1]} {int(d)}, {y}"


def money(v: float, digits: int = 0) -> str:
    return f"${v:,.{digits}f}"


def trimmed(v: float, digits: int) -> str:
    """1.0570 → 1.057, 7.4280 → 7.428"""
    text = f"{v:,.{digits}f}"
    if "." in text:
        text = text.rstrip("0").rstrip(".")
    return text


def money_exact(v: float, digits: int) -> str:
    """시세의 주당배당을 원문 자릿수 그대로 ($1.057, $4.602)"""
    return "$" + trimmed(v, digits)


def payment_label(payments: int) -> str:
    return {12: "Monthly payouts", 4: "Quarterly payouts", 2: "Semi-annual payouts"}.get(
        payments, "Annual payouts"
    )


def frequency_label(payments: int) -> str:
    return {12: "Monthly", 4: "Quarterly", 2: "Semi-annual"}.get(payments, "Annual")


def wordy_replace(html: str, old: str, new: str, log: list[str], label: str) -> str:
    """숫자 토큰 하나를 바꾸되, 다른 숫자의 일부(13.14% 안의 3.14%)는 건드리지 않는다."""
    if old == new:
        return html
    # Followed by digits or by a decimal/thousands continuation ("$44" must not hit "$44.78"),
    # but a sentence period after a token such as "3.09%." is fine.
    pattern = r"(?<![\d.,$])" + re.escape(old) + r"(?!\d|[.,]\d)"
    replaced, count = re.subn(pattern, new.replace("\\", r"\\"), html)
    if count:
        log.append(f"{label}: {old} → {new} ({count})")
    return replaced


def preset_of(html: str) -> dict | None:
    m = re.search(r"window\.DIVICALC_PAGE\s*=\s*(\{.*?\});", html)
    if not m:
        return None
    return json.loads(m.group(1))


def main() -> int:
    dry = "--dry-run" in sys.argv
    market = json.loads(DATA.read_text(encoding="utf-8"))
    tickers = market["tickers"]
    log: list[str] = []

    # ---------------------------------------------------------- 종목 페이지
    for slug, symbol in SLUGS.items():
        path = ROOT / f"{slug}-dividend-calculator.html"
        html = path.read_text(encoding="utf-8")
        preset = preset_of(html)
        if not preset:
            continue
        entry = tickers[symbol]
        new_price = entry["price"]
        new_dps = entry["annualDividend"]
        new_yield = entry["yieldPct"]
        new_pay = entry["paymentsPerYear"]
        new_asof = entry["asOf"]

        old_price = float(preset["price"])
        old_dps = float(preset["perShare"])
        old_yield = float(preset["yieldPct"])
        old_pay = int(preset.get("paymentsPerYear") or 4)
        old_asof = preset.get("asOf") or ""
        if not old_asof:
            # DIVICALC_PAGE 에는 날짜가 없다 — 스냅숏 배지에서 읽는다
            m = re.search(r'id="snap-price-date">close ([A-Z][a-z]{2} \d{1,2}, \d{4})<', html)
            if m:
                name, day, year = m.group(1).replace(",", "").split()
                old_asof = f"{year}-{MONTHS.index(name[:3]) + 1:02d}-{int(day):02d}"

        tax = float(preset.get("taxPct") or 15)

        # 1) window.DIVICALC_PAGE — JSON 한 줄을 다시 만든다
        preset["price"] = new_price
        preset["perShare"] = new_dps
        preset["yieldPct"] = new_yield
        preset["paymentsPerYear"] = new_pay
        if "frequency" in preset:
            preset["frequency"] = frequency_label(new_pay)
        new_json = "window.DIVICALC_PAGE = " + json.dumps(preset, ensure_ascii=False) + ";"
        html = re.sub(r"window\.DIVICALC_PAGE\s*=\s*\{.*?\};", new_json, html, count=1)

        # 2) 입력칸·슬라이더
        html = re.sub(
            r'(id="in-yield"[^>]*value=")[^"]*(")',
            lambda m: m.group(1) + trimmed(new_yield, 2) + m.group(2),
            html, count=1,
        )
        html = re.sub(
            r'(id="in-yield-range"[^>]*value=")[^"]*(")',
            lambda m: m.group(1) + trimmed(new_yield, 2) + m.group(2),
            html, count=1,
        )

        # 3) 스냅숏 카드
        html = re.sub(r'(id="snap-price">)[^<]*(<)', lambda m: m.group(1) + money(new_price, 2) + m.group(2), html, count=1)
        html = re.sub(r'(id="snap-per-share">)[^<]*(<)', lambda m: m.group(1) + money(new_dps, 2) + m.group(2), html, count=1)
        html = re.sub(r'(id="snap-yield">)[^<]*(<)', lambda m: m.group(1) + f"{new_yield:.2f}%" + m.group(2), html, count=1)
        if new_asof:
            html = re.sub(
                r'(id="snap-price-date">)[^<]*(<)',
                lambda m: m.group(1) + "close " + en_date(new_asof) + m.group(2),
                html, count=1,
            )

        # 4) 수익률 힌트 (page-ticker.js applyMarket 과 같은 문장)
        if new_asof:
            hint = (
                f'Preset to the {new_yield:.2f}% trailing yield at {money(new_price, 2)} '
                f'({en_date(new_asof)}). Change it if you have a newer figure.'
            )
            html = re.sub(r'(id="yield-hint">)[^<]*(<)', lambda m: m.group(1) + hint + m.group(2), html, count=1)

        # 5) 본문에 박힌 같은 숫자들 — 시세가 움직인 만큼만
        old_shares = 10000 / old_price if old_price else 0
        new_shares = 10000 / new_price if new_price else 0
        old_gross = old_shares * old_dps
        new_gross = new_shares * new_dps
        old_net = old_gross * (1 - tax / 100)
        new_net = new_gross * (1 - tax / 100)
        old_pp = old_net / old_pay
        new_pp = new_net / new_pay
        date_old = en_date(old_asof) if old_asof else ""

        pairs = [
            (f"{old_yield:.2f}%", f"{new_yield:.2f}%"),
            (money(old_price, 2), money(new_price, 2)),
            (money_exact(old_dps, 4), money_exact(new_dps, 4)),
            (money(old_dps, 2), money(new_dps, 2)),
            (money(old_gross), money(new_gross)),
            (money(old_net), money(new_net)),
            (money(old_pp), money(new_pp)),
            (money(old_pp, 2), money(new_pp, 2)),
            (f"{old_shares:,.0f} shares", f"{new_shares:,.0f} shares"),
        ]
        seen = set()
        for old, new in pairs:
            if old in seen or old == new or not old:
                continue
            seen.add(old)
            html = wordy_replace(html, old, new, log, f"{symbol}")
        if date_old and new_asof and date_old != en_date(new_asof):
            html = wordy_replace(html, date_old, en_date(new_asof), log, f"{symbol} date")

        # 6) 기본 가정 표의 수익률·날짜 문구
        html = html.replace(f"<td>{old_yield:.2f}%</td>", f"<td>{new_yield:.2f}%</td>")

        if not dry:
            path.write_text(html, encoding="utf-8")

    # ------------------------------------------------- 20개 페이지 종목 카드
    for path in sorted(ROOT.glob("*.html")):
        html = path.read_text(encoding="utf-8")
        if "tick-card" not in html:
            continue
        original = html

        def card(match: re.Match) -> str:
            block = match.group(0)
            symbol = re.search(r'<span class="tick-sym">([A-Z.]+)</span>', block)
            if not symbol:
                return block
            entry = tickers.get(symbol.group(1))
            if not entry:
                return block
            block = re.sub(
                r'(<span class="tick-yield">)[^<]*(<)',
                lambda m: m.group(1) + f"{entry['yieldPct']:.2f}%" + m.group(2),
                block, count=1,
            )
            block = re.sub(
                r'(<span class="tick-meta">)[^<]*(<)',
                lambda m: m.group(1) + payment_label(entry["paymentsPerYear"]) + m.group(2),
                block, count=1,
            )
            return block

        html = re.sub(r'<a class="tick-card".*?</a>', card, html, flags=re.S)
        if html != original and not dry:
            path.write_text(html, encoding="utf-8")

    print("\n".join(log) if log else "no prose numbers changed")
    print(("[dry-run] " if dry else "") + "presets synced to market-data.json "
          f"({market.get('asOf')}, USDKRW {market.get('usdkrw')})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
