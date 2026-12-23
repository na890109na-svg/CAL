#!/usr/bin/env node
/* ==========================================================================
   WebCalcHub — English static prerender.

   The English pages ship an empty result panel (out-final = $0, out-quick = —,
   <tbody id="year-body"></tbody>) and let assets/js/*.js fill it at load. A
   crawler, a social-card scraper or a visitor with JavaScript off therefore
   sees a calculator with no answer. This script runs the same model and the
   same string assembly the page controllers use and writes the answer into
   the HTML ahead of time.

   Usage (from the repository root):
     node tools/prerender_en.js            # writes /tmp/prerender-en.json
     node tools/prerender_en.js out.json

   The JSON it writes is { "<file>": { "<element id>": "<innerHTML>" } } and
   tools/prerender_en.py injects it. Nothing here touches the DOM: the model
   comes from assets/js/divicalc-core.js (the file the pages load), and the
   strings below are copied from the controllers one by one, so a page whose
   markup changes shows up as a mismatch in tests/e2e_en.py rather than as a
   silently wrong number.

   Inputs are read from the HTML itself (the value="" attributes the browser
   would read), so the prerendered panel is exactly what the page renders on
   first load with no saved state.
   ========================================================================== */
"use strict";

const fs = require("fs");
const path = require("path");

const ROOT = path.resolve(__dirname, "..");
const C = require(path.join(ROOT, "assets", "js", "divicalc-core.js"));

/* ------------------------------------------------------------------ helpers */

function read(file) {
  return fs.readFileSync(path.join(ROOT, file), "utf8");
}

function attr(html, id, name) {
  const m = html.match(new RegExp('id="' + id + '"[^>]*\\b' + name + '="([^"]*)"'));
  return m ? m[1] : null;
}

function inputValue(html, id, fallback) {
  const raw = attr(html, id, "value");
  return C.inputNumber(raw, fallback, -Infinity, Infinity);
}

function checked(html, id, fallback) {
  const tag = html.match(new RegExp('<input[^>]*id="' + id + '"[^>]*>'));
  if (!tag) return fallback;
  if (/\bchecked\b/.test(tag[0])) return true;
  return fallback;
}

function pagePreset(html) {
  const m = html.match(/window\.DIVICALC_PAGE\s*=\s*(\{[\s\S]*?\});/);
  if (!m) return null;
  try {
    return JSON.parse(m[1]);
  } catch (e) {
    throw new Error("DIVICALC_PAGE is not valid JSON: " + e.message);
  }
}

function tableRows(rows, label) {
  return rows
    .map(function (r, i) {
      const isLast = i === rows.length - 1;
      return (
        "<tr" + (isLast ? ' class="hl"' : "") + ">" +
        "<td>" + label + r.year + "</td>" +
        "<td>" + C.fmtMoney(r.contributions) + "</td>" +
        "<td>" + C.fmtMoney(r.totalValue) + "</td>" +
        "<td>" + C.fmtMoney(r.dividendsNet) + "</td>" +
        "<td>" + C.fmtMoney(r.cumDividendsNet) + "</td>" +
        "<td>" + C.fmtMoney(r.monthlyDividendNet) + "</td>" +
        "</tr>"
      );
    })
    .join("");
}

/* ------------------------------------------------- single-ticker calculator */
/* assets/js/page-ticker.js — render(), renderPayout(), renderTable(), fillExample() */

