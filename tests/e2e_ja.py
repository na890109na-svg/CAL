#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""End-to-end checks for the Japanese /ja/ pages.

  PLAYWRIGHT_BROWSERS_PATH=/workspace/.tools/pw-browsers \\
  LD_LIBRARY_PATH=/workspace/.tools/libs/usr/lib/x86_64-linux-gnu \\
  python3 tests/e2e_ja.py

Serves the site, loads all 11 Japanese pages in headless Chromium and asserts:
  * zero console errors and zero HTTP >= 400 on every page
  * the calculator renders 円 results, the chart and the 20-row table
  * the 100万円 / 1,000万円 cards match the same model in Python
  * the three tax presets (新NISA 10% / 特定口座 28.284% / 税引前 0%) change the numbers
  * the ドル円 rate comes from market-data.json and moves shares, not the yen payout
  * the DRIP switch, the money inputs and the reset button work
  * the hub presets work and the comparison table has ten rows
  * the page is usable at mobile width
Screenshots land in browser/ja_*.png for a visual check.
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
import ja_content as K  # noqa: E402

results = []

# 生の HTML に预先埋めておくべき結果欄（e2e 末尾のプリレンダ検査）
STATIC_IDS = [
    "out-final", "out-final-sub", "out-contrib", "out-divs", "out-divs-note",
    "out-monthly", "out-annual-note", "out-drip-gain", "out-quick",
    "p100-monthly", "p100-usd", "p100-shares", "p1000-monthly", "ex-final", "snap-yield",
]


def load_market():
    path = ROOT / "assets" / "data" / "market-data.json"
    if not path.exists():
        raise SystemExit("assets/data/market-data.json がありません")
    return json.loads(path.read_text(encoding="utf-8"))


MARKET = load_market()
USDJPY = float(MARKET["usdjpy"])


def live(t):
    return K.fill_numbers(K.merged(t, MARKET))


def money(text):
    """'1,904円' / '$33.17' / 1904 → float"""
    if isinstance(text, (int, float)):
        return float(text)
    cleaned = re.sub(r"[^0-9.]", "", text or "")
    return float(cleaned) if cleaned else 0.0


def near(a, b, tol=3):
    return abs(money(a) - money(b)) <= tol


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


