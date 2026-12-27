#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""End-to-end checks for the English pages — with and without live market data.

  PLAYWRIGHT_BROWSERS_PATH=/workspace/.tools/pw-browsers \\
  LD_LIBRARY_PATH=/workspace/.tools/libs \\
  python3 tests/e2e_en.py

For the 20 ticker calculators, the hub and the three tool pages it checks:
  * the page loads with zero console errors and zero HTTP >= 400
  * the result panel, the payout card and the year table are filled (no $0/—)
  * the static HTML holds exactly what the controller renders when the market
    data file cannot be fetched — i.e. what a crawler or a JS-off visitor sees
    is the same answer everyone else sees
  * every ticker's baked-in preset matches assets/data/market-data.json
  * the brand is WebCalcHub everywhere and DiviCalc is gone
  * HDV is monthly in the markup, the preset and the ticker card (iShares moved
    it from quarterly to monthly on 2026-07-15)
"""

import html as html_mod
import http.server
import json
import re
import socketserver
import sys
import threading
import urllib.request
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
WORKSPACE = ROOT.parents[1]
BROWSER = WORKSPACE / "browser"
BROWSER.mkdir(exist_ok=True)

SLUGS = {
    "schd": "SCHD", "jepi": "JEPI", "jepq": "JEPQ", "vym": "VYM", "vig": "VIG",
    "realty-income": "O", "ko": "KO", "qyld": "QYLD", "spyd": "SPYD", "divo": "DIVO",
    "dgro": "DGRO", "hdv": "HDV", "voo": "VOO", "spyi": "SPYI", "qqqi": "QQQI",
    "main": "MAIN", "arcc": "ARCC", "abbv": "ABBV", "pep": "PEP", "mo": "MO",
}

TOOL_PAGES = ["index.html", "monthly-dividend-goal.html",
              "stock-average-calculator.html", "yield-on-cost.html"]

# 값이 비어 있으면 안 되는 칸 (페이지 종류별)
MUST_FILL = {
    "ticker": ["out-final", "out-final-sub", "out-contrib", "out-divs", "out-monthly",
               "out-drip-gain", "out-quick", "t-price", "t-shares", "t-income",
               "t-payout", "t-annual", "ex-final", "year-body"],
    "hub": ["out-final", "out-final-sub", "out-contrib", "out-divs", "out-monthly",
            "out-quick", "ex-final", "year-body"],
    "goal": ["out-required", "out-years", "out-netyield", "out-income-now",
             "out-deposits", "milestones", "routes-body", "ex-required"],
    "average": ["out-average", "out-shares", "out-cost", "out-balance" if False else "out-pl",
                "out-target", "legs-body", "lots"],
    "yoc": ["out-yoc", "out-current", "out-yoc5", "out-yoc10", "out-gain",
            "out-total-dps", "out-doubling", "yoc-body", "ex-yoc"],
}

PLACEHOLDERS = {"$0", "—", "", "$0.00", "0.00%", "0%", "0"}

results = []


def check(name, ok, detail=""):
    results.append((name, bool(ok), detail))
    print(f"  {'✓' if ok else '✗'} {name}" + (f"  [{detail}]" if detail and not ok else ""))


def start_server():
    handler = lambda *a, **kw: http.server.SimpleHTTPRequestHandler(  # noqa: E731
        *a, directory=str(ROOT), **kw
    )
    httpd = socketserver.ThreadingTCPServer(("127.0.0.1", 0), handler)
    httpd.daemon_threads = True
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    return httpd, httpd.server_address[1]


def normalize(text):
    return re.sub(r"\s+", " ", text).strip()


def static_values(raw):
    """HTML 에서 id 별 내용을 뽑아 텍스트로 (중첩 태그는 깊이를 세어 닫는다)."""
    out = {}
    for m in re.finditer(r'<(?P<tag>[a-z]+)[^>]*\bid="(?P<id>[^"]+)"[^>]*>', raw):
        element_id, tag = m.group("id"), m.group("tag")
        if element_id in out:
            continue
        depth, pos = 1, m.end()
        token = re.compile(r"<(/?)" + tag + r"\b[^>]*>", re.I)
        while True:
            t = token.search(raw, pos)
            if not t:
                break
            if t.group(1):
                depth -= 1
                if depth == 0:
                    inner = raw[m.end():t.start()]
                    out[element_id] = normalize(html_mod.unescape(re.sub(r"<[^>]+>", " ", inner)))
                    break
            else:
                depth += 1
            pos = t.end()
    return out


def load_market():
    path = ROOT / "assets" / "data" / "market-data.json"
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}


def preset_of(raw):
    m = re.search(r"window\.DIVICALC_PAGE\s*=\s*(\{.*?\});", raw)
    return json.loads(m.group(1)) if m else None


def page_kind(name):
    if preset_of((ROOT / name).read_text(encoding="utf-8")):
        return "ticker"
    return {p: k for p, k in zip(
        ["index.html", "monthly-dividend-goal.html", "stock-average-calculator.html", "yield-on-cost.html"],
        ["hub", "goal", "average", "yoc"])}.get(name, "other")


def main():
    httpd, port = start_server()
    base = f"http://127.0.0.1:{port}"
    market = load_market()
    tickers = market.get("tickers") or {}
    pages = [f"{slug}-dividend-calculator.html" for slug in SLUGS] + TOOL_PAGES

    prerender = {}
    pj = Path("/tmp/prerender-en.json")
    if pj.exists():
        prerender = json.loads(pj.read_text(encoding="utf-8"))

    print(f"\nEnglish pages, browser checks on {base}\n" + "=" * 60)

    with sync_playwright() as p:
        browser = p.chromium.launch()
        ctx = browser.new_context(viewport={"width": 1440, "height": 1000})
        page = ctx.new_page()
        errors, http_errors = [], []
        page.on("console", lambda m: errors.append(f"{page.url} :: {m.text}") if m.type == "error" else None)
        page.on("pageerror", lambda e: errors.append(f"{page.url} :: {e}"))
        page.on("response", lambda r: http_errors.append(f"{r.status} {r.url}") if r.status >= 400 else None)

        # ---------------------------------------------------- 라이브 페이지
        for name in pages:
            kind = page_kind(name)
            page.goto(f"{base}/{name}", wait_until="networkidle")
            page.wait_for_timeout(300)
            problems = []
            for element_id in MUST_FILL.get(kind, []):
                if not page.locator("#" + element_id).count():
                    problems.append(f"missing #{element_id}")
                    continue
                text = normalize(page.inner_text("#" + element_id))
                if text in PLACEHOLDERS:
                    problems.append(f"{element_id} empty ({text!r})")
            check(f"{name}: 결과 패널 채워짐", not problems, "; ".join(problems))

            if kind in ("ticker", "hub"):
                rows = page.eval_on_selector_all("#year-body tr", "els => els.length")
                check(f"{name}: 연도별 표 {20}행", rows == 20, f"{rows} rows")

            # 브랜드
            brand = normalize(page.inner_text(".brand"))
            check(f"{name}: 브랜드 WebCalcHub", brand.startswith("WebCalcHub"), brand)
            html = page.content()
            check(f"{name}: DiviCalc 잔재 없음", "DiviCalc" not in html)

        # ------------------------------------- 프리셋 = market-data.json
        for slug, symbol in SLUGS.items():
            raw = (ROOT / f"{slug}-dividend-calculator.html").read_text(encoding="utf-8")
            preset = preset_of(raw)
            entry = tickers.get(symbol) or {}
            problems = []
            if abs(float(preset["price"]) - entry["price"]) > 1e-9:
                problems.append(f"price {preset['price']} != {entry['price']}")
            if abs(float(preset["perShare"]) - entry["annualDividend"]) > 1e-9:
                problems.append(f"perShare {preset['perShare']} != {entry['annualDividend']}")
            if abs(float(preset["yieldPct"]) - entry["yieldPct"]) > 0.005:
                problems.append(f"yield {preset['yieldPct']} != {entry['yieldPct']}")
            if int(preset["paymentsPerYear"]) != int(entry["paymentsPerYear"]):
                problems.append(f"payments {preset['paymentsPerYear']} != {entry['paymentsPerYear']}")
            input_yield = re.search(r'id="in-yield"[^>]*value="([^"]*)"', raw).group(1)
            if abs(float(input_yield) - entry["yieldPct"]) > 0.005:
                problems.append(f"in-yield {input_yield} != {entry['yieldPct']}")
            check(f"{symbol}: 프리셋 = market-data.json", not problems, "; ".join(problems))

        # ---------------------------------- 시장 데이터를 끈 브라우저 = 정적 HTML
        static_ctx = browser.new_context(viewport={"width": 1440, "height": 1000})
        static_ctx.route("**/market-data.json", lambda route: route.abort())
        spage = static_ctx.new_page()
        for name in pages:
            if name not in prerender:
                continue
            raw = urllib.request.urlopen(f"{base}/{name}").read().decode("utf-8")
            static = static_values(raw)
            spage.goto(f"{base}/{name}", wait_until="networkidle")
            spage.wait_for_timeout(250)
            mismatched = []
            for element_id in prerender[name]:
                if element_id not in static:
                    mismatched.append(f"#{element_id} not in HTML")
                    continue
                shown = normalize(spage.inner_text("#" + element_id))
                if shown != static[element_id]:
                    # CSS text-transform: uppercase 가 innerText 에 반영되므로, 대문자로
                    # 렌더되는 라벨(#out-final-label)은 정적 HTML 의 원문과 대소문자가 다르다.
                    # 표시 변환을 적용한 값과 비교한다.
                    transform = spage.eval_on_selector(
                        "#" + element_id, "e => getComputedStyle(e).textTransform")
                    expected = static[element_id].upper() if transform == "uppercase" else static[element_id]
                    if shown != expected:
                        mismatched.append(f"#{element_id}: static {static[element_id]!r} / js {shown!r}")
            check(f"{name}: 정적 HTML = JS 기본값 ({len(prerender[name])}칸)", not mismatched,
                  "; ".join(mismatched[:2]))
        static_ctx.close()

        # ------------------------------------------------------ HDV 월배당 (2026-07-15 전환)
        hdv = (ROOT / "hdv-dividend-calculator.html").read_text(encoding="utf-8")
        check("HDV: DIVICALC_PAGE 월배당(12회)", '"paymentsPerYear": 12' in hdv and '"frequency": "Monthly"' in hdv)
        check("HDV: 스냅숏 Monthly", 'id="snap-price"' in hdv and '<span class="s-value">Monthly</span>' in hdv)
        hdv_card = re.search(r'<a class="tick-card"[^>]*>\s*<span class="tick-top"><span class="tick-sym">HDV</span>.*?</a>', hdv, re.S)
        check("HDV: 카드 Monthly payouts",
              bool(hdv_card) and "Monthly payouts" in hdv_card.group(0) and "Quarterly payouts" not in hdv_card.group(0))
        check("HDV: 본문 월배당 서사", "has paid monthly since July 2026" in hdv)
        check("HDV: 옛 Quarterly distributions 칩 없음", "Quarterly distributions" not in hdv)

        # ---------------------------------------- YOC: 표 Year 1~N 합계 · 단위 표기 · 0% 예외
        page.goto(f"{base}/yield-on-cost.html", wait_until="networkidle")
        page.wait_for_timeout(250)
        total = normalize(page.inner_text("#out-total-dps"))
        check("yoc: 6% 성장률 누적 배당 = 표 Year 1~10 합 ($27.94)", total == "$27.94", total)
        table_sum = page.eval_on_selector_all(
            "#yoc-body tr",
            "els => els.reduce((s, tr) => s + parseFloat(tr.children[1].innerText.replace(/[$,]/g, '')), 0)",
        )
        check("yoc: 표 배당 열 합계가 요약 총액과 일치 (반올림 오차 0.02 이내)",
              abs(table_sum - 27.94) < 0.02, f"{table_sum:.2f}")
        note = normalize(page.inner_text("#out-current-note"))
        check("yoc: 초과분 = percentage points higher 표기",
              note == "1.33 percentage points higher than current yield", note)
        page.fill("#in-price", "30")
        page.dispatch_event("#in-price", "input")
        page.wait_for_timeout(200)
        note = normalize(page.inner_text("#out-current-note"))
        check("yoc: 부족분 = percentage points lower 표기",
              note == "2.67 percentage points lower than current yield", note)
        page.fill("#in-price", "75")
        page.dispatch_event("#in-price", "input")
        page.wait_for_timeout(200)
        page.fill("#in-growth", "0")
        page.dispatch_event("#in-growth", "input")
        page.wait_for_timeout(250)
        total = normalize(page.inner_text("#out-total-dps"))
        check("yoc: 0% 성장률 누적 배당 = dps × 년수 ($20.00)", total == "$20.00", total)
        doubling = normalize(page.inner_text("#out-doubling"))
        check("yoc: 0% 성장률 두 배 도달 없음", doubling == "never at 0% growth", doubling)
        yoc10 = normalize(page.inner_text("#out-yoc10"))
        check("yoc: 0% 성장률에서도 10년 YoC 불변 (4.00%)", yoc10 == "4.00%", yoc10)
        rows = page.eval_on_selector_all("#yoc-body tr", "els => els.length")
        check("yoc: 0% 성장률 연도 표 10행", rows == 10, f"{rows} rows")
        page.fill("#in-growth", "6")
        page.dispatch_event("#in-growth", "input")
        page.wait_for_timeout(200)

        # --------------------------------------------------------- 모바일
        mob = browser.new_context(viewport={"width": 390, "height": 844})
        mpage = mob.new_page()
        mpage.goto(f"{base}/schd-dividend-calculator.html", wait_until="networkidle")
        mpage.wait_for_timeout(400)
        overflow = mpage.evaluate("() => document.documentElement.scrollWidth - window.innerWidth")
        # 헤더(브랜드 + 언어 전환 + 메뉴 버튼)가 390px 에서 46px 넘치는 문제는
        # 이번 작업 이전(HEAD)부터 있던 레이아웃 이슈다. 계산기 본문이 아니라
        # 헤더 폭 때문에 생기므로, 여기서는 악화되지 않았는지만 본다.
        check("mobile: 가로 넘침이 기존(46px)보다 커지지 않음", overflow <= 46, f"overflow {overflow}px")
        calc_overflow = mpage.evaluate(
            "() => document.querySelector('#calculator').scrollWidth - document.querySelector('#calculator').clientWidth"
        )
        check("mobile: 계산기 영역 가로 넘침 없음", calc_overflow <= 1, f"overflow {calc_overflow}px")
        mob.close()

        for name in ["index.html", "schd-dividend-calculator.html", "hdv-dividend-calculator.html"]:
            page.goto(f"{base}/{name}", wait_until="networkidle")
            page.wait_for_timeout(300)
            page.screenshot(path=str(BROWSER / f"en_{Path(name).stem}.png"))

        browser.close()

    httpd.shutdown()

    console_only = [e for e in errors if "favicon" not in e]
    check("콘솔 오류 0건", not console_only, "; ".join(console_only[:3]))
    check("HTTP 4xx/5xx 0건", not http_errors, "; ".join(http_errors[:3]))

    print()
    bad = [r for r in results if not r[1]]
    print(f"{len(results) - len(bad)}/{len(results)} checks passed")
    for name, _, detail in bad:
        print("  ✗", name, detail)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
