# WebCalcHub — free dividend & investment calculators

Static site (plain HTML / CSS / vanilla JS). No build step, no framework, no dependencies.
Deploy target: Cloudflare Pages with **no build command** and an empty output directory
(the repository root is the site root).

## Pages

| File | Purpose |
| --- | --- |
| `index.html` | Dividend Snowball & SCHD calculator (main hub) |
| `monthly-dividend-goal.html` | Monthly dividend goal / required capital |
| `stock-average-calculator.html` | Stock average down / cost basis |
| `yield-on-cost.html` | Yield on cost (YoC) |
| `schd-dividend-calculator.html` | SCHD — per-ticker calculator (also: `dgro-`, `hdv-`, `voo-`, `spyi-`, `qqqi-`, `main-`, `arcc-`, `abbv-`, `pep-`, `mo-`, `jepi-`, `jepq-`, `vym-`, `vig-`, `realty-income-`, `ko-`, `qyld-`, `spyd-`, `divo-`) |
| `about.html` | About, formulas, disclaimer |
| `privacy.html` | Privacy & cookie policy (AdSense-ready) |
| `contact.html` | Contact |
| `404.html` | Not-found page |
| `ko/index.html` | Korean hub (`/ko/`) — 배당금 계산기 in 원, presets, 10-ticker comparison |
| `ko/*.html` | Korean per-ticker calculators (10 stocks, 1:1 with the English slugs) |
| `ko/about.html` · `privacy` · `terms` · `disclaimer` · `contact` | Korean site-information pages (translated from the English trust pages) |
| `ja/index.html` | Japanese hub (`/ja/`) — 配当金計算ツール in 円, 新NISA presets, 10-ticker comparison |
| `ja/*.html` | Japanese per-ticker calculators (10 stocks, 1:1 with the English slugs) |
| `ja/about.html` · `privacy` · `terms` · `disclaimer` · `contact` | Japanese site-information pages (translated from the English trust pages) |
| `terms.html` | Terms of use (with a Japanese summary) |
| `disclaimer.html` | Investment disclaimer (with a Japanese summary) |
| `sitemap.xml`, `robots.txt` | SEO |

## Structure

```
/
├── index.html
├── monthly-dividend-goal.html
├── stock-average-calculator.html
├── yield-on-cost.html
├── about.html
├── privacy.html
├── contact.html
├── 404.html
├── sitemap.xml
├── robots.txt
├── assets/
│   ├── css/style.css
│   ├── fonts/InterVariable.woff2  ← self-hosted Inter (OFL)
│   ├── js/divicalc-core.js   ← all math (pure functions)
│   ├── js/charts.js          ← inline SVG charts, no CDN
│   ├── js/ui.js              ← nav, sliders, local input memory
│   ├── js/page-*.js          ← one controller per calculator
│   ├── js/page-ticker.js     ← shared controller for the 20 ticker pages
│   └── img/favicon.svg, og-cover.png
└── README.md
```

## Ticker pages

Twenty per-ticker pages (`schd-`, `dgro-`, `hdv-`, `voo-`, `spyi-`, `qqqi-`,
`main-`, `arcc-`, `abbv-`, `pep-`, `mo-`, `jepi-`, `jepq-`, `vym-`, `vig-`,
`realty-income-`, `ko-`, `qyld-`, `spyd-`, `divo-` + `-dividend-calculator`)
share one markup template and `assets/js/page-ticker.js`. Each page sets its
own preset in an inline `window.DIVICALC_PAGE` block — trailing yield,
distribution per share, share price, payout frequency, dividend growth, price
growth and tax rate — and the shared snowball model in `divicalc-core.js`
produces every figure, including the prose examples.

Trailing yields/distributions were read from stockanalysis.com (S&P Global
Market Intelligence data) and the issuers' pages on 2026-12-15 (first ten
tickers) and 2026-12-16/17 (the ten added on 2026-12-17), and are quoted with
that date on every page. Rather than editing those figures by hand, run the two
scripts that keep the English HTML in step with the daily data file:

```
python3 tools/sync_presets_en.py     # preset, snapshot, ticker cards and the prose
                                     # numbers that quote them ← market-data.json
python3 tools/prerender_en.py        # fills the result panel, $10,000 card and
                                     # the 20-row year table with what the page
                                     # controller renders on first load
```

`tools/prerender_en.js` (Node, run by the Python wrapper) requires
`assets/js/divicalc-core.js` — the same model the browser runs — and copies the
string assembly from `page-ticker.js`, `page-snowball.js`, `page-goal.js`,
`page-average.js` and `page-yoc.js`. It reads the inputs out of each HTML file,
so the baked answer is what a visitor with JavaScript off or a crawler actually
receives. `tests/e2e_en.py` compares all 24 pages' static values against the
browser rendering with `market-data.json` blocked and fails on any drift.

## Korean pages (`/ko/`)

