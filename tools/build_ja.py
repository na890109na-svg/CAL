#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
WebCalcHub — /ja/ ページビルドスクリプト。

    python3 tools/build_ja.py

やること
  1. ja/index.html と ja/<slug>.html 10本を作る（データ: tools/ja_content.py
     ＋ assets/data/market-data.json の終値・分配金・ドル円）
  2. 英ページ・韓国語ページに hreflang(ja) と「日本語」リンクを足す（重複しない）
  3. sitemap.xml を 38 → 49 URL に増やす

数値は market-data.json から差し込むので、毎朝のデータ更新と食い違わない。
結果欄（0円）と年次表は tools/prerender.py が初期値で埋めてから書き出す
— JS を実行しないクローラーにも計算結果が読めるように。
"""

import json
import re
from pathlib import Path

import ja_content as J
import prerender as P

ROOT = Path(__file__).resolve().parents[1]
JA = ROOT / "ja"
BASE = J.BASE
ADSENSE = "ca-pub-7157750369380683"

MARKET = J.load_market()
J.YIELDS = {
    sym: round(float(e["annualDividend"]) / float(e["price"]) * 100, 2)
    for sym, e in (MARKET.get("tickers") or {}).items()
    if e.get("price") and e.get("annualDividend")
}
USDJPY = float(MARKET["usdjpy"])
FX_DATE = MARKET.get("jpyAsOf") or MARKET.get("asOf") or "2026-12-17"
TAX = J.TAX_SPECIFIC


def jpy(v) -> str:
    return f"{round(v):,}円"


def jpy_compact(v) -> str:
    v = round(v)
    if v >= 100_000_000:
        oku, rest = divmod(v, 100_000_000)
        man = round(rest / 10_000)
        if man >= 10000:
            oku, man = oku + 1, 0
        return f"{oku}億{man:,}万円" if man else f"{oku}億円"
    if v >= 10_000:
        return f"{round(v / 10_000):,}万円"
    return f"{v:,}円"


# ---------------------------------------------------------------------------
# 共通パーツ
# ---------------------------------------------------------------------------

def head(page, slug, canon_ja, canon_en):
    ld = json.dumps(page["ld"], ensure_ascii=False, indent=2)
    title = page["title"].replace("&", "&amp;")
    desc = page["desc"].replace("&", "&amp;")
    return f"""<!DOCTYPE html>
<html lang="ja">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{title}</title>
<meta name="description" content="{desc}">
<link rel="canonical" href="{canon_ja}">
<link rel="alternate" hreflang="ja" href="{canon_ja}">
<link rel="alternate" hreflang="en" href="{canon_en}">
<link rel="alternate" hreflang="ko" href="{page['canon_ko']}">
<link rel="alternate" hreflang="x-default" href="{canon_en}">
<meta name="robots" content="index, follow, max-image-preview:large">
<meta name="theme-color" content="#0a1e33">
<meta property="og:type" content="website">
<meta property="og:site_name" content="WebCalcHub">
<meta property="og:locale" content="ja_JP">
<meta property="og:locale:alternate" content="en_US">
<meta property="og:locale:alternate" content="ko_KR">
<meta property="og:title" content="{title}">
<meta property="og:description" content="{desc}">
<meta property="og:url" content="{canon_ja}">
<meta property="og:image" content="{BASE}/assets/img/og-cover.png">
<meta name="twitter:card" content="summary_large_image">
<meta name="twitter:title" content="{title}">
<meta name="twitter:description" content="{desc}">
<link rel="icon" href="../assets/img/favicon.svg" type="image/svg+xml">
<link rel="stylesheet" href="../assets/css/style.css">
<link rel="stylesheet" href="../assets/css/ja.css">
<script type="application/ld+json">
{ld}
</script>
<!-- Google AdSense -->
<script async src="https://pagead2.googlesyndication.com/pagead/js/adsbygoogle.js?client={ADSENSE}" crossorigin="anonymous"></script>
</head>
<body>
<a class="skip-link" href="#calculator">計算機へスキップ</a>

<header class="site-header">
  <div class="container header-inner">
    <a class="brand" href="./" aria-label="WebCalcHub ホーム">
      <span class="brand-mark" aria-hidden="true">
        <svg viewBox="0 0 24 24" fill="none"><path d="M4 19V13M9.5 19V8M15 19v-4.5M20.5 19V5" stroke="#7fe0b0" stroke-width="2.4" stroke-linecap="round"/></svg>
      </span>
      <span>WebCalcHub<small>配当金計算ツール</small></span>
    </a>
    <div class="lang-switch" aria-label="言語の切り替え">
      <a href="{canon_en.replace(BASE, '') or '/'}" hreflang="en" lang="en">EN</a>
      <a href="{page['canon_ko'].replace(BASE, '') or '/ko/'}" hreflang="ko" lang="ko">한국어</a>
      <span class="on" lang="ja">日本語</span>
    </div>
    <button class="nav-toggle" aria-expanded="false" aria-controls="site-nav" aria-label="メニューを開く"><span></span></button>
    <nav class="site-nav" id="site-nav" aria-label="メインメニュー">
      <a href="./">配当金計算ツール</a>
      <a href="./#ticker-calculators">人気10銘柄</a>
      <a href="{'#' + page.get('tax_anchor', 'tax') if slug else '#tax'}">税金とNISA</a>
      <a href="#faq">よくある質問</a>
    </nav>
  </div>
</header>
"""


def hero(t):
    chips = "\n".join(
        f'        <span class="chip"><svg viewBox="0 0 24 24" fill="currentColor"><path d="M9.6 16.8 4.8 12l1.6-1.6 3.2 3.2 8-8L19.2 7.2z"/></svg>{c}</span>'
        for c in t["chips"]
    )
    return f"""
  <section class="hero">
    <div class="container">
      <span class="eyebrow">{t['eyebrow']}</span>
      <h1>{t['h1']}</h1>
      <p class="lede">{t['lede']}</p>
      <div class="chips">
{chips}
      </div>
    </div>
  </section>
"""


def snapshot(n, t):
    freq_short = t["freq"].replace("分配", "").replace("配当", "")
    return f"""
    <section class="snapshot" aria-label="{n['ticker']} の現在の指標">
      <div class="snap-grid">
        <div class="snap"><span class="s-label">株価</span><span class="s-value" id="snap-price">{n['price_usd']}</span><span class="s-note" id="snap-price-date">{n['asof']} 終値</span></div>
        <div class="snap"><span class="s-label">円換算の株価</span><span class="s-value" id="snap-price-jpy">{n['price_jpy']}</span><span class="s-note" id="snap-fx">{n['fx']} / $1</span></div>
        <div class="snap"><span class="s-label">12か月の分配金</span><span class="s-value" id="snap-per-share">{n['per_share_usd']}</span><span class="s-note">1{n['unit']}あたり</span></div>
        <div class="snap"><span class="s-label">円換算の分配金</span><span class="s-value" id="snap-per-share-jpy">{n['per_share_jpy']}</span><span class="s-note">1{n['unit']}あたり</span></div>
        <div class="snap"><span class="s-label">分配金利回り</span><span class="s-value" id="snap-yield">{n['yield']}</span><span class="s-note">直近12か月</span></div>
        <div class="snap"><span class="s-label">支払頻度</span><span class="s-value">{freq_short}</span><span class="s-note">{n['freq_note']}</span></div>
      </div>
      <p class="snap-source">{t['source']}</p>
    </section>