function tickerPanel(html) {
  const P = pagePreset(html);
  if (!P) return null;

  const TICKER = P.ticker || "ETF";
  const PAYMENTS = Math.max(1, P.paymentsPerYear || 4);
  const PRICE = P.price > 0 ? P.price : 100;
  const PER_SHARE = P.perShare > 0 ? P.perShare : (PRICE * (P.yieldPct || 0)) / 100;
  const FREQ_LABEL = P.frequency || (PAYMENTS === 12 ? "Monthly" : PAYMENTS === 4 ? "Quarterly" : "Annual");

  const DEFAULTS = {
    initial: P.initial === undefined ? 10000 : P.initial,
    monthly: P.monthly === undefined ? 500 : P.monthly,
    yieldPct: P.yieldPct,
    divGrowthPct: P.divGrowthPct,
    priceGrowthPct: P.priceGrowthPct,
    taxPct: P.taxPct === undefined ? 15 : P.taxPct,
    years: P.years === undefined ? 20 : P.years,
    drip: true
  };

  const values = {
    initial: inputValue(html, "in-initial", DEFAULTS.initial),
    monthly: inputValue(html, "in-monthly", DEFAULTS.monthly),
    yieldPct: inputValue(html, "in-yield", DEFAULTS.yieldPct),
    divGrowthPct: inputValue(html, "in-divgrowth", DEFAULTS.divGrowthPct),
    priceGrowthPct: inputValue(html, "in-pricegrowth", DEFAULTS.priceGrowthPct),
    taxPct: inputValue(html, "in-tax", DEFAULTS.taxPct),
    years: inputValue(html, "in-years", DEFAULTS.years),
    drip: checked(html, "in-drip", DEFAULTS.drip)
  };

  const out = {};
  const result = C.snowball(values);
  const years = result.input.years;
  const active = result.active;

  out["out-final-label"] = "Projected value in " + years + (years === 1 ? " year" : " years");
  out["out-final"] = C.fmtMoney(active.finalValue);
  const priceGain = active.finalValue - active.totalContributions - active.totalDividendsNet;
  out["out-final-sub"] =
    C.fmtMoney(active.totalContributions) + " contributed + " +
    C.fmtMoney(active.totalDividendsNet) + " after-tax dividends " +
    (result.input.drip ? "reinvested" : "held as cash") +
    (priceGain >= -0.5 ? " + " : " − ") + C.fmtMoney(Math.abs(priceGain)) +
    (priceGain >= -0.5 ? " price growth" : " price decline");

  out["out-contrib"] = C.fmtMoney(active.totalContributions);
  out["out-divs"] = C.fmtMoney(active.totalDividendsNet);
  out["out-divs-note"] =
    "after " + C.fmtNumber(result.input.taxPct, 0) + "% tax · gross " + C.fmtMoney(active.totalDividendsGross);

  out["out-monthly"] = C.fmtMoney(active.finalYearMonthlyNet);
  out["out-annual-note"] =
    "annual: " + C.fmtMoney(active.finalYearDividendsNet) + " · " + C.fmtPct(active.finalNetYieldPct, 2) + " of value (after tax)";

  out["out-drip-gain"] = C.fmtMoney(result.dripOn.finalValue - result.dripOff.finalValue);

  const firstMonthly = result.active.rows.length ? result.active.rows[0].monthlyDividendNet : 0;
  const lastMonthly = active.finalYearMonthlyNet;
  const multiple = firstMonthly > 0 ? lastMonthly / firstMonthly : 0;
  out["out-quick"] =
    multiple >= 1.05
      ? "Monthly income rises from " + C.fmtMoney(firstMonthly) + " to " + C.fmtMoney(lastMonthly) +
        " — about " + C.fmtNumber(multiple, 1) + "× across " + years + " years" +
        (result.input.drip ? ", with every dividend reinvested." : ", with dividends taken as cash.")
      : "Income stays near " + C.fmtMoney(lastMonthly) + " a month — raise the yield, growth or horizon to build a snowball.";

  out["drip-note"] = result.input.drip
    ? "On: dividends buy more shares every month"
    : "Off: dividends collect as cash and do not compound";

  /* today's payout math — $10,000 at the preset price */
  const shares = PRICE > 0 ? 10000 / PRICE : 0;
  const gross = shares * PER_SHARE;
  const tax = Math.max(0, Math.min(90, values.taxPct)) / 100;
  const net = gross * (1 - tax);
  const grossPerPayment = gross / PAYMENTS;
  const netPerPayment = net / PAYMENTS;
  const yieldPct = PRICE > 0 ? (PER_SHARE / PRICE) * 100 : 0;

  out["t-price"] = C.fmtMoney(PRICE, 2);
  out["t-shares"] = C.fmtNumber(shares, 1);
  out["t-income"] = C.fmtMoney(gross);
  out["t-income-note"] = C.fmtPct(yieldPct, 2) + " of $10,000 · before tax";
  out["t-payout"] = C.fmtMoney(grossPerPayment, 2);
  out["t-payout-note"] =
    "=" + C.fmtMoney(netPerPayment, 2) + " after " + C.fmtNumber(values.taxPct, 0) + "% tax · " +
    C.fmtNumber(PAYMENTS, 0) + "× a year";
  out["t-annual"] = C.fmtMoney(net);
  out["t-annual-note"] = "after " + C.fmtNumber(values.taxPct, 0) + "% tax, before reinvestment";
  out["t-frequency"] = FREQ_LABEL;
  out["t-frequency-note"] = "trailing 12 months: " + C.fmtMoney(PER_SHARE, 2) + " per share";

  out["table-sub"] = result.input.drip ? "DRIP on" : "DRIP off · dividends kept as cash";
  out["table-ticker"] = TICKER;
  out["year-body"] = tableRows(active.rows, "Year ") ||
    '<tr><td colspan="6">Enter a horizon of at least one year.</td></tr>';

  /* worked example — always the preset, not the visitor's inputs */
  const ex = C.snowball(DEFAULTS);
  out["ex-final"] = C.fmtMoney(ex.dripOn.finalValue);
  out["ex-divs"] = C.fmtMoney(ex.dripOn.totalDividendsNet);
  out["ex-monthly"] = C.fmtMoney(ex.dripOn.finalYearMonthlyNet);
  out["ex-monthly-1"] = ex.dripOn.rows.length ? C.fmtMoney(ex.dripOn.rows[0].monthlyDividendNet) : "—";
  out["ex-nodrip"] = C.fmtMoney(ex.dripOff.finalValue);
  out["ex-contrib"] = C.fmtMoney(ex.dripOn.totalContributions);

  return out;
}

