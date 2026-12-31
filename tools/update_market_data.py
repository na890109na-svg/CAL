#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""webcalchub — daily market data refresh.

Pulls the latest close, the trailing-twelve-month distribution and the
원/달러 rate for the 20 tickers that have a calculator page, then writes
assets/data/market-data.json, which every calculator reads at page load.

The file also carries the 円/ドル rate (usdjpy) that the Japanese /ja/ pages
convert with, so one refresh feeds all three language versions.

    python3 tools/update_market_data.py            # fetch, write if changed
    python3 tools/update_market_data.py --dry-run  # fetch, print, never write
    python3 tools/update_market_data.py --check    # exit 1 when the file is stale

Data source: Yahoo Finance's public chart endpoint — no key and no login.
One request per symbol returns both the last close and every distribution in
the window, so the trailing sum and the price come from the same response.

Safety rules, because this file feeds live numbers to visitors:
  * every value is range-checked (a 0, a NaN or a 10x spike is rejected);
  * a distribution Yahoo has not posted yet can be supplied from the verified
    MANUAL_DISTRIBUTIONS layer below (added only when Yahoo lacks it, so nothing
    is ever counted twice);
  * a symbol that fails keeps the value already in the file;
  * the file is only rewritten when at least 80% of the tickers came back
    fresh — a bad day upstream leaves yesterday's data in place;
  * generatedAt only moves when a value actually changed, so an unchanged
    day produces no git commit.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone, date
from pathlib import Path

try:  # Python 3.9+
    from zoneinfo import ZoneInfo
except ImportError:  # pragma: no cover
    ZoneInfo = None  # type: ignore

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "assets" / "data" / "market-data.json"

# ticker -> distributions a year (matches the preset each page already uses)
TICKERS: list[tuple[str, int]] = [
    ("SCHD", 4),
    ("JEPI", 12),
    ("JEPQ", 12),
    ("VYM", 4),
    ("VIG", 4),
    ("O", 12),
    ("KO", 4),
    ("QYLD", 12),
    ("SPYD", 4),
    ("DIVO", 12),
    ("DGRO", 4),
    ("HDV", 12),   # iShares moved HDV from quarterly to monthly on 2026-07-15 (first monthly ex-date)
    ("VOO", 4),
    ("SPYI", 12),
    ("QQQI", 12),
    ("MAIN", 12),
    ("ARCC", 4),
    ("ABBV", 4),
    ("PEP", 4),
    ("MO", 4),
]

# Verified distributions used when Yahoo's chart feed is late or rounds an amount.
# Each entry is a real ex-date + per-share amount verified against the issuer or
# S&P Global Market Intelligence (stockanalysis.com):
#   * no Yahoo event on that date (+/- 3 days) → the entry is ADDED (Yahoo has lagged
#     a new payout for days: VYM 12/18, SPYI and QQQI 12/16 of 2026);
#   * a Yahoo event exists → its amount is replaced by the verified one, so the
#     trailing sum matches the published total to the cent (VYM $3.747 = 0.8617 +
#     0.9795 + 0.8869 + 1.0189; Yahoo stores those older payouts rounded to 3 dp).
# Nothing is counted twice, and once an ex-date leaves the trailing 365-day window
# the entry simply stops applying.
MANUAL_DISTRIBUTIONS: dict[str, list[tuple[str, float]]] = {
    # Vanguard High Dividend Yield — four quarterly payouts to Dec 18, 2026 ($1.0189 paid Dec 22)
    "VYM": [
        ("2026-03-20", 0.8617), ("2026-06-18", 0.9795),
        ("2026-09-18", 0.8869), ("2026-12-18", 1.0189),
    ],
    # NEOS S&P 500 High Income — Dec 16, 2026 $0.4866 (paid Dec 18)
    "SPYI": [("2026-12-16", 0.4866)],
    # NEOS Nasdaq-100 High Income — Dec 16, 2026 $0.5566 (paid Dec 18)
    "QQQI": [("2026-12-16", 0.5566)],
    # Altria Group — Dec 28, 2026 $1.11 ex-date (declared Dec 16, record Dec 28, paid Jan 11, 2027)
    "MO": [("2026-12-28", 1.11)],
    # Amplify CWP Enhanced Dividend Income — Dec 30, 2026 $0.18172 (paid Dec 31)
    "DIVO": [("2026-12-30", 0.18172)],
    # JPMorgan Equity Premium Income — Dec 31, 2026 $0.46792 ex-date (record Dec 31, paid Jan 5, 2027)
    "JEPI": [("2026-12-31", 0.46792)],
    # JPMorgan Nasdaq Equity Premium Income — Dec 31, 2026 $0.7266 ex-date (record Dec 31, paid Jan 5, 2027)
    "JEPQ": [("2026-12-31", 0.7266)],
    # Realty Income — Dec 31, 2026 $0.2745 ex-date (declared Dec 8, record Dec 31, paid Jan 15, 2027)
    "O": [("2026-12-31", 0.2745)],
}