"""


def tax_presets(tax_value):
    def btn(key, name, meta, tax):
        pressed = "true" if abs(tax - tax_value) < 0.001 else "false"
        return (
            f'            <button type="button" class="preset" data-tax="{tax:g}" aria-pressed="{pressed}">\n'
            f'              <span class="p-name">{name}</span><span class="p-meta">{meta}</span>\n'
            f"            </button>"
        )

    buttons = "\n".join(
        [
            btn("nisa", "新NISA", "米国10%のみ", J.TAX_NISA),
            btn("specific", "特定口座", f"実効{J.pct(J.TAX_SPECIFIC, 3)}", J.TAX_SPECIFIC),
            btn("gross", "税引前", "税金なし", J.TAX_GROSS),
        ]
    )
    return f"""          <p class="field-label" id="tax-presets-label">税金の前提 <span class="tag">切り替え</span></p>
          <div class="tax-presets" role="group" aria-labelledby="tax-presets-label">
{buttons}
          </div>
          <p class="hint tax-note" id="tax-preset-note">特定口座（源泉徴収あり）: 米国10%＋日本の20.315%（米国源泉後の90%に対して）＝実効{J.pct(J.TAX_SPECIFIC, 3)}。申告は原則不要です。</p>
"""


def inputs(t, tax_default=TAX, presets=None):
    preset_block = presets if presets is not None else tax_presets(tax_default)
    return f"""
    <div class="calc-layout">
      <section class="card" aria-labelledby="inputs-title">
        <div class="card-head">
          <h2 id="inputs-title">あなたの投資プラン</h2>
          <span class="sub">入力するとすぐ計算します</span>
        </div>
        <div class="card-pad">
{preset_block}
          <div class="field-row">
            <div class="field">
              <label for="in-initial">初期投資額 <span class="tag">円</span></label>
              <div class="input-shell">
                <span class="affix">¥</span>
                <input id="in-initial" type="text" inputmode="numeric" autocomplete="off" value="1,000,000" aria-describedby="in-initial-help">
              </div>
              <input id="in-initial-range" type="range" min="0" max="100000000" step="100000" value="1000000" aria-label="初期投資額のスライダー">
              <p class="hint" id="in-initial-help">カンマなしでも入力できます。100万円 = 1,000,000円</p>
            </div>
            <div class="field">
              <label for="in-monthly">毎月の積立額 <span class="tag">円</span></label>
              <div class="input-shell">
                <span class="affix">¥</span>
                <input id="in-monthly" type="text" inputmode="numeric" autocomplete="off" value="30,000">
              </div>
              <input id="in-monthly-range" type="range" min="0" max="1000000" step="10000" value="30000" aria-label="毎月の積立額のスライダー">
            </div>
          </div>

          <div class="field-row">
            <div class="field">
              <label for="in-fx">ドル円レート</label>
              <div class="input-shell">
                <input id="in-fx" type="number" min="70" max="250" step="0.01" value="{USDJPY:g}" inputmode="decimal">
                <span class="affix suffix">円</span>
              </div>
              <input id="in-fx-range" type="range" min="90" max="250" step="0.5" value="{USDJPY:g}" aria-label="ドル円レートのスライダー">
              <p class="hint">{FX_DATE} 時点のレートです。変えると買える株数と円換算の株価が変わります。円での投資額を基準にすると、分配金は「投資額 × 利回り」で決まるため、為替は金額そのものを変えません。</p>
            </div>
            <div class="field">
              <label for="in-tax">税率（分配金）</label>
              <div class="input-shell">
                <input id="in-tax" type="number" min="0" max="60" step="0.001" value="{tax_default:g}" inputmode="decimal">
                <span class="affix suffix">%</span>
              </div>
              <input id="in-tax-range" type="range" min="0" max="40" step="0.001" value="{tax_default:g}" aria-label="税率のスライダー">
              <p class="hint">{J.pct(J.TAX_SPECIFIC, 3)} = 米国10% + 日本20.315%×0.9。新NISAなら米国10%のみ、確定申告で外国税額控除を受けるなら20%前後です。控除には限度額があり、実際の負担率は所得と税額で変わります。</p>
            </div>
          </div>

          <div class="field">
            <label for="in-yield">{t['ticker_yield_label']}</label>
            <div class="input-shell">
              <input id="in-yield" type="number" min="0" max="30" step="0.01" value="{t['yield']}" inputmode="decimal">
              <span class="affix suffix">%</span>
            </div>
            <input id="in-yield-range" type="range" min="0" max="20" step="0.05" value="{t['yield']}" aria-label="分配金利回りのスライダー">
            <p class="hint" id="yield-hint">{t['yield_hint']}</p>
          </div>

          <div class="field-row">
            <div class="field">
              <label for="in-divgrowth">分配金の成長率（年）</label>
              <div class="input-shell">
                <input id="in-divgrowth" type="number" min="0" max="50" step="0.1" value="{t['div_growth']}" inputmode="decimal">
                <span class="affix suffix">%</span>
              </div>
              <input id="in-divgrowth-range" type="range" min="0" max="20" step="0.1" value="{t['div_growth']}" aria-label="分配金の成長率のスライダー">
            </div>
            <div class="field">
              <label for="in-pricegrowth">株価の上昇率（年）</label>
              <div class="input-shell">
                <input id="in-pricegrowth" type="number" min="-20" max="30" step="0.1" value="{t['price_growth']}" inputmode="decimal">
                <span class="affix suffix">%</span>
              </div>
              <input id="in-pricegrowth-range" type="range" min="-5" max="15" step="0.1" value="{t['price_growth']}" aria-label="株価の上昇率のスライダー">
            </div>
          </div>

          <div class="field">
            <label for="in-years">投資期間</label>
            <div class="input-shell">
              <input id="in-years" type="number" min="1" max="50" step="1" value="20" inputmode="numeric">
              <span class="affix suffix">年</span>
            </div>
            <input id="in-years-range" type="range" min="1" max="50" step="1" value="20" aria-label="投資期間のスライダー">
          </div>

          <div class="field">
            <label class="switch-row" for="in-drip" style="margin:0;cursor:pointer">
              <span class="switch-copy">
                <strong>分配金の再投資（複利）</strong>
                <span id="drip-note">オン: 受け取った分配金で毎月買い増します</span>
              </span>
              <span class="switch">
                <input id="in-drip" type="checkbox" checked aria-label="分配金の再投資">
                <span class="track" aria-hidden="true"></span>
              </span>
            </label>
          </div>

          <p class="hint" style="margin-top:14px">入力値はこのブラウザにだけ保存されます。サーバーには送信しません。</p>
        </div>
      </section>
