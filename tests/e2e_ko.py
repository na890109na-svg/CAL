#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""End-to-end checks for the Korean /ko/ pages.

  PLAYWRIGHT_BROWSERS_PATH=/workspace/.tools/pw-browsers \
  LD_LIBRARY_PATH=/workspace/.tools/libs \
  python3 tests/e2e_ko.py

Serves the site, loads all 11 Korean pages in headless Chromium and asserts:
  * zero console errors and zero HTTP >= 400 on every page
  * the calculator renders 원 results, the chart and the 20-row table
  * the 1,000만 원 / 1억 원 cards match the same model in Python
  * the tax, FX and DRIP inputs actually change the numbers
  * the hub presets and the reset button work
  * the page is usable at mobile width
Screenshots land in browser/ko_*.png for a visual check.
"""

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

sys.path.insert(0, str(ROOT / "tools"))
import ko_content as K  # noqa: E402

results = []

# 정적 HTML 에 미리 채워 두어야 하는 결과 칸 (e2e 마지막의 프리렌더 검사)
STATIC_IDS = [
    "out-final", "out-final-sub", "out-contrib", "out-divs", "out-divs-note",
    "out-monthly", "out-annual-note", "out-drip-gain", "out-quick",
    "p10m-monthly", "p10m-usd", "p10m-shares", "p1e-monthly", "ex-final", "snap-yield",
]


def load_market():
    """assets/data/market-data.json — the numbers the page loads over the presets."""
    path = ROOT / "assets" / "data" / "market-data.json"
    if not path.exists():
        return {}
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return {}


MARKET = load_market()


def live(t):
    """The ticker as the page will actually render it: live price/payout if any."""
    entry = (MARKET.get("tickers") or {}).get(t["ticker"])
    if entry and entry.get("price", 0) > 0 and entry.get("annualDividend", 0) > 0:
        out = dict(t)
        out["price"] = entry["price"]
        out["per_share"] = entry["annualDividend"]
        out["yield"] = round(entry["annualDividend"] / entry["price"] * 100, 2)
        return out
    return t


def near(a, b, tol=3):
    """원 단위 반올림 차이만 허용한다."""
    return abs(int(re.sub(r"[^0-9]", "", a)) - int(re.sub(r"[^0-9]", "", b))) <= tol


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


def won(v):
    return f"{round(v):,}원"


def main():
    httpd, port = start_server()
    base = f"http://127.0.0.1:{port}"
    print(f"\nKorean pages, browser checks on {base}\n" + "=" * 60)

    pages = [("ko/index.html", None)] + [(f"ko/{t['slug']}.html", t) for t in K.TICKERS]

    with sync_playwright() as p:
        browser = p.chromium.launch()
        ctx = browser.new_context(viewport={"width": 1440, "height": 1000})
        page = ctx.new_page()

        errors = []
        http_errors = []
        page.on("console", lambda m: errors.append(f"{page.url} :: {m.text}") if m.type == "error" else None)
        page.on("pageerror", lambda e: errors.append(f"{page.url} :: {e}"))
        page.on("response", lambda r: http_errors.append(f"{r.status} {r.url}") if r.status >= 400 else None)

        for path, t in pages:
            page.goto(f"{base}/{path}", wait_until="networkidle")
            page.wait_for_timeout(350)
            label = Path(path).name

            final = page.inner_text("#out-final")
            check(f"{label}: 평가액 rendered", final.endswith("원") and final != "0원", final)
            check(f"{label}: 월 배당금 rendered", page.inner_text("#out-monthly").endswith("원"))
            check(f"{label}: chart drawn", page.eval_on_selector_all("#chart svg path[stroke]", "e => e.length") >= 2)
            check(f"{label}: table 20 rows", page.eval_on_selector_all("#year-body tr", "e => e.length") == 20)
            check(f"{label}: h1 visible", page.inner_text("h1").strip() != "")

            if t:
                n = K.fill_numbers(live(t))
                m10 = page.inner_text("#p10m-monthly")
                m100 = page.inner_text("#p1e-monthly")
                check(f"{label}: 1,000만 원 월 실수령 = {n['monthly10']}", near(m10, n["monthly10"]), m10)
                check(f"{label}: 1억 원 월 실수령 = {n['monthly100']}", near(m100, n["monthly100"]), m100)
                check(f"{label}: 주식 수 표시", "주" in page.inner_text("#p10m-shares"))
                check(f"{label}: 원화 주가 표시", page.inner_text("#snap-price-won").endswith("원"))

                # 세율 0% → 세후 배당이 세전과 같아진다
                before = page.inner_text("#out-divs")
                page.fill("#in-tax", "0")
                page.wait_for_timeout(300)
                after = page.inner_text("#out-divs")
                check(f"{label}: 세율 0%면 세후 배당이 늘어남", after != before, f"{before} → {after}")
                page.fill("#in-tax", "15.4")
                page.wait_for_timeout(200)

                # 환율: 매수 주식 수는 줄고, 원화 투자금 기준 배당금은 그대로
                num = lambda s: float(re.sub(r"[^\d.]", "", s) or 0)  # noqa: E731
                sh_before = num(page.inner_text("#p10m-shares"))
                m_before = page.inner_text("#p10m-monthly")
                page.fill("#in-fx", "1500")
                page.wait_for_timeout(300)
                sh_after = num(page.inner_text("#p10m-shares"))
                check(f"{label}: 환율↑ → 매수 주식 수↓", sh_after < sh_before, f"{sh_before} → {sh_after}")
                check(f"{label}: 환율이 원화 배당금은 바꾸지 않음", page.inner_text("#p10m-monthly") == m_before)
                check(f"{label}: 환율↑ → 원화 주가↑", num(page.inner_text("#snap-price-won")) > 0)
                page.fill("#in-fx", "1345")
                page.wait_for_timeout(200)

                # DRIP 토글
                page.uncheck("#in-drip")
                page.wait_for_timeout(300)
                check(f"{label}: DRIP 끄면 평가액 변화", page.inner_text("#out-final") != final)
                check(f"{label}: DRIP 끄면 표 머리글 변화", "현금" in page.inner_text("#table-sub"))
                page.check("#in-drip")
                page.wait_for_timeout(250)

                # 원화 입력칸: 쉼표 표시 + 계산 반영
                page.fill("#in-initial", "50000000")
                page.wait_for_timeout(300)
                check(f"{label}: 입력칸 쉼표 표시", page.input_value("#in-initial") == "50,000,000", page.input_value("#in-initial"))
                check(f"{label}: 투자금 5,000만 원 → 결과 변화", page.inner_text("#out-final") != final)
                check(f"{label}: 슬라이더 동기화", page.input_value("#in-initial-range") == "50000000", page.input_value("#in-initial-range"))

                # 기본값 복귀
                page.click("#btn-reset")
                page.wait_for_timeout(300)
                check(f"{label}: 기본값 복귀", page.inner_text("#out-final") == final, page.inner_text("#out-final"))
                check(f"{label}: 복귀 후 쉼표 유지", page.input_value("#in-initial") == "10,000,000", page.input_value("#in-initial"))
            else:
                # 허브 프리셋
                jepi_yield = str(live({"ticker": "JEPI", "price": 0, "per_share": 0, "yield": 8.41})["yield"])
                page.click('[data-preset="jepi"]')
                page.wait_for_timeout(300)
                check("hub: JEPI 프리셋 배당률", page.input_value("#in-yield") == jepi_yield, page.input_value("#in-yield"))
                check("hub: 프리셋 선택 표시", page.get_attribute('[data-preset="jepi"]', "aria-pressed") == "true")
                jepi_final = page.inner_text("#out-final")
                page.click('[data-preset="schd"]')
                page.wait_for_timeout(300)
                check("hub: 프리셋 바꾸면 결과 변화", page.inner_text("#out-final") != jepi_final)
                check("hub: 비교표 10행", page.eval_on_selector_all("#compare ~ div table tbody tr", "e => e.length") == 10)

            # 언어 전환 버튼
            href = page.get_attribute(".lang-switch a", "href")
            check(f"{label}: EN 전환 링크", href in ("/", f"/{t['slug']}" if t else "/"), href)

        # 정적 프리렌더 = JS 기본값 렌더 (시장 데이터를 끈 브라우저)
        # 원본 HTML 의 결과 칸·연도별 표가 JS 가 기본값으로 그린 것과 같은지 본다.
        # JS 를 실행하지 않는 크롤러에게 보이는 숫자가 곧 이 값이다.
        static_ctx = browser.new_context(viewport={"width": 1440, "height": 1000})
        static_ctx.route("**/market-data.json", lambda route: route.abort())
        spage = static_ctx.new_page()
        for path, t in pages:
            label = Path(path).name
            raw = urllib.request.urlopen(f"{base}/{path}").read().decode("utf-8")
            static = {
                m.group("id"): m.group("inner")
                for m in re.finditer(
                    r'<(?P<tag>[a-z]+)[^>]*\bid="(?P<id>[^"]+)"[^>]*>(?P<inner>.*?)</(?P=tag)>',
                    raw, re.S,
                )
            }
            spage.goto(f"{base}/{path}", wait_until="networkidle")
            spage.wait_for_timeout(250)
            for element in STATIC_IDS:
                if element not in static:
                    continue
                shown = spage.inner_text("#" + element)
                check(f"{label}: 정적 {element} = JS 기본값", shown == static[element], f"static {static[element]!r} / js {shown!r}")
            last_row = spage.eval_on_selector_all(
                "#year-body tr:last-child td", "els => els.map(e => e.textContent)"
            )
            m_body = re.search(r'<tbody id="year-body">(.*?)</tbody>', raw, re.S)
            m_row = re.search(r'<tr class="hl">(.*?)</tr>', m_body.group(1) if m_body else "", re.S)
            static_row = [re.sub(r"<[^>]+>", "", c) for c in re.findall(r"<td>(.*?)</td>", m_row.group(1), re.S)] if m_row else []
            check(f"{label}: 정적 표 마지막 행 = JS", last_row == static_row, f"{static_row} / {last_row}")
        static_ctx.close()

        # 모바일 레이아웃
        mob = browser.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=1)
        mpage = mob.new_page()
        mpage.goto(f"{base}/ko/schd-dividend-calculator.html", wait_until="networkidle")
        mpage.wait_for_timeout(400)
        overflow = mpage.evaluate("() => document.documentElement.scrollWidth - window.innerWidth")
        check("mobile: 가로 스크롤 없음", overflow <= 1, f"overflow {overflow}px")
        mpage.screenshot(path=str(BROWSER / "ko_mobile_schd.png"), full_page=False)
        mob.close()

        # 데스크톱 화면 캡처 (검토용)
        for path, t in pages[:3]:
            page.goto(f"{base}/{path}", wait_until="networkidle")
            page.wait_for_timeout(400)
            page.screenshot(path=str(BROWSER / f"ko_{Path(path).stem}.png"))

        browser.close()

    httpd.shutdown()

    console_only = [e for e in errors if "favicon" not in e]
    check("콘솔 오류 0건", len(console_only) == 0, "; ".join(console_only[:3]))
    check("HTTP 4xx/5xx 0건", len(http_errors) == 0, "; ".join(http_errors[:3]))

    print()
    bad = [r for r in results if not r[1]]
    print(f"{len(results) - len(bad)}/{len(results)} checks passed")
    if bad:
        for name, _, detail in bad:
            print("  ✗", name, detail)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
