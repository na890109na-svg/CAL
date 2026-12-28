#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
WebCalcHub — /ko/ 페이지 빌드 스크립트.

    python3 tools/build_ko.py

하는 일
  1. ko/index.html 과 ko/<slug>.html 10개를 만든다 (데이터: tools/ko_content.py)
  2. 영문 11개 페이지에 hreflang(ko) 과 상단 언어 전환 버튼을 넣는다 (한 번만)
  3. sitemap.xml 을 27개 → 38개 URL 로 갱신한다

수치·본문은 모두 ko_content.py 에 있고, 여기서는 마크업만 조립한다.
결과 칸(0원)과 연도별 표는 tools/prerender.py 가 기본값으로 채운 뒤 내보낸다 —
JS 를 실행하지 않는 크롤러도 계산기 결과를 읽을 수 있게.
"""

import json
import re
from pathlib import Path

import ko_content as K
import prerender as P

ROOT = Path(__file__).resolve().parents[1]
KO = ROOT / "ko"
JA_DIR = ROOT / "ja"
BASE = K.BASE
ADSENSE = "ca-pub-7157750369380683"


def ja_url_for(slug):
    """/ja/ 대응 페이지가 있으면 그 URL, 없으면 None."""
    if slug and (JA_DIR / f"{slug}.html").exists():
        return f"{BASE}/ja/{slug}"
    if not slug and (JA_DIR / "index.html").exists():
        return f"{BASE}/ja/"
    return None


# ---------------------------------------------------------------------------
# 공통 조각
# ---------------------------------------------------------------------------

def head(t, slug, canonical_ko, canonical_en, canonical_ja=None):
    ld = json.dumps(t["ld"], ensure_ascii=False, indent=2)
    # 제목/설명의 & 는 HTML 엔티티로 (JSON-LD 쪽은 원문 유지)
    title = t["title"].replace("&", "&amp;")
    desc = t["desc"].replace("&", "&amp;")
    # /ja/ 대응 페이지가 있으면 hreflang(ja) 과 언어 전환 링크를 같이 넣는다.
    # (build_ja.py 의 patch_languages 가 하던 일을 빌드 단계에서 한 번에 —
    #  ko 만 다시 빌드해도 일본어 링크가 사라지지 않는다.)
    ja_link = (
        f'<link rel="alternate" hreflang="ja" href="{canonical_ja}">\n' if canonical_ja else ""
    )
    ja_switch = (
        f'      <a href="{canonical_ja.replace(BASE, "") or "/"}" hreflang="ja" lang="ja">日本語</a>\n'
        if canonical_ja else ""
    )
    return f"""<!DOCTYPE html>
<html lang="ko">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{title}</title>
<meta name="description" content="{desc}">
<link rel="canonical" href="{canonical_ko}">
<link rel="alternate" hreflang="ko" href="{canonical_ko}">
<link rel="alternate" hreflang="en" href="{canonical_en}">
<link rel="alternate" hreflang="x-default" href="{canonical_en}">
{ja_link}<meta name="robots" content="index, follow, max-image-preview:large">
<meta name="theme-color" content="#0a1e33">
<meta property="og:type" content="website">
<meta property="og:site_name" content="WebCalcHub">
<meta property="og:locale" content="ko_KR">
<meta property="og:locale:alternate" content="en_US">
<meta property="og:title" content="{title}">
<meta property="og:description" content="{desc}">
<meta property="og:url" content="{canonical_ko}">
<meta property="og:image" content="{BASE}/assets/img/og-cover.png">
<meta name="twitter:card" content="summary_large_image">
<meta name="twitter:title" content="{title}">
<meta name="twitter:description" content="{desc}">
<link rel="icon" href="../assets/img/favicon.svg" type="image/svg+xml">
<link rel="stylesheet" href="../assets/css/style.css">
<link rel="stylesheet" href="../assets/css/ko.css">
<script type="application/ld+json">
{ld}
</script>
<!-- Google AdSense -->
<script async src="https://pagead2.googlesyndication.com/pagead/js/adsbygoogle.js?client={ADSENSE}" crossorigin="anonymous"></script>
</head>
<body>
<a class="skip-link" href="#calculator">계산기로 바로 가기</a>

<header class="site-header">
  <div class="container header-inner">
    <a class="brand" href="./" aria-label="WebCalcHub 홈">
      <span class="brand-mark" aria-hidden="true">
        <svg viewBox="0 0 24 24" fill="none"><path d="M4 19V13M9.5 19V8M15 19v-4.5M20.5 19V5" stroke="#7fe0b0" stroke-width="2.4" stroke-linecap="round"/></svg>
      </span>
      <span>WebCalcHub<small>배당금 계산기</small></span>
    </a>
    <div class="lang-switch" aria-label="언어 선택">
      <a href="{canonical_en.replace(BASE, '') or '/'}" hreflang="en" lang="en">EN</a>
      <span class="on" lang="ko">한국어</span>
{ja_switch}    </div>
    <button class="nav-toggle" aria-expanded="false" aria-controls="site-nav" aria-label="메뉴 열기"><span></span></button>
    <nav class="site-nav" id="site-nav" aria-label="주요 메뉴">
      <a href="./">배당금 계산기</a>
      <a href="./#ticker-calculators">인기 10종</a>
      <a href="{('#' + t.get('tax_anchor', 'tax')) if slug else '#tax'}">배당소득세</a>
      <a href="#faq">자주 묻는 질문</a>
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
    return f"""
    <section class="snapshot" aria-label="{n['ticker']} 현재 지표">
      <div class="snap-grid">
        <div class="snap"><span class="s-label">주가</span><span class="s-value" id="snap-price">{n['price_usd']}</span><span class="s-note" id="snap-price-date">{n['asof']} 종가</span></div>
        <div class="snap"><span class="s-label">원화 환산 주가</span><span class="s-value" id="snap-price-won">{n['price_won']}</span><span class="s-note" id="snap-fx">{K.FX:,}원 / $1</span></div>
        <div class="snap"><span class="s-label">12개월 배당금</span><span class="s-value" id="snap-per-share">{n['per_share_usd']}</span><span class="s-note">주당</span></div>
        <div class="snap"><span class="s-label">원화 환산 배당금</span><span class="s-value" id="snap-per-share-won">{n['per_share_won']}</span><span class="s-note">주당</span></div>
        <div class="snap"><span class="s-label">배당률</span><span class="s-value" id="snap-yield">{n['yield']}</span><span class="s-note">최근 12개월</span></div>
        <div class="snap"><span class="s-label">지급 주기</span><span class="s-value">{n['freq'].replace('배당','')}</span><span class="s-note">{n['freq_note']}</span></div>
      </div>
      <p class="snap-source">{t['source']}</p>
    </section>
"""