"""


def results():
    return f"""
      <aside class="result-panel" aria-label="計算結果">
        <div class="card">
          <div class="result-hero">
            <div class="rh-label" id="out-final-label">20年後の評価額（予想）</div>
            <div class="rh-value" id="out-final">0円</div>
            <div class="rh-sub" id="out-final-sub">&nbsp;</div>
          </div>
          <div class="stat-grid">
            <div class="stat">
              <div class="s-label">累計投資額</div>
              <div class="s-value" id="out-contrib">0円</div>
              <div class="s-note">自分で入れたお金</div>
            </div>
            <div class="stat accent">
              <div class="s-label">税引後の分配金合計</div>
              <div class="s-value" id="out-divs">0円</div>
              <div class="s-note" id="out-divs-note">税率 28.284%</div>
            </div>
            <div class="stat accent">
              <div class="s-label">最終年の月平均分配金</div>
              <div class="s-value" id="out-monthly">0円</div>
              <div class="s-note" id="out-annual-note">年 0円</div>
            </div>
            <div class="stat">
              <div class="s-label">再投資効果</div>
              <div class="s-value" id="out-drip-gain">0円</div>
              <div class="s-note">現金で受け取った場合との差</div>
            </div>
          </div>
        </div>
        <div class="card card-pad" style="margin-top:16px">
          <p class="small" style="margin:0 0 8px;color:var(--muted)"><strong style="color:var(--navy)">ひとこと:</strong> <span id="out-quick">—</span></p>
          <div class="btn-row">
            <button type="button" class="btn btn-ghost btn-sm" id="btn-copy">結果をコピー</button>
            <button type="button" class="btn btn-ghost btn-sm" id="btn-reset">初期値に戻す</button>
          </div>
        </div>
        <p class="result-note">※ 入力税率（初期値 特定口座 {J.pct(J.TAX_SPECIFIC, 3)}）基準 ・ 新NISAや外国税額控除など口座・所得状況により実際の手取りは異なります。</p>
      </aside>
    </div>
"""


def payout_cards(n):
    unit = n["unit"]

    def card(prefix, invest, title, hl):
        return f"""        <div class="pay-card card card-pad{' hl' if hl else ''}">
          <p class="pay-head"><strong>{title}</strong><span class="tag">税引後</span></p>
          <div class="pay-hero"><span id="{prefix}-monthly">—</span><small>月平均の手取り</small></div>
          <div class="pay-rows">
            <div><span>円換算額</span><b id="{prefix}-usd">—</b></div>
            <div><span>購入できる{unit}数</span><b id="{prefix}-shares">—</b></div>
            <div><span>年間分配金（税引前）</span><b id="{prefix}-gross">—</b></div>
            <div><span>年間分配金（税引後）</span><b id="{prefix}-net">—</b></div>
            <div><span>1回あたり（税引後）</span><b id="{prefix}-pp">—</b></div>
          </div>
        </div>"""

    return f"""
    <section class="card" aria-labelledby="pay-title" style="margin-top:22px">
      <div class="card-head">
        <h2 id="pay-title">{n['ticker']}、100万円・1,000万円なら毎月いくら？</h2>
        <span class="sub">今日の株価・入力したレートで</span>
      </div>
      <div class="pay-grid">
{card('p100', J.INITIAL, '100万円', False)}
{card('p1000', J.INITIAL_BIG, '1,000万円', True)}
      </div>
      <p class="table-note" style="padding:0 18px 18px">分配金利回り・株価・為替がこのまま続く前提の計算です。実際の入金額は支払日の為替と実際の分配金で決まります。</p>
    </section>
"""


def chart_and_table():
    return """
    <section class="card chart-card" aria-labelledby="chart-title" style="margin-top:22px">
      <div class="card-head">
        <h2 id="chart-title">再投資と現金受け取りの比較</h2>
        <div class="chart-toolbar">
          <div class="seg" role="group" aria-label="グラフの指標">
            <button type="button" data-metric="value" aria-pressed="true">評価額</button>
            <button type="button" data-metric="income" aria-pressed="false">年間分配金</button>
          </div>
        </div>
      </div>
      <div class="card-pad">
        <div class="legend">
          <span class="lg"><i style="background:#0fa968"></i> 再投資</span>
          <span class="lg dashed"><i></i> 現金で受け取り</span>
        </div>
        <div class="chart-wrap" id="chart"></div>
      </div>
    </section>

    <section class="card" aria-labelledby="table-title" style="margin-top:22px">
      <div class="card-head">
        <h2 id="table-title"><span id="table-ticker">配当</span> の年次シミュレーション</h2>
        <span class="sub" id="table-sub">分配金を再投資</span>
      </div>
      <div class="table-scroll" style="max-height:430px">
        <table class="data-table" id="year-table">
          <thead>
            <tr>
              <th scope="col">年</th>
              <th scope="col">累計投資額</th>
              <th scope="col">評価額</th>
              <th scope="col">年間分配金</th>
              <th scope="col">累計分配金</th>
              <th scope="col">月平均分配金</th>
            </tr>
          </thead>
          <tbody id="year-body"></tbody>
        </table>
      </div>
      <p class="table-note">分配金は入力した税率を適用した税引後の金額です。「月平均分配金」はその年の分配金を12で割った平均で、実際の支払い頻度とは異なります。</p>
    </section>
"""


def article(blocks, ticker=None):
    inner = "\n".join(blocks)
    if ticker:
        lead = f"<strong>{ticker} のページは投資助言ではありません。</strong>{ticker} の分配金利回り・株価・為替は{FX_DATE}時点で確認した値で、読む時点では変わっています。"
    else:
        lead = f"<strong>このページは投資助言ではありません。</strong>分配金利回り・株価・為替は{FX_DATE}時点で確認した値で、読む時点では変わっています。"
    return f"""
    <section class="section">
      <div class="article">
{inner}
        <div class="callout">
          <p>{lead}成長率と税率はこちらで置いた前提であり、計算機が出すすべての数字は前提を変えれば一緒に変わる仮定の結果です。税制と口座の条件は人によって異なるため、納税の前に税理士や証券会社の案内で確認してください。</p>
        </div>
      </div>
    </section>