/* ------------------------------------------------------- hub (index.html) */
/* assets/js/page-snowball.js — DEFAULTS are the defaults written in the markup */

function snowballPanel(html) {
  const DEFAULTS = {
    initial: 10000,
    monthly: 500,
    yieldPct: 3.5,
    divGrowthPct: 10,
    priceGrowthPct: 6,
    years: 20,
    taxPct: 15,
    drip: true
  };

  const values = {
    initial: inputValue(html, "in-initial", DEFAULTS.initial),
    monthly: inputValue(html, "in-monthly", DEFAULTS.monthly),
    yieldPct: inputValue(html, "in-yield", DEFAULTS.yieldPct),
    divGrowthPct: inputValue(html, "in-divgrowth", DEFAULTS.divGrowthPct),
    priceGrowthPct: inputValue(html, "in-pricegrowth", DEFAULTS.priceGrowthPct),
    taxPct: inputValue(html, "in-tax", DEFAULTS.taxPct),
    years: inputValue(html, "in-years", DEFAULTS.years),
    drip: checked(html, "in-drip", DEFAULTS.drip)
  };

  const out = {};
  const result = C.snowball(values);
  const years = result.input.years;
  const active = result.active;

  out["out-final-label"] = "Projected value in " + years + (years === 1 ? " year" : " years");
  out["out-final"] = C.fmtMoney(active.finalValue);
  const priceGain = active.finalValue - active.totalContributions - active.totalDividendsNet;
  out["out-final-sub"] =
    C.fmtMoney(active.totalContributions) + " contributed + " +
    C.fmtMoney(active.totalDividendsNet) + " after-tax dividends " +
    (result.input.drip ? "reinvested" : "held as cash") +
    (priceGain >= -0.5 ? " + " : " − ") + C.fmtMoney(Math.abs(priceGain)) +
    (priceGain >= -0.5 ? " price growth" : " price decline");
  out["out-contrib"] = C.fmtMoney(active.totalContributions);
  out["out-divs"] = C.fmtMoney(active.totalDividendsNet);
  out["out-divs-note"] =
    "after " + C.fmtNumber(result.input.taxPct, 0) + "% tax · gross " + C.fmtMoney(active.totalDividendsGross);
  out["out-monthly"] = C.fmtMoney(active.finalYearMonthlyNet);
  out["out-annual-note"] =
    "annual: " + C.fmtMoney(active.finalYearDividendsNet) + " · " + C.fmtPct(active.finalNetYieldPct, 2) + " of value (after tax)";
  out["out-drip-gain"] = C.fmtMoney(result.dripOn.finalValue - result.dripOff.finalValue);

  const firstMonthly = result.active.rows.length ? result.active.rows[0].monthlyDividendNet : 0;
  const lastMonthly = active.finalYearMonthlyNet;
  const multiple = firstMonthly > 0 ? lastMonthly / firstMonthly : 0;
  out["out-quick"] =
    multiple >= 1.05
      ? "Monthly dividend income rises from " + C.fmtMoney(firstMonthly) + " to " + C.fmtMoney(lastMonthly) +
        " — about " + C.fmtNumber(multiple, 1) + "× in " + years + " years" +
        (result.input.drip ? ", with every dividend reinvested." : ", with dividends taken as cash.")
      : "Your income stays near " + C.fmtMoney(lastMonthly) + " a month — raise the yield, dividend growth or horizon to build a snowball.";
  out["drip-note"] = result.input.drip
    ? "On: dividends buy more shares every month"
    : "Off: dividends collect as cash and do not compound";
  out["table-sub"] = result.input.drip ? "DRIP on" : "DRIP off · dividends kept as cash";
  out["year-body"] = tableRows(active.rows, "Year ") ||
    '<tr><td colspan="6">Enter a horizon of at least one year.</td></tr>';

  /* The worked example quotes the page's default inputs (in-yield, in-divgrowth,
     in-pricegrowth ...) — the same values page-snowball.js holds in DEFAULTS. */
  const ex = C.snowball(Object.assign({}, values, { drip: true }));
  out["ex-final"] = C.fmtMoney(ex.dripOn.finalValue);
  out["ex-divs"] = C.fmtMoney(ex.dripOn.totalDividendsNet);
  out["ex-monthly"] = C.fmtMoney(ex.dripOn.finalYearMonthlyNet);
  out["ex-monthly-1"] = ex.dripOn.rows.length ? C.fmtMoney(ex.dripOn.rows[0].monthlyDividendNet) : "—";
  out["ex-nodrip"] = C.fmtMoney(ex.dripOff.finalValue);

  return out;
}