def inputs(t):
    return f"""
    <div class="calc-layout">
      <section class="card" aria-labelledby="inputs-title">
        <div class="card-head">
          <h2 id="inputs-title">내 투자 계획</h2>
          <span class="sub">입력하면 바로 계산됩니다</span>
        </div>
        <div class="card-pad">
          <div class="field-row">
            <div class="field">
              <label for="in-initial">초기 투자금 <span class="tag">원</span></label>
              <div class="input-shell">
                <span class="affix">₩</span>
                <input id="in-initial" type="text" inputmode="numeric" autocomplete="off" value="10,000,000" aria-describedby="in-initial-help">
              </div>
              <input id="in-initial-range" type="range" min="0" max="300000000" step="1000000" value="10000000" aria-label="초기 투자금 슬라이더">
              <p class="hint" id="in-initial-help">쉼표 없이 입력해도 됩니다. 1,000만 원 = 10,000,000원</p>
            </div>
            <div class="field">
              <label for="in-monthly">매월 추가 투자금 <span class="tag">원</span></label>
              <div class="input-shell">
                <span class="affix">₩</span>
                <input id="in-monthly" type="text" inputmode="numeric" autocomplete="off" value="300,000">
              </div>
              <input id="in-monthly-range" type="range" min="0" max="3000000" step="100000" value="300000" aria-label="매월 추가 투자금 슬라이더">
            </div>
          </div>

          <div class="field-row">
            <div class="field">
              <label for="in-fx">원/달러 환율</label>
              <div class="input-shell">
                <input id="in-fx" type="number" min="500" max="3000" step="1" value="{K.FX}" inputmode="numeric">
                <span class="affix suffix">원</span>
              </div>
              <input id="in-fx-range" type="range" min="900" max="1800" step="1" value="{K.FX}" aria-label="환율 슬라이더">
              <p class="hint">{K.FX_SOURCE}입니다. 환율을 바꾸면 매수 주식 수와 원화 주가가 함께 바뀝니다. 원화 투자금 기준 배당금은 배당률이 정하므로 환율과 무관합니다.</p>
            </div>
            <div class="field">
              <label for="in-tax">배당소득세율</label>
              <div class="input-shell">
                <input id="in-tax" type="number" min="0" max="60" step="0.1" value="15.0" inputmode="decimal">
                <span class="affix suffix">%</span>
              </div>
              <input id="in-tax-range" type="range" min="0" max="45" step="0.1" value="15.0" aria-label="배당소득세율 슬라이더">
              <p class="hint">미국 상장 15.0% = 미국 원천징수 15%. 국내 상장 미국 배당 ETF의 세금은 아래 '배당소득세' 절을 참고하세요.</p>
            </div>
          </div>

          <div class="field">
            <label for="in-yield">{t['ticker_yield_label']}</label>
            <div class="input-shell">
              <input id="in-yield" type="number" min="0" max="30" step="0.01" value="{t['yield']}" inputmode="decimal">
              <span class="affix suffix">%</span>
            </div>
            <input id="in-yield-range" type="range" min="0" max="20" step="0.05" value="{t['yield']}" aria-label="배당률 슬라이더">
            <p class="hint">{t['yield_hint']}</p>
          </div>

          <div class="field-row">
            <div class="field">
              <label for="in-divgrowth">배당 성장률(연)</label>
              <div class="input-shell">
                <input id="in-divgrowth" type="number" min="0" max="50" step="0.1" value="{t['div_growth']}" inputmode="decimal">
                <span class="affix suffix">%</span>
              </div>
              <input id="in-divgrowth-range" type="range" min="0" max="20" step="0.1" value="{t['div_growth']}" aria-label="배당 성장률 슬라이더">
            </div>
            <div class="field">
              <label for="in-pricegrowth">주가 상승률(연)</label>
              <div class="input-shell">
                <input id="in-pricegrowth" type="number" min="-20" max="30" step="0.1" value="{t['price_growth']}" inputmode="decimal">
                <span class="affix suffix">%</span>
              </div>
              <input id="in-pricegrowth-range" type="range" min="-5" max="15" step="0.1" value="{t['price_growth']}" aria-label="주가 상승률 슬라이더">
            </div>
          </div>

          <div class="field">
            <label for="in-years">투자 기간</label>
            <div class="input-shell">
              <input id="in-years" type="number" min="1" max="50" step="1" value="20" inputmode="numeric">
              <span class="affix suffix">년</span>
            </div>
            <input id="in-years-range" type="range" min="1" max="50" step="1" value="20" aria-label="투자 기간 슬라이더">
          </div>

          <div class="field">
            <label class="switch-row" for="in-drip" style="margin:0;cursor:pointer">
              <span class="switch-copy">
                <strong>배당 재투자(DRIP)</strong>
                <span id="drip-note">켜짐: 받은 배당으로 매달 주식을 더 삽니다</span>
              </span>
              <span class="switch">
                <input id="in-drip" type="checkbox" checked aria-label="배당 재투자">
                <span class="track" aria-hidden="true"></span>
              </span>
            </label>
          </div>

          <p class="hint" style="margin-top:14px">입력값은 이 브라우저에만 남습니다. 서버로 보내지 않습니다.</p>
        </div>
      </section>
"""


