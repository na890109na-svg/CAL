#!/usr/bin/env python3
"""Render-check every per-ticker calculator in a headless browser.

Run from the repository root:  python3 tests/check_tickers.py
Each page must load without console errors, fill the $10,000 payout card with
figures that match its own preset, render the DRIP chart and the 20 ticker cards.
"""
import pathlib
import re
import sys

from playwright.sync_api import sync_playwright

ROOT = pathlib.Path(__file__).resolve().parent.parent

TICKERS = {
    # slug: (price, per share, payments per year)
    "schd": (33.63, 1.0557, 4),
    "jepi": (None, None, 0), "jepq": (None, None, 0), "vym": (None, None, 0),
    "vig": (None, None, 0), "realty-income": (None, None, 0), "ko": (None, None, 0),
    "qyld": (None, None, 0), "spyd": (None, None, 0), "divo": (None, None, 0),
    "dgro": (75.72, 1.5754, 4),
    "hdv": (28.88, 0.9118, 12),
    "voo": (639.83, 7.4282, 4),
    "spyi": (48.08, 6.3166, 12),
    "qqqi": (47.52, 7.5843, 12),
    "main": (55.85, 4.38, 12),
    "arcc": (17.64, 1.92, 4),
    "abbv": (284.50, 7.28, 4),
    "pep": (136.10, 5.92, 4),
    "mo": (74.72, 4.44, 4),
}

failures = []


def money(text):
    return float(re.sub(r"[^0-9.\-]", "", text))


def main():
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        page = browser.new_page(viewport={"width": 1280, "height": 900})
        errors = []
        page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
        page.on("pageerror", lambda e: errors.append(str(e)))

        for slug, (price, per_share, payments) in TICKERS.items():
            errors.clear()
            url = (ROOT / (slug + "-dividend-calculator.html")).as_uri()
            page.goto(url)
            page.wait_for_timeout(400)

            cards = page.locator(".tick-card").count()
            canvas = page.locator("#chart svg, #chart canvas").count()
            rows = page.locator("#year-body tr").count()
            final = page.locator("#out-final").inner_text()
            problems = []
            if errors:
                problems.append("console: " + "; ".join(errors[:3]))
            if cards != 20:
                problems.append("tick cards=%d" % cards)
            if canvas < 1:
                problems.append("no chart")
            if rows < 1:
                problems.append("empty year table")
            if final in ("$0", ""):
                problems.append("final value empty")

            detail = ""
            if price:
                shares = money(page.locator("#t-shares").inner_text())
                gross = money(page.locator("#t-income").inner_text())
                per_pay = money(page.locator("#t-payout").inner_text())
                exp_shares = 10000 / price
                exp_gross = exp_shares * per_share
                exp_pay = exp_gross / payments
                detail = "shares %.1f gross %.0f/pay %.2f" % (shares, gross, per_pay)
                if abs(shares - exp_shares) > 0.2:
                    problems.append("shares %.1f != %.1f" % (shares, exp_shares))
                if abs(gross - exp_gross) > 1.5:
                    problems.append("income %.1f != %.1f" % (gross, exp_gross))
                if abs(per_pay - exp_pay) > 0.1:
                    problems.append("per payment %.2f != %.2f" % (per_pay, exp_pay))

            status = "ok " if not problems else "FAIL"
            print("%s %-8s %-40s %s" % (status, slug.upper(), detail, "; ".join(problems)))
            if problems:
                failures.append((slug, problems))

        browser.close()

    if failures:
        print("\n%d page(s) failed" % len(failures))
        sys.exit(1)
    print("\nall %d ticker pages rendered and computed correctly" % len(TICKERS))


if __name__ == "__main__":
    main()