/* ------------------------------------------------ monthly dividend goal page */
/* assets/js/page-goal.js — render(), fillExample(), milestones, routes */

function duration(months) {
  if (!isFinite(months)) return "100+ yrs";
  if (months <= 0) return "Reached";
  let y = Math.floor(months / 12);
  let m = Math.round(months % 12);
  if (m === 12) {
    y += 1;
    m = 0;
  }
  if (y === 0) return m + " mo";
  return y + " yr" + (m ? " " + m + " mo" : "");
}

function goalPanel(html) {
  const DEFAULTS = {
    targetMonthly: 1000,
    yieldPct: 3.5,
    taxPct: 15,
    currentValue: 0,
    monthlyContribution: 500
  };

  const values = {
    targetMonthly: inputValue(html, "in-target", DEFAULTS.targetMonthly),
    yieldPct: inputValue(html, "in-yield", DEFAULTS.yieldPct),
    taxPct: inputValue(html, "in-tax", DEFAULTS.taxPct),
    currentValue: inputValue(html, "in-current", DEFAULTS.currentValue),
    monthlyContribution: inputValue(html, "in-monthly", DEFAULTS.monthlyContribution)
  };

  const out = {};
  const g = C.monthlyGoal(values);

  if (!g.feasible) {
    out["out-required"] = "—";
    out["out-required-sub"] = "A yield above 0% is needed to calculate the capital.";
    out["out-years"] = "—";
    out["out-months-note"] = "—";
    out["out-income-now"] = "—";
    out["out-deposits"] = "—";
    out["out-deposits-note"] = "—";
    out["out-netyield"] = "—";
    out["out-prompt"] = "";
  } else {
    out["out-required"] = C.fmtMoney(g.requiredValue);
    out["out-required-sub"] =
      "to pay " + C.fmtMoney(g.input.targetMonthly) + "/mo after a " +
      C.fmtNumber(g.input.taxPct, 0) + "% dividend tax at a " + C.fmtPct(g.input.yieldPct, 1) + " yield";
    out["out-years"] = duration(g.months);
    out["out-months-note"] = isFinite(g.months)
      ? Math.round(g.months) + " months · " + (g.months === 0 ? "goal already met" : C.fmtMoney(g.input.monthlyContribution) + "/mo")
      : "not reachable within 100 years";
    out["out-netyield"] = C.fmtPct(g.netYieldPct, 2);
    out["out-gross-note"] = "gross " + C.fmtPct(g.input.yieldPct, 1) + " after " + C.fmtNumber(g.input.taxPct, 0) + "% tax";
    out["out-income-now"] = C.fmtMoney(g.incomeNowMonthly) + "/mo";
    const deposits = isFinite(g.months) ? g.months * g.input.monthlyContribution : 0;
    out["out-deposits"] = C.fmtMoney(deposits);
    out["out-deposits-note"] = isFinite(g.months)
      ? Math.round(g.months) + " deposits of " + C.fmtMoney(g.input.monthlyContribution)
      : "goal not reachable at this rate";
    out["out-progress-label"] = C.fmtPct(g.progressPct, 1) + " of the way";
    out["out-today"] = C.fmtMoney(g.input.currentValue);
  }

  /* milestones */
  out["milestones"] = g.milestones
    .map(function (m) {
      return (
        '<li><span class="m-label">' + C.fmtMoney(m.monthlyIncome) + "/mo</span>" +
        '<span class="m-val">' + duration(m.months) + "</span></li>"
      );
    })
    .join("");

  /* routes table */
  const rows = [];
  if (!g.feasible) {
    rows.push('<tr><td colspan="4">Add a yield above 0% to see the timeline.</td></tr>');
  } else {
    const withContrib = g.months;
    const contributed = isFinite(withContrib) ? withContrib * g.input.monthlyContribution + g.input.currentValue : 0;
    const fromDividends = isFinite(withContrib) ? Math.max(0, g.requiredValue - contributed) : 0;
    rows.push(
      "<tr><td><strong>Keep contributing</strong> " + C.fmtMoney(g.input.monthlyContribution) + "/mo</td>" +
      "<td>" + duration(withContrib) + "</td>" +
      "<td>" + C.fmtMoney(contributed) + "</td>" +
      "<td>" + C.fmtMoney(fromDividends) + "</td></tr>"
    );
    const noContrib = g.monthsNoContribution;
    rows.push(
      "<tr><td><strong>Stop contributing</strong> — let the balance work</td>" +
      "<td>" + duration(noContrib) + "</td>" +
      "<td>" + C.fmtMoney(g.input.currentValue) + "</td>" +
      "<td>" + C.fmtMoney(Math.max(0, g.requiredValue - g.input.currentValue)) + "</td></tr>"
    );
  }
  out["routes-body"] = rows.join("");

  const ex = C.monthlyGoal(DEFAULTS);
  out["ex-required"] = C.fmtMoney(ex.requiredValue);
  out["ex-monthly"] = C.fmtMoney(DEFAULTS.monthlyContribution);
  out["ex-years"] = duration(ex.months);
  out["ex-contrib"] = C.fmtMoney(isFinite(ex.months) ? ex.months * DEFAULTS.monthlyContribution : 0);

  return out;
}