def results():
    return f"""
      <aside class="result-panel" aria-label="계산 결과">
        <div class="card">
          <div class="result-hero">
            <div class="rh-label" id="out-final-label">20년 후 예상 평가액</div>
            <div class="rh-value" id="out-final">0원</div>
            <div class="rh-sub" id="out-final-sub">&nbsp;</div>
          </div>
          <div class="stat-grid">
            <div class="stat">
              <div class="s-label">총 투입금</div>
              <div class="s-value" id="out-contrib">0원</div>
              <div class="s-note">내가 넣은 돈</div>
            </div>
            <div class="stat accent">
              <div class="s-label">세후 배당 합계</div>
              <div class="s-value" id="out-divs">0원</div>
              <div class="s-note" id="out-divs-note">세율 15.0%</div>
            </div>
            <div class="stat accent">
              <div class="s-label">마지막 해 월 배당금</div>
              <div class="s-value" id="out-monthly">0원</div>
              <div class="s-note" id="out-annual-note">연 0원</div>
            </div>
            <div class="stat">
              <div class="s-label">재투자 효과</div>
              <div class="s-value" id="out-drip-gain">0원</div>
              <div class="s-note">현금으로 받았을 때와의 차이</div>
            </div>
          </div>
        </div>
        <div class="card card-pad" style="margin-top:16px">
          <p class="small" style="margin:0 0 8px;color:var(--muted)"><strong style="color:var(--navy)">한 줄 요약:</strong> <span id="out-quick">—</span></p>
          <div class="btn-row">
            <button type="button" class="btn btn-ghost btn-sm" id="btn-copy">결과 복사</button>
            <button type="button" class="btn btn-ghost btn-sm" id="btn-reset">기본값으로 되돌리기</button>
          </div>
        </div>
        <p class="result-note">※ 입력 세율(기본 미국 원천징수 {K.TAX:.1f}%) 가정 · ISA·연금계좌, 종합소득세·지방소득세에 따라 실수령액이 달라질 수 있습니다.</p>
      </aside>
    </div>
"""


def payout_cards(n):
    def card(prefix, amount, title, hl):
        return f"""        <div class="pay-card card card-pad{' hl' if hl else ''}">
          <p class="pay-head"><strong>{title}</strong><span class="tag">세후 기준</span></p>
          <div class="pay-hero"><span id="{prefix}-monthly">—</span><small>월평균 실수령액(세후)</small></div>
          <div class="pay-rows">
            <div><span>환산 금액</span><b id="{prefix}-usd">—</b></div>
            <div><span>매수 주식 수</span><b id="{prefix}-shares">—</b></div>
            <div><span>연 배당금(세전)</span><b id="{prefix}-gross">—</b></div>
            <div><span>연 배당금(세후)</span><b id="{prefix}-net">—</b></div>
            <div><span>1회 지급액(세후)</span><b id="{prefix}-pp">—</b></div>
          </div>
        </div>"""

    return f"""
    <section class="card" aria-labelledby="pay-title" style="margin-top:22px">
      <div class="card-head">
        <h2 id="pay-title">{n['ticker']}, 1,000만 원·1억 원이면 매달 얼마?</h2>
        <span class="sub">오늘 주가·입력한 환율 기준</span>
      </div>
      <div class="pay-grid">
{card('p10m', 10_000_000, '1,000만 원', False)}
{card('p1e', 100_000_000, '1억 원', True)}
      </div>
      <p class="table-note" style="padding:0 18px 18px">배당률·주가·환율이 지금 그대로 유지된다는 가정의 산수입니다. 실제 입금액은 배당락일의 환율과 실제 분배금으로 정해집니다.</p>
    </section>
"""


def chart_and_table():
    return """
    <section class="card chart-card" aria-labelledby="chart-title" style="margin-top:22px">
      <div class="card-head">
        <h2 id="chart-title">배당 재투자 vs 현금 수령</h2>
        <div class="chart-toolbar">
          <div class="seg" role="group" aria-label="차트 지표">
            <button type="button" data-metric="value" aria-pressed="true">평가액</button>
            <button type="button" data-metric="income" aria-pressed="false">연간 배당금</button>
          </div>
        </div>
      </div>
      <div class="card-pad">
        <div class="legend">
          <span class="lg"><i style="background:#0fa968"></i> 배당 재투자</span>
          <span class="lg dashed"><i></i> 배당 현금 수령</span>
        </div>
        <div class="chart-wrap" id="chart"></div>
      </div>
    </section>

    <section class="card" aria-labelledby="table-title" style="margin-top:22px">
      <div class="card-head">
        <h2 id="table-title"><span id="table-ticker">배당</span> 연도별 시뮬레이션</h2>
        <span class="sub" id="table-sub">배당 재투자</span>
      </div>
      <div class="table-scroll" style="max-height:430px">
        <table class="data-table" id="year-table">
          <thead>
            <tr>
              <th scope="col">연차</th>
              <th scope="col">누적 투입금</th>
              <th scope="col">평가액</th>
              <th scope="col">연 배당금</th>
              <th scope="col">누적 배당금</th>
              <th scope="col">월 배당금</th>
            </tr>
          </thead>
          <tbody id="year-body"></tbody>
        </table>
      </div>
      <p class="table-note">배당금은 입력한 세율을 적용한 세후 금액입니다. '월 배당금'은 그해 배당을 12로 나눈 평균값이고, 실제 지급 주기는 위의 지급 주기를 따릅니다.</p>
    </section>
"""


def article(blocks, ticker=None):
    inner = "\n".join(blocks)
    if ticker:
        lead = f"<strong>{ticker} 페이지는 투자 조언이 아닙니다.</strong> {ticker}의 배당률·주가·환율은 {K.ASOF} 기준 값으로, 읽는 시점에는 달라져 있습니다. "
    else:
        lead = f"<strong>이 페이지는 투자 조언이 아닙니다.</strong> 배당률·주가·환율은 {K.ASOF} 기준 값으로, 읽는 시점에는 달라져 있습니다. "
    return f"""
    <section class="section">
      <div class="article">
{inner}
        <div class="callout">
          <p>{lead}성장률과 세율은 가정이고, 계산기가 출력하는 모든 숫자는 가정을 바꾸면 함께 바뀌는 가상의 결과입니다. 세법과 계좌 조건은 개인마다 다르니 납세 전에 전문가 확인을 권합니다.</p>
        </div>
      </div>
    </section>
"""


def faq_block(faq_html):
    return f"""
    <section class="section" aria-labelledby="faq-title">
      <div class="section-head">
        <p class="kicker">FAQ</p>
        <h2 id="faq-title">자주 묻는 질문</h2>
      </div>
{faq_html}
    </section>
"""