# (json key, yahoo symbol, min, max, as-of key, label)
FX_PAIRS: list[tuple[str, str, float, float, str, str]] = [
    ("usdkrw", "USDKRW=X", 500.0, 3000.0, "fxAsOf", "원/달러"),
    ("usdjpy", "USDJPY=X", 70.0, 250.0, "jpyAsOf", "엔/달러"),
]

PRICE_MIN, PRICE_MAX = 0.5, 5000.0
DIV_MIN, DIV_MAX = 0.0001, 500.0
YIELD_MIN, YIELD_MAX = 0.05, 40.0

MIN_FRESH_RATIO = 0.8
TIMEOUT = 25
UA = "Mozilla/5.0 (compatible; webcalchub market-data bot; +https://webcalchub.com/contact.html)"


# --------------------------------------------------------------------- fetch


def yahoo_chart(symbol: str, years: int = 2) -> dict:
    """Return the first chart result for a symbol, or raise."""
    quote = urllib.parse.quote(symbol, safe="")
    last_error: Exception | None = None
    for host in ("query1", "query2"):
        url = (
            f"https://{host}.finance.yahoo.com/v8/finance/chart/{quote}"
            f"?range={years}y&interval=1d&events=div"
        )
        for attempt in range(2):
            try:
                req = urllib.request.Request(
                    url, headers={"User-Agent": UA, "Accept": "application/json"}
                )
                with urllib.request.urlopen(req, timeout=TIMEOUT) as resp:
                    payload = json.load(resp)
                result = (payload.get("chart") or {}).get("result") or []
                if not result:
                    raise ValueError("empty chart result")
                return result[0]
            except (urllib.error.URLError, urllib.error.HTTPError, ValueError, OSError) as exc:
                last_error = exc
                time.sleep(1.5 * (attempt + 1))
    raise RuntimeError(f"{symbol}: {last_error}")


def market_date(result: dict) -> date:
    """The exchange's own date for the last regular session."""
    meta = result.get("meta") or {}
    ts = meta.get("regularMarketTime")
    if not ts:
        raise ValueError("no regularMarketTime")
    tzname = meta.get("exchangeTimezoneName") or "America/New_York"
    tz = ZoneInfo(tzname) if ZoneInfo else timezone.utc
    return datetime.fromtimestamp(int(ts), tz).date()