"""


def faq_block(faq_html):
    return f"""
    <section class="section" aria-labelledby="faq-title">
      <div class="section-head">
        <p class="kicker">FAQ</p>
        <h2 id="faq-title">よくある質問</h2>
      </div>
{faq_html}
    </section>
"""


def ticker_grid(current_slug=None, heading="人気10銘柄の配当金計算ツール"):
    cards = []
    for t in J.TICKERS:
        n = J.fill_numbers(J.merged(t, MARKET))
        cur = ' aria-current="page"' if t["slug"] == current_slug else ""
        cards.append(
            f"""        <a class="tick-card" href="{t['slug']}"{cur}>
          <span class="tick-top"><span class="tick-sym">{t['ticker']}</span><span class="tick-yield">{n['yield']}</span></span>
          <span class="tick-name">{t['name_ja']}</span>
          <span class="tick-meta">{n['freq']} ・ 100万円 → 月 {n['monthly1']}</span>
        </a>"""
        )
    return f"""
    <section class="section" id="ticker-calculators" aria-labelledby="tick-title">
      <div class="section-head">
        <p class="kicker">銘柄別の計算ツール</p>
        <h2 id="tick-title">{heading}</h2>
        <p>各ページはその商品の実際の分配金利回りと支払頻度で始まります。カードの金額は100万円を投資したときの、特定口座（実効28.284%）での月平均の手取りです。</p>
      </div>
      <div class="tick-grid">
{chr(10).join(cards)}
      </div>
      <p class="hint">分配金利回りは{FX_DATE}時点の確認値です。投資助言ではありません。</p>
    </section>
"""


def related(current):
    others = [t for t in J.TICKERS if t["slug"] != current]
    picks = [t for t in others if t["ticker"] in ("SCHD", "JEPI", "VOO", "O")][:3]
    cards = []
    for t in picks:
        n = J.fill_numbers(J.merged(t, MARKET))
        cards.append(
            f"""        <a class="rel-card" href="{t['slug']}">
          <h3>{t['ticker']} ・ {t['name_ja']}</h3>
          <p>分配金利回り {n['yield']}、{n['freq']}。100万円なら税引後で月 {n['monthly1']}。</p>
          <p class="small"><span class="arrow">→</span> {t['ticker']} を計算する</p>
        </a>"""
        )
    cards.append(
        """        <a class="rel-card" href="./">
          <h3>配当金計算ツール（ハブ）</h3>
          <p>銘柄を決めていないときはこちら。利回りと成長率を自分で入れて計算できます。</p>
          <p class="small"><span class="arrow">→</span> ハブへ戻る</p>
        </a>"""
    )
    return f"""
    <section class="section" aria-labelledby="rel-title">
      <div class="section-head">
        <p class="kicker">あわせて読む</p>
        <h2 id="rel-title">ほかの配当金計算ツール</h2>
      </div>
      <div class="rel-grid">
{chr(10).join(cards)}
      </div>
    </section>
"""


def footer():
    return """
<footer class="site-footer">
  <div class="container">
    <div class="footer-grid">
      <div>
        <a class="brand" href="./">
          <span class="brand-mark" aria-hidden="true">
            <svg viewBox="0 0 24 24" fill="none"><path d="M4 19V13M9.5 19V8M15 19v-4.5M20.5 19V5" stroke="#7fe0b0" stroke-width="2.4" stroke-linecap="round"/></svg>
          </span>
          <span>WebCalcHub</span>
        </a>
        <p class="about">配当金・分配金の計算ツール。会員登録もサーバー保存もなく、ブラウザだけで計算します。</p>
      </div>
      <div>
        <h4>計算ツール</h4>
        <a href="./">配当金計算ツール</a>
        <a href="schd-dividend-calculator">SCHD</a>
        <a href="jepi-dividend-calculator">JEPI</a>
        <a href="voo-dividend-calculator">VOO</a>
        <a href="realty-income-dividend-calculator">リアルティ・インカム（O）</a>
        <a href="#ticker-calculators">10銘柄すべて</a>
      </div>
      <div>
        <h4>サイト情報</h4>
        <a href="about">運営者情報</a>
        <a href="privacy">プライバシーポリシー</a>
        <a href="terms">利用規約</a>
        <a href="disclaimer">免責事項</a>
        <a href="contact">お問い合わせ</a>
      </div>
      <div>
        <h4>ほかの言語</h4>
        <a href="/">WebCalcHub（English）</a>
        <a href="/ko/">배당금 계산기（한국어）</a>
        <p class="about">本サイトは投資・税務・法律の助言を行うものではなく、金融商品取引業者でもありません。</p>
      </div>
    </div>
    <p class="footer-disclaimer">WebCalcHub はブローカー・投資助言者・金融機関ではありません。表示される数値はすべて入力した前提から計算した仮定の結果で、実際の結果とは異なります。税率と口座の条件は人によって異なるため、納税の前に専門家へ確認してください。</p>
    <div class="footer-bottom">
      <span>© <span data-year>2026</span> WebCalcHub</span>
      <span>米国株の配当金を円で計算する</span>
    </div>
  </div>
</footer>
"""


def scripts(cfg):
    payload = json.dumps(cfg, ensure_ascii=False)
    return f"""