/* --------------------------------------------------- stock average page */
/* assets/js/page-average.js — render(), renderLots(), renderTable(), renderTarget() */

function averagePanel(html) {
  const state = {
    lots: [
      { shares: 100, price: 100 },
      { shares: 50, price: 78 }
    ],
    currentPrice: 78,
    targetAverage: 85
  };

  const out = {};
  const result = C.averageDown({ lots: state.lots, currentPrice: state.currentPrice });

  /* the lot editor rows — a no-JS visitor needs these to be able to type */
  out["lots"] = state.lots
    .map(function (lot, i) {
      const removable = i > 0;
      return (
        '<div class="lot-row" data-index="' + i + '">' +
        '<span class="leg-num">' + (i + 1) + "</span>" +
        "<div>" +
        '<label class="sr-only" for="lot-shares-' + i + '">Shares in buy ' + (i + 1) + "</label>" +
        '<div class="input-shell"><input id="lot-shares-' + i + '" data-field="shares" type="number" min="0" step="1" inputmode="numeric" value="' + lot.shares + '"></div>' +
        "</div>" +
        "<div>" +
        '<label class="sr-only" for="lot-price-' + i + '">Price per share in buy ' + (i + 1) + "</label>" +
        '<div class="input-shell"><span class="affix">$</span><input id="lot-price-' + i + '" data-field="price" type="number" min="0" step="0.5" inputmode="decimal" value="' + lot.price + '"></div>' +
        "</div>" +
        (removable
          ? '<button type="button" class="remove" data-remove="' + i + '" aria-label="Remove buy ' + (i + 1) + '">×</button>'
          : "<span></span>") +
        "</div>"
      );
    })
    .join("");

  if (!result.hasPosition) {
    out["out-average"] = "—";
    out["out-average-sub"] = "Add at least one buy with shares and a price.";
    out["out-shares"] = "0";
    out["out-shares-note"] = "no position yet";
    out["out-cost"] = "$0";
    out["out-breakeven"] = "—";
    out["out-breakeven-note"] = "—";
    out["out-pl"] = "—";
    out["out-pl-note"] = "—";
    out["legs-body"] = '<tr><td colspan="6">Enter shares and a price to see the breakdown.</td></tr>';
    out["out-target"] = "Enter a position and a current price first.";
    return out;
  }

  out["out-average"] = C.fmtMoney(result.average, 2);
  out["out-average-sub"] =
    "was " + C.fmtMoney(result.firstAverage, 2) + " · " +
    (result.avgCutPct < 0 ? "down " + C.fmtPct(Math.abs(result.avgCutPct), 1) : "up " + C.fmtPct(result.avgCutPct, 1));
  out["out-shares"] = C.fmtNumber(result.totalShares, 0);
  out["out-shares-note"] =
    result.addedShares > 0 ? "added " + C.fmtNumber(result.addedShares, 0) + " · " + C.fmtMoney(result.addedCapital) : "one buy only";
  out["out-cost"] = C.fmtMoney(result.totalCost);
  out["out-cost-note"] = "avg " + C.fmtMoney(result.average, 2) + " per share";

  if (result.breakEvenPct === null) {
    out["out-breakeven"] = "—";
    out["out-breakeven-note"] = "enter the current price";
  } else {
    out["out-breakeven"] = (result.breakEvenPct >= 0 ? "+" : "") + C.fmtPct(result.breakEvenPct, 1);
    out["out-breakeven-note"] = result.breakEvenPct >= 0
      ? "to " + C.fmtMoney(result.average, 2) + " from " + C.fmtMoney(result.currentPrice, 2)
      : "already above your average";
  }

  if (result.currentPrice > 0) {
    out["out-pl"] = (result.unrealized >= 0 ? "+" : "−") + C.fmtMoney(Math.abs(result.unrealized));
    out["out-pl-note"] = (result.unrealizedPct >= 0 ? "+" : "−") + C.fmtPct(Math.abs(result.unrealizedPct), 1) + " at the current price";
  } else {
    out["out-pl"] = "—";
    out["out-pl-note"] = "enter the current price";
  }

  /* legs table */
  let rows = result.lots
    .map(function (leg, i) {
      return (
        "<tr><td>Buy " + (i + 1) + "</td>" +
        "<td>" + C.fmtNumber(leg.shares, 0) + "</td>" +
        "<td>" + C.fmtMoney(leg.price, 2) + "</td>" +
        "<td>" + C.fmtMoney(leg.cost) + "</td>" +
        "<td>" + C.fmtNumber(leg.cumShares, 0) + "</td>" +
        "<td>" + C.fmtMoney(leg.avgAfter, 2) + "</td></tr>"
      );
    })
    .join("");
  rows +=
    '<tr class="hl"><td>Position after all buys</td>' +
    "<td>" + C.fmtNumber(result.totalShares, 0) + "</td>" +
    "<td>—</td>" +
    "<td>" + C.fmtMoney(result.totalCost) + "</td>" +
    "<td>" + C.fmtNumber(result.totalShares, 0) + "</td>" +
    "<td>" + C.fmtMoney(result.average, 2) + "</td></tr>";
  out["legs-body"] = rows;

  /* the reverse "how many more shares" line */
  const target = state.targetAverage;
  const shares = C.sharesToTargetAverage(result.totalShares, result.average, target, result.currentPrice);
  if (shares <= 0) {
    out["out-target"] =
      "A target of " + C.fmtMoney(target, 2) + " is not reachable by buying at " + C.fmtMoney(result.currentPrice, 2) +
      " — pick a target above the current price and below your average of " + C.fmtMoney(result.average, 2) + ".";
  } else {
    out["out-target"] =
      "Buy about " + C.fmtNumber(Math.ceil(shares), 0) + " more shares at " + C.fmtMoney(result.currentPrice, 2) +
      " (≈ " + C.fmtMoney(Math.ceil(shares) * result.currentPrice) + ") to bring your average to " + C.fmtMoney(target, 2) + ".";
  }

  return out;
}