def ticker_grid(current_slug=None, heading="인기 10종 배당금 계산기"):
    cards = []
    for t in K.TICKERS:
        n = K.fill_numbers(t)
        cur = ' aria-current="page"' if t["slug"] == current_slug else ""
        cards.append(
            f"""        <a class="tick-card" href="{t['slug']}"{cur}>
          <span class="tick-top"><span class="tick-sym">{t['ticker']}</span><span class="tick-yield">{n['yield']}</span></span>
          <span class="tick-name">{t['name_ko']}</span>
          <span class="tick-meta">{n['freq']} · 1,000만 원 → 월 {n['monthly10']}</span>
        </a>"""
        )
    return f"""
    <section class="section" id="ticker-calculators" aria-labelledby="tick-title">
      <div class="section-head">
        <p class="kicker">종목별 계산기</p>
        <h2 id="tick-title">{heading}</h2>
        <p>각 페이지는 그 상품의 실제 배당률과 지급 주기로 시작합니다. 카드의 월 금액은 1,000만 원을 넣었을 때의 세후 평균입니다.</p>
      </div>
      <div class="tick-grid">
{chr(10).join(cards)}
      </div>
      <p class="hint">배당률은 {K.ASOF} 기준값입니다. 투자 조언이 아닙니다.</p>
    </section>
"""


def related(current):
    others = [t for t in K.TICKERS if t["slug"] != current]
    picks = [t for t in others if t["ticker"] in ("SCHD", "JEPI", "QQQI", "O")][:3]
    cards = []
    for t in picks:
        n = K.fill_numbers(t)
        cards.append(
            f"""        <a class="rel-card" href="{t['slug']}">
          <h3>{t['ticker']} · {t['name_ko']}</h3>
          <p>배당률 {n['yield']}, {n['freq']}. 1,000만 원이면 세후 월 {n['monthly10']}.</p>
          <p class="small"><span class="arrow">→</span> {t['ticker']} 계산하기</p>
        </a>"""
        )
    cards.append(
        """        <a class="rel-card" href="./">
          <h3>배당금 계산기 허브</h3>
          <p>종목을 정하지 않았을 때. 배당률·성장률을 직접 넣어 계산합니다.</p>
          <p class="small"><span class="arrow">→</span> 허브로 가기</p>
        </a>"""
    )
    return f"""
    <section class="section" aria-labelledby="rel-title">
      <div class="section-head">
        <p class="kicker">함께 보기</p>
        <h2 id="rel-title">다른 배당 계산기</h2>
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
        <p class="about">배당금·투자 계산기. 회원가입도, 서버 저장도 없이 브라우저에서 바로 계산합니다.</p>
      </div>
      <div>
        <h4>계산기</h4>
        <a href="./">배당금 계산기</a>
        <a href="schd-dividend-calculator">SCHD</a>
        <a href="jepi-dividend-calculator">JEPI</a>
        <a href="qqqi-dividend-calculator">QQQI</a>
        <a href="realty-income-dividend-calculator">리얼티인컴(O)</a>
        <a href="#ticker-calculators">전체 10종</a>
      </div>
      <div>
        <h4>사이트 정보</h4>
        <a href="about">소개·계산 공식</a>
        <a href="privacy">개인정보 처리방침</a>
        <a href="terms">이용약관</a>
        <a href="disclaimer">면책 고지</a>
        <a href="contact">문의하기</a>
      </div>
      <div>
        <h4>다른 언어</h4>
        <a href="/" hreflang="en" lang="en">WebCalcHub (English)</a>
        <a href="/ja/" hreflang="ja" lang="ja">日本語</a>
        <p class="about">교육용 계산기입니다. 투자·세무·법률 조언이 아니며, 원금 손실 위험이 있습니다.</p>
      </div>
    </div>
    <p class="footer-disclaimer">WebCalcHub는 브로커·자문업자·금융기관이 아닙니다. 모든 수치는 입력한 가정으로 계산한 가상의 결과이고 실제와 다를 수 있습니다. 세율과 세법은 개인 상황에 따라 달라지므로 납세 전 전문가 확인을 권합니다.</p>
    <div class="footer-bottom">
      <span>© <span data-year>2026</span> WebCalcHub</span>
      <span>서학개미를 위한 배당금 계산기</span>
    </div>
  </div>
</footer>
"""


def scripts(page_cfg):
    cfg = json.dumps(page_cfg, ensure_ascii=False)
    return f"""
<script>
window.DIVICALC_PAGE = {cfg};
</script>
<script src="../assets/js/divicalc-core.js"></script>
<script src="../assets/js/ui.js"></script>
<script src="../assets/js/charts.js"></script>
<script src="../assets/js/ko-core.js"></script>
<script src="../assets/js/market-live.js"></script>
<script src="../assets/js/ko-calc.js"></script>
</body>
</html>
"""


# ---------------------------------------------------------------------------
# JSON-LD
# ---------------------------------------------------------------------------