<script>
window.DIVICALC_PAGE = {payload};
</script>
<script src="../assets/js/divicalc-core.js"></script>
<script src="../assets/js/ui.js"></script>
<script src="../assets/js/charts.js"></script>
<script src="../assets/js/market-live.js"></script>
<script src="../assets/js/ja-core.js"></script>
<script src="../assets/js/ja-calc.js"></script>
</body>
</html>
"""


# ---------------------------------------------------------------------------
# JSON-LD
# ---------------------------------------------------------------------------

def ld_graph(name, url, desc, faq_items, crumbs):
    return {
        "@context": "https://schema.org",
        "@graph": [
            {
                "@type": "WebApplication",
                "name": name,
                "url": url,
                "applicationCategory": "FinanceApplication",
                "operatingSystem": "Any",
                "browserRequirements": "JavaScriptが必要です",
                "inLanguage": "ja",
                "offers": {"@type": "Offer", "price": "0", "priceCurrency": "JPY"},
                "description": desc,
            },
            {
                "@type": "BreadcrumbList",
                "itemListElement": [
                    {"@type": "ListItem", "position": i + 1, "name": nm, "item": it}
                    for i, (nm, it) in enumerate(crumbs)
                ],
            },
            {
                "@type": "FAQPage",
                "inLanguage": "ja",
                "mainEntity": [
                    {
                        "@type": "Question",
                        "name": q,
                        "acceptedAnswer": {"@type": "Answer", "text": a},
                    }
                    for q, a in faq_items
                ],
            },
        ],
    }


# ---------------------------------------------------------------------------
# 銘柄ページ
# ---------------------------------------------------------------------------

KO_SLUGS = {
    "schd-dividend-calculator", "jepi-dividend-calculator", "jepq-dividend-calculator",
    "realty-income-dividend-calculator", "voo-dividend-calculator", "main-dividend-calculator",
    "ko-dividend-calculator",
}


def calc_cfg(t, unit="株"):
    """inputs() が出力する初期値と同じ計算入力（prerender 用）。

    ブラウザで ja-calc.js が読む値（inputs() の value=""）と必ず一致させる。
    ずれると JS が動いた瞬間に数字が飛ぶ。
    """
    return {
        "initial": J.INITIAL,
        "monthly": J.MONTHLY,
        "yieldPct": t["yield"],
        "divGrowthPct": t["div_growth"],
        "priceGrowthPct": t["price_growth"],
        "taxPct": TAX,
        "years": J.YEARS,
        "fx": USDJPY,
        "price": t.get("price", 0),
        "perShare": t.get("per_share", 0),
        "payments": t.get("payments", 4),
        "unit": unit,
        "fxDate": FX_DATE,
    }


def ticker_page(t, n):
    slug = t["slug"]
    url_ja = f"{BASE}/ja/{slug}"
    url_en = f"{BASE}/{slug}"
    url_ko = f"{BASE}/ko/{slug}" if slug in KO_SLUGS else f"{BASE}/ko/"

    body_blocks = [
        f"""
        <h2 id="about">{n['name']}（{n['ticker']}）とは</h2>
        <p>{t['intro'][0].format(**n)}</p>
        <p>{t['intro'][1].format(**n)}</p>""",
        J.section_numbers(n),
        J.section_preset(n, t),
        J.section_tax(n, t.get("nisa_line")),
        J.section_account(n),
        f"""
        <h2>{t['specific']['h2']}</h2>
        <p>{t['specific']['paras'][0]}</p>
        <p>{t['specific']['paras'][1]}</p>""",
        J.section_points(n),
        J.section_example(n),
        *([J.section_deep(n, t)] if "deep" in t else []),
        J.section_limits(n),
        f"""
        <h2 id="note">覚えておきたいこと</h2>
        <p>{t['meta_note']}</p>""",
    ]

    faq_items, faq_html = J.section_faq(n, t)

    page = {
        "title": t["title"],
        "desc": t["desc"],
        "canon_ko": url_ko,
        "tax_anchor": "tax",
        "ld": ld_graph(
            f"{n['ticker']} 配当金計算ツール",
            url_ja,
            t["desc"],
            faq_items,
            [
                ("配当金計算ツール", f"{BASE}/ja/"),
                ("銘柄別の計算ツール", f"{BASE}/ja/#ticker-calculators"),
                (f"{n['ticker']} 配当金計算ツール", url_ja),
            ],
        ),
    }

    cfg = {
        "ticker": n["ticker"],
        "key": slug,
        "slug": slug,
        "unit": n["unit"],
        "yieldPct": t["yield"],
        "divGrowthPct": t["div_growth"],
        "priceGrowthPct": t["price_growth"],
        "taxPct": TAX,
        "price": t["price"],
        "perShare": t["per_share"],
        "paymentsPerYear": t["payments"],
        "frequencyJa": t["freq"],
        "fx": USDJPY,
    }

    t2 = dict(t)
    t2["ticker_yield_label"] = f"{n['ticker']} の分配金利回り"
    t2["yield_hint"] = (
        f"{n['asof_ja']}の終値{n['price_usd']}と直近12か月の分配金{n['per_share_usd']}で計算した{n['yield']}です。"
        "より新しい数字があれば入れ替えてください。"
    )

    body = (
        hero(t2)
        + '\n  <div class="container" id="calculator">'
        + snapshot(n, t)
        + J.section_summary(n, t)
        + inputs(t2)
        + results()
        + payout_cards(n)
        + chart_and_table()
        + article(body_blocks, n["ticker"])
        + faq_block(faq_html)
        + related(slug)
        + ticker_grid(slug, "人気10銘柄の配当金計算ツール")
        + "\n  </div>\n</main>\n"
        + footer()
        + scripts(cfg)
    )
    html = head(page, slug, url_ja, url_en) + body.replace("&S&P", "&S&amp;P").replace("S&P", "S&amp;P")
    # 結果欄と年次表を初期値で埋めておく（クローラー・JS 無しの閲覧者向け）
    values, rows = P.ja_values(calc_cfg(t, n["unit"]))
    return P.apply(html, values, rows)


# ---------------------------------------------------------------------------
# ハブ
# ---------------------------------------------------------------------------

HUB_FAQ = [
    (
        "配当金計算ツールはどう使いますか？",
        "円での投資額と分配金利回りを入れるだけです。初期投資額、毎月の積立額、ドル円レート、税率、利回り、分配金の成長率、株価の上昇率、期間を変えると、税引後の月平均分配金と最終的な評価額がその場で計算されます。計算はすべてブラウザの中で行われ、入力内容がサーバーに送られることはありません。",
    ),
    (
        "税金は28.284%で合っていますか？",
        "特定口座（源泉徴収あり）で、確定申告をしない場合の実効税率です。米国が日米租税条約で10%を源泉徴収し、日本が20.315%（所得税15.315%＋住民税5%）を、米国で引かれた後の90%に対して課税します。10%＋20.315%×0.9＝28.2835%で、表示は四捨五入した28.284%です。これが受け取り時に引かれる合計になります。確定申告で外国税額控除を申請すれば米国分の10%が戻り、実効負担は20%前後になりますが、控除には限度額があり、実際に戻る額と最終的な負担率はその年の所得・所得税額・他の外国税額で変わります。20%前後はあくまで目安として扱ってください。",
    ),
    (
        "新NISAだと税金はどう変わりますか？",
        "新NISAの成長投資枠で買った米国株・ETFの分配金は、日本国内では非課税です。米国の源泉徴収10%だけが引かれるので、手取りは分配金の90%。特定口座（実効28.284%）と比べて年間で約18.3ポイント手取りが増えます。ただし年間投資枠（成長投資枠240万円、生涯1,200万円）の範囲内であることが条件です。米国上場ETFの分配金は外国証券口座に米ドルで入り、NISA口座なら日本分の課税は自動的に免除されます。国内株式の配当で必要な「株式数比例配分方式」の受取設定は外国上場株には制度がなく、別途の手続きも要りません。",
    ),
    (
        "分配金の再投資（複利）を切るとどうなりますか？",
        "受け取った分配金が新しい株を買わずに現金として積み上がります。総資産には加わりますが複利が働かないため、20年続けると再投資した場合と大きな差になります。グラフが両方を並べて表示し、「再投資効果」の欄がその差を円で示します。",
    ),
    (
        "為替は結果にどう影響しますか？",
        "ドル円レートの欄は、株価と分配金の円換算、そして買える株数に使われます。円での投資額を基準にすると、分配金は「投資額 × 利回り」で決まるため、レートそのものが金額を変えるわけではありません。ただし実際の入金額は、ドルの分配金を円に換える時点のレートで決まります。円安になれば同じ分配金の円換算額は増え、円高なら減ります。この計算機は今日の1本のレートで換算します。",
    ),
    (
        "月10万円の分配金を受け取るには、いくら必要ですか？",
        "特定口座（実効28.284%）で月10万円の手取りを得るには、税引前で年約167万円の分配金が必要です。利回り3%なら約5,580万円、4%なら約4,180万円、6%なら約2,790万円、8%なら約2,090万円。下の逆算表で目標額ごとに確認できます。利回りが高いほど必要な元本は減りますが、その分だけ元本の変動と減配のリスクが大きくなります。",
    ),
    (
        "計算結果をそのまま信じてもよいですか？",
        "いいえ。市場から取っているのは分配金利回りだけで、成長率と税率は前提です。分配金が減ったり株価が下がったりすれば結果は変わり、外国税額控除・社会保険料・為替手数料は反映していません。「この前提ならこのくらい」という範囲として読み、利回りを低く、成長率を0%にして、もう一度計算してみてください。",
    ),
    (
        "分配金の成長率5%は現実的な仮定ですか？",
        "商品によります。分配金ETFは長期にわたって年5〜10%前後の成長を記録したことがありますが、SCHDは2025年+5.4%、2026年+0.8%と最近は鈍化しました。高利回りのカバードコール商品はほとんど伸びません。20年の計画には3〜6%が無難で、10%以上はストレステストとしてだけ使ってください。この計算機のプリセットはSCHD 5%、JEPI 1.5%、VOO 5.5%、O 2.5%です。",
    ),
    (
        "権利落ち日と支払日はどう違いますか？",
        "権利落ち日（ex-dividend date）は、その日から買っても今回の分配金を受け取れない日、支払日（payment date）は実際にお金が入る日です。権利落ち日には株価が分配金の分だけ下がって始まるので、株価が下がってから分配金を受け取っても損ではありません。日付は銘柄ごとに違い、計算機の支払頻度と権利落ちの月が目安になります。",
    ),
    (
        "分配金を再投資しないと税金は減りますか？",
        "いいえ。税金は受け取った分配金にかかるので、再投資するかどうかで変わりません。DRIPを切ると、税引後の分配金が現金として積み上がるだけです。",
    ),
]


def _merged(ticker):
    for item in J.TICKERS:
        if item["ticker"] == ticker:
            return J.merged(item, MARKET)
    raise KeyError(ticker)


def _y(ticker):
    """その銘柄の直近12か月の分配金利回り（build 時点の market-data.json 基準）。"""
    m = _merged(ticker)
    return round(m["per_share"] / m["price"] * 100, 2)


def hub_page():
    url_ja = f"{BASE}/ja/"
    url_en = f"{BASE}/"
    url_ko = f"{BASE}/ko/"

    t = {
        "title": "米国株・ETFの配当金計算ツール｜手取り28.284%・新NISA対応",
        "desc": "米国株・ETFの配当金（分配金）を円で計算。米国10%＋日本20.315%の二重課税を反映した手取り、新NISA（成長投資枠）なら10%だけの手取り、100万円・1,000万円の月額、20年の再投資まで無料で確認できます。",
        "eyebrow": "日本語の配当金計算ツール",
        "h1": "米国株の配当金計算ツール：手取りは月いくらになるか",
        "lede": "円での投資額と分配金利回りを入れるだけで、米国10%＋日本20.315%を引いた手取りと、20年後に月いくらになるかがすぐ出ます。人気10銘柄の専用計算ツールも揃っています。",
        "chips": ["手取りベースで計算", "特定口座28.284%／新NISA10%", "再投資の複利シミュレーション"],
    }

    n = J.fill_numbers(J.merged(J.TICKERS[3], MARKET))  # SCHD を例に
    n_yield = _y('SCHD')
    n["ticker"] = "利回り3%台のETF"

    reverse = J.reverse_table()

    rows = []
    for tt in J.TICKERS:
        nn = J.fill_numbers(J.merged(tt, MARKET))
        rows.append(
            f"<tr><td><a href=\"{tt['slug']}\">{tt['ticker']}</a></td><td>{tt['name_ja']}</td>"
            f"<td>{nn['yield']}</td><td>{nn['freq']}</td><td>{nn['monthly1']}</td><td>{nn['monthly10']}</td></tr>"
        )
    table = (
        '<div class="table-scroll" id="compare-table"><table class="data-table">'
        '<thead><tr><th scope="col">ティッカー</th><th scope="col">商品</th><th scope="col">分配金利回り</th>'
        '<th scope="col">支払頻度</th><th scope="col">100万円の月額（税引後）</th><th scope="col">1,000万円の月額（税引後）</th></tr></thead>'
        "<tbody>" + "".join(rows) + "</tbody></table></div>"
    )

    blocks = [
        """
        <h2 id="what">この計算ツールが答える3つの問い</h2>
        <p>米国株の配当金を計算するとき、実際に知りたいことは3つです。いまいくら受け取れるのか、その金額は毎年どれくらい増えるのか、税金と為替を引いたら手元にいくら残るのか。この計算ツールはその3つを1画面で答えます。利回りだけ入れても計算でき、分配金の成長率や株価の上昇率まで自分で決めることもできます。</p>
        <p>計算は1か月単位で進みます。今月受け取った分配金が来月の株を買い、その株がまた分配金を生む。1年単位でざっくり計算すると20年後に大きくずれるため、月単位で回して表とグラフにそのまま出しています。分配金の再投資を切れば、同じ条件で現金として受け取った場合の結果が並びます。</p>
        <p>日本の投資家にとって重要なのは、税金と為替です。この計算ツールは特定口座（源泉徴収あり）の実効税率28.284%を初期値にして、結果をすべて円で表示します。ドル円レートの欄は米国株の株価と分配金を円に換算するのに使い、銘柄別ページでは100万円・1,000万円を投資したときの税引後の手取りまでその場で確認できます。分配金はドルで入りますが、生活費は円で払うので、両方の数字を並べて見る必要があります。</p>
        """,
        J.section_tax(n, full=True),
        J.section_account(n, full=True),
        f"""
        <h2 id="compare">人気10銘柄を、数字で比べる</h2>
        <p>利回りだけを見ればJEPQやJEPIが圧倒的です。ただし利回りの高い商品は、その分だけ元本の変動が大きく、分配金の性格も異なります。下の表は100万円と1,000万円を投資したときの、特定口座（実効28.284%）での月平均の手取りを同じ条件で並べたものです。</p>
        {table}
        <p>読み方はかんたんです。SCHD・VYM・VOO・KOは利回りが低い代わりに分配金が毎年増え、株価も一緒に上がる構造です。JEPI・JEPQ・SPYDはオプションや高配当セクターで当面の現金を作りますが、元本の成長は緩やかです。OとMAINは毎月の分配が安定していて、MAINは特別配当が付きます。どれが優れているかではなく、「いま使うお金」が必要なのか「20年後の大きな金額」が必要なのかで選ぶ問題です。</p>
        """,
        f"""
        <h2 id="reverse">月いくらほしいかから、必要なお金を逆算する</h2>
        <p>「毎月10万円の分配金がほしい」という目標から逆算すると、必要な元本がはっきりします。下の表は特定口座（実効28.284%）でその手取りを得るために、利回りごとに必要な投資額を計算したものです。税引前の年間分配金は、月の目標額×12を0.71716で割って求めています。</p>
        {reverse}
        <p>表から分かるのは、利回りを上げるほど必要な元本は減るけれど、その分だけ元本が大きく振れるということです。利回り8%で月10万円を狙うなら約2,090万円。同じ2,090万円を利回り6%の商品に入れれば月7万5千円ほどにしかなりませんが、元本の下落は小さくなります。目標額と、耐えられる変動幅の両方から選んでください。</p>
        """,
        f"""
        <h2 id="how">計算機が置いている前提</h2>
        <p>分配金利回りは各商品の直近12か月の分配金を現在の株価で割った値です。分配金の成長率と株価の上昇率は、過去の記録と商品の構造から選んだ仮定で、画面から自由に変えられます。税率は28.284%の単一値で、外国税額控除や社会保険料の算定は反映していません。</p>
        <p>ドル円レートは{J.jp_date(FX_DATE)}時点のレートを初期値にしています。計算機の上のレート欄を書き換えれば、買える株数と円換算の株価がすぐ計算し直されます。円での投資額を基準にした場合、分配金は「投資額 × 利回り」で決まるので、レートを変えても円での分配金額は変わりません。変わるのは、同じ円で買える株数と、将来ドルの分配金を円に換えるときの価値です。</p>
        """,
        J.deep_section(n, J.HUB_DEEP, n_yield, TAX, J.TICKERS[3]["div_growth"]),
        J.section_limits(n, full=True),
    ]

    page = {
        "title": t["title"],
        "desc": t["desc"],
        "canon_ko": url_ko,
        "tax_anchor": "tax",
        "ld": ld_graph(
            "米国株の配当金計算ツール",
            url_ja,
            t["desc"],
            HUB_FAQ,
            [("配当金計算ツール", url_ja)],
        ),
    }

    faq_lis = "\n".join(
        f"""        <details{' open' if i == 0 else ''}>
          <summary>{q}</summary>
          <div class="a"><p>{a}</p></div>
        </details>"""
        for i, (q, a) in enumerate(HUB_FAQ)
    )
    faq_html = f"""
      <div class="faq">
{faq_lis}
      </div>