def ttm_dividend(result: dict, asof: date, symbol: str | None = None) -> tuple[float, int, date | None, list[str]]:
    """Sum of distributions with an ex-date inside the last 365 days.

    Returns (total, count, last ex-date, notes). The verified MANUAL_DISTRIBUTIONS
    layer fills in a payout Yahoo has not posted yet.
    """
    events = (result.get("events") or {}).get("dividends") or {}
    cutoff = asof - timedelta(days=365)
    rows: list[tuple[date, float]] = []
    for stamp, event in events.items():
        try:
            ex_date = datetime.fromtimestamp(int(stamp), timezone.utc).date()
            amount = float((event or {}).get("amount") or 0)
        except (TypeError, ValueError):
            continue
        if cutoff < ex_date <= asof and amount > 0:
            rows.append((ex_date, amount))
    notes: list[str] = []
    for iso, amount in MANUAL_DISTRIBUTIONS.get(symbol or "", []):
        ex_date = date.fromisoformat(iso)
        if not (cutoff < ex_date <= asof):
            continue
        match = next((i for i, (d, _a) in enumerate(rows) if abs((d - ex_date).days) <= 3), None)
        if match is not None:
            if abs(rows[match][1] - amount) > 1e-9:
                notes.append(f"  ~ {symbol}: manual amount {iso} ${amount} (Yahoo had ${rows[match][1]})")
            rows[match] = (rows[match][0], amount)
        else:
            rows.append((ex_date, amount))
            notes.append(f"  + {symbol}: manual distribution {iso} ${amount} added (Yahoo feed missing it)")
    total = sum(a for _, a in rows)
    last_ex = max((d for d, _ in rows), default=None)
    return total, len(rows), last_ex, notes


def valid_number(value, low: float, high: float) -> bool:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return False
    return number == number and low <= number <= high  # number == number rejects NaN


# ---------------------------------------------------------------------- main


def load_previous() -> dict:
    if not OUT.exists():
        return {}
    try:
        return json.loads(OUT.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}


def build(previous: dict) -> tuple[dict, list[str], int]:
    """Fetch everything, fall back to the previous file, and report."""
    prev_tickers = (previous.get("tickers") or {}) if isinstance(previous, dict) else {}
    tickers: dict[str, dict] = {}
    notes: list[str] = []
    fresh = 0

    for symbol, payments in TICKERS:
        prev = prev_tickers.get(symbol) or {}
        entry = {
            "price": prev.get("price"),
            "annualDividend": prev.get("annualDividend"),
            "yieldPct": prev.get("yieldPct"),
            "asOf": prev.get("asOf"),
            "paymentsPerYear": payments,
            "paymentsTTM": prev.get("paymentsTTM"),
            "lastExDate": prev.get("lastExDate"),
            "status": "stale",
        }
        try:
            result = yahoo_chart(symbol)
            asof = market_date(result)
            price = float((result.get("meta") or {}).get("regularMarketPrice"))
            div, count, last_ex, manual_notes = ttm_dividend(result, asof, symbol)
            if not valid_number(price, PRICE_MIN, PRICE_MAX):
                raise ValueError(f"price out of range: {price!r}")
            if not valid_number(div, DIV_MIN, DIV_MAX) or count < 1:
                raise ValueError(f"trailing dividend out of range: {div!r} ({count} payments)")
            yield_pct = round(div / price * 100, 2)
            if not valid_number(yield_pct, YIELD_MIN, YIELD_MAX):
                raise ValueError(f"yield out of range: {yield_pct!r}")
            notes.extend(manual_notes)
            entry.update(
                price=round(price, 2),
                annualDividend=round(div, 4),
                yieldPct=yield_pct,
                asOf=asof.isoformat(),
                paymentsTTM=count,
                lastExDate=last_ex.isoformat() if last_ex else None,
                status="ok",
            )
            fresh += 1
        except Exception as exc:  # noqa: BLE001 — one bad symbol must not stop the run
            notes.append(f"  ! {symbol}: {exc} — keeping previous value")
            if not (entry["price"] and entry["annualDividend"]):
                entry["status"] = "missing"
        tickers[symbol] = entry

    # 환율 — one quote per pair, kept from the file when the quote fails.
    rates: dict[str, object] = {}
    for key, symbol, lo, hi, asof_key, label in FX_PAIRS:
        prev_value = previous.get(key)
        value, value_asof = prev_value, previous.get(asof_key)
        try:
            fx_result = yahoo_chart(symbol, years=1)
            fx_price = float((fx_result.get("meta") or {}).get("regularMarketPrice"))
            if not valid_number(fx_price, lo, hi):
                raise ValueError(f"fx out of range: {fx_price!r}")
            value = round(fx_price, 2)
            value_asof = market_date(fx_result).isoformat()
        except Exception as exc:  # noqa: BLE001
            notes.append(f"  ! {label} ({symbol}): {exc} — keeping previous rate {prev_value}")
        rates[key] = value
        rates[asof_key] = value_asof

    as_of = max((t["asOf"] for t in tickers.values() if t.get("asOf")), default=None)
    data = {
        "asOf": as_of,
        "usdkrw": rates["usdkrw"],
        "fxAsOf": rates["fxAsOf"],
        "usdjpy": rates["usdjpy"],
        "jpyAsOf": rates["jpyAsOf"],
        "source": "Yahoo Finance chart API (last close + trailing 12-month distributions)",
        "tickers": tickers,
    }
    return data, notes, fresh


