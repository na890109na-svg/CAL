#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
webcalchub — 정적 결과 프리렌더.

build_ko.py · build_ja.py 가 만든 HTML 의 계산 결과 칸(`0원` / `0円`)과 연도별
시뮬레이션 표 `<tbody>` 를 페이지 기본 입력값으로 미리 채운다. 자바스크립트를
실행하지 않는 크롤러·미리보기에게도 "값이 들어 있는 계산기"로 보이게 하는 것이
목적이고, 브라우저에서 ko-calc.js · ja-calc.js 가 뜨면 지금처럼 라이브
market-data.json 과 사용자 입력으로 다시 그린다(덮어쓰기만 하므로 안전하다).

계산은 assets/js/divicalc-core.js 의 snowball() 을 그대로 옮긴 것이고,
출력 문자열은 assets/js/ko-core.js · ja-core.js 의 포매터와 같은 규칙
(반올림 방향 · 소수 자릿수 · 3자리 구분 · 단위)을 따른다. 두 구현이
어긋나지 않는지는 tests/e2e_ko.py · tests/e2e_ja.py 의 "시장 데이터를 끈
브라우저 = 정적 HTML" 검사가 확인한다.
"""

import math
import re
from decimal import Decimal, ROUND_HALF_UP

BASE_PRICE = 100.0

# 원/엔 기본 환율 — ko-core.js / ja-core.js 의 FX_DEFAULT 와 같다.
FX_KRW = 1345
FX_JPY = 161.85


# ---------------------------------------------------------------------------
# 숫자 유틸 (divicalc-core.js 의 clamp · toNumber · inputNumber · roundTo)
# ---------------------------------------------------------------------------

def clamp(v, lo, hi):
    if lo > hi:
        lo, hi = hi, lo
    return min(max(v, lo), hi)


def js_round(v):
    """Math.round — 0.5 는 큰 쪽(양의 무한대 방향)으로 간다."""
    return math.floor(v + 0.5)


def to_number(value, fallback):
    if value is None or value == "":
        return fallback
    if isinstance(value, (int, float)):
        return float(value) if math.isfinite(float(value)) else fallback
    cleaned = re.sub(r"[,\s$%]", "", str(value))
    if cleaned in ("", "-", "."):
        return fallback
    try:
        number = float(cleaned)
    except ValueError:
        return fallback
    return number if math.isfinite(number) else fallback


def input_number(value, fallback, lo, hi):
    return clamp(to_number(value, fallback), lo, hi)


# ---------------------------------------------------------------------------
# 포매터
# ---------------------------------------------------------------------------

def _fixed(v, digits):
    """toFixed / Intl 처럼 반올림한 절댓값 문자열 (반올림은 0에서 멀어지는 쪽)."""
    quant = Decimal(1).scaleb(-digits)
    return str(Decimal(abs(v)).quantize(quant, rounding=ROUND_HALF_UP))


def group(v, digits=0):
    """3자리 구분 — 1,234,567 / 12.34"""
    whole, _, frac = _fixed(v, digits).partition(".")
    whole = "{:,}".format(int(whole))
    return "{}.{}".format(whole, frac) if digits else whole


def trim_zeros(text):
    return text.rstrip("0").rstrip(".") if "." in text else text


def js_number_text(v):
    """JS 의 `Math.round(multiple * 10) / 10` 를 문자열로 (3.7 / 4)."""
    tenth = js_round(v * 10)
    return str(tenth // 10) if tenth % 10 == 0 else "{:.1f}".format(tenth / 10)


def fmt_krw(v):
    """1,234,567원"""
    if not math.isfinite(v):
        return "—"
    sign = "-" if v < 0 else ""
    return sign + group(js_round(abs(v)), 0) + "원"


def fmt_krw_compact(v):
    """1억 2,340만원 / 3,450만원 / 1,234원"""
    if not math.isfinite(v):
        return "—"
    a = abs(v)
    s = "-" if v < 0 else ""
    if a >= 1e12:
        return s + trim_zeros(_fixed(a / 1e12, 2)) + "조원"
    if a >= 1e8:
        return s + trim_zeros(_fixed(a / 1e8, 3 if a < 1e9 else 2)) + "억원"
    if a >= 1e4:
        return s + group(js_round(a / 1e4), 0) + "만원"
    return s + group(js_round(a), 0) + "원"


def fmt_usd(v, digits=2):
    if not math.isfinite(v):
        return "—"
    sign = "-" if v < 0 else ""
    return sign + "$" + group(abs(v), digits)


def fmt_pct(v, digits=2):
    if not math.isfinite(v):
        return "—"
    return group(v, digits) + "%"


def fmt_jpy(v):
    """1,234,567円"""
    if not math.isfinite(v):
        return "—"
    sign = "-" if v < 0 else ""
    return sign + group(js_round(abs(v)), 0) + "円"


def fmt_jpy_compact(v):
    """1億2,340万円 / 3,450万円 / 1,234円 (ja-core.js 는 억·만을 함께 쓴다)"""
    if not math.isfinite(v):
        return "—"
    a = abs(v)
    s = "-" if v < 0 else ""
    if a >= 1e12:
        return s + trim_zeros(_fixed(a / 1e12, 2)) + "兆円"
    if a >= 1e8:
        oku = math.floor(a / 1e8)
        man = js_round((a - oku * 1e8) / 1e4)
        if man >= 10000:
            oku, man = oku + 1, 0
        if man:
            return s + group(oku, 0) + "億" + group(man, 0) + "万円"
        return s + group(oku, 0) + "億円"
    if a >= 1e4:
        return s + group(js_round(a / 1e4), 0) + "万円"
    return s + group(js_round(a), 0) + "円"


def fmt_shares(v, unit="주"):
    if not math.isfinite(v):
        return "—"
    return group(v, 2) + unit


def fmt_fx_jpy(v):
    if not math.isfinite(v):
        return "—"
    return group(v, 2) + "円"


# ---------------------------------------------------------------------------
# 모델 (divicalc-core.js: simulateSnowball · snowball)
# ---------------------------------------------------------------------------

def simulate_snowball(cfg):
    years = int(math.floor(clamp(cfg["years"], 0, 60)))
    initial = max(0.0, cfg["initial"])
    monthly = max(0.0, cfg["monthly"])
    yield0 = clamp(cfg["yieldPct"], 0, 30) / 100
    div_growth = clamp(cfg["divGrowthPct"], 0, 50) / 100
    price_growth = clamp(cfg["priceGrowthPct"], -20, 30) / 100
    tax = clamp(cfg["taxPct"], 0, 90) / 100
    drip = bool(cfg["drip"])

    shares = initial / BASE_PRICE if initial > 0 else 0.0
    cash = 0.0
    contributions = initial
    cum_gross = 0.0
    cum_net = 0.0
    rows = []

    for y in range(1, years + 1):
        dps = BASE_PRICE * yield0 * math.pow(1 + div_growth, y - 1)
        year_gross = 0.0
        year_net = 0.0

        for m in range(1, 13):
            t = (y - 1) * 12 + m
            price = BASE_PRICE * math.pow(1 + price_growth, t / 12)
            gross = (shares * dps) / 12
            net = gross * (1 - tax)
            year_gross += gross
            year_net += net

            if drip:
                if price > 0:
                    shares += net / price
            else:
                cash += net

            if monthly > 0 and price > 0:
                shares += monthly / price
                contributions += monthly

        year_end_price = BASE_PRICE * math.pow(1 + price_growth, y)
        cum_gross += year_gross
        cum_net += year_net

        rows.append({
            "year": y,
            "contributions": contributions,
            "price": year_end_price,
            "shares": shares,
            "portfolioValue": shares * year_end_price,
            "cash": cash,
            "totalValue": shares * year_end_price + cash,
            "dividendsGross": year_gross,
            "dividendsNet": year_net,
            "cumDividendsGross": cum_gross,
            "cumDividendsNet": cum_net,
            "monthlyDividendGross": year_gross / 12,
            "monthlyDividendNet": year_net / 12,
        })

    last = rows[-1] if rows else None
    final_value = last["totalValue"] if last else initial

    return {
        "rows": rows,
        "finalValue": final_value,
        "finalPortfolio": last["portfolioValue"] if last else initial,
        "finalCash": last["cash"] if last else 0.0,
        "totalContributions": contributions,
        "totalDividendsGross": cum_gross,
        "totalDividendsNet": cum_net,
        "taxPaid": cum_gross - cum_net,
        "finalYearDividendsGross": last["dividendsGross"] if last else 0.0,
        "finalYearDividendsNet": last["dividendsNet"] if last else 0.0,
        "finalYearMonthlyGross": last["monthlyDividendGross"] if last else 0.0,
        "finalYearMonthlyNet": last["monthlyDividendNet"] if last else 0.0,
        "finalYieldPct": (last["dividendsGross"] / last["totalValue"]) * 100
        if last and last["totalValue"] > 0 else 0.0,
        # 결과 카드의 금액이 세후이므로 비율도 세후 기준으로 맞춘다
        "finalNetYieldPct": (last["dividendsNet"] / last["totalValue"]) * 100
        if last and last["totalValue"] > 0 else 0.0,
        "totalReturn": final_value - contributions,
        "growthMultiple": final_value / contributions if contributions > 0 else 0.0,
        "years": years,
    }


def snowball(cfg):
    base = {
        "initial": input_number(cfg.get("initial"), 10000, 0, 1e9),
        "monthly": input_number(cfg.get("monthly"), 500, 0, 1e6),
        "yieldPct": input_number(cfg.get("yieldPct"), 3.5, 0, 30),
        "divGrowthPct": input_number(cfg.get("divGrowthPct"), 10, 0, 50),
        "priceGrowthPct": input_number(cfg.get("priceGrowthPct"), 6, -20, 30),
        "years": int(js_round(input_number(cfg.get("years"), 20, 0, 60))),
        "taxPct": input_number(cfg.get("taxPct"), 15, 0, 90),
        "drip": True if cfg.get("drip") is None else bool(cfg.get("drip")),
    }
    with_drip = simulate_snowball(dict(base, drip=True))
    no_drip = simulate_snowball(dict(base, drip=False))
    return {
        "input": base,
        "active": with_drip if base["drip"] else no_drip,
        "dripOn": with_drip,
        "dripOff": no_drip,
    }


def payout(invest, price, per_share, payments, tax_pct, fx, fallback_fx):
    """ko-core.js / ja-core.js 의 payout() — 원·엔 모두 같은 식."""
    rate = fx if fx > 0 else fallback_fx
    price = price if price > 0 else 0.0
    per_share = per_share if per_share > 0 else 0.0
    tax = clamp(tax_pct, 0, 90) / 100
    pp = max(1, int(js_round(payments or 4)))
    usd = invest / rate
    shares = usd / price if price > 0 else 0.0
    gross_usd = shares * per_share
    gross = gross_usd * rate
    net = gross * (1 - tax)
    return {
        "fx": rate,
        "usd": usd,
        "shares": shares,
        "gross": gross,
        "net": net,
        "netPerPayment": net / pp,
        "monthlyNet": net / 12,
        "paymentsPerYear": pp,
    }


def _quick_multiple(active, first_monthly):
    """1년차 대비 마지막 해 월 배당 배수 (out-quick 문장에 쓴다)."""
    last_monthly = active["finalYearMonthlyNet"]
    multiple = last_monthly / first_monthly if first_monthly > 0 else 0.0
    return last_monthly, multiple


def price_gain(active):
    """주가 상승분 = 최종 평가액 − 총 투입 − 세후 배당.

    DRIP 을 꺼도 현금 보유분이 세후 배당 합계와 같으므로 같은 식이 성립한다.
    결과 카드 요약의 금액이 최종 평가액과 합으로 맞아떨어지게 한다.
    """
    return active["finalValue"] - active["totalContributions"] - active["totalDividendsNet"]


# ---------------------------------------------------------------------------
# ko-calc.js render() · fillExample() 와 같은 문자열
# ---------------------------------------------------------------------------

def ko_values(cfg):
    r = snowball(cfg)
    inp = r["input"]
    active = r["active"]
    drip = inp["drip"]
    years = inp["years"]

    first_monthly = active["rows"][0]["monthlyDividendNet"] if active["rows"] else 0.0
    last_monthly, multiple = _quick_multiple(active, first_monthly)

    values = {
        "out-final-label": "{}년 후 예상 평가액".format(years),
        "out-final": fmt_krw_compact(active["finalValue"]),
        "out-final-sub": (
            fmt_krw(active["finalValue"])
            + " · 총 투입 " + fmt_krw_compact(active["totalContributions"])
            + " + 세후 배당 " + fmt_krw_compact(active["totalDividendsNet"])
            + " " + ("재투자" if drip else "현금 보유")
            + (" + 주가 상승분 " if price_gain(active) >= -0.5 else " − 주가 하락분 ")
            + fmt_krw_compact(abs(price_gain(active)))
        ),
        "out-contrib": fmt_krw(active["totalContributions"]),
        "out-divs": fmt_krw(active["totalDividendsNet"]),
        "out-divs-note": (
            "세율 " + fmt_pct(inp["taxPct"], 1)
            + " 적용 · 세전 " + fmt_krw_compact(active["totalDividendsGross"])
        ),
        "out-monthly": fmt_krw(active["finalYearMonthlyNet"]),
        "out-annual-note": (
            "연 " + fmt_krw_compact(active["finalYearDividendsNet"])
            + " · 평가액 대비 " + fmt_pct(active["finalNetYieldPct"], 2) + " (세후 기준)"
        ),
        "out-drip-gain": fmt_krw(r["dripOn"]["finalValue"] - r["dripOff"]["finalValue"]),
        "out-quick": (
            "월 배당금이 " + fmt_krw(first_monthly) + "에서 " + fmt_krw(last_monthly)
            + "으로 " + str(years) + "년 동안 약 " + js_number_text(multiple) + "배 늘어납니다"
            + (" — 배당을 계속 재투자했을 때 기준입니다." if drip
               else " — 배당을 현금으로 받았을 때 기준입니다.")
            if multiple >= 1.05 else
            "월 배당금이 " + fmt_krw(last_monthly) + " 근처에 머뭅니다. 배당률·성장률·기간을 올려보세요."
        ),
        "drip-note": (
            "켜짐: 받은 배당으로 매달 주식을 더 삽니다" if drip
            else "꺼짐: 배당을 현금으로 모으고 재투자하지 않습니다"
        ),
    }

    # 스냅숏 (paintSnapshot)
    price = float(cfg.get("price") or 0)
    per_share = float(cfg.get("perShare") or 0)
    if not per_share and price > 0:
        per_share = price * float(cfg.get("yieldPct") or 0) / 100
    fx = to_number(cfg.get("fx"), FX_KRW)
    fx = fx if fx > 0 else FX_KRW
    if price > 0:
        values["snap-price"] = fmt_usd(price, 2)
        values["snap-price-won"] = fmt_krw(price * fx)
        values["snap-per-share"] = fmt_usd(per_share, 2)
        values["snap-per-share-won"] = fmt_krw(per_share * fx)
        values["snap-yield"] = fmt_pct((per_share / price) * 100, 2)
    values["snap-fx"] = fmt_krw(fx) + " / $1"

    # 1,000만 원 · 1억 원 카드
    if price > 0 and cfg.get("payments"):
        for prefix, invest in (("p10m", 10_000_000), ("p1e", 100_000_000)):
            m = payout(invest, price, per_share, cfg["payments"], inp["taxPct"], fx, FX_KRW)
            values[prefix + "-usd"] = "약 " + fmt_usd(m["usd"], 0) + " (" + fmt_krw(m["fx"]) + "/$ 기준)"
            values[prefix + "-shares"] = fmt_shares(m["shares"], "주")
            values[prefix + "-gross"] = fmt_krw(m["gross"])
            values[prefix + "-net"] = fmt_krw(m["net"])
            values[prefix + "-monthly"] = fmt_krw(m["monthlyNet"])
            values[prefix + "-pp"] = fmt_krw(m["netPerPayment"]) + " × " + str(m["paymentsPerYear"]) + "회"

    # 계산 예시 (fillExample) — 페이지 기본값 기준, 저장된 입력과 무관
    example = snowball(dict(cfg, drip=True))
    on = example["dripOn"]
    values.update({
        "ex-final": fmt_krw(on["finalValue"]),
        "ex-final-compact": fmt_krw_compact(on["finalValue"]),
        "ex-divs": fmt_krw(on["totalDividendsNet"]),
        "ex-contrib": fmt_krw(on["totalContributions"]),
        "ex-monthly": fmt_krw(on["finalYearMonthlyNet"]),
        "ex-monthly-1": fmt_krw(on["rows"][0]["monthlyDividendNet"] if on["rows"] else 0),
        "ex-nodrip": fmt_krw(example["dripOff"]["finalValue"]),
    })
    if price > 0 and cfg.get("payments"):
        m = payout(inp["initial"], price, per_share, cfg["payments"], inp["taxPct"], fx, FX_KRW)
        values["ex-shares"] = fmt_shares(m["shares"], "주")
        values["ex-year1"] = fmt_krw(m["net"])

    rows = []
    for row in active["rows"]:
        rows.append(
            "<tr{}><td>{}년</td><td>{}</td><td>{}</td><td>{}</td><td>{}</td><td>{}</td></tr>".format(
                ' class="hl"' if row is active["rows"][-1] else "",
                row["year"],
                fmt_krw(row["contributions"]),
                fmt_krw(row["totalValue"]),
                fmt_krw(row["dividendsNet"]),
                fmt_krw(row["cumDividendsNet"]),
                fmt_krw(row["monthlyDividendNet"]),
            )
        )
    return values, "".join(rows)


# ---------------------------------------------------------------------------
# ja-calc.js render() · fillExample() 와 같은 문자열
# ---------------------------------------------------------------------------

def ja_values(cfg):
    r = snowball(cfg)
    values = {}
    inp = r["input"]
    active = r["active"]
    drip = inp["drip"]
    years = inp["years"]
    unit = cfg.get("unit") or "株"
    fx_date = cfg.get("fxDate") or "2026-12-17"

    first_monthly = active["rows"][0]["monthlyDividendNet"] if active["rows"] else 0.0
    last_monthly, multiple = _quick_multiple(active, first_monthly)

    values.update({
        "out-final-label": "{}年後の評価額（予想）".format(years),
        "out-final": fmt_jpy_compact(active["finalValue"]),
        "out-final-sub": (
            fmt_jpy(active["finalValue"])
            + " ・ 累計投資 " + fmt_jpy_compact(active["totalContributions"])
            + " ＋ 税引後の分配金 " + fmt_jpy_compact(active["totalDividendsNet"])
            + " " + ("を再投資" if drip else "を現金で保有")
            + (" ＋ 株価上昇分 " if price_gain(active) >= -0.5 else " − 株価下落分 ")
            + fmt_jpy_compact(abs(price_gain(active)))
        ),
        "out-contrib": fmt_jpy(active["totalContributions"]),
        "out-divs": fmt_jpy(active["totalDividendsNet"]),
        "out-divs-note": (
            "税率 " + fmt_pct(inp["taxPct"], 3)
            + " 適用 ・ 税引前 " + fmt_jpy_compact(active["totalDividendsGross"])
        ),
        "out-monthly": fmt_jpy(active["finalYearMonthlyNet"]),
        "out-annual-note": (
            "年 " + fmt_jpy_compact(active["finalYearDividendsNet"])
            + " ・ 評価額比 " + fmt_pct(active["finalNetYieldPct"], 2) + "（税引後ベース）"
        ),
        "out-drip-gain": fmt_jpy(r["dripOn"]["finalValue"] - r["dripOff"]["finalValue"]),
        "out-quick": (
            "月平均の分配金は " + fmt_jpy(first_monthly) + " から " + fmt_jpy(last_monthly)
            + " へ、" + str(years) + "年で約 " + js_number_text(multiple) + "倍になります"
            + ("（分配金を再投資した場合）。" if drip else "（分配金を現金で受け取った場合）。")
            if multiple >= 1.05 else
            "月平均の分配金は " + fmt_jpy(last_monthly) + " 前後で推移します。利回り・成長率・期間を上げてみてください。"
        ),
        "drip-note": (
            "オン: 受け取った分配金で毎月買い増します" if drip
            else "オフ: 分配金は現金で積み立て、再投資しません"
        ),
    })

    price = float(cfg.get("price") or 0)
    per_share = float(cfg.get("perShare") or 0)
    if not per_share and price > 0:
        per_share = price * float(cfg.get("yieldPct") or 0) / 100
    fx = to_number(cfg.get("fx"), FX_JPY)
    fx = fx if fx > 0 else FX_JPY
    if price > 0:
        values["snap-price"] = fmt_usd(price, 2)
        values["snap-price-jpy"] = fmt_jpy(price * fx)
        values["snap-per-share"] = fmt_usd(per_share, 2)
        values["snap-per-share-jpy"] = fmt_jpy(per_share * fx)
        values["snap-yield"] = fmt_pct((per_share / price) * 100, 2)
    values["snap-fx"] = fmt_fx_jpy(fx) + " / $1（" + fx_date + "）"

    if price > 0 and cfg.get("payments"):
        for prefix, invest in (("p100", 1_000_000), ("p1000", 10_000_000)):
            m = payout(invest, price, per_share, cfg["payments"], inp["taxPct"], fx, FX_JPY)
            values[prefix + "-usd"] = "約 " + fmt_usd(m["usd"], 0) + "（" + fmt_fx_jpy(m["fx"]) + "/$）"
            values[prefix + "-shares"] = fmt_shares(m["shares"], unit)
            values[prefix + "-gross"] = fmt_jpy(m["gross"])
            values[prefix + "-net"] = fmt_jpy(m["net"])
            values[prefix + "-monthly"] = fmt_jpy(m["monthlyNet"])
            values[prefix + "-pp"] = fmt_jpy(m["netPerPayment"]) + " × " + str(m["paymentsPerYear"]) + "回"

    example = snowball(dict(cfg, drip=True))
    on = example["dripOn"]
    values.update({
        "ex-final": fmt_jpy(on["finalValue"]),
        "ex-divs": fmt_jpy(on["totalDividendsNet"]),
        "ex-contrib": fmt_jpy(on["totalContributions"]),
        "ex-monthly": fmt_jpy(on["finalYearMonthlyNet"]),
        "ex-monthly-1": fmt_jpy(on["rows"][0]["monthlyDividendNet"] if on["rows"] else 0),
        "ex-nodrip": fmt_jpy(example["dripOff"]["finalValue"]),
    })
    if price > 0 and cfg.get("payments"):
        m = payout(inp["initial"], price, per_share, cfg["payments"], inp["taxPct"], fx, FX_JPY)
        values["ex-shares"] = fmt_shares(m["shares"], unit)
        values["ex-year1"] = fmt_jpy(m["net"])

    rows = []
    for row in active["rows"]:
        rows.append(
            "<tr{}><td>{}年目</td><td>{}</td><td>{}</td><td>{}</td><td>{}</td><td>{}</td></tr>".format(
                ' class="hl"' if row is active["rows"][-1] else "",
                row["year"],
                fmt_jpy(row["contributions"]),
                fmt_jpy(row["totalValue"]),
                fmt_jpy(row["dividendsNet"]),
                fmt_jpy(row["cumDividendsNet"]),
                fmt_jpy(row["monthlyDividendNet"]),
            )
        )
    return values, "".join(rows)


# ---------------------------------------------------------------------------
# HTML 주입
# ---------------------------------------------------------------------------

def set_inner(html, element_id, inner):
    """id 가 가리키는 요소의 내용만 바꾼다 (중첩 없는 요소 전제)."""
    pattern = re.compile(
        r'(<(?P<tag>[a-zA-Z][\w-]*)\b[^>]*\bid="' + re.escape(element_id) + r'"[^>]*>)'
        r".*?"
        r'(</(?P=tag)>)',
        re.S,
    )
    replaced, count = pattern.subn(lambda m: m.group(1) + inner + m.group(3), html, count=1)
    return replaced if count else html


def apply(html, values, year_rows=None):
    """계산 결과 칸과 연도별 표를 채운 HTML 을 돌려준다."""
    for element_id, text in values.items():
        html = set_inner(html, element_id, text)
    if year_rows is not None:
        html = set_inner(html, "year-body", year_rows)
    return html