"""

    preset_buttons = "".join(
        f"""
            <button type="button" class="preset" data-preset="{key}" aria-pressed="{'true' if key == 'schd' else 'false'}">
              <span class="p-name">{label}</span><span class="p-meta">{meta}</span>
            </button>"""
        for key, label, meta in [
            ("schd", "SCHD", f"{_y('SCHD'):.2f}% ・ 増配重視"),
            ("jepi", "JEPI", f"{_y('JEPI'):.2f}% ・ 毎月分配"),
            ("voo", "VOO", f"{_y('VOO'):.2f}% ・ S&amp;P500"),
            ("o", "O ・ リアルティ", f"{_y('O'):.2f}% ・ 毎月分配"),
        ]
    )

    preset_block = (
        f"""          <p class="field-label" id="presets-label">銘柄プリセット <span class="tag">参考値</span></p>
          <div class="presets" role="group" aria-labelledby="presets-label">"""
        + preset_buttons
        + """
          </div>
          <p class="hint" style="margin:-8px 0 18px">実際の分配金利回りを読み込んだプリセットです。選んだあともすべての値を変更できます。</p>

"""
        + tax_presets(TAX)
    )

    t2 = dict(t)
    t2["ticker_yield_label"] = "分配金利回り"
    t2["yield_hint"] = (
        f"SCHDの直近12か月の利回り{n['yield']}で始まります。狙いたい利回りに変えてください。"
    )
    t2["div_growth"] = 5
    t2["price_growth"] = 5
    t2["yield"] = n_yield

    cfg = {
        "ticker": "配当ポートフォリオ",
        "key": "hub",
        "slug": "",
        "unit": "株",
        "yieldPct": n_yield,
        "divGrowthPct": 5,
        "priceGrowthPct": 5,
        "taxPct": TAX,
        "price": 0,
        "perShare": 0,
        "paymentsPerYear": 4,
        "fx": USDJPY,
    }

    body = (
        hero(t2)
        + '\n  <div class="container" id="calculator">'
        + inputs(t2, TAX, preset_block).replace(
            '<h2 id="inputs-title">あなたの投資プラン</h2>',
            '<h2 id="inputs-title">あなたの配当プラン</h2>',
        )
        + results()
        + chart_and_table()
        + article(blocks)
        + faq_block(faq_html)
        + ticker_grid(None)
        + "\n  </div>\n</main>\n"
        + footer()
        + scripts(cfg)
    )
    html = head(page, "", url_ja, url_en) + body.replace("S&P", "S&amp;P")
    values, rows = P.ja_values(calc_cfg(t2))
    return P.apply(html, values, rows)


# ---------------------------------------------------------------------------
# 英・韓国語ページへの hreflang(ja) と言語リンク
# ---------------------------------------------------------------------------

def _insert_after(html, needle, addition):
    idx = html.find(needle)
    if idx == -1:
        return html, False
    end = idx + len(needle)
    return html[:end] + addition + html[end:], True


def patch_languages():
    """英ページと韓国語ページに ja の hreflang と「日本語」リンクを足す。

    - 英語ページ: index.html と /ja/ を持つ10銘柄
    - 韓国語ページ: /ja/ と /ko/ の両方を持つ7銘柄
    すでに入っていれば何もしない（何度実行しても同じ結果）。
    """
    ja_slugs = [t["slug"] for t in J.TICKERS]
    ko_slugs = [s for s in ja_slugs if s in KO_SLUGS]

    targets = [("index.html", "", "/ja/", "/ko/")]
    for slug in ja_slugs:
        targets.append(
            (f"{slug}.html", slug, f"/ja/{slug}", f"/ko/{slug}" if slug in KO_SLUGS else "/ko/")
        )

    for page, slug, ja_path, ko_path in targets:
        path = ROOT / page
        if not path.exists():
            print(f"  ! {page} がないのでスキップ")
            continue
        html = path.read_text(encoding="utf-8")
        changed = False

        if 'hreflang="ja"' not in html:
            ja_url = f"{BASE}{ja_path}"
            if 'hreflang="x-default"' in html:
                m = re.search(r'<link rel="alternate" hreflang="x-default" href="[^"]+">\n', html)
                html, ok = _insert_after(
                    html, m.group(0), f'<link rel="alternate" hreflang="ja" href="{ja_url}">\n'
                )
                changed = changed or ok
            else:
                # 英語ページで hreflang がまだ無いもの（vym・hdv・spyd）
                m = re.search(r'<link rel="canonical" href="[^"]+">\n', html)
                en_url = f"{BASE}/{slug}"
                block = (
                    f'<link rel="alternate" hreflang="en" href="{en_url}">\n'
                    f'<link rel="alternate" hreflang="ja" href="{ja_url}">\n'
                    f'<link rel="alternate" hreflang="x-default" href="{en_url}">\n'
                )
                html, ok = _insert_after(html, m.group(0), block)
                changed = changed or ok
            if not changed:
                print(f"  ! {page}: hreflang を差し込めませんでした")

        if 'class="lang-switch"' not in html:
            switch = (
                '    <div class="lang-switch" aria-label="Language">\n'
                '      <span class="on" lang="en">EN</span>\n'
                f'      <a href="{ko_path}" hreflang="ko" lang="ko">한국어</a>\n'
                f'      <a href="{ja_path}" hreflang="ja" lang="ja">日本語</a>\n'
                '    </div>\n'
            )
            needle = '\n    <button class="nav-toggle"'
            if needle in html:
                # ボタンタグの「前」に差し込む（タグの途中に入れない）
                html = html.replace(needle, '\n' + switch + '    <button class="nav-toggle"', 1)
                changed = True
            else:
                print(f"  ! {page}: nav-toggle が見つかりません")
        elif 'lang="ja">日本語</a>' not in html:
            ja_link = f'      <a href="{ja_path}" hreflang="ja" lang="ja">日本語</a>\n'
            if 'lang="ko">한국어</a>\n' in html:
                html, ok = _insert_after(html, 'lang="ko">한국어</a>\n', ja_link)
                changed = changed or ok
            elif 'class="on" lang="ko">한국어</span>\n' in html:
                html, ok = _insert_after(html, 'class="on" lang="ko">한국어</span>\n', ja_link)
                changed = changed or ok
            else:
                print(f"  ! {page}: 言語リンクの差し込み位置が見つかりません")

        if changed:
            path.write_text(html, encoding="utf-8")
            print(f"  patched {page}")

    # 韓国語ページにも日本語リンクを足す（/ja/ があるものだけ）
    for slug in ko_slugs:
        path = ROOT / "ko" / f"{slug}.html"
        if not path.exists():
            continue
        html = path.read_text(encoding="utf-8")
        changed = False
        if 'hreflang="ja"' not in html:
            m = re.search(r'<link rel="alternate" hreflang="x-default" href="[^"]+">\n', html)
            if m:
                html, changed = _insert_after(
                    html, m.group(0), f'<link rel="alternate" hreflang="ja" href="{BASE}/ja/{slug}">\n'
                )
        if 'lang="ja">日本語</a>' not in html:
            ja_link = f'      <a href="/ja/{slug}" hreflang="ja" lang="ja">日本語</a>\n'
            if 'class="on" lang="ko">한국어</span>\n' in html:
                html, ok = _insert_after(html, 'class="on" lang="ko">한국어</span>\n', ja_link)
                changed = changed or ok
        if changed:
            path.write_text(html, encoding="utf-8")
            print(f"  patched ko/{slug}.html")

    # ko/index.html
    path = ROOT / "ko" / "index.html"
    if path.exists():
        html = path.read_text(encoding="utf-8")
        changed = False
        if 'hreflang="ja"' not in html:
            m = re.search(r'<link rel="alternate" hreflang="x-default" href="[^"]+">\n', html)
            if m:
                html, changed = _insert_after(
                    html, m.group(0), f'<link rel="alternate" hreflang="ja" href="{BASE}/ja/">\n'
                )
        if 'lang="ja">日本語</a>' not in html:
            if 'class="on" lang="ko">한국어</span>\n' in html:
                html, ok = _insert_after(
                    html, 'class="on" lang="ko">한국어</span>\n',
                    '      <a href="/ja/" hreflang="ja" lang="ja">日本語</a>\n',
                )
                changed = changed or ok
        if changed:
            path.write_text(html, encoding="utf-8")
            print("  patched ko/index.html")


# ---------------------------------------------------------------------------
# sitemap
# ---------------------------------------------------------------------------

def update_sitemap():
    path = ROOT / "sitemap.xml"
    xml = path.read_text(encoding="utf-8")

    if "/ja/" not in xml:
        entries = [
            f"""  <url>
    <loc>{BASE}/ja/</loc>
    <lastmod>{FX_DATE}</lastmod>
    <changefreq>weekly</changefreq>
    <priority>1.0</priority>
  </url>"""
        ]
        for t in J.TICKERS:
            prio = "0.9" if t["ticker"] in ("SCHD", "JEPI", "VOO", "O") else "0.8"
            entries.append(
                f"""  <url>
    <loc>{BASE}/ja/{t['slug']}</loc>
    <lastmod>{FX_DATE}</lastmod>
    <changefreq>monthly</changefreq>
    <priority>{prio}</priority>
  </url>"""
            )
        xml = xml.replace("</urlset>", "\n".join(entries) + "\n</urlset>")

    path.write_text(xml, encoding="utf-8")
    print(f"  sitemap.xml → {len(re.findall(r'<loc>', xml))} URLs")


# ---------------------------------------------------------------------------
# main
# ---------------------------------------------------------------------------

def main():
    JA.mkdir(exist_ok=True)

    print(f"building /ja/ pages (USDJPY {USDJPY}, asOf {MARKET.get('asOf')})")
    hub = hub_page()
    (JA / "index.html").write_text(hub, encoding="utf-8")
    print("  ja/index.html")

    for t in J.TICKERS:
        t_full = J.merged(t, MARKET)
        n = J.fill_numbers(t_full)
        html = ticker_page(t_full, n)
        (JA / f"{t['slug']}.html").write_text(html, encoding="utf-8")
        chars = len(re.sub(r"<[^>]+>", " ", html))
        print(f"  ja/{t['slug']}.html  ({chars:,} chars)")

    print("patching language links")
    patch_languages()

    print("updating sitemap")
    update_sitemap()


if __name__ == "__main__":
    main()
