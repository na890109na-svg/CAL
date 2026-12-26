#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""webcalchub — market-data.json 하나로 영·한·일 정적 HTML 전체를 맞춘다.

매일 아침 tools/update_market_data.py 가 assets/data/market-data.json 을 갱신한
직후(또는 언제든) 한 번 실행하면, 세 언어 페이지에 박혀 있는 정적 숫자가 모두
그 파일과 같은 기준일로 통일된다.

    python3 tools/sync_html_from_market_data.py            # 갱신
    python3 tools/sync_html_from_market_data.py --check    # 바뀔 게 있으면 exit 1
                                                           # (파일은 원래대로 되돌림)

하는 일 (모두 멱등 — 같은 데이터로 두 번 돌려도 두 번째는 아무것도 바꾸지 않는다)
  1. /ko/  — tools/build_ko.py 재빌드. tools/ko_content.py 가 market-data.json 을
             읽어 종목 수치·환율·기준일을 채우고, 문구에 박힌 옛 배당률·주가·
             날짜도 같은 값으로 바꾼다(비교 표·FAQ·JSON-LD·메타·프리셋 포함).
  2. /ja/  — tools/build_ja.py 재빌드. 빌드가 market-data.json 을 직접 읽는다.
             (환율 예시 문구는 tools/ja_content.py 의 둥근 가정 "160→150, 약 6%").
  3. 영문  — tools/sync_presets_en.py(프리셋·스냅샷·본문 숫자·기준일) +
             이 스크립트의 후처리:
               * 다른 종목을 언급하는 교차 배당률(예: "JEPI at 8.41%")
               * $10,000 기준 파생 금액(연·월·분기·세후·보유 주식 수)
               * 메인 허브(/)의 프리셋 실제 배당률·기본값·안내 문구
               * 홈 하단 "Trailing yields checked <날짜>"
               * tools/deep_guides_en.py — 심층 가이드(시나리오 표·흔한 실수·
                 추가 FAQ 와 FAQPage JSON-LD·내부 링크)를 시세 파일 기준으로 재생성
             + tools/prerender_en.py (계산 결과 칸·연도별 표 재계산).
  4. JS 기본값 — ko-core.js / ja-core.js 의 FX_DEFAULT·FX_DATE,
             page-snowball.js 의 DEFAULTS·PRESETS 를 시세 파일과 맞춘다.