/* ------------------------------------------------------ yield on cost page */
/* assets/js/page-yoc.js — render(), renderTable(), fillExample() */

function yocPanel(html) {
  const DEFAULTS = { avgCost: 50, currentPrice: 75, dps: 2, growthPct: 6, years: 10 };

  const values = {
    avgCost: inputValue(html, "in-cost", DEFAULTS.avgCost),
    currentPrice: inputValue(html, "in-price", DEFAULTS.currentPrice),
    dps: inputValue(html, "in-dps", DEFAULTS.dps),
    growthPct: inputValue(html, "in-growth", DEFAULTS.growthPct),
    years: inputValue(html, "in-years", DEFAULTS.years)
  };

  const out = {};
  const y = C.yieldOnCost(values);

  out["out-yoc"] = C.fmtPct(y.yocPct, 2);
  out["out-yoc-sub"] = "on a cost of " + C.fmtMoney(y.input.avgCost, 2) + " with a " + C.fmtMoney(y.input.dps, 2) + " dividend";
  out["out-current"] = C.fmtPct(y.currentYieldPct, 2);
  out["out-current-note"] = y.yocPremiumPct >= 0
    ? C.fmtNumber(y.yocPremiumPct, 2) + " percentage points higher than current yield"
    : C.fmtNumber(Math.abs(y.yocPremiumPct), 2) + " percentage points lower than current yield";
  out["out-yoc5"] = C.fmtPct(y.yoc5Pct, 2);
  out["out-yoc5-note"] = "dividend per share " + C.fmtMoney(y.byYear[5].dps, 2);
  out["out-yoc10"] = C.fmtPct(y.yoc10Pct, 2);
  out["out-yoc10-note"] = "dividend per share " + C.fmtMoney(y.byYear[10].dps, 2);
  out["out-income-year"] = String(y.years);
  const gain = y.capitalGainPct;
  out["out-gain"] = (gain >= 0 ? "+" : "−") + C.fmtPct(Math.abs(gain), 1);
  out["out-gain-note"] = "price vs your " + C.fmtMoney(y.input.avgCost, 2) + " average";
  out["out-income-now"] = C.fmtMoney(y.incomePer100SharesNow, 2);
  out["out-income-horizon"] = C.fmtMoney(y.incomePer100SharesAtHorizon, 2);
  out["out-total-dps"] = C.fmtMoney(y.totalDividendsPerShare, 2);
  out["out-doubling"] = isFinite(y.doublingYears) ? C.fmtNumber(y.doublingYears, 1) + " years" : "never at 0% growth";

  out["yoc-body"] = y.byYear
    .filter(function (row) { return row.year > 0 && row.year <= Math.max(y.years, 1); })
    .map(function (row) {
      return (
        "<tr><td>Year " + row.year + "</td>" +
        "<td>" + C.fmtMoney(row.dps, 2) + "</td>" +
        "<td>" + C.fmtPct(row.yocPct, 2) + "</td>" +
        "<td>" + C.fmtPct(row.yieldPct, 2) + "</td>" +
        "<td>" + C.fmtMoney(row.dps * 100) + "</td></tr>"
      );
    })
    .join("") || '<tr><td colspan="5">Set a holding period of at least one year.</td></tr>';

  const ex = C.yieldOnCost(DEFAULTS);
  out["ex-current"] = C.fmtPct(ex.currentYieldPct, 2);
  out["ex-yoc"] = C.fmtPct(ex.yocPct, 2);
  out["ex-yoc5"] = C.fmtPct(ex.yoc5Pct, 2);
  out["ex-yoc10"] = C.fmtPct(ex.yoc10Pct, 2);
  out["ex-total"] = C.fmtMoney(ex.totalDividendsPerShare, 2);
  out["ex-gain"] = C.fmtPct(ex.capitalGainPct, 1);

  return out;
}

/* ---------------------------------------------------------------- manifest */

const PAGES = {};

for (const file of fs.readdirSync(ROOT)) {
  if (!file.endsWith(".html")) continue;
  const html = read(file);
  if (pagePreset(html)) {
    PAGES[file] = tickerPanel(html);
  } else if (file === "index.html") {
    PAGES[file] = snowballPanel(html);
  } else if (file === "monthly-dividend-goal.html") {
    PAGES[file] = goalPanel(html);
  } else if (file === "stock-average-calculator.html") {
    PAGES[file] = averagePanel(html);
  } else if (file === "yield-on-cost.html") {
    PAGES[file] = yocPanel(html);
  }
}

const target = process.argv[2] || path.join(require("os").tmpdir(), "prerender-en.json");
fs.writeFileSync(target, JSON.stringify(PAGES, null, 2));
console.log(
  "prerender-en: " + Object.keys(PAGES).length + " pages, " +
  Object.values(PAGES).reduce((n, page) => n + Object.keys(page).length, 0) + " values → " + target
);