Sixteen Korean pages: a hub at `/ko/`, ten ticker calculators
(`schd-`, `jepi-`, `jepq-`, `realty-income-`, `voo-`, `spyi-`, `qqqi-`, `main-`,
`vig-`, `ko-`) that mirror the English slugs one-for-one, and five
site-information pages (`about`, `privacy`, `terms`, `disclaimer`, `contact`).
Each page carries `hreflang="en"` / `hreflang="ko"` / `ja` / `x-default` and an
`EN | 한국어 | 日本語` switch in the header; the footer's 사이트 정보 column links
the Korean pages to the Korean trust pages.

They are **generated**, not hand-written:

```
python3 tools/build_ko.py            # writes ko/index.html + ko/<slug>.html, patches the
                                     # English pages' hreflang/switch, refreshes sitemap.xml
python3 tools/build_trust_pages.py   # writes the ko/ · ja/ trust pages (body text in
                                     # trust_ko.py · trust_ja.py) and adds sitemap URLs
```

- `tools/ko_content.py` — per-ticker facts (price, trailing payout, yield,
  payout schedule), the Korean article text and FAQ. Numbers in the prose are
  computed from these fields, so the article and the calculator cannot drift.
- `assets/js/ko-core.js` — 원 formatting (1,234,567원, 억/만원), the 원/달러 rate
  (default 1,345원 = 2026-12-17 Seoul close 1,344.80), and the 1,000만 원 /
  1억 원 payout math.
- `assets/js/ko-calc.js` — one controller for the hub and the ticker pages.
  Tax preset is 15.0%: US withholding on a US-listed dividend, with the Korean
  15.4% (14% + 1.4% local) fully offset by the foreign tax credit, so nothing
  more is withheld or filed below the 2,000만 원 financial-income threshold.
  Domestic-listed US-dividend ETFs have US tax withheld at fund level first, and
  from 2025 part of that foreign tax paid is credited when the broker withholds
  tax on distributions (actual burden varies by product, account and individual).
  Korean stocks keep 15.4% — editable to 0% or 15.4%.
- `tools/prerender.py` — fills the result card, the payout cards and the 20-row
yearly table with the numbers the default inputs produce, so the HTML a crawler
receives is a filled calculator rather than `0원`. It ports `snowball()` and the
ko/ja formatters; `tests/e2e_ko.py` (and `e2e_ja.py`) compare the baked values
against what the same page renders in the browser with `market-data.json`
blocked, and fail if the two ever drift.
- `assets/css/ko.css` — Korean typography (Pretendard/Apple SD Gothic Neo/
  Malgun Gothic fallback, `word-break: keep-all`) plus the payout cards.

When refreshing a ticker, change the numbers in `tools/ko_content.py` and any
sentence that quotes a figure, then re-run the build. The FX preset lives in
`ko_content.py` (`FX`) and `assets/js/ko-core.js` (`FX_DEFAULT`) — update both.

## Japanese pages (`/ja/`)

Sixteen Japanese pages: a hub at `/ja/`, ten ticker calculators (`vym-`,
`hdv-`, `spyd-`, `schd-`, `jepi-`, `jepq-`, `voo-`, `realty-income-`, `ko-`,
`main-`) and five site-information pages (`about`, `privacy`, `terms`,
`disclaimer`, `contact`). Each page carries `hreflang="ja"` / `en` / `ko` /
`x-default` and an `EN | 한국어 | 日本語` switch in the header; the footer's
サイト情報 column links to the Japanese trust pages.

```
python3 tools/build_ja.py            # writes ja/index.html + ja/<slug>.html, patches the
                                     # English/Korean pages, refreshes sitemap.xml
python3 tools/build_trust_pages.py   # writes the ko/ · ja/ trust pages and their sitemap URLs
```

- `tools/ja_content.py` — per-ticker Japanese copy, growth assumptions and FAQ.
  **Prices, trailing distributions and the USD/JPY rate are not in this file:**
  the build reads `assets/data/market-data.json` (`usdjpy`) and computes every
  yen figure from it, so a rebuild picks up the latest close.
- `assets/js/ja-core.js` — 円 formatting (1,234,567円, 万円/億円), the ドル円 rate,
  and the 100万円 / 1,000万円 payout math.
- `assets/js/ja-calc.js` — one controller for the hub and the ticker pages, with
  the three Japanese tax presets: 新NISA (10% US only) / 特定口座 (28.284% =
  10% + 20.315% × 0.9) / 税引前 (0%).
- `assets/css/ja.css` — Japanese typography (Hiragino/Noto Sans JP/Yu Gothic
  fallback) plus the payout cards and the tax-preset selector.

`usdjpy` and `jpyAsOf` are written by `tools/update_market_data.py` alongside
`usdkrw`, so the daily refresh keeps all three language versions current.
Rebuild the pages (`build_ja.py` / `build_ko.py`) after a data change if you
want the article prose to quote the new figures as well. Run `build_ko.py`
before `build_ja.py`: the Japanese build is the one that adds the 日本語 switch
to the English pages, while the Korean build emits its own `hreflang="ja"` link
and switch entry when `ja/<slug>.html` exists.

## Deep-guide sections (en · ko · ja)

Ten English pages carry a reusable in-depth block inside the article, wrapped in
`<!-- deep-guide:start -->` … `<!-- deep-guide:end -->` and rebuilt from
`assets/data/market-data.json` by `tools/deep_guides_en.py` (run inside
`sync_html_from_market_data.py`, after the preset sync and before the prerender):