def same_data(old: dict, new: dict) -> bool:
    strip = lambda d: {k: v for k, v in d.items() if k != "generatedAt"}  # noqa: E731
    return bool(old) and strip(old) == strip(new)


def main() -> int:
    parser = argparse.ArgumentParser(description="Refresh webcalchub market data.")
    parser.add_argument("--dry-run", action="store_true", help="print the result, write nothing")
    parser.add_argument("--check", action="store_true", help="exit 1 when the file is stale")
    parser.add_argument("--max-age-hours", type=int, default=30, help="staleness limit for --check")
    args = parser.parse_args()

    previous = load_previous()

    if args.check:
        if not previous:
            print("market-data.json is missing")
            return 1
        stamp = previous.get("generatedAt")
        try:
            generated = datetime.fromisoformat(str(stamp).replace("Z", "+00:00"))
        except ValueError:
            print(f"market-data.json has no usable generatedAt ({stamp!r})")
            return 1
        age = (datetime.now(timezone.utc) - generated).total_seconds() / 3600
        ok = age <= args.max_age_hours
        print(f"generatedAt={stamp} age={age:.1f}h {'ok' if ok else 'STALE'}")
        return 0 if ok else 1

    data, notes, fresh = build(previous)
    total = len(TICKERS)

    for note in notes:
        print(note)
    print(f"\nfresh: {fresh}/{total} tickers")
    for symbol, _ in TICKERS:
        t = data["tickers"][symbol]
        price = t.get("price")
        div = t.get("annualDividend")
        yld = t.get("yieldPct")
        print(
            f"  {symbol:<6} {('%.2f' % price) if price else '   —':>9}  "
            f"{('%.4f' % div) if div else '    —':>8}  "
            f"{('%.2f%%' % yld) if yld else '   —':>7}  {t.get('asOf') or '—'}  "
            f"{str(t.get('paymentsTTM') or '—'):>2}/{t.get('paymentsPerYear')}  "
            f"ex {t.get('lastExDate') or '—'}  {t['status']}"
        )
    print(f"  USDKRW {data['usdkrw']} ({data['fxAsOf']})")
    print(f"  USDJPY {data['usdjpy']} ({data['jpyAsOf']})")

    if fresh < total * MIN_FRESH_RATIO:
        print(
            f"\nrefusing to write: only {fresh}/{total} fresh "
            f"(need {int(total * MIN_FRESH_RATIO)}+). Yesterday's file stays as it is."
        )
        return 1

    if same_data(previous, data):
        print("\nno change — file left untouched")
        return 0

    data["generatedAt"] = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    payload = json.dumps(data, ensure_ascii=False, indent=2) + "\n"

    if args.dry_run:
        print("\n--- dry run, not written ---")
        print(payload)
        return 0

    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(payload, encoding="utf-8")
    print(f"\nwrote {OUT.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
