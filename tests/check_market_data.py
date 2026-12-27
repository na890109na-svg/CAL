#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Validate assets/data/market-data.json before (and after) a deploy.

    python3 tests/check_market_data.py            # structure + value sanity
    python3 tests/check_market_data.py --max-age-days 10

Runs in the daily GitHub Action after the update step and by hand whenever the
file is edited. It never touches the network.

Beyond the value sanity checks it enforces the payment schedule, so a missing
distribution (the reason VYM showed 1.69% instead of 2.32% on 2026-12-27) fails
the build instead of going live:
  * paymentsPerYear must equal the fund's real schedule (quarterly 4 / monthly 12);
  * the trailing-12-month payment count (paymentsTTM, after the manual layer in
    tools/update_market_data.py) must reach that schedule: 4 for a quarterly
    payer, 12 for a monthly payer (HDV has a dated transition exception);
  * lastExDate must be present and not in the future — and when it is older than
    one regular payment interval allows, a warning is printed so a lagging Yahoo
    feed is noticed before the next payout.
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import date, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "assets" / "data" / "market-data.json"

TICKERS = [
    "SCHD", "JEPI", "JEPQ", "VYM", "VIG", "O", "KO", "QYLD", "SPYD", "DIVO",
    "DGRO", "HDV", "VOO", "SPYI", "QQQI", "MAIN", "ARCC", "ABBV", "PEP", "MO",
]

# Real payout schedule of each fund (distributions per year).
EXPECTED_PAYMENTS = {
    "SCHD": 4, "JEPI": 12, "JEPQ": 12, "VYM": 4, "VIG": 4, "O": 12, "KO": 4,
    "QYLD": 12, "SPYD": 4, "DIVO": 12, "DGRO": 4, "HDV": 12, "VOO": 4,
    "SPYI": 12, "QQQI": 12, "MAIN": 12, "ARCC": 4, "ABBV": 4, "PEP": 4, "MO": 4,
}

# HDV: iShares moved it from quarterly to monthly on 2026-07-15 (after a 5-for-1
# split in April 2026). Until mid-2027 the trailing window mixes 2 quarterly and 6
# monthly payments (8), so the monthly minimum of 12 only applies after this date.
TRANSITIONAL_MIN = {"HDV": (8, date(2027, 8, 1))}

# How long after the last ex-date a window may still look normal (days).
MAX_DAYS_SINCE_EX = {4: 100, 12: 35}

problems: list[str] = []
warnings: list[str] = []


def check(ok: bool, message: str) -> None:
    if not ok:
        problems.append(message)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--max-age-days", type=int, default=10)
    args = parser.parse_args()

    if not DATA.exists():
        print(f"missing {DATA.relative_to(ROOT)}")
        return 1

    try:
        data = json.loads(DATA.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        print(f"not valid JSON: {exc}")
        return 1

    tickers = data.get("tickers") or {}
    check(isinstance(tickers, dict), "tickers is not an object")
    for symbol in TICKERS:
        t = tickers.get(symbol)
        if not isinstance(t, dict):
            problems.append(f"{symbol}: missing")
            continue
        price = t.get("price")
        div = t.get("annualDividend")
        yld = t.get("yieldPct")
        check(isinstance(price, (int, float)) and 0.5 <= price <= 5000, f"{symbol}: price {price!r}")
        check(isinstance(div, (int, float)) and 0 < div <= 500, f"{symbol}: annualDividend {div!r}")
        check(isinstance(yld, (int, float)) and 0 < yld <= 40, f"{symbol}: yieldPct {yld!r}")
        if isinstance(price, (int, float)) and isinstance(div, (int, float)) and price > 0:
            derived = div / price * 100
            check(abs(derived - (yld or 0)) < 0.06, f"{symbol}: yield {yld} != {derived:.2f}")
        check(isinstance(t.get("paymentsPerYear"), int) and 1 <= t["paymentsPerYear"] <= 12,
              f"{symbol}: paymentsPerYear {t.get('paymentsPerYear')!r}")
        expected_pay = EXPECTED_PAYMENTS.get(symbol)
        check(t.get("paymentsPerYear") == expected_pay,
              f"{symbol}: paymentsPerYear {t.get('paymentsPerYear')!r} != actual schedule "
              f"({expected_pay} per year)")
        count = t.get("paymentsTTM")
        check(isinstance(count, int) and 1 <= count <= 20, f"{symbol}: paymentsTTM {count!r}")
        if isinstance(count, int) and expected_pay:
            need = expected_pay
            if symbol in TRANSITIONAL_MIN and datetime.now().date() < TRANSITIONAL_MIN[symbol][1]:
                need = TRANSITIONAL_MIN[symbol][0]
            check(count >= need,
                  f"{symbol}: only {count} distribution(s) in the trailing 12 months "
                  f"(need at least {need} for a {expected_pay}-per-year payer) — "
                  f"a missing distribution is the likely cause")
        last_ex_raw = t.get("lastExDate")
        try:
            last_ex = date.fromisoformat(str(last_ex_raw))
            asof_check = date.fromisoformat(str(t.get("asOf")))
            check(last_ex <= asof_check, f"{symbol}: lastExDate {last_ex} is after asOf {asof_check}")
            gap = (asof_check - last_ex).days
            limit = MAX_DAYS_SINCE_EX.get(expected_pay)
            if limit and gap > limit:
                warnings.append(
                    f"{symbol}: last ex-date {last_ex} is {gap} days before asOf {asof_check} "
                    f"(normal for a {expected_pay}-per-year payer is <= {limit}) — check for a missing distribution"
                )
        except ValueError:
            problems.append(f"{symbol}: lastExDate {last_ex_raw!r} is not a date")
        try:
            asof = date.fromisoformat(str(t.get("asOf")))
            age = (datetime.now().date() - asof).days
            check(age <= args.max_age_days, f"{symbol}: asOf {asof} is {age} days old")
            check(age >= -1, f"{symbol}: asOf {asof} is in the future")
        except ValueError:
            problems.append(f"{symbol}: asOf {t.get('asOf')!r} is not a date")

    fx = data.get("usdkrw")
    check(isinstance(fx, (int, float)) and 500 <= fx <= 3000, f"usdkrw {fx!r}")

    # 円/ドル — the /ja/ pages convert with this; 70〜250 catches a wrong quote.
    jpy = data.get("usdjpy")
    check(isinstance(jpy, (int, float)) and 70 <= jpy <= 250, f"usdjpy {jpy!r}")
    jpy_asof = data.get("jpyAsOf")
    try:
        age = (datetime.now().date() - date.fromisoformat(str(jpy_asof))).days
        check(0 <= age <= args.max_age_days + 2, f"jpyAsOf {jpy_asof} is {age} days old")
    except ValueError:
        problems.append(f"jpyAsOf {jpy_asof!r} is not a date")

    if warnings:
        print(f"{len(warnings)} warning(s):")
        for w in warnings:
            print("  !", w)

    if problems:
        print(f"{len(problems)} problem(s) in {DATA.relative_to(ROOT)}:")
        for p in problems:
            print("  -", p)
        return 1

    print(
        f"market-data.json ok — {len(tickers)} tickers, asOf {data.get('asOf')}, "
        f"USDKRW {fx} ({data.get('fxAsOf')}), USDJPY {jpy} ({jpy_asof})"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