검증은 tests/check_static_sync.py 가 맡는다(구조 앵커 + 옛 값 잔존 스캔).
"""

from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "assets" / "data" / "market-data.json"
JS = ROOT / "assets" / "js"

SLUGS = {
    "schd": "SCHD", "jepi": "JEPI", "jepq": "JEPQ", "vym": "VYM", "vig": "VIG",
    "realty-income": "O", "ko": "KO", "qyld": "QYLD", "spyd": "SPYD", "divo": "DIVO",
    "dgro": "DGRO", "hdv": "HDV", "voo": "VOO", "spyi": "SPYI", "qqqi": "QQQI",
    "main": "MAIN", "arcc": "ARCC", "abbv": "ABBV", "pep": "PEP", "mo": "MO",
}

# 영문 메인 허브(/)의 프리셋 네 개 — 한국어·일본어판과 같은 성장률 가정을 쓴다.
HUB_PRESETS = {"schd": ("SCHD", 5, 5), "jepi": ("JEPI", 1.5, 3), "voo": ("VOO", 5.5, 6), "o": ("O", 2.5, 3)}

MONTHS = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")


def en_date(iso: str) -> str:
    y, m, d = iso.split("-")
    return f"{MONTHS[int(m) - 1]} {int(d)}, {y}"


def money(v: float, digits: int = 0) -> str:
    return f"${v:,.{digits}f}"


def live_yield(t: dict) -> float:
    """시세 파일의 가격·주당배당에서 바로 계산한 배당률 (소수 둘째 자리)."""
    return round(t["annualDividend"] / t["price"] * 100, 2)


def gnum(v: float) -> str:
    return f"{v:g}"


def run_tool(*args: str) -> None:
    cmd = [sys.executable, *[str(a) for a in args]]
    proc = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True)
    if proc.returncode != 0:
        sys.stderr.write(proc.stdout)
        sys.stderr.write(proc.stderr)
        raise SystemExit(f"failed: {' '.join(cmd)}")
    tail = [ln for ln in proc.stdout.splitlines() if ln.strip()]
    for ln in tail[-3:]:
        print("  " + ln)


# ---------------------------------------------------------------------------
# 영문: 다른 종목 배당률·$10,000 파생 금액
# ---------------------------------------------------------------------------
# "growth", "tax", "preset", "range" 따위가 가까이 있는 퍼센트는 배당률이 아니다.
_NOT_YIELD = re.compile(
    r"(?i)growth|grew|grown|growing|tax|decline|return|ratio|inflation|stress|preset|"
    r"drop|lower|set (?:it|the yield) to|compounded|price growth|dividend growth|range|"
    r"beta|fee|expense|yield on cost|percentage"
)
_NOT_YIELD_POST = re.compile(
    r"^\s*(?:price |dividend |distribution |payout )?(?:growth|grew|increase|decline|tax|a year|rate)\b"
)


def sync_en_cross_yields(market: dict, log: list[str]) -> None:
    tickers = market["tickers"]
    yields = {sym: live_yield(t) for sym, t in tickers.items()}
    sym_pat = re.compile(r"\b(" + "|".join(sorted(yields, key=len, reverse=True)) + r")\b")

    for path in sorted(ROOT.glob("*.html")):
        html = path.read_text(encoding="utf-8")
        original = html
        own = None
        m_own = re.search(r"window\.DIVICALC_PAGE\s*=\s*(\{.*?\});", html)
        if m_own:
            own = json.loads(m_own.group(1)).get("ticker")

        edits: list[tuple[int, int, str]] = []
        for m in re.finditer(r"(?<![\d.])(\d+\.\d+)%", html):
            val = float(m.group(1))
            pre = html[max(0, m.start() - 100):m.start()]
            post = html[m.end():m.end() + 60]
            if any(k in pre[-30:] for k in ('yieldPct', 'in-yield', 'tick-yield', 'snap-yield')):
                continue
            cands = list(sym_pat.finditer(pre))
            sym = cands[-1].group(1) if cands else None
            if not sym:
                mm = sym_pat.search(post[:30])
                if mm:
                    sym = mm.group(1)
            if not sym:
                # 관련 카드(rel-card) 안이면 그 카드의 링크가 종목을 알려준다
                window_start = max(0, m.start() - 400)
                cards = list(re.finditer(r'<a class="rel-card" href="([a-z-]+)-dividend-calculator"', html[window_start:m.start()]))
                if cards and "</a>" not in html[window_start + cards[-1].end():m.start()]:
                    sym = SLUGS.get(cards[-1].group(1))
            if not sym:
                continue
            y = yields[sym]
            if abs(val - y) <= 0.02:
                continue
            if own and abs(val - yields.get(own, -1)) <= 0.02:
                continue          # 이 페이지 주인공의 현재 배당률을 다른 종목으로 오인한 경우
            if not (y * 0.55 <= val <= y * 1.45):
                continue
            if _NOT_YIELD.search(pre[-30:]) or _NOT_YIELD_POST.search(post[:20]):
                continue
            new_txt = f"{y:.2f}%"
            if new_txt in html[max(0, m.start() - 20):m.start()]:
                continue          # 바로 앞에 교차 비교 대상(예: "15.15% against")이 있는 문장은 손대지 않는다
            edits.append((m.start(), m.end(), new_txt))

        if edits:
            for s, e, txt in reversed(edits):
                html = html[:s] + txt + html[e:]
            log.append(f"{path.name}: 교차 배당률 {len(edits)}건")
        if html != original:
            path.write_text(html, encoding="utf-8")


def _fmt_shares(x: float) -> str:
    return f"{x:,.1f}".rstrip("0").rstrip(".") if x < 20 else f"{x:,.0f}"


_FRAG_STOP = re.compile(r'\.(?=[\s"<]|$)|[?]|</|\n')


def _transform_10k_fragment(frag: str, gross: float, shares: float) -> str:
    frag = re.sub(
        r"(buys about )([\d.,]+)( shares)",
        lambda m: m.group(1) + _fmt_shares(shares) + m.group(3),
        frag,
    )
    tm = re.search(r"after an? (\d+(?:\.\d+)?)%", frag)
    tax = float(tm.group(1)) if tm else None

    def monthly_after(m: re.Match) -> str:
        t = float(m.group(3))
        return "$" + f"{round(gross * (1 - t / 100) / 12):,.0f}" + m.group(2)

    frag = re.sub(
        r"\$([\d,]+)( a month after an? (\d+(?:\.\d+)?)%(?: tax)? rate)",
        monthly_after,
        frag,
    )
    if tax is not None:
        frag = re.sub(
            r"\$([\d,]+)( a month net)",
            lambda m: "$" + f"{round(gross * (1 - tax / 100) / 12):,.0f}" + m.group(2),
            frag,
        )

    def net_sub(m: re.Match) -> str:
        prior = frag[max(0, m.start() - 45):m.start()]
        rate = gross * (1 - float(m.group(3)) / 100)
        if re.search(r"(a month|monthly)", prior):
            val = rate / 12
        elif re.search(r"(a quarter|quarterly)", prior):
            val = rate / 4
        else:
            val = rate
        return "$" + f"{round(val):,.0f}" + m.group(2)

    frag = re.sub(r"\$([\d,]+)( after an? (\d+(?:\.\d+)?)%)", net_sub, frag)
    frag = re.sub(
        r"(?P<pre>(?:about|roughly|or|is|of) \$)([\d,]+)( a month(?![ ]?(?:after|net|for)))",
        lambda m: m.group("pre") + f"{round(gross / 12):,.0f}" + m.group(3),
        frag,
    )
    frag = re.sub(
        r"\$([\d,]+)( a year)",
        lambda m: "$" + f"{round(gross):,.0f}" + m.group(2),
        frag,
    )

    def quarter_sub(m: re.Match) -> str:
        prior = frag[:m.start()]
        net_ctx = bool(re.search(r"after an? [\d.]+%", prior[-120:])) or bool(re.search(r"\bnet\b", m.group(2)))
        val = (gross * (1 - (tax or 0) / 100) / 4) if net_ctx else gross / 4
        return "$" + f"{round(val):,.0f}" + m.group(2)

    frag = re.sub(r"\$([\d,]+)( (?:a quarter|per quarterly payment))", quarter_sub, frag)
    return frag


def sync_en_derived_10k(market: dict, log: list[str]) -> None:
    for path in sorted(ROOT.glob("*-dividend-calculator.html")):
        html = path.read_text(encoding="utf-8")
        m = re.search(r"window\.DIVICALC_PAGE\s*=\s*(\{.*?\});", html)
        if not m:
            continue
        ticker = json.loads(m.group(1))["ticker"]
        entry = market["tickers"].get(ticker)
        if not entry:
            continue
        gross = 10000 * entry["annualDividend"] / entry["price"]
        shares = 10000 / entry["price"]
        out = []
        last = 0
        count = 0
        for mm in re.finditer(r"\$10,000", html):
            if mm.start() < last:
                continue
            stop = _FRAG_STOP.search(html, mm.end())
            if not stop:
                continue
            end = stop.start() + 1 if stop.group(0) == "." else stop.start()
            frag = html[mm.start():end]
            if not any(k in frag for k in ("a year", "month", "quarter")):
                continue
            new = _transform_10k_fragment(frag, gross, shares)
            if new != frag:
                out.append((mm.start(), end, new))
                last = end
                count += 1
        if out:
            for s, e, txt in reversed(out):
                html = html[:s] + txt + html[e:]
            path.write_text(html, encoding="utf-8")
            log.append(f"{path.name}: $10,000 파생 금액 {count}건")


# ---------------------------------------------------------------------------
# 영문 메인 허브 (/)
# ---------------------------------------------------------------------------

def sync_en_hub(market: dict, log: list[str]) -> None:
    path = ROOT / "index.html"
    html = path.read_text(encoding="utf-8")
    original = html
    tk = market["tickers"]
    y = {sym: live_yield(tk[sym]) for sym in ("SCHD", "JEPI", "VOO", "O")}
    asof = en_date(market["asOf"])

    # 프리셋 라벨·칩
    html = re.sub(
        r'(<p class="field-label" id="presets-label">Quick presets <span class="tag">)[^<]*(</span></p>)',
        r"\1trailing yields\2",
        html,
    )
    for key, (sym, dg, pg) in HUB_PRESETS.items():
        meta = f"{y[sym]:.2f}% yield · {gnum(dg)}% div growth"
        html = re.sub(
            r'(<button[^>]*data-preset="' + key + r'"[^>]*>\s*<span class="p-name">[^<]*</span>'
            r'<span class="p-meta">)[^<]*(</span>)',
            lambda m: m.group(1) + meta + m.group(2),
            html,
        )
    html = re.sub(
        r'(<p class="hint" style="margin:-8px 0 18px">)[^<]*(</p>\s*<div class="field-row">)',
        lambda m: m.group(1)
        + f"Presets load the latest trailing 12-month yields (as of {asof}) and pair them with long-run growth assumptions. Every value stays editable."
        + m.group(2),
        html,
        count=1,
    )

    # 기본 입력값 — SCHD 프리셋과 같은 값(배당률은 실제, 성장률은 가정)
    schd_dg, schd_pg = HUB_PRESETS["schd"][1], HUB_PRESETS["schd"][2]
    for fid, val in (("in-yield", f"{y['SCHD']:.2f}"), ("in-divgrowth", gnum(schd_dg)), ("in-pricegrowth", gnum(schd_pg))):
        html = re.sub(r'(id="' + fid + r'"[^>]*value=")[^"]*(")', lambda m, v=val: m.group(1) + v + m.group(2), html, count=1)
        html = re.sub(r'(id="' + fid + r'-range"[^>]*value=")[^"]*(")', lambda m, v=val: m.group(1) + v + m.group(2), html, count=1)

    # A worked example 문장 — 기본값과 같은 숫자
    html = re.sub(
        r"(<p>Start with \$10,000, add \$500 a month, assume a )[\d.]+(% dividend yield growing )[\d.]+(% a year, share prices appreciating )[\d.]+(% a year, a 15% dividend tax and a 20-year horizon:</p>)",
        lambda m: m.group(1) + f"{y['SCHD']:.2f}" + m.group(2) + gnum(schd_dg) + m.group(3) + gnum(schd_pg) + m.group(4),
        html,
    )

    # 규칙 문장
    html = re.sub(
        r"A fund yielding [\d.]+% is not going to pay [\d.]+% just because you want it to\.",
        "A low-yield fund is not going to pay a high-yield fund's rate just because you want it to.",
        html,
    )
    html = re.sub(
        r"we conservatively set the SCHD preset to [\d.]+%",
        lambda m: f"we conservatively set the SCHD preset to {gnum(schd_dg)}%",
        html,
    )

    # What the presets mean — 실제 배당률로 다시 쓴다
    presets_p = (
        "The four preset buttons load each fund's latest trailing yield and pair it with long-run assumptions, nothing more. "
        f"<strong>SCHD</strong> (Schwab US Dividend Equity ETF) is a large-cap dividend fund yielding about {y['SCHD']:.1f}% "
        "with a record of steady payout growth. "
        "<strong>JEPI</strong> (JPMorgan Equity Premium Income ETF) writes options against a large-cap portfolio to produce "
        f"a much higher distribution — about {y['JEPI']:.1f}% — that grows slowly. "
        f"<strong>VOO</strong> is the S&amp;P 500, so its yield is low (about {y['VOO']:.1f}%) but its dividend growth and "
        "price growth assumptions are the highest of the four. "
        "<strong>O</strong>, Realty Income, is a monthly-paying net-lease REIT yielding about "
        f"{y['O']:.1f}% with modest dividend growth; REIT distributions are usually taxed as ordinary income, so try a "
        "higher tax rate when you model it."
    )
    html = re.sub(
        r"(<h2>What the presets mean</h2>\s*<p>).*?(</p>)",
        lambda m: m.group(1) + presets_p + m.group(2),
        html,
        count=1,
        flags=re.S,
    )
    html = re.sub(
        r"<p>Presets are starting points[^<]*</p>",
        f"<p>Presets are starting points for a conversation with yourself, not forecasts. The yields are trailing 12-month "
        f"figures at the {asof} close and move with price; funds change strategy, and none of these numbers are quotes.</p>",
        html,
    )

    # FAQ (본문 + JSON-LD)
    html = html.replace(
        "The four preset buttons fill in illustrative long-run assumptions for SCHD, JEPI, VOO and Realty Income (O)",
        "The four preset buttons load each fund's latest trailing 12-month yield and pair it with long-run growth assumptions for SCHD, JEPI, VOO and Realty Income (O)",
    )
    # 홈 하단 기준일
    html = re.sub(
        r'(<p class="hint">Trailing yields checked )[A-Z][a-z]{2} \d{1,2}, \d{4}( from stockanalysis\.com)',
        lambda m: m.group(1) + asof + m.group(2),
        html,
    )
    # market-live.js 를 불러와 프리셋 메타가 로드 직후 최신 배당률을 볼 수 있게
    if 'assets/js/market-live.js' not in html:
        html = html.replace(
            '<script src="assets/js/page-snowball.js"></script>',
            '<script src="assets/js/market-live.js"></script>\n<script src="assets/js/page-snowball.js"></script>',
            1,
        )

    if html != original:
        path.write_text(html, encoding="utf-8")
        log.append("index.html: 허브 프리셋·문구·기준일")


def sync_en_checked_dates(market: dict, log: list[str]) -> None:
    """'checked Dec 16–17, 2026' 같은 확인일 표기를 기준일 하루로 맞춘다."""
    asof = en_date(market["asOf"])
    pat = re.compile(r"checked [A-Z][a-z]{2} \d{1,2}(?:[–-]\d{1,2})?, \d{4}")
    for path in sorted(ROOT.glob("*.html")):
        html = path.read_text(encoding="utf-8")
        updated = pat.sub(f"checked {asof}", html)
        if updated != html:
            path.write_text(updated, encoding="utf-8")
            log.append(f"{path.name}: 확인일 표기")


def sync_en_known_sentences(market: dict, log: list[str]) -> None:
    """종목 코드 대신 회사 이름이 쓰여 자동 판별이 안 되는 문장들."""
    tk = market["tickers"]
    y = {sym: live_yield(tk[sym]) for sym in tk}

    edits = {
        "qqqi-dividend-calculator.html": [
            (r"QQQI distributes more \([\d.]+% against (?:JEPQ's )?[\d.]+%\)",
             f"QQQI distributes more ({y['QQQI']:.2f}% against JEPQ's {y['JEPQ']:.2f}%)"),
        ],
        "abbv-dividend-calculator.html": [
            (r"PepsiCo's [\d.]+% or Altria's [\d.]+%",
             f"PepsiCo's {y['PEP']:.2f}% or Altria's {y['MO']:.2f}%"),
        ],
        "ko-dividend-calculator.html": [
            (r"Realty Income \([\d.]+%, growing [\d.]+%\)",
             f"Realty Income ({y['O']:.2f}%, growing {gnum(HUB_PRESETS['o'][1])}%)"),
        ],
        "voo-dividend-calculator.html": [
            (r"Broad US dividend growth at [\d.]+%, between VOO",
             f"Broad US dividend growth fund, yielding {y['DGRO']:.2f}%, between VOO"),
        ],
        "main-dividend-calculator.html": [
            (r"A [\d.]+% starting yield", f"A {y['MAIN']:.2f}% starting yield"),
        ],
        "realty-income-dividend-calculator.html": [
            (r"yields about [\d.]+%", f"yields about {y['O']:.2f}%"),
            (r"a [\d.]+% monthly payer", f"a {y['O']:.2f}% monthly payer"),
            (r"a REIT that yields [\d.]+%", f"a REIT that yields {y['O']:.2f}%"),
            (r"REIT that yields [\d.]+%", f"REIT that yields {y['O']:.2f}%"),
        ],
    }
    for name, rules in edits.items():
        path = ROOT / name
        if not path.exists():
            continue
        html = path.read_text(encoding="utf-8")
        updated = html
        for pattern, repl in rules:
            updated = re.sub(pattern, lambda m, r=repl: r, updated)
        if updated != html:
            path.write_text(updated, encoding="utf-8")
            log.append(f"{name}: 알려진 문장 수치")


# ---------------------------------------------------------------------------
# JS 기본값 (폴백) — 페이지 안의 정적 값과 어긋나지 않게
# ---------------------------------------------------------------------------

def sync_js_fallbacks(market: dict, log: list[str]) -> None:
    usdkrw = int(round(float(market["usdkrw"])))
    usdjpy = float(market["usdjpy"])
    fx_date = market.get("fxAsOf") or market.get("asOf")
    jpy_date = market.get("jpyAsOf") or market.get("asOf")

    for name, fx, date in (("ko-core.js", usdkrw, fx_date), ("ja-core.js", usdjpy, jpy_date)):
        path = JS / name
        js = path.read_text(encoding="utf-8")
        original = js
        fx_txt = f"{fx:.2f}".rstrip("0").rstrip(".") if name == "ja-core.js" else str(fx)
        js = re.sub(r"(var FX_DEFAULT = )[\d.]+;", lambda m: m.group(1) + fx_txt + ";", js, count=1)
        js = re.sub(r'(var FX_DATE = ")[\d-]+(";)', lambda m: m.group(1) + date + m.group(2), js, count=1)
        if name == "ko-core.js":
            js = re.sub(
                r"/\* 원/달러 기준값[\s\S]*?\*/",
                "/* 원/달러 기준값 — market-data.json 의 usdkrw·fxAsOf 를 tools/sync_html_from_market_data.py 가\n     반영한다. 페이지의 환율 입력칸에서 언제든 바꿀 수 있다. */",
                js, count=1,
            )
        else:
            js = re.sub(
                r"/\* 円/ドル基準値[^\n]*\*/",
                "/* 円/ドル基準値 — market-data.json の usdjpy・jpyAsOf（tools/sync_html_from_market_data.py が更新）。ページの入力欄から変更できる。 */",
                js, count=1,
            )
        if js != original:
            path.write_text(js, encoding="utf-8")
            log.append(f"{name}: FX_DEFAULT {fx_txt}, FX_DATE {date}")

    # 영문 허브 컨트롤러 — DEFAULTS · PRESETS
    path = JS / "page-snowball.js"
    js = path.read_text(encoding="utf-8")
    original = js
    tk = market["tickers"]
    y = {sym: live_yield(tk[sym]) for sym in ("SCHD", "JEPI", "VOO", "O")}
    schd_dg, schd_pg = HUB_PRESETS["schd"][1], HUB_PRESETS["schd"][2]
    js = re.sub(
        r"(var DEFAULTS = \{\s*initial: \d+,\s*monthly: \d+,\s*yieldPct: )[\d.]+(,\s*divGrowthPct: )[\d.]+(,\s*priceGrowthPct: )[\d.]+",
        lambda m: m.group(1) + f"{y['SCHD']:.2f}" + m.group(2) + gnum(schd_dg) + m.group(3) + gnum(schd_pg),
        js,
        count=1,
    )
    entries = ",\n".join(
        f"    {key}: {{ yieldPct: {y[sym]:.2f}, divGrowthPct: {gnum(dg)}, priceGrowthPct: {gnum(pg)} }}"
        for key, (sym, dg, pg) in HUB_PRESETS.items()
    )
    js = re.sub(
        r"var PRESETS = \{[\s\S]*?\n  \};",
        "var PRESETS = {\n" + entries + "\n  };",
        js,
        count=1,
    )
    if js != original:
        path.write_text(js, encoding="utf-8")
        log.append("page-snowball.js: DEFAULTS·PRESETS")


# ---------------------------------------------------------------------------
# 실행
# ---------------------------------------------------------------------------

def snapshot() -> dict[Path, bytes]:
    out = {}
    for p in ROOT.rglob("*"):
        if not p.is_file():
            continue
        if ".git" in p.parts or "__pycache__" in p.parts:
            continue
        out[p] = p.read_bytes()
    return out


def run_pipeline(market: dict, log: list[str]) -> None:
    print("[1/5] /ko/ rebuild")
    run_tool(ROOT / "tools" / "build_ko.py")
    print("[2/5] /ja/ rebuild")
    run_tool(ROOT / "tools" / "build_ja.py")
    print("[3/5] EN presets")
    run_tool(ROOT / "tools" / "sync_presets_en.py")
    print("[4/5] EN cross-ticker · $10,000 · hub")
    sync_en_cross_yields(market, log)
    sync_en_derived_10k(market, log)
    sync_en_hub(market, log)
    sync_en_known_sentences(market, log)
    sync_en_checked_dates(market, log)
    print("[4b/5] EN deep guides")
    run_tool(ROOT / "tools" / "deep_guides_en.py")
    print("[5/5] EN prerender + JS fallbacks")
    run_tool(ROOT / "tools" / "prerender_en.py")
    sync_js_fallbacks(market, log)


def main() -> int:
    check_only = "--check" in sys.argv
    if not DATA.exists():
        print("missing assets/data/market-data.json — run tools/update_market_data.py first")
        return 1
    market = json.loads(DATA.read_text(encoding="utf-8"))

    before = snapshot()
    log: list[str] = []
    run_pipeline(market, log)
    after = snapshot()

    changed = sorted(str(p.relative_to(ROOT)) for p in after if before.get(p) != after[p])
    removed = sorted(str(p.relative_to(ROOT)) for p in before if p not in after)

    if check_only:
        # 파일을 원래대로 되돌린다
        for p, data in before.items():
            if after.get(p) != data:
                p.write_bytes(data)
        for p in after:
            if p not in before:
                p.unlink()
        if changed or removed:
            print("out of sync:")
            for name in changed + removed:
                print("  -", name)
            return 1
        print(f"in sync with market-data.json ({market.get('asOf')})")
        return 0

    print(f"synced with market-data.json (asOf {market.get('asOf')}, USDKRW {market.get('usdkrw')}, USDJPY {market.get('usdjpy')})")
    if log:
        print("notes:")
        for line in log:
            print("  -", line)
    print(f"{len(changed)} file(s) changed" if changed else "no file changed (already in sync)")
    for name in changed:
        print("  *", name)
    return 0


if __name__ == "__main__":
    sys.exit(main())
