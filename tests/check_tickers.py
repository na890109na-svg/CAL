#!/usr/bin/env python3
"""Render-check every per-ticker calculator in a headless browser.

Run from the repository root:  python3 tests/check_tickers.py

Serves the site over HTTP (the calculators fetch /assets/data/market-data.json,
which file:// cannot do) and checks that each page loads without console errors,
picks up the live price/payout from that JSON, fills the $10,000 payout card with
figures that match it, dates the badge, renders the DRIP chart and the 20 ticker
cards. A page whose ticker is missing from the JSON must fall back to its own
preset without error — that is why the file is read here instead of assumed.
"""
import http.server
import json
import pathlib
import re
import socketserver
import sys
import threading

from playwright.sync_api import sync_playwright

ROOT = pathlib.Path(__file__).resolve().parent.parent

SLUGS = [
    "schd", "jepi", "jepq", "vym", "vig", "realty-income", "ko", "qyld", "spyd",
    "divo", "dgro", "hdv", "voo", "spyi", "qqqi", "main", "arcc", "abbv", "pep", "mo",
]

PRESET = {
    # slug: ticker, price, per share, payments per year — the values baked into the HTML
    "schd": ("SCHD", 33.63, 1.0557, 4), "jepi": ("JEPI", 54.75, 4.60, 12),
    "jepq": ("JEPQ", 52.24, 7.04, 12), "vym": ("VYM", 154.72, 3.68, 4),
    "vig": ("VIG", 236.32, 3.65, 4), "realty-income": ("O", 59.14, 3.26, 12),
    "ko": ("KO", 93.43, 2.12, 4), "qyld": ("QYLD", 16.60, 2.13, 12),
    "spyd": ("SPYD", 47.24, 2.06, 4), "divo": ("DIVO", 43.80, 2.99, 12),
    "dgro": ("DGRO", 75.72, 1.5754, 4), "hdv": ("HDV", 28.88, 0.9118, 12),
    "voo": ("VOO", 639.83, 7.4282, 4), "spyi": ("SPYI", 48.08, 6.3166, 12),
    "qqqi": ("QQQI", 47.52, 7.5843, 12), "main": ("MAIN", 55.85, 4.38, 12),
    "arcc": ("ARCC", 17.64, 1.92, 4), "abbv": ("ABBV", 284.50, 7.28, 4),
    "pep": ("PEP", 136.10, 5.92, 4), "mo": ("MO", 74.72, 4.44, 4),
}

failures = []


def money(text):
    return float(re.sub(r"[^0-9.\-]", "", text))


def start_server():
    handler = lambda *a, **kw: http.server.SimpleHTTPRequestHandler(  # noqa: E731
        *a, directory=str(ROOT), **kw
    )
    httpd = socketserver.ThreadingTCPServer(("127.0.0.1", 0), handler)
    httpd.daemon_threads = True
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    return httpd.server_address[1]


def badge_date(iso, months=("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")):
    """2026-12-16 → Dec 16, 2026, the way the English pages print it."""
    year, month, day = iso.split("-")
    return f"{months[int(month) - 1]} {int(day)}, {year}"


def expected(slug):
    """What the page must show: the live JSON value when present, else its preset."""
    data_path = ROOT / "assets" / "data" / "market-data.json"
    live = {}
    if data_path.exists():
        live = json.loads(data_path.read_text(encoding="utf-8")).get("tickers", {})
    ticker, price, per_share, payments = PRESET[slug]
    entry = live.get(ticker)
    if entry and entry.get("price", 0) > 0 and entry.get("annualDividend", 0) > 0:
        return ticker, entry["price"], entry["annualDividend"], entry.get("paymentsPerYear") or payments, entry
    return ticker, price, per_share, payments, None


def main():
    port = start_server()
    base = f"http://127.0.0.1:{port}"

    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        page = browser.new_page(viewport={"width": 1280, "height": 900})
        errors = []
        page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
        page.on("pageerror", lambda e: errors.append(str(e)))
        bad_http = []
        page.on("response", lambda r: bad_http.append(f"{r.status} {r.url}") if r.status >= 400 else None)

        for slug in SLUGS:
            errors.clear()
            bad_http.clear()
            ticker, price, per_share, payments, entry = expected(slug)
            page.goto(f"{base}/{slug}-dividend-calculator.html", wait_until="networkidle")
            page.wait_for_timeout(350)

            cards = page.locator(".tick-card").count()
            canvas = page.locator("#chart svg, #chart canvas").count()
            rows = page.locator("#year-body tr").count()
            final = page.locator("#out-final").inner_text()
            problems = []
            if errors:
                problems.append("console: " + "; ".join(errors[:3]))
            if bad_http:
                problems.append("http: " + "; ".join(bad_http[:3]))
            if cards != 20:
                problems.append("tick cards=%d" % cards)
            if canvas < 1:
                problems.append("no chart")
            if rows < 1:
                problems.append("empty year table")
            if final in ("$0", ""):
                problems.append("final value empty")

            shares = money(page.locator("#t-shares").inner_text())
            gross = money(page.locator("#t-income").inner_text())
            per_pay = money(page.locator("#t-payout").inner_text())
            shown_price = money(page.locator("#t-price").inner_text())
            exp_shares = 10000 / price
            exp_gross = exp_shares * per_share
            exp_pay = exp_gross / payments
            detail = "price %.2f shares %.1f gross %.0f/pay %.2f" % (shown_price, shares, gross, per_pay)
            if abs(shown_price - price) > 0.01:
                problems.append("price %.2f != %.2f" % (shown_price, price))
            if abs(shares - exp_shares) > 0.2:
                problems.append("shares %.1f != %.1f" % (shares, exp_shares))
            if abs(gross - exp_gross) > 1.5:
                problems.append("income %.1f != %.1f" % (gross, exp_gross))
            if abs(per_pay - exp_pay) > 0.1:
                problems.append("per payment %.2f != %.2f" % (per_pay, exp_pay))

            if entry:
                badge = page.locator("#t-price-date").inner_text().strip()
                if entry.get("asOf") and badge_date(entry["asOf"]) != badge:
                    problems.append("badge %r != %r" % (badge, badge_date(entry["asOf"])))
                shown_yield = money(page.locator("#in-yield").input_value())
                live_yield = per_share / price * 100
                if abs(shown_yield - live_yield) > 0.02:
                    problems.append("yield %.2f != %.2f" % (shown_yield, live_yield))
                # hero snapshot + yield hint quote the same figures
                hero = money(page.locator("#snap-price").inner_text())
                if abs(hero - price) > 0.01:
                    problems.append("hero price %.2f != %.2f" % (hero, price))
                hero_yield = money(page.locator("#snap-yield").inner_text())
                if abs(hero_yield - live_yield) > 0.02:
                    problems.append("hero yield %.2f != %.2f" % (hero_yield, live_yield))
                hint = page.locator("#yield-hint").inner_text()
                if "%.2f%%" % live_yield not in hint:
                    problems.append("hint stale: %r" % hint[:60])

            status = "ok " if not problems else "FAIL"
            print("%s %-8s %-44s %s" % (status, ticker, detail, "; ".join(problems)))
            if problems:
                failures.append((slug, problems))

        browser.close()

    if failures:
        print("\n%d page(s) failed" % len(failures))
        sys.exit(1)
    print("\nall %d ticker pages rendered live market data correctly" % len(SLUGS))


if __name__ == "__main__":
    main()