def ld_graph(name, url, desc, faq_items, crumbs, lang_note=""):
    return {
        "@context": "https://schema.org",
        "@graph": [
            {
                "@type": "WebApplication",
                "name": name,
                "url": url,
                "applicationCategory": "FinanceApplication",
                "operatingSystem": "Any",
                "browserRequirements": "자바스크립트가 필요합니다",
                "inLanguage": "ko",
                "offers": {"@type": "Offer", "price": "0", "priceCurrency": "KRW"},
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
                "inLanguage": "ko",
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
# 계산기 기본값 (prerender)
# ---------------------------------------------------------------------------

def calc_cfg(t):
    """inputs() 가 찍는 기본값 그대로 — 정적 HTML 에 미리 채울 계산 입력.

    브라우저에서 ko-calc.js 가 읽는 값(inputs() 의 value="") 과 반드시 같아야
    한다. 다르면 JS 가 켜지는 순간 숫자가 튄다.
    """
    return {
        "initial": K.INITIAL,
        "monthly": K.MONTHLY,
        "yieldPct": t["yield"],
        "divGrowthPct": t["div_growth"],
        "priceGrowthPct": t["price_growth"],
        "taxPct": K.TAX,
        "years": K.YEARS,
        "fx": K.FX,
        "price": t.get("price", 0),
        "perShare": t.get("per_share", 0),
        "payments": t.get("payments", 4),
    }


# ---------------------------------------------------------------------------
# 종목 페이지
# ---------------------------------------------------------------------------

def ticker_page(t):
    n = K.fill_numbers(t)
    url_ko = f"{BASE}/ko/{t['slug']}"
    url_en = f"{BASE}/{t['slug']}"

    body_blocks = [
        f"""
        <h2 id="about">{n['name_ko']}({n['ticker']})란</h2>
        <p>{t['intro'][0].format(**n)}</p>
        <p>{t['intro'][1].format(**n)}</p>""",
        K.section_numbers(n),
        K.section_preset(n, t),
        K.section_tax(n),
        K.section_account(n),
        f"""
        <h2>{t['specific']['h2']}</h2>
        <p>{t['specific']['paras'][0]}</p>
        <p>{t['specific']['paras'][1]}</p>""",
        K.section_points(n),
        K.section_example(n),
        *([K.section_deep(n, t)] if "deep" in t else []),
        K.section_limits(n),
    ]

    faq_items, faq_html = K.section_faq(n, t)

    page = {
        "title": t["title"],
        "desc": t["desc"],
        "ld": ld_graph(
            f"{n['ticker']} 배당금 계산기",
            url_ko,
            t["desc"],
            faq_items,
            [
                ("배당금 계산기", f"{BASE}/ko/"),
                ("종목별 계산기", f"{BASE}/ko/#ticker-calculators"),
                (f"{n['ticker']} 배당금 계산기", url_ko),
            ],
        ),
    }

    cfg = {
        "ticker": n["ticker"],
        "key": t["slug"],
        "slug": t["slug"],
        "yieldPct": t["yield"],
        "divGrowthPct": t["div_growth"],
        "priceGrowthPct": t["price_growth"],
        "taxPct": K.TAX,
        "price": t["price"],
        "perShare": t["per_share"],
        "paymentsPerYear": t["payments"],
        "frequencyKo": t["freq"],
        "fx": K.FX,
    }

    t2 = dict(t)
    t2["ticker_yield_label"] = f"{n['ticker']} 배당률"
    t2["yield_hint"] = f"{n['asof']} 종가 {n['price_usd']}와 12개월 배당 {n['per_share_usd']}로 계산한 {n['yield']}입니다. 더 최신 수치가 있으면 바꿔 넣으세요."
    t2["tax_anchor"] = "tax"

    body = (
        hero(t2)
        + '\n  <div class="container" id="calculator">'
        + snapshot(n, t)
        + inputs(t2)
        + results()
        + payout_cards(n)
        + chart_and_table()
        + article(body_blocks, n["ticker"])
        + faq_block(faq_html)
        + related(t["slug"])
        + ticker_grid(t["slug"], "서학개미 인기 10종 배당금 계산기")
        + "\n  </div>\n</main>\n"
        + footer()
        + scripts(cfg)
    )
    # "S&P500" 같은 앰퍼샌드는 본문에서 엔티티로 (JSON-LD 스크립트 안은 그대로)
    html = head(page, t["slug"], url_ko, url_en, ja_url_for(t["slug"])) + body.replace("&S&P", "&S&amp;P").replace("S&P", "S&amp;P")
    # 결과 칸·연도별 표를 기본값으로 미리 채운다 (크롤러·JS 꺼진 방문자용)
    values, rows = P.ko_values(calc_cfg(t))
    return P.apply(html, values, rows), n


# ---------------------------------------------------------------------------
# 허브
# ---------------------------------------------------------------------------

def hub_faq():
    """허브 FAQ. 세율(K.TAX)과 최신 배당률에서 역산한 투자금을 문구에 그대로 반영한다."""
    need_gross = 120 / (1 - K.TAX / 100)      # 세후 연 120만 원(월 10만 원) → 세전 (15.0%면 141.18만 원)
    need_schd = int(round(need_gross / (_y("SCHD") / 100) / 100) * 100)
    need_jepi = int(round(need_gross / (_y("JEPI") / 100) / 100) * 100)
    return [
        (
            "배당금 계산기는 어떻게 쓰나요?",
            "원화 투자금과 배당률만 넣으면 됩니다. 초기 투자금, 매월 추가 투자금, 배당률, 배당 성장률, 주가 상승률, 배당소득세율, 투자 기간을 입력하면 세후 월 배당금과 최종 평가액이 바로 계산됩니다. 결과는 입력을 바꿀 때마다 다시 계산되고, 서버에는 아무것도 저장되지 않습니다.",
        ),
        (
            "배당소득세 15.0%는 어떻게 계산된 건가요?",
            (
                "일반적으로 금융소득이 연 2,000만 원 이하이면 미국 배당소득은 미국 원천징수 15%로 과세가 종결되고, 한국에 따로 신고할 필요가 없습니다. "
                "미국이 조세조약에 따라 통상 15%를 떼고, 한국의 배당소득세 15.4%(소득세 14% + 지방소득세 1.4%)는 외국납부세액공제로 상계되어 국내 추가 부담이 없기 때문입니다. "
                "다만 지방소득세 처리나 개인별 종합소득세 상황에 따라 달라질 수 있으므로, 개별 세무 처리는 증권사·국세청 안내를 기준으로 확인하세요. "
                f"한국 주식 배당은 15.4%가 그대로 원천징수되고, {K.DOMESTIC_TAX_SHORT} 금융소득이 2,000만 원을 넘으면 종합소득세 신고 대상이 되어 실효세율이 올라갑니다."
            ),
        ),
        (
            "배당 재투자(DRIP)를 끄면 결과가 어떻게 달라지나요?",
            "받은 배당이 새 주식을 사지 않고 현금으로 쌓입니다. 총자산에는 더해지지만 복리가 생기지 않아, 20년을 굴리면 재투자했을 때와 큰 차이가 납니다. 화면의 차트가 두 경우를 나란히 보여주고, '재투자 효과' 칸이 그 차이를 원화로 표시합니다.",
        ),
        (
            "환율은 결과에 어떤 영향을 주나요?",
            "환율 칸은 주가와 배당의 원화 환산, 매수 주식 수에 쓰입니다. 원화 투자금을 기준으로 하면 배당금은 '투자금 × 배당률'이라 환율이 금액 자체를 바꾸지는 않습니다. 다만 실제 입금액은 달러 배당을 원화로 바꾸는 시점의 환율이 정하므로, 원/달러가 오르면 같은 배당의 원화 값도 커집니다. 이 계산기는 오늘 환율 하나로만 환산합니다.",
        ),
        (
            "1,000만 원으로 월 10만 원 배당을 받으려면 어떻게 해야 하나요?",
            (
                f"세후 월 10만 원은 연 120만 원, 세율 {K.TAX:.1f}% 기준 세전으로는 약 {need_gross:.0f}만 원입니다. "
                f"배당률 3%대 상품(SCHD, {_y('SCHD'):.2f}%)이라면 약 {need_schd:,}만 원, 8%대 상품(JEPI, {_y('JEPI'):.2f}%)이라면 약 {need_jepi:,}만 원이 필요합니다. "
                "배당률이 높을수록 필요한 자본은 줄지만 원금 변동과 분배금 지속성 위험이 커집니다."
            ),
        ),
        (
            "ISA나 연금저축에 담으면 세금이 줄어드나요?",
            (
                "줄어듭니다. 다만 ISA와 연금저축·IRP는 국내 상장 상품만 담을 수 있어 미국 상장 ETF(SCHD·JEPI 등)를 계좌에 직접 담을 수는 없고, 같은 지수를 국내에 상장한 대체 ETF(예: TIGER·SOL·ACE 미국배당다우존스)로 담아야 합니다. "
                f"{K.DOMESTIC_TAX_SHORT} ISA·연금저축 안에서는 그 분배금에 계좌의 과세 방식(분리과세·과세이연)이 적용됩니다. "
                "중개형 ISA는 국내 과세를 만기까지 미루고 비과세 한도(일반형 200만 원)를 넘는 부분만 9.9%로 분리과세하며, 금융소득종합과세 합산에서 빠집니다. 의무가입 3년을 채우기 전에도 납입원금 범위 안에서는 중도인출할 수 있지만, 납입원금을 넘는 인출이나 3년 전 해지는 세제혜택 추징 대상입니다. 연금저축·IRP는 납입 시 세액공제와 과세이연을 주고, 연금으로 받을 때는 연 1,500만 원까지 3.3~5.5%의 연금소득세로 분리과세되고, 넘으면 16.5% 분리과세와 종합과세 중 선택합니다."
            ),
        ),
        (
            "계산 결과를 그대로 믿어도 되나요?",
            "아닙니다. 배당률만 시장에서 가져온 값이고 성장률·세율은 가정입니다. 배당이 줄거나 주가가 빠지면 결과는 달라지고, 금융소득종합과세와 양도소득세는 반영하지 않았습니다. 결과는 '이 가정이면 이 정도'를 보여주는 범위로 읽고, 비관적인 값으로 한 번 더 계산해 보세요.",
        ),
        (
            "배당 성장률 5%는 현실적인 가정인가요?",
            (
                "상품에 따라 다릅니다. 배당 ETF는 장기간 한 자릿수 후반~두 자릿수 초반의 배당 성장을 보인 적이 있지만, "
                "SCHD는 2025년 5.4%, 2026년 0.8%로 최근 둔화했습니다. 하이일드 커버드콜 상품은 거의 늘지 않습니다. "
                "20년 계획에는 3~6%가 무난하고, 10% 이상은 스트레스 테스트로만 쓰세요. 이 계산기의 프리셋은 SCHD 5%, "
                "JEPI 1.5%, VOO 5.5%, O 2.5%입니다."
            ),
        ),
        (
            "배당락일과 지급일은 어떻게 다른가요?",
            (
                "배당락일(ex-dividend date)은 그날부터 주식을 사면 이번 배당을 받지 못하는 날이고, 지급일(payment date)은 "
                "실제로 돈이 들어오는 날입니다. 배당락일에는 주가가 배당금만큼 내려 열리므로 주가가 빠진 뒤 배당을 받아도 "
                "손해가 아닙니다. 종목마다 날짜가 다르며, 계산기의 지급 주기와 배당락이 잡히는 달을 참고하세요."
            ),
        ),
        (
            "배당 재투자(DRIP)를 끄면 세금은 줄어드나요?",
            "아닙니다. 세금은 받은 배당에 붙으므로 재투자 여부와 관계없이 같습니다. DRIP를 끄면 세후 배당이 현금으로 쌓일 뿐입니다.",
        ),
    ]


def _k(ticker):
    """ticker 코드로 K.TICKERS 항목 찾기 (허브 프리셋 문구용)."""
    for item in K.TICKERS:
        if item["ticker"] == ticker:
            return item
    raise KeyError(ticker)


def _y(ticker):
    return _k(ticker)["yield"]


def hub_page():
    url_ko = f"{BASE}/ko/"
    url_en = f"{BASE}/"

    t = {
        "title": "배당금 계산기 — 미국 배당 15% 원천징수·원화 실수령액 | WebCalcHub",
        "desc": "원화 투자금으로 배당금을 계산합니다. 미국 배당 원천징수 15.0%를 뗀 월 실수령액, 배당 재투자 20년 시뮬레이션, 서학개미 인기 10종(SCHD·JEPI·QQQI·리얼티인컴) 계산기.",
        "eyebrow": "한국어 배당금 계산기",
        "h1": "배당금 계산기: 배당 재투자로 월 배당금은 얼마까지 커질까",
        "lede": "원화 투자금과 배당률만 넣으면 미국 원천징수 15.0%를 뗀 월 실수령액과 20년 뒤 배당금이 바로 나옵니다. 서학개미가 많이 찾는 10종 전용 계산기도 함께 있습니다.",
        "chips": ["원화 실수령액", "배당소득세 15.0% 기본", "배당 재투자 시뮬레이션"],
        "ticker": "배당 포트폴리오",
        "ticker_yield_label": "연 배당률",
        "yield": K.TICKERS[0]["yield"],
        "div_growth": K.TICKERS[0]["div_growth"],
        "price_growth": 5,
        "yield_hint": f"SCHD의 최근 12개월 배당률 {K.TICKERS[0]['yield']:.2f}%로 시작합니다. 원하는 배당률로 바꿔보세요.",
        "tax_anchor": "tax",
    }

    # 허브의 세금·계좌 섹션은 SCHD 수치를 예시로 쓴다 (가장 흔한 시작점).
    n = K.fill_numbers(K.TICKERS[0])
    n["ticker"] = f"배당률 {K.TICKERS[0]['yield']:.1f}% ETF"

    blocks = [
        """
        <h2 id="what">배당금 계산기가 답하는 세 가지 질문</h2>
        <p>배당 투자를 시작할 때 사람들이 실제로 궁금한 것은 세 가지입니다. 지금 얼마를 받는지, 그 돈이 매년 얼마나 커지는지, 세금을 떼면 손에 얼마가 남는지. 이 계산기는 그 셋을 한 화면에서 답합니다. 배당률 하나만 넣어도 되고, 배당 성장률과 주가 상승률까지 직접 정할 수도 있습니다.</p>
        <p>계산기는 매달 단위로 움직입니다. 이번 달에 받은 배당이 다음 달 주식을 사고, 그 주식이 다시 배당을 만듭니다. 1년 단위로 어림하면 20년 뒤에 눈에 띄게 틀어지기 때문에, 월 단위로 굴려서 표와 차트에 그대로 보여줍니다. 배당 재투자를 끄면 같은 조건에서 배당을 현금으로만 받았을 때의 결과가 나옵니다.</p>
        <p>한국 투자자에게 중요한 것은 세금과 환율입니다. 이 계산기는 미국 원천징수 15.0%를 기본값으로 두고 결과를 모두 원화로 보여줍니다. 한국 주식 배당은 15.4%로 바꿔 계산할 수 있고, 국내 상장 미국 배당 ETF의 세금은 아래 '배당소득세' 절에서 다룹니다. 환율 칸은 미국 종목의 주가와 배당을 원화로 환산할 때 쓰이고, 종목별 페이지에서는 1,000만 원·1억 원을 넣었을 때의 세후 실수령액까지 바로 확인할 수 있습니다. 미국 배당은 달러로 들어오지만 생활비는 원화로 쓰기 때문에, 두 숫자를 함께 봐야 실제 감이 잡힙니다.</p>
        """,
        K.section_tax(n, full=True),
        K.section_account(n, table_pos="below", full=True),
        f"""
        <h2 id="compare">서학개미 인기 10종, 숫자로 비교</h2>
        <p>배당률만 보면 QQQI와 SPYI가 압도적입니다. 하지만 배당률이 높은 상품은 그만큼 원금 변동이 크고 분배금의 성격도 다릅니다. 아래 표는 1,000만 원과 1억 원을 넣었을 때 세후 월 실수령액을 같은 기준으로 계산한 것입니다. 환율은 {K.FX:,}원, 세율은 {K.TAX:.1f}%를 적용했습니다.</p>
        {{table}}
        <p>표를 읽는 방법은 간단합니다. SCHD·VIG·VOO·KO는 배당률이 낮은 대신 배당이 매년 늘고 주가도 함께 오르는 구조입니다. JEPI·JEPQ·SPYI·QQQI는 옵션 프리미엄으로 당장의 현금흐름을 만들지만 원금 성장은 느립니다. O와 MAIN은 월배당이 꾸준하고, MAIN은 추가배당이 붙습니다. 어느 쪽이 나은지는 '지금 쓸 돈'이 필요한지 '20년 뒤 큰돈'이 필요한지로 갈립니다.</p>
        """,
        f"""
        <h2 id="how">계산기가 쓰는 가정</h2>
        <p>배당률은 각 상품의 최근 12개월 배당을 현재 주가로 나눈 값입니다. 배당 성장률과 주가 상승률은 과거 기록과 구조를 보고 고른 가정이고, 화면에서 자유롭게 바꿀 수 있습니다. 세율은 15.0% 단일 값이며 금융소득종합과세(연 2,000만 원 초과)는 반영하지 않습니다.</p>
        <p>환율은 {K.FX_SOURCE}을 기본값으로 넣었습니다. 계산기 위쪽 환율 칸에서 오늘 환율로 바꾸면 1,000만 원·1억 원 카드와 주가 환산이 즉시 다시 계산됩니다.</p>
        """,
        K.deep_section(n, K.HUB_DEEP, K.TICKERS[0]["yield"], K.TAX, K.TICKERS[0]["div_growth"]),
        K.section_limits(n, full=True),
    ]

    # 비교 표
    rows = []
    for tt in K.TICKERS:
        nn = K.fill_numbers(tt)
        rows.append(
            f"<tr><td><a href=\"{tt['slug']}\">{tt['ticker']}</a></td><td>{tt['name_ko']}</td><td>{nn['yield']}</td><td>{nn['freq']}</td><td>{nn['monthly10']}</td><td>{nn['monthly100']}</td></tr>"
        )
    table = (
        '<div class="table-scroll" id="compare-table"><table class="data-table">'
        "<thead><tr><th scope=\"col\">티커</th><th scope=\"col\">상품</th><th scope=\"col\">배당률</th><th scope=\"col\">주기</th><th scope=\"col\">1,000만 원 월 세후</th><th scope=\"col\">1억 원 월 세후</th></tr></thead>"
        "<tbody>" + "".join(rows) + "</tbody></table></div>"
    )
    blocks = [b.replace("{table}", table) for b in blocks]

    faq = hub_faq()
    page = {
        "title": t["title"],
        "desc": t["desc"],
        "ld": ld_graph(
            "배당금 계산기",
            url_ko,
            t["desc"],
            faq,
            [("배당금 계산기", url_ko)],
        ),
    }

    faq_lis = "\n".join(
        f"""        <details{' open' if i == 0 else ''}>
          <summary>{q}</summary>
          <div class="a"><p>{a}</p></div>
        </details>"""
        for i, (q, a) in enumerate(faq)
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
            ("schd", "SCHD", f"{_y('SCHD'):.2f}% 배당률 · 성장 {_k('SCHD')['div_growth']:g}%"),
            ("jepi", "JEPI", f"{_y('JEPI'):.2f}% 배당률 · 월배당"),
            ("voo", "VOO", f"{_y('VOO'):.2f}% 배당률 · S&amp;P500"),
            ("o", "O · 리얼티인컴", f"{_y('O'):.2f}% 배당률 · 월배당"),
        ]
    )

    hub_inputs = inputs(t).replace(
        """        <div class="card-pad">
          <div class="field-row">""",
        """        <div class="card-pad">
          <p class="field-label" id="presets-label">빠른 선택 <span class="tag">참고용</span></p>
          <div class="presets" role="group" aria-labelledby="presets-label">""" + preset_buttons + """
          </div>
          <p class="hint" style="margin:-8px 0 18px">실제 배당률을 불러온 프리셋입니다. 선택 후에도 모든 값을 직접 바꿀 수 있습니다.</p>

          <div class="field-row">""",
    )
    hub_inputs = hub_inputs.replace(
        """        <div class="card-head">
          <h2 id="inputs-title">내 투자 계획</h2>""",
        """        <div class="card-head">
          <h2 id="inputs-title">내 배당 계획</h2>""",
    )

    cfg = {
        "ticker": "배당 포트폴리오",
        "key": "hub",
        "slug": "",
        "yieldPct": K.TICKERS[0]["yield"],
        "divGrowthPct": K.TICKERS[0]["div_growth"],
        "priceGrowthPct": K.TICKERS[0]["price_growth"],
        "taxPct": K.TAX,
        "price": 0,
        "perShare": 0,
        "paymentsPerYear": 4,
        "fx": K.FX,
    }

    body = (
        hero(t)
        + '\n  <div class="container" id="calculator">'
        + hub_inputs
        + results()
        + chart_and_table()
        + article(blocks)
        + faq_block(faq_html)
        + ticker_grid(None)
        + "\n  </div>\n</main>\n"
        + footer()
        + scripts(cfg)
    )
    html = head(page, "", url_ko, url_en, ja_url_for("")) + body.replace("S&P", "S&amp;P")
    values, rows = P.ko_values(calc_cfg(t))
    return P.apply(html, values, rows), n


# ---------------------------------------------------------------------------
# 영문 페이지 패치 (hreflang + 언어 전환)
# ---------------------------------------------------------------------------

def patch_english():
    pairs = [("index.html", "", "ko/index.html")] + [
        (f"{t['slug']}.html", t["slug"], f"ko/{t['slug']}.html") for t in K.TICKERS
    ]
    for page, slug, _ in pairs:
        path = ROOT / page
        html = path.read_text(encoding="utf-8")
        en_url = f"{BASE}/{slug}"
        ko_url = f"{BASE}/ko/{slug}" if slug else f"{BASE}/ko/"
        changed = False

        if 'hreflang="ko"' not in html:
            block = (
                f'<link rel="alternate" hreflang="en" href="{en_url}">\n'
                f'<link rel="alternate" hreflang="ko" href="{ko_url}">\n'
                f'<link rel="alternate" hreflang="x-default" href="{en_url}">\n'
            )
            html, count = re.subn(
                r'(<link rel="canonical" href="[^"]+">\n)', r"\1" + block.replace("\\", "\\\\"), html, count=1
            )
            if count:
                changed = True
            else:
                raise SystemExit(f"canonical not found in {page}")

        if 'class="lang-switch"' not in html:
            switch = (
                '    <div class="lang-switch" aria-label="Language">\n'
                '      <span class="on" lang="en">EN</span>\n'
                f'      <a href="/ko/{slug}" hreflang="ko" lang="ko">한국어</a>\n'
                '    </div>\n'
            )
            html, count = re.subn(r'(\n    <button class="nav-toggle")', "\n" + switch + r"\1", html, count=1)
            if count:
                changed = True
            else:
                raise SystemExit(f"nav-toggle not found in {page}")

        if changed:
            path.write_text(html, encoding="utf-8")
        print(f"  patched {page}")


# ---------------------------------------------------------------------------
# sitemap
# ---------------------------------------------------------------------------

def update_sitemap():
    path = ROOT / "sitemap.xml"
    xml = path.read_text(encoding="utf-8")

    # 영문 11개 페이지 lastmod 갱신
    for slug in [""] + [t["slug"] for t in K.TICKERS]:
        loc = f"{BASE}/{slug}"
        pattern = re.compile(
            r"(<loc>" + re.escape(loc) + r"</loc>\s*<lastmod>)([^<]+)(</lastmod>)"
        )
        xml = pattern.sub(r"\g<1>" + K.FX_DATE + r"\g<3>", xml)

    if "/ko/" not in xml:
        entries = []
        entries.append(
            f"""  <url>
    <loc>{BASE}/ko/</loc>
    <lastmod>{K.FX_DATE}</lastmod>
    <changefreq>weekly</changefreq>
    <priority>1.0</priority>
  </url>"""
        )
        for t in K.TICKERS:
            prio = "0.9" if t["ticker"] in ("SCHD", "JEPI", "QQQI", "O") else "0.8"
            entries.append(
                f"""  <url>
    <loc>{BASE}/ko/{t['slug']}</loc>
    <lastmod>{K.FX_DATE}</lastmod>
    <changefreq>monthly</changefreq>
    <priority>{prio}</priority>
  </url>"""
            )
        xml = xml.replace("</urlset>", "\n".join(entries) + "\n</urlset>")

    path.write_text(xml, encoding="utf-8")
    urls = len(re.findall(r"<loc>", xml))
    print(f"  sitemap.xml → {urls} URLs")


# ---------------------------------------------------------------------------
# main
# ---------------------------------------------------------------------------

def main():
    KO.mkdir(exist_ok=True)

    print("building /ko/ pages")
    hub, _ = hub_page()
    (KO / "index.html").write_text(hub, encoding="utf-8")
    print("  ko/index.html")

    for t in K.TICKERS:
        html, n = ticker_page(t)
        (KO / f"{t['slug']}.html").write_text(html, encoding="utf-8")
        words = len(re.sub(r"<[^>]+>", " ", html).split())
        print(f"  ko/{t['slug']}.html  ({words} tokens)")

    print("patching English pages")
    patch_english()

    print("updating sitemap")
    update_sitemap()


if __name__ == "__main__":
    main()
