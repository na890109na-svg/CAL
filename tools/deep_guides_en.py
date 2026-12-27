#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
webcalchub — English deep-guide sections (scenario tables, common mistakes,
extra FAQ + visible/JSON-LD FAQ sync, internal guide links).

    python3 tools/deep_guides_en.py            # rebuild the marked sections
    python3 tools/deep_guides_en.py --check    # exit 1 when a page would change

The page's own calculator preset (window.DIVICALC_PAGE) supplies the yield,
dividend growth and tax rate; the scenario numbers come from the same
month-by-month model the browser runs (tools/prerender.py simulate_snowball,
the Python port of assets/js/divicalc-core.js). Every run rebuilds the marked
blocks from assets/data/market-data.json, so the daily sync keeps them current.

Each page gets, inside its article (before the closing callout):

  <!-- deep-guide:start -->
  <h2 id="plans">…</h2>          scenario comparison table (after-tax income)
  <h2 id="mistakes">…</h2>       common mistakes / things that change the answer
  <h2 id="next">…</h2>           internal links to guides & sibling calculators
  <!-- deep-guide:end -->

and a few extra <details> FAQ items. The FAQPage JSON-LD is rebuilt from the
visible FAQ list on every run, so the schema text always equals the markup.
"""

from __future__ import annotations

import html as H
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import prerender as P  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "assets" / "data" / "market-data.json"
BASE = "https://webcalchub.com"
MONTHS = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")

START = "<!-- deep-guide:start -->"
END = "<!-- deep-guide:end -->"

# 심층 가이드 블록은 없지만, 보이는 FAQ 와 FAQPage JSON-LD 문구가 미세하게 어긋나
# 있던 페이지 — 보이는 FAQ 를 기준으로 JSON-LD 만 다시 맞춘다.
FAQ_SYNC_ONLY = (
    "hdv-dividend-calculator.html",
    "spyi-dividend-calculator.html",
    "vym-dividend-calculator.html",
)


# ---------------------------------------------------------------------------
# 숫자 포맷
# ---------------------------------------------------------------------------

def en_date(iso: str) -> str:
    y, m, d = iso.split("-")
    return f"{MONTHS[int(m) - 1]} {int(d)}, {y}"


def rnd(v: float) -> int:
    return int(P.js_round(v))


def money(v: float) -> str:
    return f"${rnd(v):,}"


def pct(v: float, digits: int = 2) -> str:
    text = f"{v:.{digits}f}"
    return f"{text}%"


def gnum(v: float) -> str:
    return f"{v:g}"


# ---------------------------------------------------------------------------
# 시나리오 계산 — divicalc-core.js snowball() 과 같은 모델
# ---------------------------------------------------------------------------

def scenario(initial, growth, price_growth, drip, yield_pct, tax_pct, years=20):
    r = P.simulate_snowball(dict(
        initial=float(initial), monthly=0.0,
        yieldPct=float(yield_pct), divGrowthPct=float(growth),
        priceGrowthPct=float(price_growth), taxPct=float(tax_pct),
        drip=bool(drip), years=int(years),
    ))
    rows = r["rows"]
    out = {
        "y1": rows[0]["dividendsNet"],
        "y1m": rows[0]["monthlyDividendNet"],
        "y10m": rows[9]["monthlyDividendNet"] if len(rows) >= 10 else rows[-1]["monthlyDividendNet"],
        "y20": rows[-1]["dividendsNet"],
        "y20m": rows[-1]["monthlyDividendNet"],
        "cum": r["totalDividendsNet"],
        "val": r["finalValue"],
        "y1_gross": rows[0]["dividendsGross"],
    }
    return out


def fmt_metrics(m: dict) -> dict:
    return {
        "y1": money(m["y1"]), "y1m": money(m["y1m"]), "y10m": money(m["y10m"]),
        "y20": money(m["y20"]), "y20m": money(m["y20m"]), "cum": money(m["cum"]),
        "val": money(m["val"]),
    }


def auto_label(initial, growth, price_growth, drip) -> str:
    parts = [f"${initial:,.0f}"]
    if price_growth:
        parts.append(f"price {price_growth:+g}%/yr")
    parts.append("0% growth" if not growth else f"{gnum(growth)}% growth")
    parts.append("DRIP on" if drip else "cash out")
    return " · ".join(parts)


COLUMNS = (
    "Plan",
    "Year 1 after tax (per year)",
    "Year 10 monthly",
    "Year 20 monthly",
    "After-tax dividends, years 1–20",
    "Value at year 20",
)


def scenario_table(y: float, tax: float, specs) -> tuple[str, dict]:
    """specs: list of (initial, growth|None, price_growth|None, drip)."""
    trs = []
    vals: dict[str, str] = {}
    for i, (initial, growth, price_growth, drip) in enumerate(specs, start=1):
        if growth is None:
            raise ValueError("growth must be explicit")
        pg = 0 if price_growth is None else price_growth
        m = scenario(initial, growth, pg, drip, y, tax)
        f = fmt_metrics(m)
        for k, v in f.items():
            vals[f"r{i}_{k}"] = v
        trs.append(
            "<tr>"
            f"<th scope=\"row\">{auto_label(initial, growth, pg, drip)}</th>"
            f"<td>{f['y1']}</td><td>{f['y10m']}</td><td>{f['y20m']}</td>"
            f"<td>{f['cum']}</td><td>{f['val']}</td>"
            "</tr>"
        )
    head = "".join(f'<th scope="col">{c}</th>' for c in COLUMNS)
    html = (
        '<div class="table-scroll">\n'
        '          <table class="data-table">\n'
        f"            <thead><tr>{head}</tr></thead>\n"
        "            <tbody>\n              " + "\n              ".join(trs) + "\n            </tbody>\n"
        "          </table>\n"
        "        </div>"
    )
    return html, vals


def need_capital(monthly_after_tax: float, tax_pct: float, yield_pct: float) -> float:
    gross_year = monthly_after_tax * 12 / (1 - tax_pct / 100)
    return gross_year / (yield_pct / 100)


def round_to(v: float, step: int = 100) -> int:
    return int(round(v / step) * step)


# ---------------------------------------------------------------------------
# 페이지별 콘텐츠
# ---------------------------------------------------------------------------

def page_configs(market: dict) -> dict:
    tk = market["tickers"]
    y = {sym: round(t["annualDividend"] / t["price"] * 100, 2) for sym, t in tk.items()}
    asof = en_date(market["asOf"])

    pages: dict[str, dict] = {}

    # ---------------------------------------------------------------- hub (/)
    pages["index.html"] = {
        "yield": y["SCHD"], "tax": 15.0, "growth": 5.0,
        "scenario": {
            "heading": "What one decision at a time is worth: the snowball in six plans",
            "intro": (
                "The calculator above moves every input at once. To see what each assumption contributes, "
                "this table holds the share price flat and changes one thing at a time — dividend growth, "
                "reinvestment (DRIP) and the size of the starting position — using the SCHD preset the page "
                "opens on: a {Y} trailing yield ({asof} close) and a {tax} dividend tax."
            ),
            "specs": [
                (10000, 0, 0, False),
                (10000, 0, 0, True),
                (10000, "{g}", 0, False),
                (10000, "{g}", 0, True),
                (50000, "{g}", 0, True),
                (100000, "{g}", 0, True),
            ],
            "note": (
                "Share price held flat at today's level so the comparison isolates dividend growth and "
                "reinvestment; the calculator above adds its own price-growth input. All figures are after "
                "the {tax} tax. “Year 1” is the full first year's after-tax dividends; the year 10 and "
                "year 20 columns are one twelfth of that year's after-tax dividends."
            ),
            "outro": [
                "Read row 4 against row 1. $10,000 invested at {Y} gives {r1_y1} a year after tax, and with no "
                "growth and no reinvestment that is still {r1_y1} in year 20. Reinvesting a flat payout (row 2) "
                "lifts year-20 income to {r2_y20} a year, about {r2_y20m} a month. Growing the payout at {g} "
                "without reinvesting (row 3) gets to {r3_y20} a year. Doing both (row 4) produces {r4_y20} a "
                "year by year 20 — {r4_y20m} a month — and a position worth about {r4_val}.",
                "The bottom two rows are the same arithmetic scaled up: $50,000 and $100,000 give exactly five "
                "and ten times the income. A snowball does not depend on the balance; it depends on the yield, "
                "the growth rate and whether the dividends are put back to work. Change any of those fields in "
                "the calculator and the same shape reappears with different numbers.",
                "Two things this table does not show: the share price can fall as well as rise (the value column "
                "treats it as flat), and the {g} growth rate is an assumption, not a property of the fund. The "
                "“What the presets mean” section above explains where that number comes from.",
            ],
        },
        "mistakes": {
            "heading": "Six dividend snowball mistakes that change the answer",
            "items": [
                ("Confusing dividend growth with share price growth.",
                 "A rising payout raises the cash you receive; a rising price changes what the position is worth "
                 "and what your reinvested dividends can buy. The two inputs are separate on purpose, and the "
                 "projection uses each in a different place."),
                ("Using today's yield as if it were a promise.",
                 "A yield is last year's payout divided by today's price. It rises when the price falls and falls "
                 "when the price rises, and a fund's board can hold or cut the payout at any time."),
                ("Forgetting that DRIP spends after-tax money.",
                 "Reinvested dividends are still taxed in a taxable account. Only the after-tax amount buys new "
                 "shares, which is why the tax field matters even when DRIP is on."),
                ("Reading “monthly income” as money that arrives monthly.",
                 "Most US dividend ETFs and stocks pay quarterly. The monthly figure is one twelfth of the year's "
                 "dividends — useful for comparing, not a payment schedule."),
                ("Assuming the projection includes cuts, specials or inflation.",
                 "It does not: one growth rate is applied every year. A cut resets the whole line, and $1,000 in "
                 "twenty years buys less than $1,000 today."),
                ("Treating the snowball as total return.",
                 "The income line answers “will this pay me more later?”, a different question from “will this be "
                 "worth more later?”. Share price growth and dividends together make the total return; this "
                 "calculator keeps them apart."),
            ],
        },
        "faq": [
            ("How much do I need to invest to earn $100 a month in dividends?",
             "At a {Y} yield and a {tax} tax rate, $100 a month after tax is $1,200 a year after tax, which "
             "needs about {gross100} a year before tax — roughly {need100} at today's yield. A higher-yield "
             "fund needs less capital, but the yield is not guaranteed and the price moves. The Monthly "
             "Dividend Goal calculator works the same sum backwards from any target."),
            ("Is a dividend snowball calculator the same as a compound interest calculator?",
             "Not quite. Compound interest grows one balance at a fixed rate. The snowball grows the number of "
             "shares you own as well as the dividend per share, and it keeps the two rates separate: the payout "
             "grows at the dividend-growth rate, the share price grows at the price-growth rate, and "
             "reinvestment buys shares at that price. Setting both growth rates to zero leaves a plain "
             "compound-interest calculation."),
            ("What dividend growth rate is realistic?",
             "It depends on the fund. Broad dividend ETFs have raised payouts at a high single-digit pace over "
             "long stretches, but they can stall — SCHD's payout grew 5.4% in 2025 and 0.8% in 2026 against a "
             "ten-year average of about 10.6%. High-yield covered-call funds grow slowly or not at all. A rate "
             "above 10% for twenty years is a stress test, not a base case; 3% to 6% is a defensible planning "
             "range for most dividend ETFs."),
        ],
        "links": {
            "heading": "Compare the four presets and the guides",
            "items": [
                ("schd-dividend-calculator", "SCHD dividend calculator",
                 "The page whose preset this hub loads — yield, payout growth and the 3-for-1 split explained."),
                ("jepi-dividend-calculator", "JEPI dividend calculator",
                 "The high-yield, monthly alternative: option premium instead of dividend growth."),
                ("voo-dividend-calculator", "VOO dividend calculator",
                 "The whole S&amp;P 500 at market weight — a low yield with most of the return in price."),
                ("realty-income-dividend-calculator", "Realty Income (O) dividend calculator",
                 "A monthly-paying REIT and what a 5% yield taxed as ordinary income actually leaves."),
                ("yield-on-cost", "Yield on Cost calculator",
                 "The other half of the story: what your dividends are worth against the price you paid."),
                ("monthly-dividend-goal", "Monthly Dividend Goal calculator",
                 "Work backwards from the income you want to the capital it takes."),
            ],
        },
    }

    # ---------------------------------------------------------------- SCHD
    pages["schd-dividend-calculator.html"] = {
        "ticker": "SCHD",
        "scenario": {
            "heading": "The same {Y} yield in six plans: what growth and reinvestment each add",
            "intro": (
                "The projection above changes several inputs at once. This table holds SCHD's share price flat "
                "at today's level and changes only the things an investor chooses: how much to invest, whether to "
                "assume the payout grows, and whether to reinvest it. The yield is SCHD's {Y} trailing figure at "
                "{price} ({asof}), and the tax is the {tax} qualified-dividend rate used above."
            ),
            "specs": [
                (10000, 0, 0, False),
                (10000, 0, 0, True),
                (10000, "{g}", 0, False),
                (10000, "{g}", 0, True),
                (50000, "{g}", 0, True),
                (100000, "{g}", 0, True),
            ],
            "note": (
                "Share price held flat so the comparison isolates dividend growth and reinvestment; the "
                "calculator above adds its own share-price-growth input. All figures after the {tax} tax. "
                "“Year 1” is the full first year's after-tax dividends; the year 10 and year 20 columns are "
                "one twelfth of that year's after-tax dividends."
            ),
            "outro": [
                "Read row 4 against row 1. $10,000 of SCHD pays {r1_y1} a year after tax at today's yield, and "
                "with no growth and no reinvestment that never changes. Reinvesting a flat payout (row 2) lifts "
                "year-20 income to {r2_y20} a year; growing the payout at {g} without reinvesting (row 3) gets to "
                "{r3_y20}; doing both (row 4) produces {r4_y20} a year — {r4_y20m} a month — and a position worth "
                "about {r4_val}.",
                "The gap between row 2 and row 4 is the part of the answer that depends on the dividend-growth "
                "assumption. At 2% growth instead of {g}, the same $10,000 would finish closer to the middle of "
                "those two numbers; the calculator above lets you move that field without touching anything else. "
                "The bottom two rows simply scale the result: $100,000 is ten times $10,000, because a yield has "
                "no memory of the balance.",
                "With DRIP off, the cash accumulates outside the position: row 1's value at year 20 is {r1_val} — "
                "$10,000 still invested plus {r1_cum} of dividends collected. That is not a worse outcome, it is a "
                "different objective; the value column lets you compare them directly.",
            ],
        },
        "mistakes": {
            "heading": "Six SCHD mistakes that change the answer",
            "items": [
                ("Reading the 3-for-1 split as a dividend cut.",
                 "SCHD split on October 11, 2024, so every pre-split per-share figure fell by two thirds without "
                 "anyone's income changing. Restated in today's shares, 2024 paid $0.9944 and 2025 paid $1.0476 "
                 "— a 5.4% rise, not a 60% collapse. Check whether a chart is split-adjusted before drawing a "
                 "conclusion from it."),
                ("Using the ten-year dividend growth rate as a forecast.",
                 "Split-adjusted, the payout grew about 10.6% a year over the ten years to 2025 and 9.2% over the "
                 "five — but just 5.4% in 2025 and 0.8% in 2026. The preset's {g} is already above the recent "
                 "range; typing 10% extrapolates the best stretch of the record."),
                ("Treating the {Y} yield as fixed.",
                 "It is {dps} ÷ {price}. A 10% price rise takes the same payout to {y_after_10pct}; a cut in the "
                 "distribution moves it the other way. Use yield on cost for shares you already own and the "
                 "current yield only for money you are about to invest."),
                ("Forgetting that DRIP buys with after-tax dollars.",
                 "A reinvested dividend is still taxable in a taxable account; only the {tax}-reduced amount buys "
                 "shares. That is why the tax field is in the model even when reinvestment is on."),
                ("Expecting twelve payments.",
                 "SCHD pays four times a year; the monthly column is one twelfth of the year's dividends. Budget "
                 "for quarterly arrivals unless the fund is held inside an account that distributes monthly."),
                ("Mistaking the projection for total return.",
                 "The value column here comes only from dividends and reinvestment because the price is held "
                 "flat. In real life the share price is the larger part of the total return — in either direction."),
            ],
        },
        "faq": [
            ("How much SCHD would I need to earn $500 a month after tax?",
             "At the {Y} trailing yield and a {tax} tax rate, $500 a month after tax is $6,000 a year after tax "
             "— about {gross500} before tax — which takes roughly {need500} of SCHD at today's price. That is "
             "today's arithmetic with no growth assumed; the table above shows how much faster income arrives "
             "when the payout grows and the dividends are reinvested. Because the yield and the price move, "
             "treat the figure as a starting point, not a fixed target."),
            ("How does SCHD compare with JEPI, VOO or DGRO for income?",
             "SCHD's {Y} yield sits between VOO's {y_voo} and JEPI's {y_jepi}. VOO is the whole S&amp;P 500 with "
             "a low yield and the fastest dividend growth in the group; JEPI sells options for a high monthly "
             "payout that barely grows; DGRO yields {y_dgro} but its payout has recently grown faster than "
             "SCHD's (about 8.6% against 0.8% over the past year). If you need the cash now, SCHD pays more than "
             "VOO or DGRO; if you are reinvesting for twenty years, compare the growth assumptions on each page "
             "rather than the yield alone — all four calculators use the same model."),
            ("Does SCHD's 0.06% expense ratio come out of the dividend?",
             "No — the fee is deducted from the fund's assets, so it reduces NAV and total return rather than the "
             "distribution itself. On $10,000 that is about $6 a year. It matters over decades, which is why "
             "SCHD's 0.06% is part of the pitch against pricier covered-call funds."),
        ],
        "links": {
            "heading": "Compare and go deeper",
            "items": [
                ("jepi-dividend-calculator", "JEPI dividend calculator",
                 "The high-yield, monthly alternative: option premium instead of dividend growth."),
                ("voo-dividend-calculator", "VOO dividend calculator",
                 "The S&amp;P 500 at market weight — low yield, most of the return in price."),
                ("dgro-dividend-calculator", "DGRO dividend calculator",
                 "The other dividend-growth ETF: lower yield, faster recent payout growth."),
                ("yield-on-cost", "Yield on Cost calculator",
                 "What the {Y} becomes against the price you actually paid."),
                ("monthly-dividend-goal", "Monthly Dividend Goal calculator",
                 "Start from the income you want and solve for the capital."),
                ("stock-average-calculator", "Stock Average Down calculator",
                 "See what averaging in at lower prices does to your yield on cost."),
            ],
        },
    }

    # ---------------------------------------------------------------- QYLD
    pages["qyld-dividend-calculator.html"] = {
        "ticker": "QYLD",
        "scenario": {
            "heading": "What reinvestment does for QYLD — and what it cannot do",
            "intro": (
                "QYLD's table is deliberately different. Its payout has no growth mechanism — the preset assumes "
                "0% a year — so the two levers left are how much you invest and whether you reinvest. The share "
                "price is held flat, the yield is the {Y} trailing figure at {price} ({asof}), and the tax is "
                "{tax}."
            ),
            "specs": [
                (10000, 0, 0, False),
                (10000, 0, 0, True),
                (50000, 0, 0, False),
                (50000, 0, 0, True),
                (100000, 0, 0, False),
                (100000, 0, 0, True),
            ],
            "note": (
                "Share price held flat, distribution growth 0%, tax {tax} — the same assumptions as the QYLD "
                "preset above except the 1% price growth, which is set to zero here so the table shows "
                "reinvestment alone. All figures after the {tax} tax."
            ),
            "outro": [
                "$10,000 of QYLD pays about {r1_y1} a year after tax — {r1_y1m} a month — and with the cash taken "
                "out that is where it stays: the year-20 income is identical to year one (row 1). Reinvesting the "
                "same cheques (row 2) lifts year-20 income to {r2_y20} a year, about {r2_y20m} a month, on a "
                "position of {r2_val}, because every payment buys more shares at a flat price.",
                "That improvement comes entirely from buying more shares, not from the fund growing. It holds "
                "only if two things hold: the distribution stays at {Y} of a flat NAV, and you never spend the "
                "income. QYLD's own record makes both uncertain — the trailing year's distribution fell 3.4%, "
                "and its NAV has spent most of its life flat to lower. Scale the position fivefold or tenfold and "
                "the pattern repeats exactly (rows 3–6): a yield has no memory of the balance.",
            ],
        },
        "mistakes": {
            "heading": "Six QYLD mistakes that change the answer",
            "items": [
                ("Adding the yield to the price change.",
                 "A {Y} distribution and a falling share price do not add up to a {Y} return. Total return is "
                 "price change plus distributions (before tax); a fund can pay 12% and still lose money for you "
                 "if the NAV shrinks by more."),
                ("Calling the distribution a dividend.",
                 "Most of it is option premium, and a large part is often classified as return of capital for tax "
                 "purposes — your own money coming back, with your cost basis reduced rather than the payment "
                 "taxed as income today."),
                ("Assuming the monthly amount is fixed.",
                 "Recent payments ran about $0.16–$0.19 a share and move with implied volatility: more in a "
                 "turbulent month, less in a calm one."),
                ("Extrapolating the yield into growth.",
                 "The preset uses 0% distribution growth because the fund has no mechanism to raise the payout — "
                 "the trailing year's distribution fell 3.4%. A {Y} yield that never grows is a very different "
                 "object from a 3% yield growing 5%."),
                ("Buying QYLD for Nasdaq-100 upside.",
                 "Selling at-the-money calls against the index caps the rally: the gains above the strike go to "
                 "the option buyer. In strong bull markets QYLD has lagged a plain Nasdaq-100 holding by a wide "
                 "margin."),
                ("Ignoring how your account will classify the payments.",
                 "Ordinary income, short-term capital gains and return of capital are taxed differently and the "
                 "mix changes from year to year — one flat 22% is a planning shortcut, not your 1099."),
            ],
        },
        "faq": [
            ("How much QYLD would I need to earn $500 a month?",
             "At the {Y} trailing yield and a {tax} tax rate, $500 a month after tax is $6,000 a year after tax "
             "— about {gross500} before tax — which takes roughly {need500} of QYLD at today's price. That "
             "assumes the distribution continues at the trailing rate and the share price stays where it is. "
             "Because the payout is option premium that changes with volatility, a quiet stretch can pay "
             "noticeably less."),
            ("How does return of capital affect my cost basis?",
             "Return of capital is not taxed when you receive it; it reduces your cost basis per share instead. "
             "If part of QYLD's distribution is ROC, your basis drops by that amount, and once it reaches zero "
             "further distributions are taxed as capital gains. When you eventually sell, a lower basis means a "
             "larger reported gain — so ROC defers tax rather than erasing it. The fund's year-end tax "
             "supplement gives the actual split for each year."),
            ("How does QYLD compare with JEPI, JEPQ or SPYI?",
             "All four sell options for income; the differences are the index and the structure. QYLD writes "
             "calls on the Nasdaq-100, JEPI on a defensive large-cap portfolio, JEPQ on the Nasdaq-100 with a "
             "different structure, and SPYI on the S&amp;P 500 with a tax-managed options overlay. QYLD's {Y} "
             "yield is lower than JEPQ's {y_jepq} and higher than SPYI's {y_spyi} and JEPI's {y_jepi}, and its "
             "0.60% fee is higher than JEPI's "
             "0.35%. Compare total return and the NAV chart, not the yield line — each has a calculator on this "
             "site."),
        ],
        "links": {
            "heading": "Compare and go deeper",
            "items": [
                ("jepq-dividend-calculator", "JEPQ dividend calculator",
                 "The Nasdaq-100 covered-call fund with the higher distribution."),
                ("spyi-dividend-calculator", "SPYI dividend calculator",
                 "S&amp;P 500 option income with a tax-managed structure."),
                ("jepi-dividend-calculator", "JEPI dividend calculator",
                 "Option premium on a defensive large-cap portfolio — the lower-beta sibling."),
                ("schd-dividend-calculator", "SCHD dividend calculator",
                 "A lower yield that grows: the opposite trade to QYLD."),
                ("yield-on-cost", "Yield on Cost calculator",
                 "Track what QYLD's payments are worth against the price you paid."),
                ("monthly-dividend-goal", "Monthly Dividend Goal calculator",
                 "Work backwards from a monthly income target to the capital it needs."),
            ],
        },
    }

    # ---------------------------------------------------------------- Realty Income (O)
    pages["realty-income-dividend-calculator.html"] = {
        "ticker": "O",
        "scenario": {
            "heading": "What $10,000 of Realty Income becomes with and without growth and DRIP",
            "intro": (
                "Realty Income's {Y} yield and monthly payments make it the most literal “monthly income” on the "
                "site. This table holds the share price flat and the yield at {Y} (the {asof} close), uses the "
                "{tax} ordinary-income tax rate from the preset and varies only dividend growth, reinvestment "
                "and the size of the position."
            ),
            "specs": [
                (10000, 0, 0, False),
                (10000, 0, 0, True),
                (10000, "{g}", 0, False),
                (10000, "{g}", 0, True),
                (50000, "{g}", 0, True),
                (100000, "{g}", 0, True),
            ],
            "note": (
                "Share price held flat so the comparison isolates dividend growth and reinvestment; the "
                "calculator above adds its own price-growth input. All figures after the {tax} tax. “Year 1” is "
                "the full first year's after-tax dividends; the year 10 and year 20 columns are one twelfth of "
                "that year's after-tax dividends."
            ),
            "outro": [
                "Read row 4 against row 1. $10,000 pays about {r1_y1} a year after tax — {r1_y1m} a month — and "
                "with no growth and no reinvestment that is still the figure in year 20. Reinvesting a flat "
                "payout (row 2) gets to {r2_y20} a year; growing the payout at {g} without reinvesting (row 3) "
                "gets to {r3_y20}; doing both (row 4) reaches {r4_y20} a year, about {r4_y20m} a month, with the "
                "position at about {r4_val}.",
                "Most of that change comes from reinvestment: row 2 alone gets to {r2_y20}, while growth alone "
                "(row 3) only reaches {r3_y20}. That is the shape of a REIT whose payout is large and whose "
                "recent growth is slow — about 1% over the trailing year. The {g} assumption is more than twice "
                "that pace; at 1% the row 4 income would land much nearer row 2. And monthly is genuine here: "
                "the monthly column is close to what actually arrives each month, unlike the quarterly funds.",
            ],
        },
        "mistakes": {
            "heading": "Six Realty Income mistakes that change the answer",
            "items": [
                ("Reading the 224% payout ratio as a cut warning.",
                 "GAAP earnings subtract depreciation, a non-cash expense, while the properties usually hold "
                 "their value. Against AFFO the payout has run in the mid-70s percent — a normal level for a "
                 "net-lease REIT."),
                ("Using the 15% qualified-dividend rate.",
                 "REIT distributions are generally non-qualified and taxed at ordinary rates for US taxpayers; "
                 "individuals can deduct up to 20% of qualified REIT dividends under section 199A (within an "
                 "income limit), which brings a 24% bracket down to about 19.2%. The preset uses {tax} as a rough "
                 "pre-deduction bracket rate. Non-US investors face 30% US withholding unless a treaty lowers it — with "
                 "a Form W-8BEN, individual investors with a small stake are generally at 15% for residents of "
                 "Korea and 10% for residents of Japan (30% above a 10% stake under the Japan treaty), though "
                 "some treaties give REIT dividends narrower relief."),
                ("Expecting the 32-year streak to mean large raises.",
                 "The dividend has gone up every year for 32 years and has been paid monthly for more than 660 "
                 "months, but the trailing year's increase was about 1%. A streak is evidence of intent, not of "
                 "pace."),
                ("Treating a monthly dividend as twelve equal payments of a fixed number.",
                 "The board sets the monthly rate each quarter, and it can change. The monthly column is one "
                 "twelfth of the annual payout."),
                ("Treating O as a bond substitute.",
                 "Monthly, contract-backed income is bond-like, but the price is equity: it falls when bond "
                 "yields rise, tenants can default, and a severe recession can force a cut."),
                ("Buying the day before the ex-dividend date to “get the dividend”.",
                 "You must own the shares before the ex-date; on the ex-date the price opens lower by roughly "
                 "the dividend. The payment is not free money."),
            ],
        },
        "faq": [
            ("How much Realty Income would I need to earn $500 a month?",
             "At the {Y} trailing yield and the {tax} tax rate in the preset, $500 a month after tax is $6,000 a "
             "year after tax — about {gross500} before tax — which takes roughly {need500} of Realty Income at "
             "today's price. With a monthly payer the arithmetic is direct: the annual figure divided by twelve "
             "is close to what lands in the account each month."),
            ("How reliable is Realty Income's dividend?",
             "It has one of the longest records on this site: 32 consecutive years of increases and more than 660 "
             "consecutive monthly payments, with an AFFO payout in the mid-70s percent. The risks are on the "
             "other side of the ledger — tenants' credit, interest rates and the pace of acquisitions. The "
             "payout is safe in an ordinary year; it is not guaranteed, and the recent increase was only about "
             "1%."),
            ("Why does Realty Income's share price fall when interest rates rise?",
             "A REIT is priced against the alternatives. When Treasury yields rise, a {Y} yield looks smaller "
             "relative to a bond, so the share price falls until the yield is attractive again. The dividend per "
             "share usually keeps coming in the meantime — the price adjusts, the payout does not."),
        ],
        "links": {
            "heading": "Compare and go deeper",
            "items": [
                ("main-dividend-calculator", "MAIN dividend calculator",
                 "Another monthly payer — a business development company with supplemental dividends."),
                ("schd-dividend-calculator", "SCHD dividend calculator",
                 "The quarterly dividend-growth alternative to a 5% REIT yield."),
                ("jepi-dividend-calculator", "JEPI dividend calculator",
                 "Monthly option income — a different source of cash from rent."),
                ("yield-on-cost", "Yield on Cost calculator",
                 "What O's monthly payments are worth against your own purchase price."),
                ("monthly-dividend-goal", "Monthly Dividend Goal calculator",
                 "Solve for the monthly income you want and the capital it takes."),
            ],
        },
    }

    # ---------------------------------------------------------------- KO (Coca-Cola)
    pages["ko-dividend-calculator.html"] = {
        "ticker": "KO",
        "scenario": {
            "heading": "What Coca-Cola's {Y} pays — growth is doing the heavy lifting",
            "intro": (
                "Coca-Cola's yield is one of the lowest on this site, so the table makes the trade visible: a "
                "small starting yield that grows against a large one that does not. It holds the share price "
                "flat, uses KO's {Y} trailing yield at {price} ({asof}), the {tax} qualified-dividend rate and "
                "compares no growth with the preset's {g}."
            ),
            "specs": [
                (10000, 0, 0, False),
                (10000, 0, 0, True),
                (10000, "{g}", 0, False),
                (10000, "{g}", 0, True),
                (50000, "{g}", 0, True),
                (100000, "{g}", 0, True),
            ],
            "note": (
                "Share price held flat so the comparison isolates dividend growth and reinvestment; the "
                "calculator above adds its own price-growth input. All figures after the {tax} tax. “Year 1” is "
                "the full first year's after-tax dividends; the year 10 and year 20 columns are one twelfth of "
                "that year's after-tax dividends."
            ),
            "outro": [
                "$10,000 of KO pays about {r1_y1} a year after tax — {r1_y1m} a month — and stays there without "
                "growth or reinvestment (row 1). Growing the payout at {g} without reinvesting (row 3) takes "
                "year-20 income to {r3_y20} a year; reinvesting a flat payout (row 2) only gets to {r2_y20}; "
                "doing both (row 4) reaches {r4_y20} a year, about {r4_y20m} a month, and a position of about "
                "{r4_val}.",
                "That is why a {Y} yield can be a serious income holding: the payout has risen every year for 64 "
                "years, and {g} a year doubles the dividend roughly every eighteen years. Set against a higher "
                "yield that never grows — the Realty Income preset on the calculator above, at {y_o} and "
                "assuming O's dividend does not grow (0% dividend growth) — the "
                "after-tax incomes cross over around year {cross_o} (each after its preset tax rate). Before then "
                "the high yield is ahead; after it, the grower is.",
            ],
        },
        "mistakes": {
            "heading": "Six Coca-Cola mistakes that change the answer",
            "items": [
                ("Treating the 64-year streak as a guarantee.",
                 "A long record is evidence of management's priorities, not a contract. The streak survives "
                 "because the raises are small — about {g} a year, roughly in line with earnings — and the 62.5% "
                 "payout ratio leaves room. Both can change."),
                ("Judging KO by its {Y} yield alone.",
                 "A high-yield fund pays more today and grows little; KO's advantage is that the payout has risen "
                 "every year for six decades. Yield is the starting point; growth and the payout ratio decide "
                 "what the income becomes."),
                ("Extrapolating 6% or more dividend growth.",
                 "Earnings have to support it. The trailing year's increase was 3.9% and the long-run average is "
                 "similar, so {g} is the defensible base case rather than 8–10%."),
                ("Forgetting the dollar.",
                 "Coca-Cola earns most of its revenue outside the United States; a strong dollar shrinks the "
                 "reported earnings that fund the dividend, which helps explain why some years' increases are "
                 "smaller."),
                ("Confusing the ex-dividend date with the payment date.",
                 "KO went ex-dividend on Mar 13, Jun 15, Sep 15 and Dec 1 in 2026 (with T+1 settlement the "
                 "ex-date is also the record date), with payment on Apr 1, Jul 1, Oct 1 and Dec 15 — roughly "
                 "two weeks later. Buy after the ex-date and you wait a quarter for the next one."),
                ("Assuming a defensive stock cannot fall.",
                 "KO's price has had long flat stretches; the preset's {pg} price growth is an assumption. Income "
                 "is the reason to own it, so optimise the income line, not the value line."),
            ],
        },
        "faq": [
            ("How much Coca-Cola would I need to earn $1,000 a year in dividends?",
             "At the {Y} trailing yield and a {tax} tax rate, $1,000 a year after tax needs about {gross1000} "
             "before tax — roughly {need1000} of KO at today's price. The {g} dividend growth assumption matters "
             "more than the capital figure over time: at that pace the income doubles roughly every eighteen "
             "years without any reinvestment."),
            ("Is Coca-Cola a Dividend King?",
             "Yes. A Dividend King is a company that has raised its dividend for at least 50 consecutive years; "
             "Coca-Cola's current streak is 64 years, one of the longest in the US market. The label describes "
             "consistency, not size: recent increases have been about 4% a year."),
            ("Why is Coca-Cola's yield lower than JEPI's or QYLD's?",
             "Because they are different instruments. JEPI and QYLD use option premium to pay 8–12% a year, and "
             "their payouts barely grow; KO pays {Y} from earnings and has raised the payout every year for six "
             "decades. A lower starting yield with a growing payout and a rising share price is a different "
             "trade from a high yield that stands still."),
        ],
        "links": {
            "heading": "Compare and go deeper",
            "items": [
                ("schd-dividend-calculator", "SCHD dividend calculator",
                 "A higher starting yield ({y_schd}) with slower payout growth."),
                ("realty-income-dividend-calculator", "Realty Income (O) dividend calculator",
                 "The high-yield, monthly comparison used in the crossover above."),
                ("jepi-dividend-calculator", "JEPI dividend calculator",
                 "Option premium instead of dividends — 8% a year, little growth."),
                ("yield-on-cost", "Yield on Cost calculator",
                 "What KO's growing payout is worth against the price you paid."),
                ("monthly-dividend-goal", "Monthly Dividend Goal calculator",
                 "Work backwards from a monthly income target to the capital it needs."),
            ],
        },
    }

    # ---------------------------------------------------------------- DGRO
    pages["dgro-dividend-calculator.html"] = {
        "ticker": "DGRO",
        "scenario": {
            "heading": "What $10,000 in DGRO becomes: growth does the work",
            "intro": (
                "DGRO yields less than SCHD but its payout has grown faster; this table shows what that means in "
                "dollars. Share price held flat, the {Y} trailing yield at {price} ({asof}), the {tax} "
                "qualified-dividend rate, and the preset's {g} dividend growth set against a flat payout."
            ),
            "specs": [
                (10000, 0, 0, False),
                (10000, 0, 0, True),
                (10000, "{g}", 0, False),
                (10000, "{g}", 0, True),
                (50000, "{g}", 0, True),
                (100000, "{g}", 0, True),
            ],
            "note": (
                "Share price held flat so the comparison isolates dividend growth and reinvestment; the "
                "calculator above adds its own share-price-growth input. All figures after the {tax} tax. “Year "
                "1” is the full first year's after-tax dividends; the year 10 and year 20 columns are one "
                "twelfth of that year's after-tax dividends."
            ),
            "outro": [
                "$10,000 of DGRO pays about {r1_y1} a year after tax — {r1_y1m} a month — at the {Y} trailing "
                "yield, and with no growth or reinvestment that never changes (row 1). Growth without "
                "reinvestment (row 3) takes year-20 income to {r3_y20}; reinvesting a flat payout (row 2) only "
                "reaches {r2_y20}; both together (row 4) reach {r4_y20} a year, about {r4_y20m} a month, on a "
                "position worth about {r4_val}.",
                "Look at how much of the gain comes from row 3: the {g} growth assumption, not reinvestment, is "
                "what lifts DGRO. That is also the assumption to attack first. The fund's payout grew 8.6% in "
                "2026 and 4.7% in 2025, about 7.8% a year over 2022–2026 — one good year should not be turned "
                "into ten. Set growth to 4% in the calculator and the year-20 income lands much closer to row 2.",
            ],
        },
        "mistakes": {
            "heading": "Six DGRO mistakes that change the answer",
            "items": [
                ("Comparing DGRO's {Y} with SCHD's {y_schd} and stopping there.",
                 "DGRO's payout has grown faster recently — about 8.6% over the past year against SCHD's 0.8% — "
                 "so the yield gap narrows over a long reinvestment horizon. Compare the growth assumptions on "
                 "both pages before choosing."),
                ("Missing the December lump.",
                 "DGRO's four payments are not equal: December 2026 was $0.5288 against $0.3311 in March and "
                 "$0.3306 in June. It is the fourth quarter, not a raise; plan around the ~$0.39 average and "
                 "treat December as the bonus."),
                ("Extrapolating 8.6% for twenty years.",
                 "The 2026 increase came on top of 4.7% in 2025, and the fund's payout ratio is 42.65%. The "
                 "preset's {g} already sits near the high end of what the record supports."),
                ("Assuming qualified means tax-free.",
                 "For US taxpayers DGRO's distributions are generally qualified — 0%, 15% or 20% depending on "
                 "income, with the 3.8% NIIT possibly on top. Non-US investors face US withholding (usually 15% "
                 "with a treaty, 30% without) and their own country's rules."),
                ("Thinking the fund is market-weighted.",
                 "DGRO weights by the dollars of dividend paid, not by market value; its top ten holdings are "
                 "26.7% of assets and it holds about 397 stocks. It is a dividend portfolio, not the S&amp;P 500 "
                 "with a screen."),
                ("Forgetting that a dividend-growth fund can still cut.",
                 "The index sells the slowest raisers each year, but in a year when energy profits fall or a "
                 "large holding cuts its dividend, the December payment shrinks and the annual total with it."),
            ],
        },
        "faq": [
            ("Are DGRO dividends qualified?",
             "For US taxpayers, yes — DGRO's distributions have generally been treated as qualified dividends, "
             "taxed at 0%, 15% or 20% depending on taxable income rather than at ordinary rates. The fund "
             "reports the final breakdown each year in its tax supplement. Non-US investors do not use the US "
             "qualified rate; they usually face 15% US withholding under a treaty or 30% without one, plus "
             "their own country's tax."),
            ("How much DGRO would I need to earn $500 a month after tax?",
             "At the {Y} trailing yield and a {tax} tax rate, $500 a month after tax is $6,000 a year after tax "
             "— about {gross500} before tax — which takes roughly {need500} of DGRO at today's price. That is "
             "the income a new position buys today; the table above shows how fast the payout has to grow to "
             "change the picture."),
            ("How does DGRO's dividend growth compare with SCHD's?",
             "Recently DGRO's has been faster: its per-share payout grew about 8.6% from 2025 to 2026 and about "
             "7.8% a year over 2022–2026, against SCHD's 5.4% in 2025 and 0.8% in 2026 (about 7.0% a year over "
             "2022–2025). Over longer periods the two are closer. DGRO starts from a lower yield but spreads "
             "across about 400 stocks; SCHD starts higher and holds about 100."),
        ],
        "links": {
            "heading": "Compare and go deeper",
            "items": [
                ("schd-dividend-calculator", "SCHD dividend calculator",
                 "The higher-yield dividend ETF DGRO is most often compared with."),
                ("hdv-dividend-calculator", "HDV dividend calculator",
                 "The high-yield screen — where DGRO's lower yield comes from."),
                ("vig-dividend-calculator", "VIG dividend calculator",
                 "Dividend growers with an even lower starting yield."),
                ("yield-on-cost", "Yield on Cost calculator",
                 "What DGRO's growing payout is worth against the price you paid."),
                ("monthly-dividend-goal", "Monthly Dividend Goal calculator",
                 "Work backwards from a monthly income target to the capital it needs."),
            ],
        },
    }

    # ---------------------------------------------------------------- JEPI
    pages["jepi-dividend-calculator.html"] = {
        "ticker": "JEPI",
        "scenario": {
            "heading": "What JEPI's {Y} pays — and how much reinvesting does",
            "intro": (
                "JEPI's distribution barely grows, so the table separates the two things it has: a big yield and "
                "the choice of what to do with it. Share price held flat, the {Y} trailing yield at {price} "
                "({asof}), the {tax} tax rate used above (most of the distribution is ordinary income), and the "
                "preset's {g} distribution growth set against a flat payout."
            ),
            "specs": [
                (10000, 0, 0, False),
                (10000, 0, 0, True),
                (10000, "{g}", 0, False),
                (10000, "{g}", 0, True),
                (50000, "{g}", 0, True),
                (100000, "{g}", 0, True),
            ],
            "note": (
                "Share price held flat so the comparison isolates distribution growth and reinvestment; the "
                "calculator above adds its own price-growth input. All figures after the {tax} tax. “Year 1” is "
                "the full first year's after-tax distributions; the year 10 and year 20 columns are one twelfth "
                "of that year's after-tax distributions."
            ),
            "outro": [
                "$10,000 of JEPI pays about {r1_y1} a year after tax — {r1_y1m} a month — at the {Y} trailing "
                "yield, and with no growth or reinvestment that is still the figure in year 20 (row 1). With the "
                "preset's {g} distribution growth but no reinvestment (row 3), year-20 income reaches {r3_y20}; "
                "reinvesting the same cheques (row 2) takes it to {r2_y20} a year, about {r2_y20m} a month; both "
                "together (row 4) give {r4_y20} a year, about {r4_y20m} a month, on a position of about "
                "{r4_val}.",
                "Almost all of JEPI's income growth in this model comes from buying more shares with the "
                "distribution, not from a rising payout — row 2 beats row 3 by a wide margin. That is why "
                "turning DRIP off changes the JEPI answer so much more than it changes a dividend-growth fund's. "
                "It also explains the risk: reinvesting assumes the {Y} yield is still there next year. When "
                "volatility falls, the premium and the yield fall with it.",
            ],
        },
        "mistakes": {
            "heading": "Six JEPI mistakes that change the answer",
            "items": [
                ("Calling the {Y} a dividend.",
                 "Most of JEPI's distribution is option premium, not dividends paid by the companies it holds. "
                 "Recent monthly payments ran from about $0.34 to $0.45 a share — the amount is not fixed."),
                ("Using the 15% qualified-dividend rate.",
                 "Most of the distribution is ordinary income for US taxpayers, which is why the preset uses "
                 "{tax}; non-US investors typically face 30% US withholding unless a treaty reduces it."),
                ("Assuming the payout grows like a dividend fund's.",
                 "The trailing twelve months fell about 1.8% year over year to December 2026. The payout follows "
                 "volatility, not corporate dividend policy — {g} is already more optimistic than the record."),
                ("Expecting S&amp;P 500 upside.",
                 "JEPI's beta is 0.52: it sells the upside above its option strikes. In strong bull markets it "
                 "has lagged the index by a wide margin; 3% price growth is the preset for a reason."),
                ("Treating {Y} as a safe retirement number.",
                 "It rises in volatile years and falls in calm ones. A plan that still works at 5–6% is more "
                 "robust than one that needs the trailing figure every year for twenty years."),
                ("Ignoring how the fund gets its premium.",
                 "JEPI's option exposure is held through exchange-traded notes (ELNs) issued by banks, which "
                 "brings counterparty and tax-classification wrinkles that a direct index option would not. Read "
                 "the fund's own tax supplement before assuming a rate."),
            ],
        },
        "faq": [
            ("How much JEPI would I need to earn $500 a month?",
             "At the {Y} trailing yield and a {tax} tax rate, $500 a month after tax is $6,000 a year after tax "
             "— about {gross500} before tax — which takes roughly {need500} of JEPI at today's price. Because "
             "the distribution is option premium, a quiet market can pay noticeably less; check the same figure "
             "at a 6% yield before committing."),
            ("Are JEPI's distributions qualified dividends?",
             "Mostly no. For US taxpayers, the larger part of JEPI's distribution has been ordinary income, "
             "taxed at marginal rates rather than the qualified-dividend rate; some can be short-term capital "
             "gain. The exact split varies by year and is reported in the fund's tax supplement. Non-US "
             "investors usually face 30% US withholding unless a treaty applies."),
            ("What happens to JEPI in a sharp market fall?",
             "JEPI's beta of about 0.52 means it has typically fallen roughly half as much as the S&amp;P 500 in "
             "selloffs — cushioning, not protection. Option premiums usually rise when volatility spikes, which "
             "can support the distribution in a falling market, but the share price can still drop far more "
             "than the premium adds."),
        ],
        "links": {
            "heading": "Compare and go deeper",
            "items": [
                ("jepq-dividend-calculator", "JEPQ dividend calculator",
                 "The Nasdaq-100 version of the same option-income idea, with a higher yield."),
                ("schd-dividend-calculator", "SCHD dividend calculator",
                 "Lower yield, rising payout — the opposite trade."),
                ("qyld-dividend-calculator", "QYLD dividend calculator",
                 "The higher-yield, lower-growth covered-call comparison."),
                ("spyi-dividend-calculator", "SPYI dividend calculator",
                 "S&amp;P 500 option income with a tax-managed structure."),
                ("yield-on-cost", "Yield on Cost calculator",
                 "What JEPI's monthly payments are worth against your own purchase price."),
                ("monthly-dividend-goal", "Monthly Dividend Goal calculator",
                 "Solve for the capital a monthly income target needs."),
            ],
        },
    }

    # ---------------------------------------------------------------- VOO
    pages["voo-dividend-calculator.html"] = {
        "ticker": "VOO",
        "scenario": {
            "heading": "What VOO's {Y} pays — small today, compounding later",
            "intro": (
                "VOO is not a dividend fund, so its table is the shortest. Share price held flat, the {Y} "
                "trailing yield at {price} ({asof}), the {tax} qualified-dividend rate, and the preset's {g} "
                "dividend growth set against a flat payout."
            ),
            "specs": [
                (10000, 0, 0, False),
                (10000, 0, 0, True),
                (10000, "{g}", 0, False),
                (10000, "{g}", 0, True),
                (50000, "{g}", 0, True),
                (100000, "{g}", 0, True),
            ],
            "note": (
                "Share price held flat so the comparison isolates dividend growth and reinvestment; the "
                "calculator above adds its own price-growth input. All figures after the {tax} tax. “Year 1” is "
                "the full first year's after-tax dividends; the year 10 and year 20 columns are one twelfth of "
                "that year's after-tax dividends."
            ),
            "outro": [
                "$10,000 of VOO pays about {r1_y1} a year after tax — {r1_y1m} a month — and with no growth or "
                "reinvestment that never changes (row 1). Growth without reinvestment (row 3) takes year-20 "
                "income to {r3_y20}; reinvesting a flat payout (row 2) reaches only {r2_y20}; both together "
                "(row 4) give {r4_y20} a year, about {r4_y20m} a month, on a position of about {r4_val}.",
                "The point of the table is what it leaves out: with the price held flat, twenty years of VOO "
                "dividends at these assumptions is a story about a few hundred dollars a year. VOO's return is "
                "mostly price appreciation — the preset's {pg} price growth is where the money actually comes "
                "from — and the dividend is the small half. If your goal is income today, a higher-yield fund "
                "such as SCHD or JEPI produces more cash from the same capital; if the goal is total return in a "
                "tax-advantaged account, the low yield is a feature.",
            ],
        },
        "mistakes": {
            "heading": "Six VOO mistakes that change the answer",
            "items": [
                ("Judging VOO by its yield.",
                 "{Y} is not a flaw — VOO holds the whole S&amp;P 500 at market weight, and the biggest "
                 "companies return money through buybacks rather than dividends. Compare total return, not "
                 "yield, against dividend funds."),
                ("Reading a higher yield as a dividend raise.",
                 "VOO's yield rose when the index fell about 5% from its 2026 high; the payment did not change. "
                 "Yield is payout ÷ price, so a falling price lifts it."),
                ("Expecting a managed payout.",
                 "VOO distributes whatever the 500 companies declare: quarterly amounts ran from $1.7710 to "
                 "$2.0439, and the trailing twelve months grew about 9.0%. Watch the trailing figure, not one "
                 "quarter."),
                ("Forgetting that reinvested dividends are still taxed in a taxable account.",
                 "DRIP automates the purchase; it does not defer tax. In an IRA or similar account both the "
                 "dividend and the growth compound untaxed, which is where a low-yield, high-growth holding "
                 "works best."),
                ("Plugging in 8–10% price growth for twenty years.",
                 "The preset uses {pg} after a four-month slide; at 3% the projection is about 27% "
                 "smaller. This is the field that moves the answer most."),
                ("Buying VOO for income today.",
                 "At {Y} it is a modest income holding: $10,000 pays about {r1_y1} a year after tax."),
            ],
        },
        "faq": [
            ("How much VOO would I need to earn $100 a month in dividends?",
             "At the {Y} trailing yield and a {tax} tax rate, $100 a month after tax is $1,200 a year after tax "
             "— about {gross100} before tax — which takes roughly {need100} of VOO at today's price. With a "
             "yield this low, the capital needed for a given income is large; a higher-yield fund gets there "
             "with less, at the cost of slower growth."),
            ("Does VOO pay qualified dividends?",
             "For US taxpayers, VOO's distributions have generally been treated as qualified dividends, taxed "
             "at 0%, 15% or 20% depending on income. Non-US investors usually face 15% US withholding under a "
             "treaty or 30% without one. High-income US taxpayers may also owe the 3.8% Net Investment Income "
             "Tax on top."),
        ],
        "links": {
            "heading": "Compare and go deeper",
            "items": [
                ("schd-dividend-calculator", "SCHD dividend calculator",
                 "A higher-yield dividend fund for the same capital."),
                ("jepi-dividend-calculator", "JEPI dividend calculator",
                 "Monthly option income — the high-yield end of the range."),
                ("dgro-dividend-calculator", "DGRO dividend calculator",
                 "A dividend-growth ETF sitting between VOO and SCHD on yield."),
                ("yield-on-cost", "Yield on Cost calculator",
                 "What VOO's dividends are worth against the price you paid."),
                ("monthly-dividend-goal", "Monthly Dividend Goal calculator",
                 "Work backwards from a monthly income target to the capital it takes."),
            ],
        },
    }

    return pages


# ---------------------------------------------------------------------------
# 정적(시세 무관) 가이드 페이지 — yield-on-cost · stock-average-calculator
# ---------------------------------------------------------------------------

def yoc_table_html() -> str:
    """$50 cost, $2.00 DPS → 4.00% starting YoC, growth 0/3/6/9%, years 5/10/15/20."""
    cost, dps = 50.0, 2.0
    rows = []
    for g in (0, 3, 6, 9):
        cells = []
        for n in (5, 10, 15, 20):
            yoc = dps * (1 + g / 100) ** n / cost * 100
            cells.append(f"<td>{yoc:.2f}%</td>")
        total = sum(dps * (1 + g / 100) ** k for k in range(1, 21))
        rows.append(
            f"<tr><th scope=\"row\">{g}% a year</th>{''.join(cells)}<td>${total:.2f}</td></tr>"
        )
    head = (
        '<th scope="col">Dividend growth</th><th scope="col">Year 5</th><th scope="col">Year 10</th>'
        '<th scope="col">Year 15</th><th scope="col">Year 20</th>'
        '<th scope="col">Dividends collected per share, years 1–20</th>'
    )
    return (
        '<div class="table-scroll">\n'
        '          <table class="data-table">\n'
        f"            <thead><tr>{head}</tr></thead>\n"
        "            <tbody>\n              " + "\n              ".join(rows) + "\n            </tbody>\n"
        "          </table>\n"
        "        </div>"
    )


def average_down_table_html() -> str:
    """100 shares at $100 + 50 shares at $90/$80/$70/$60."""
    rows = []
    for price in (90, 80, 70, 60):
        added = 50 * price
        avg = (100 * 100 + added) / 150
        rise = (avg / price - 1) * 100
        rows.append(
            f"<tr><th scope=\"row\">${price}</th><td>50</td><td>150</td><td>${avg:.2f}</td>"
            f"<td>{rise:.1f}%</td><td>${added:,}</td><td>${10_000 + added:,}</td></tr>"
        )
    head = (
        '<th scope="col">If the price is</th><th scope="col">You add</th><th scope="col">New share count</th>'
        '<th scope="col">New average</th><th scope="col">Break-even rise from that price</th>'
        '<th scope="col">Money added</th><th scope="col">Position cost</th>'
    )
    return (
        '<div class="table-scroll">\n'
        '          <table class="data-table">\n'
        f"            <thead><tr>{head}</tr></thead>\n"
        "            <tbody>\n              " + "\n              ".join(rows) + "\n            </tbody>\n"
        "          </table>\n"
        "        </div>"
    )


def target_average_table_html() -> str:
    """100 shares at $100, current price $78 — shares needed to reach a target average."""
    rows = []
    for target in (95, 90, 85, 80):
        need = 100 * (100 - target) / (target - 78)
        rows.append(
            f"<tr><th scope=\"row\">${target}.00</th><td>{need:,.1f}</td><td>{100 + need:,.1f}</td>"
            f"<td>${need * 78:,.0f}</td></tr>"
        )
    head = (
        '<th scope="col">Target average</th><th scope="col">Shares to buy at $78</th>'
        '<th scope="col">New share count</th><th scope="col">Money added</th>'
    )
    return (
        '<div class="table-scroll">\n'
        '          <table class="data-table">\n'
        f"            <thead><tr>{head}</tr></thead>\n"
        "            <tbody>\n              " + "\n              ".join(rows) + "\n            </tbody>\n"
        "          </table>\n"
        "        </div>"
    )


def guide_configs() -> dict:
    """Static guide blocks (no market data) + FAQ + links for the two guide calculators."""
    pages: dict[str, dict] = {}

    pages["yield-on-cost.html"] = {
        "raw_scenario": (
            '<h2 id="plans">Where a 4.00% yield on cost goes: 0% to 9% dividend growth</h2>\n'
            '        <p>The calculator above defaults to a $50 cost, a $2.00 dividend and 6% growth — a 4.00% '
            "yield on cost. This table holds that starting point and shows what different dividend-growth "
            "rates do to it over 5, 10, 15 and 20 years. The last column is the cash you would have collected "
            "per share along the way.</p>\n"
            "        " + yoc_table_html() + "\n"
            '        <p>The yield on cost in each cell is the dividend per share at that year divided by your '
            "$50 cost — not a return on the stock's current price, which the table does not assume. Dividend "
            "growth is applied year on year, and the dividend collected column counts the grown payments "
            "(year 1 is $2.00 grown once, the same convention as the calculator above).</p>\n"
            '        <p>At 0% growth the yield on cost stays at 4.00% forever and twenty years of dividends '
            "come to $40.00 a share. At 6% — the calculator's default — it reaches 7.16% after ten years and "
            "12.83% after twenty, and the dividends collected come to $77.99, about double the 0% case. At 9% "
            "it reaches 22.42% after twenty years. Note that even 3% growth, barely above inflation, lifts the "
            "twenty-year yield on cost to 7.22%: a fixed cost basis does most of the work. That is why a yield "
            "on cost figure says more about how long you have held something than about whether it is a good "
            "buy today.</p>\n"
            '        <p>Read from the other end, the same table is a warning. If the dividend is cut, the yield '
            "on cost falls at once from the new, lower payout — none of the growth in this table protects you "
            "from that.</p>"
        ),
        "mistakes": {
            "heading": "Six yield on cost mistakes",
            "items": [
                ("Treating yield on cost as a return.",
                 "It counts income only. A stock bought at $50 with a $2 dividend shows a 4.00% yield on cost "
                 "whether the shares are worth $30 or $90 today; the capital gain or loss is a separate number "
                 "and it is usually the larger one."),
                ("Comparing your yield on cost with someone else's current yield.",
                 "The current yield is the same for every holder and is what new money can buy today. Your "
                 "yield on cost is a record of your own entry price — the two answer different questions."),
                ("Comparing yield on cost across holdings bought at different times.",
                 "A position held for fifteen years will almost always show a higher yield on cost than one "
                 "bought last year, regardless of which is the better investment now. Compare candidates on "
                 "current yield, dividend growth and total return."),
                ("Assuming a rising share price raises yield on cost.",
                 "It does not. The cost is fixed; only the dividend per share moves it. A price rise lowers the "
                 "current yield and leaves your yield on cost where it was."),
                ("Letting a high yield on cost justify holding a stalled payer.",
                 "The number is a museum piece if the dividend has stopped growing — next year's cash comes "
                 "from next year's dividend, not from your entry price."),
                ("Using a yield on cost that ignores cuts or specials.",
                 "One-off special dividends inflate the annual payout and the table; a cut resets the whole "
                 "line. Use the regular dividend and re-run the projection after either event."),
            ],
        },
        "faq": [
            ("What is the yield on cost formula?",
             "Yield on cost = annual dividend per share ÷ your average cost per share × 100. Bought at $50 with "
             "a $2.00 dividend, that is 4.00%. To project it forward, grow the dividend at g for n years: "
             "(DPS × (1 + g)^n ÷ cost) × 100. The calculator uses the grown dividend from year 1 onward, so a 6% "
             "growth rate turns $2.00 into $2.12 in the first year and $3.58 by year ten."),
            ("What is a good yield on cost?",
             "There is no single threshold — it depends on the risk taken and on how long you have held the "
             "position. A 4% yield on cost bought last year is a different achievement from 4% after fifteen "
             "years. What matters is whether the dividend is still growing and whether the total return, "
             "including price change, beats your next-best option."),
            ("Does reinvesting dividends change my yield on cost?",
             "Yes, on the whole position. DRIP buys new shares at the current price, so it pulls your average "
             "cost toward today's price. The yield on cost of the original shares does not change, but the "
             "blended figure — total dividends ÷ total cost — rises more slowly, and falls if today's yield is "
             "below your original cost yield. That is bookkeeping, not a loss: you own more shares and collect "
             "more income."),
        ],
        "links": {
            "heading": "Where to go next",
            "items": [
                ("./", "Dividend Snowball &amp; SCHD calculator",
                 "Project income with dividend growth, price growth and DRIP."),
                ("monthly-dividend-goal", "Monthly Dividend Goal calculator",
                 "Turn a monthly income target into a capital target and a timeline."),
                ("stock-average-calculator", "Stock Average Down calculator",
                 "Lower your average cost and lift your yield on cost at the same time."),
                ("schd-dividend-calculator", "SCHD dividend calculator",
                 "See a growing payout against a 3.04% trailing yield."),
                ("ko-dividend-calculator", "Coca-Cola (KO) dividend calculator",
                 "A 64-year dividend grower where yield on cost does the talking."),
            ],
        },
    }

    pages["stock-average-calculator.html"] = {
        "raw_scenario": (
            '<h2 id="plans">What one more buy does at $90, $80, $70 and $60</h2>\n'
            '        <p>The calculator above starts from 100 shares bought at $100. This table keeps that '
            "position and adds 50 shares at four falling prices, so you can see what averaging down buys and "
            "what it costs before you type your own numbers.</p>\n"
            "        " + average_down_table_html() + "\n"
            '        <p>Each extra buy cuts the break-even rise — from 11.1% with the original $100 average at $90 to '
            "7.4% after adding 50 shares at $90 — but it also adds money. At $60 the same 50 shares cost $3,000 and only "
            "cut the required recovery to 44.4%, because you are averaging into a bigger position in a deeper "
            "loss. That is the trade: a lower break-even for a larger exposure.</p>\n"
            '        <p>The reverse question — “how much would it take to get my average back to $X?” — has a '
            "single answer at a given price. With 100 shares at $100 and the stock at $78, pulling the average "
            "down to $90 takes 83 more shares; reaching $80 takes 1,000 shares and $78,000. The closer the "
            "target is to the current price, the more shares the formula demands — which is why the "
            "calculator's reverse solve returns nothing when the target is below the current price.</p>\n"
            "        " + target_average_table_html() + "\n"
            '        <p>And remember what a loss needs to recover: a 10% fall needs an 11.1% rise to get back '
            "to even, a 20% fall needs 25.0%, a 30% fall 42.9% and a 50% fall 100%. The percentage you lose is "
            "never the percentage you need.</p>"
        ),
        "mistakes": {
            "heading": "Six averaging down mistakes",
            "items": [
                ("“I only need to make back the percentage I lost.”",
                 "A 20% fall needs a 25% rise to break even; a 50% fall needs 100%. Percentages are measured "
                 "from a shrinking base, so losses and recoveries are not symmetrical."),
                ("Thinking averaging down lowers your loss.",
                 "It lowers your average price and your break-even. It does not bring back money already lost, "
                 "and it enlarges the position, so a further fall costs more in dollars than before."),
                ("Confusing “same number of shares” with “same dollar amount”.",
                 "Buying 50 shares at $78 adds $3,900; buying $3,900 of shares buys 50. It is the same trade "
                 "here, but at $60 or $40 the dollars buy far more shares, which is why the average drops faster "
                 "the lower you go — and why the cost rises."),
                ("Averaging down until it comes back.",
                 "If the fall reflects something structural — a dividend cut, lost contracts, a balance sheet "
                 "that no longer works — averaging down turns a small mistake into a large one. The arithmetic "
                 "is neutral; the outcome depends on why the stock fell."),
                ("Forgetting the wash-sale rule when you also sell.",
                 "In the US, the wash-sale rule disallows the loss if you buy substantially identical shares in "
                 "the 61-day window around the sale — from 30 days before to 30 days after it, including the "
                 "sale day — whether with new money, in another account or in an IRA. Buying more without a "
                 "loss sale is fine; selling at a loss and rebuying inside that window is not. It is a US tax "
                 "rule for US taxpayers: a Korean resident's Korean tax on overseas-stock gains has no "
                 "wash-sale rule."),
                ("Ignoring dividends in the break-even.",
                 "The calculator's break-even is a price-only number. A stock paying $5 a year recovers its "
                 "cost sooner in total-return terms — each dividend lowers your effective cost — so compare the "
                 "price break-even with the yield on cost you can check on the Yield on Cost page."),
            ],
        },
        "faq": [
            ("What is the break-even price after averaging down?",
             "The break-even price is your new average cost. After buying 50 shares at $78 alongside 100 shares "
             "at $100, the average is $13,900 ÷ 150 = $92.67, so $92.67 is the price at which the position is "
             "even — 18.8% above the $78 you just paid, against the 28.2% rise the original $100 average "
             "needed. The “break-even rise” the calculator shows is (new average ÷ current price − 1) × 100."),
            ("Is averaging down the same as dollar-cost averaging?",
             "No. Dollar-cost averaging buys a fixed amount on a schedule regardless of price; averaging down "
             "is a discretionary buy after a fall. Mechanically both lower your average when prices are lower, "
             "but averaging down concentrates the extra money in one stock — which is the risk the calculator "
             "cannot measure for you."),
            ("How do dividends change my break-even?",
             "The price break-even ignores dividends. A dividend lowers the total-return break-even: if a $78 "
             "stock pays $5 a year, after a year your effective cost is $73 before tax. That is why dividend "
             "investors watch both the average price and the yield on cost — and why a falling price can be an "
             "opportunity rather than a loss."),
        ],
        "links": {
            "heading": "Where to go next",
            "items": [
                ("./", "Dividend Snowball &amp; SCHD calculator",
                 "Project income with dividend growth, price growth and DRIP."),
                ("yield-on-cost", "Yield on Cost calculator",
                 "See what a lower average price does to the yield on cost of your dividends."),
                ("monthly-dividend-goal", "Monthly Dividend Goal calculator",
                 "Turn a monthly income target into a capital target and a timeline."),
                ("ko-dividend-calculator", "Coca-Cola (KO) dividend calculator",
                 "A long-running dividend grower with 64 straight years of increases."),
                ("schd-dividend-calculator", "SCHD dividend calculator",
                 "A 3.04% trailing yield and what averaging in does to it."),
            ],
        },
    }

    return pages


# ---------------------------------------------------------------------------
# HTML 조립
# ---------------------------------------------------------------------------

def esc(s: str) -> str:
    """본문에 넣을 텍스트 — & 만 엔티티로 (이미 &amp; 인 경우는 건드리지 않는다)."""
    return re.sub(r"&(?![a-zA-Z][a-zA-Z0-9]*;|#\d+;|#x[0-9a-fA-F]+;)", "&amp;", s)


def render_mistakes(m: dict, fmt: dict) -> str:
    items = []
    for title, body in m["items"]:
        t = esc(title.format(**fmt))
        b = esc(body.format(**fmt))
        items.append(f"          <li><strong>{t}</strong> {b}</li>")
    return (
        f'        <h2 id="mistakes">{esc(m["heading"].format(**fmt))}</h2>\n'
        "        <ul>\n" + "\n".join(items) + "\n        </ul>"
    )


def render_links(lk: dict, fmt: dict) -> str:
    items = []
    for href, label, blurb in lk["items"]:
        items.append(
            f'          <li><a href="{href}">{esc(label.format(**fmt))}</a> — {esc(blurb.format(**fmt))}</li>'
        )
    return (
        f'        <h2 id="next">{esc(lk["heading"].format(**fmt))}</h2>\n'
        "        <ul>\n" + "\n".join(items) + "\n        </ul>"
    )


def render_deep_block(page: dict, fmt: dict) -> str:
    parts = []
    sc = page.get("scenario")
    if sc:
        table_html, row_vals = scenario_table(
            float(fmt["_y"]), float(fmt["_tax"]), [
                (init, (float(fmt["_g"]) if g == "{g}" else g), pg, drip)
                for (init, g, pg, drip) in sc["specs"]
            ]
        )
        fmt = {**fmt, **row_vals}
        outro = "\n".join(f"        <p>{esc(p.format(**fmt))}</p>" for p in sc["outro"])
        parts.append(
            f'        <h2 id="plans">{esc(sc["heading"].format(**fmt))}</h2>\n'
            f'        <p>{esc(sc["intro"].format(**fmt))}</p>\n'
            f"        {table_html}\n"
            f'        <p><small>{esc(sc["note"].format(**fmt))}</small></p>\n'
            f"{outro}"
        )
    if page.get("raw_scenario"):
        # static guide block: already HTML, placeholders like {Y} are not used there
        parts.append("        " + page["raw_scenario"])
    if page.get("mistakes"):
        parts.append(render_mistakes(page["mistakes"], fmt))
    if page.get("links"):
        parts.append(render_links(page["links"], fmt))
    inner = "\n\n".join(parts)
    return f"{START}\n{inner}\n        {END}"


# ---------------------------------------------------------------------------
# FAQ · JSON-LD
# ---------------------------------------------------------------------------

def strip_tags(s: str) -> str:
    s = re.sub(r"</p>\s*<p[^>]*>", " ", s)
    s = re.sub(r"<[^>]+>", "", s)
    return re.sub(r"\s+", " ", H.unescape(s)).strip()


def parse_faq(html: str):
    """Return (block_match_span, list of (question, answer, raw_block))."""
    m = re.search(r'(<div class="faq">)(.*?)(\n\s*</div>)', html, re.S)
    if not m:
        raise SystemExit("faq block not found")
    body = m.group(2)
    blocks = re.findall(r"<details[^>]*>.*?</details>", body, re.S)
    items = []
    for b in blocks:
        q = re.search(r"<summary>(.*?)</summary>", b, re.S)
        a = re.search(r'<div class="a">(.*?)</div>', b, re.S)
        qtext = strip_tags(q.group(1)) if q else ""
        atext = strip_tags(a.group(1)) if a else ""
        items.append((qtext, atext, b))
    return m, items


def render_faq_item(q: str, a: str, open_: bool = False) -> str:
    return (
        f'        <details{" open" if open_ else ""}>\n'
        f"          <summary>{esc(q)}</summary>\n"
        f'          <div class="a"><p>{esc(a)}</p></div>\n'
        "        </details>"
    )


def sync_faq_and_ld(html: str, extra: list[tuple[str, str]]) -> str:
    m, items = parse_faq(html)
    extra_qs = {strip_tags(q).strip() for q, _ in extra}
    # 기존 항목 중 우리가 추가한 FAQ 는 빼고, 보이는 순서 그대로 다시 붙인다
    new_blocks = ["        " + b.lstrip(" ") for (q, _, b) in items if q not in extra_qs]
    for q, a in extra:
        new_blocks.append(render_faq_item(q.strip(), a.strip()))
    body_new = "\n" + "\n".join(new_blocks)
    html = html[:m.start(2)] + body_new + html[m.end(2):]

    # JSON-LD FAQPage mainEntity ← 보이는 FAQ 와 똑같이
    _, final_items = parse_faq(html)
    faq_entities = [
        {"@type": "Question", "name": q, "acceptedAnswer": {"@type": "Answer", "text": a}}
        for q, a, _ in final_items
    ]
    blocks = list(re.finditer(r'(<script type="application/ld\+json">\s*)(.*?)(\s*</script>)', html, re.S))
    for mm in blocks:
        try:
            data = json.loads(mm.group(2))
        except json.JSONDecodeError:
            continue
        graph = data.get("@graph", [data])
        changed = False
        for g in graph:
            if g.get("@type") == "FAQPage":
                g["mainEntity"] = faq_entities
                changed = True
        if changed:
            new_ld = mm.group(1) + json.dumps(data, ensure_ascii=False, indent=2) + mm.group(3)
            html = html[:mm.start()] + new_ld + html[mm.end():]
            break
    return html


# ---------------------------------------------------------------------------
# 본문 삽입
# ---------------------------------------------------------------------------

def insert_deep(html: str, block: str) -> str:
    if START in html and END in html:
        a = html.index(START)
        b = html.index(END) + len(END)
        return html[:a] + block + html[b:]

    m = re.search(r'(<div class="article">)(.*?)(</div>\s*</section>)', html, re.S)
    if not m:
        raise SystemExit("article block not found")
    inner = m.group(2)
    # close-out callout 이 있으면 그 앞에, 없으면 글 끝에
    c = inner.rfind('<div class="callout">')
    if c != -1:
        idx = c
        while idx > 0 and inner[idx - 1] in " \t":
            idx -= 1
        lead = inner[:idx].rstrip("\n")
        tail = inner[idx:]
        new_inner = lead + "\n\n" + block + "\n        " + tail.lstrip()
    else:
        lead = inner.rstrip()
        new_inner = lead + "\n\n" + block + "\n      "
    return html[:m.start(2)] + new_inner + html[m.end(2):]


# ---------------------------------------------------------------------------
# main
# ---------------------------------------------------------------------------

def build_ctx(page: dict, preset: dict | None, market: dict) -> dict:
    tk = market["tickers"]
    y_live = {sym: round(t["annualDividend"] / t["price"] * 100, 2) for sym, t in tk.items()}

    sym = page.get("ticker")
    if sym:
        entry = tk[sym]
        y = y_live[sym]
        price = entry["price"]
        dps = entry["annualDividend"]
    elif page.get("yield") is not None:
        y = round(float(page["yield"]), 2)
        price = 0.0
        dps = 0.0
    else:
        y = 0.0
        price = 0.0
        dps = 0.0

    tax = float(page.get("tax") if page.get("tax") is not None else (preset["taxPct"] if preset else 0))
    growth = float(page.get("growth") if page.get("growth") is not None else (preset["divGrowthPct"] if preset else 0))
    pgrowth = float(preset["priceGrowthPct"]) if preset else 0.0

    fmt = {
        "_y": y, "_tax": tax, "_g": growth,
        "Y": pct(y), "tax": f"{gnum(tax)}%", "g": f"{gnum(growth)}%", "pg": f"{gnum(pgrowth)}%",
        "price": f"${price:,.2f}", "dps": f"${dps:,.4f}".rstrip("0").rstrip(".") if dps else "",
        "asof": en_date(market["asOf"]),
        "y_o": pct(y_live["O"]), "y_schd": pct(y_live["SCHD"]), "y_jepi": pct(y_live["JEPI"]),
        "y_jepq": pct(y_live["JEPQ"]), "y_spyi": pct(y_live["SPYI"]),
        "y_dgro": pct(y_live["DGRO"]), "y_voo": pct(y_live["VOO"]),
    }
    fmt["dps"] = f"${dps:,.3f}".rstrip("0").rstrip(".") if dps else ""

    # capital needed for common income targets
    if y > 0:
        for name, monthly in (("need100", 100), ("need500", 500), ("need1000", 1000 / 12)):
            cap = need_capital(monthly, tax, y)
            fmt[name] = f"${round_to(cap, 100):,}"
        fmt["gross100"] = money(100 * 12 / (1 - tax / 100))
        fmt["gross500"] = money(500 * 12 / (1 - tax / 100))
        fmt["gross1000"] = money(1000 / (1 - tax / 100))
    else:
        for name in ("need100", "need500", "need1000", "gross100", "gross500", "gross1000"):
            fmt[name] = ""

    if sym == "SCHD":
        fmt["y_after_10pct"] = pct(dps / (price * 1.1) * 100)
    if sym == "KO":
        # KO(15% tax, preset growth) vs Realty Income (24% tax, no growth) crossover year
        import math
        ko_net = y / 100 * (1 - 15 / 100)
        o_net = y_live["O"] / 100 * (1 - 24 / 100)
        n = 1 + math.log(o_net / ko_net) / math.log(1 + growth / 100)
        fmt["cross_o"] = str(int(math.ceil(n)))
    return fmt


def process(path: Path, page: dict, preset: dict | None, market: dict, dry: bool) -> bool:
    html = path.read_text(encoding="utf-8")
    fmt = build_ctx(page, preset, market)
    block = render_deep_block(page, fmt)
    html2 = insert_deep(html, block)
    html2 = sync_faq_and_ld(html2, [(q.format(**fmt), a.format(**fmt)) for q, a in page.get("faq", [])])
    if html2 != html and not dry:
        path.write_text(html2, encoding="utf-8")
    return html2 != html


def main() -> int:
    dry = "--check" in sys.argv
    market = json.loads(DATA.read_text(encoding="utf-8"))

    ticker_pages = page_configs(market)
    guide_pages = guide_configs()
    all_pages = {**ticker_pages, **guide_pages}

    changed = []
    for name, page in all_pages.items():
        path = ROOT / name
        html = path.read_text(encoding="utf-8")
        m = re.search(r"window\.DIVICALC_PAGE\s*=\s*(\{.*?\});", html)
        preset = json.loads(m.group(1)) if m else None
        if process(path, page, preset, market, dry):
            changed.append(name)

    # FAQ 문구와 JSON-LD 만 다시 맞추는 페이지
    for name in FAQ_SYNC_ONLY:
        path = ROOT / name
        html = path.read_text(encoding="utf-8")
        new = sync_faq_and_ld(html, [])
        if new != html:
            if not dry:
                path.write_text(new, encoding="utf-8")
            changed.append(name)

    print(f"deep guides (en): {len(all_pages)} page(s), {len(changed)} changed")
    for c in changed:
        print("  *", c)
    if dry and changed:
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