- `/` (hub), `schd-`, `jepi-`, `voo-`, `ko-`, `qyld-`, `dgro-`,
  `realty-income-dividend-calculator.html`, `yield-on-cost.html`,
  `stock-average-calculator.html` — scenario comparison tables (`#plans`), common
  mistakes (`#mistakes`), internal guide links (`#next`), 2–3 extra FAQ items.
- The scenario tables come from `prerender.simulate_snowball()` (the Python port
  of `divicalc-core.js`) with the share price held flat, so only dividend growth,
  DRIP and the starting position move the after-tax income figures.
- The script also rebuilds the visible FAQ list and the `FAQPage` JSON-LD from the
  same visible items, so the two always match (it repaired three older pages —
  HDV, SPYI, VYM — whose schema text had drifted). `tests/check_faq_schema.py`
  checks that parity on every page of all three languages.

The Korean and Japanese equivalents live in `tools/ko_content.py`
(`deep` entries on the SCHD and JEPI tickers + `HUB_DEEP`) and
`tools/ja_content.py` (`deep` on VYM and SCHD + `HUB_DEEP`), rendered by
`deep_section()` inside `build_ko.py` / `build_ja.py`. Their numbers are
computed on every build from the live market data, and the extra FAQ goes through
the same `section_faq()` list that feeds the JSON-LD.

## Tests

`tests/check_tickers.py` loads every per-ticker page in headless Chromium and
checks the console, the $10,000 payout arithmetic, the DRIP chart and the 20-card
ticker grid: `python3 tests/check_tickers.py` (needs Playwright).

Korean pages have their own pair: `python3 tests/check_ko.py` (static — hreflang
pairs, JSON-LD, FAQ count, duplicate ids, broken links, 600+ words of prose,
61-URL sitemap, and the ko/ trust pages) and `python3 tests/e2e_ko.py` (headless Chromium — every
calculator, the 원 payout cards, tax/FX/DRIP inputs, hub presets, mobile width,
zero console errors).

English pages: `python3 tests/e2e_en.py` (headless Chromium — the result
panel, $10,000 card and year table are filled on all 24 pages; every static
value equals the browser rendering with `market-data.json` blocked; every
preset equals `market-data.json`; the brand is `WebCalcHub` everywhere; HDV is
quarterly; zero console errors).

Japanese pages: `python3 tests/check_ja.py` (static — hreflang quad, JSON-LD in
Japanese, tax explainer present, 1,200+ characters of prose, 61-URL sitemap, the
ja/ trust pages, and that the English/Korean counterparts link back) and
`python3 tests/e2e_ja.py`
(headless Chromium — 円 results, 100万円/1,000万円 cards against the Python model,
the three tax presets, USD/JPY from `market-data.json`, DRIP, money inputs,
mobile width, zero console errors). The formula
test suite and the link/SEO checker used during development are kept outside this
repository so the deployment stays a pure static bundle.

FAQ schema parity: `python3 tests/check_faq_schema.py` — visible `<details>` FAQ
and `FAQPage` JSON-LD must match on every page (en · ko · ja).

## Daily sync — one file, three languages

`assets/data/market-data.json` is the single source for every number on the site.

```
python3 tools/sync_html_from_market_data.py            # rebuild + sync (idempotent)
python3 tools/sync_html_from_market_data.py --check    # exit 1 when any page is out of sync
python3 tests/check_static_sync.py                     # verify every baked-in number/date
```

`sync_html_from_market_data.py` rebuilds /ko/ (`build_ko.py`, whose `ko_content.py`
now reads market-data.json for price, payout, yield, FX and 기준일) and /ja/
(`build_ja.py`), syncs the English ticker presets (`sync_presets_en.py`) plus
cross-ticker yields in prose/related cards, $10,000 derived amounts, the English
hub presets and dates, rebuilds the English deep-guide blocks and FAQ schema
(`deep_guides_en.py`), re-runs the English prerender (`prerender_en.py`), and keeps
the JS fallbacks (`ko-core.js`, `ja-core.js`, `page-snowball.js`) in step. Run it
right after `tools/update_market_data.py`; running it twice changes nothing the
second time. The 07:10 scheduled refresh chains both.

## Before going live

1. Custom domain is live: `https://webcalchub.com` (Cloudflare Registrar, connected to this
   Pages project). Canonicals, `og:url`/`og:image`, JSON-LD `@id`/`url`, `sitemap.xml` and
   `robots.txt` all point at it. If the domain ever changes, replace `https://webcalchub.com`
   in the seven HTML files, in `sitemap.xml`, and in `robots.txt`.
2. The AdSense script tag is already in every page's `<head>`. When the account
   is approved, drop real ad units into the `<!-- AdSense placement -->` comment
   in the article area — the empty `ad-slot` placeholders were removed because a
   blank "Advertisement" box is a thin-content signal.
3. Submit `sitemap.xml` in Google Search Console after the first deploy
   (61 URLs: 29 English + 16 Korean + 16 Japanese).
