#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Validate assets/data/market-data.json before (and after) a deploy.

    python3 tests/check_market_data.py            # structure + value sanity
    python3 tests/check_market_data.py --max-age-days 10

Runs in the daily GitHub Action after the update step and by hand whenever the
file is edited. It never touches the network.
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

problems: list[str] = []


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