def main():
    httpd, port = start_server()
    base = f"http://127.0.0.1:{port}"
    print(f"\nJapanese pages, browser checks on {base}  (USDJPY {USDJPY})\n" + "=" * 60)

    pages = [("ja/index.html", None)] + [(f"ja/{t['slug']}.html", t) for t in K.TICKERS]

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
            page.wait_for_timeout(400)
            label = Path(path).name

            final = page.inner_text("#out-final")
            check(f"{label}: 評価額 rendered", final.endswith("円") and final != "0円", final)
            check(f"{label}: 月平均分配金 rendered", page.inner_text("#out-monthly").endswith("円"))
            check(f"{label}: chart drawn", page.eval_on_selector_all("#chart svg path[stroke]", "e => e.length") >= 2)
            check(f"{label}: table 20 rows", page.eval_on_selector_all("#year-body tr", "e => e.length") == 20)
            check(f"{label}: h1 visible", page.inner_text("h1").strip() != "")
            check(f"{label}: ドル円 loaded from market-data",
                  abs(float(page.input_value("#in-fx")) - USDJPY) < 0.02, page.input_value("#in-fx"))

            if t:
                n = live(t)
                m100 = page.inner_text("#p100-monthly")
                m1000 = page.inner_text("#p1000-monthly")
                check(f"{label}: 100万円の月額 = {n['monthly1']}", near(m100, n["monthly1"]), m100)
                check(f"{label}: 1,000万円の月額 = {n['monthly10']}", near(m1000, n["monthly10"]), m1000)
                check(f"{label}: 株数表示", t["unit"] in page.inner_text("#p100-shares"))
                check(f"{label}: 円換算株価", page.inner_text("#snap-price-jpy").endswith("円"))
                check(f"{label}: 円換算株価が為替どおり",
                      near(page.inner_text("#snap-price-jpy"), n["price"] * USDJPY, 2),
                      page.inner_text("#snap-price-jpy"))

                # 税率プリセット: 特定口座 → 新NISA で手取りが増える
                before = page.inner_text("#out-divs")
                page.click('[data-tax="10"]')
                page.wait_for_timeout(300)
                nisa = page.inner_text("#out-divs")
                check(f"{label}: 新NISA 10%で手取り増", money(nisa) > money(before), f"{before} → {nisa}")
                check(f"{label}: 新NISA が選択表示", page.get_attribute('[data-tax="10"]', "aria-pressed") == "true")
                gross = page.inner_text("#p100-gross")
                net = page.inner_text("#p100-net")
                check(f"{label}: 新NISAの手取り = 税引前×0.9", near(net, money(gross) * 0.9, 3), f"{gross} / {net}")

                # 税引前 0%
                page.click('[data-tax="0"]')
                page.wait_for_timeout(300)
                check(f"{label}: 税引前なら手取り=税引前",
                      near(page.inner_text("#p100-net"), money(page.inner_text("#p100-gross")), 3),
                      page.inner_text("#p100-net"))

                # 特定口座に戻す
                page.click('[data-tax="28.284"]')
                page.wait_for_timeout(300)
                check(f"{label}: 特定口座に戻ると元の手取り", page.inner_text("#out-divs") == before,
                      page.inner_text("#out-divs"))
                check(f"{label}: 28.284 が入力欄に反映", page.input_value("#in-tax") == "28.284", page.input_value("#in-tax"))

                # 為替: 株数は減り、円の分配金は変わらない
                sh_before = page.inner_text("#p100-shares")
                m_before = page.inner_text("#p100-monthly")
                page.fill("#in-fx", "150")
                page.wait_for_timeout(300)
                check(f"{label}: 円高 → 買える株数↑", money(page.inner_text("#p100-shares")) > money(sh_before),
                      f"{sh_before} → {page.inner_text('#p100-shares')}")
                check(f"{label}: 為替は円の分配金を変えない", page.inner_text("#p100-monthly") == m_before)
                page.fill("#in-fx", str(USDJPY))
                page.wait_for_timeout(250)

                # DRIP
                page.uncheck("#in-drip")
                page.wait_for_timeout(300)
                check(f"{label}: 再投資オフで評価額が変わる", page.inner_text("#out-final") != final)
                check(f"{label}: 表の見出しが現金に", "現金" in page.inner_text("#table-sub"))
                page.check("#in-drip")
                page.wait_for_timeout(250)

                # 円の入力欄
                page.fill("#in-initial", "50000000")
                page.wait_for_timeout(300)
                check(f"{label}: 3桁区切り表示", page.input_value("#in-initial") == "50,000,000", page.input_value("#in-initial"))
                check(f"{label}: 5,000万円で結果が変わる", page.inner_text("#out-final") != final)
                check(f"{label}: スライダー同期", page.input_value("#in-initial-range") == "50000000",
                      page.input_value("#in-initial-range"))

                page.click("#btn-reset")
                page.wait_for_timeout(350)
                check(f"{label}: 初期値に戻る", page.inner_text("#out-final") == final, page.inner_text("#out-final"))
                check(f"{label}: 戻した初期値は100万円", page.input_value("#in-initial") == "1,000,000",
                      page.input_value("#in-initial"))
                check(f"{label}: 税率も28.284に戻る", page.input_value("#in-tax") == "28.284", page.input_value("#in-tax"))
            else:
                jepi = next(x for x in K.TICKERS if x["ticker"] == "JEPI")
                jepi_yield = live(jepi)["yield_raw"]
                page.click('[data-preset="jepi"]')
                page.wait_for_timeout(300)
                check("hub: JEPI プリセットの利回り", page.input_value("#in-yield") == jepi_yield, page.input_value("#in-yield"))
                check("hub: プリセット選択の表示", page.get_attribute('[data-preset="jepi"]', "aria-pressed") == "true")
                jepi_final = page.inner_text("#out-final")
                page.click('[data-preset="schd"]')
                page.wait_for_timeout(300)
                check("hub: プリセットを変えると結果が変わる", page.inner_text("#out-final") != jepi_final)
                check("hub: 比較表10行", page.eval_on_selector_all("#compare-table tbody tr", "e => e.length") == 10,
                      str(page.eval_on_selector_all("#compare-table tbody tr", "e => e.length")))
                check("hub: 逆算表4行", page.eval_on_selector_all("#reverse-table tbody tr", "e => e.length") == 4)
                check("hub: 税率プリセットあり", page.locator("[data-tax]").count() == 3)

            # 言語切り替え
            en_href = page.get_attribute(".lang-switch a", "href")
            check(f"{label}: EN へのリンク", en_href in ("/", f"/{t['slug']}" if t else "/"), en_href)
            ko_href = page.get_attribute('.lang-switch a[hreflang="ko"]', "href")
            check(f"{label}: 한국어 へのリンク", ko_href.startswith("/ko/"), ko_href)

        # 静的プリレンダ = 初期値での JS 描画（市況データを切ったブラウザ）
        # 生の HTML の結果欄・年次表が、JS が初期値で描いたものと一致するか。
        # JS を実行しないクローラーに見える数字が、まさにこの値。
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
                check(f"{label}: 静的 {element} = JS 初期値", shown == static[element], f"static {static[element]!r} / js {shown!r}")
            last_row = spage.eval_on_selector_all(
                "#year-body tr:last-child td", "els => els.map(e => e.textContent)"
            )
            m_body = re.search(r'<tbody id="year-body">(.*?)</tbody>', raw, re.S)
            m_row = re.search(r'<tr class="hl">(.*?)</tr>', m_body.group(1) if m_body else "", re.S)
            static_row = [re.sub(r"<[^>]+>", "", c) for c in re.findall(r"<td>(.*?)</td>", m_row.group(1), re.S)] if m_row else []
            check(f"{label}: 静的 年次表の最終行 = JS", last_row == static_row, f"{static_row} / {last_row}")
        static_ctx.close()

        # モバイル
        mob = browser.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=1)
        mpage = mob.new_page()
        mpage.goto(f"{base}/ja/jepi-dividend-calculator.html", wait_until="networkidle")
        mpage.wait_for_timeout(500)
        overflow = mpage.evaluate("() => document.documentElement.scrollWidth - window.innerWidth")
        check("mobile: 横スクロールなし", overflow <= 1, f"overflow {overflow}px")
        mpage.screenshot(path=str(BROWSER / "ja_mobile_jepi.png"), full_page=False)
        mob.close()

        # デスクトップの画面キャプチャ
        for path, _ in pages[:3]:
            page.goto(f"{base}/{path}", wait_until="networkidle")
            page.wait_for_timeout(400)
            page.screenshot(path=str(BROWSER / f"ja_{Path(path).stem}.png"))

        browser.close()

    httpd.shutdown()

    console_only = [e for e in errors if "favicon" not in e]
    check("コンソールエラー 0件", len(console_only) == 0, "; ".join(console_only[:3]))
    check("HTTP 4xx/5xx 0件", len(http_errors) == 0, "; ".join(http_errors[:3]))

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
