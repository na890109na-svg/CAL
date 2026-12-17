# DiviCalc — free dividend & investment calculators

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
that date on every page. When refreshing, update the page's
`window.DIVICALC_PAGE` numbers, the snapshot strip, the assumptions table and
the FAQ answers that quote a dollar figure, then re-check `sitemap.xml`.

## Tests

`tests/check_tickers.py` loads every per-ticker page in headless Chromium and
checks the console, the $10,000 payout arithmetic, the DRIP chart and the 20-card
ticker grid: `python3 tests/check_tickers.py` (needs Playwright). The formula
test suite and the link/SEO checker used during development are kept outside this
repository so the deployment stays a pure static bundle.

## Before going live

1. Custom domain is live: `https://webcalchub.com` (Cloudflare Registrar, connected to this
   Pages project). Canonicals, `og:url`/`og:image`, JSON-LD `@id`/`url`, `sitemap.xml` and
   `robots.txt` all point at it. If the domain ever changes, replace `https://webcalchub.com`
   in the seven HTML files, in `sitemap.xml`, and in `robots.txt`.
2. Paste the AdSense script tag in each page's `<head>` and replace the
   `<div class="ad-slot">` placeholders with real ad units once the account is approved.
3. Submit `sitemap.xml` in Google Search Console after the first deploy.
