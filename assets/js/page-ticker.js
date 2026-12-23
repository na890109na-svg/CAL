/* ==========================================================================
   WebCalcHub — page controller: single-ticker dividend calculators
   (schd-, jepi-, jepq-, vym-, vig-, realty-income-, ko-, qyld-, spyd-, divo-)

   Every ticker page loads the same markup and this one controller. The page
   supplies its own defaults and facts through window.DIVICALC_PAGE before
   this script runs, so the numbers, chart and prose all come from the same
   WebCalcHub.snowball() model as the hub page.
   ========================================================================== */
(function () {
  "use strict";

  var C = window.WebCalcHub;
  var U = window.DiviUI;
  var D = document;

  var P = window.DIVICALC_PAGE || {};
  var TICKER = P.ticker || "ETF";
  var PAYMENTS = Math.max(1, P.paymentsPerYear || 4);
  var PRICE = P.price > 0 ? P.price : 100;
  var PER_SHARE = P.perShare > 0 ? P.perShare : (PRICE * (P.yieldPct || 0)) / 100;

  var DEFAULTS = {
    initial: P.initial === undefined ? 10000 : P.initial,
    monthly: P.monthly === undefined ? 500 : P.monthly,
    yieldPct: P.yieldPct,
    divGrowthPct: P.divGrowthPct,
    priceGrowthPct: P.priceGrowthPct,
    taxPct: P.taxPct === undefined ? 15 : P.taxPct,
    years: P.years === undefined ? 20 : P.years,
    drip: true
  };

  var FIELDS = {
    initial: "in-initial",
    monthly: "in-monthly",
    yieldPct: "in-yield",
    divGrowthPct: "in-divgrowth",
    priceGrowthPct: "in-pricegrowth",
    taxPct: "in-tax",
    years: "in-years"
  };

  var RANGES = {
    initial: "in-initial-range",
    monthly: "in-monthly-range",
    yieldPct: "in-yield-range",
    divGrowthPct: "in-divgrowth-range",
    priceGrowthPct: "in-pricegrowth-range",
    taxPct: "in-tax-range",
    years: "in-years-range"
  };

  var FREQ_LABEL = P.frequency || (PAYMENTS === 12 ? "Monthly" : PAYMENTS === 4 ? "Quarterly" : "Annual");

  var chart = null;
  var metric = "value";
  var last = null;

  function node(key) {
    return D.getElementById(FIELDS[key]);
  }

  function readAll() {
    var out = {};
    Object.keys(FIELDS).forEach(function (key) {
      out[key] = U.readNumber(FIELDS[key], DEFAULTS[key]);
    });
    out.drip = U.readToggle("in-drip", DEFAULTS.drip);
    return out;
  }

  function writeAll(values) {
    Object.keys(FIELDS).forEach(function (key) {
      var input = node(key);
      var range = D.getElementById(RANGES[key]);
      var v = values[key] === undefined ? DEFAULTS[key] : values[key];
      if (input) input.value = v;
      if (range) {
        var min = parseFloat(range.min);
        var max = parseFloat(range.max);
        range.value = Math.max(min, Math.min(max, v));
      }
    });
    var drip = D.getElementById("in-drip");
    if (drip) drip.checked = values.drip === undefined ? DEFAULTS.drip : !!values.drip;
  }

  /* ------------------------------------------------- today's payout math */

  /* What the share price and the trailing distribution mean for a $10,000
     position today, before any growth assumption. */
  function payoutMath(taxPct) {
    var shares = PRICE > 0 ? 10000 / PRICE : 0;
    var gross = shares * PER_SHARE;
    var net = gross * (1 - Math.max(0, Math.min(90, taxPct)) / 100);
    return {
      shares: shares,
      gross: gross,
      net: net,
      grossPerPayment: gross / PAYMENTS,
      netPerPayment: net / PAYMENTS,
      yieldPct: PRICE > 0 ? (PER_SHARE / PRICE) * 100 : 0
    };
  }

  function renderPayout(values) {
    var m = payoutMath(values.taxPct);
    U.setText("t-price", C.fmtMoney(PRICE, 2));
    U.setText("t-shares", C.fmtNumber(m.shares, 1));
    U.setText("t-income", C.fmtMoney(m.gross));
    U.setText("t-income-note", C.fmtPct(m.yieldPct, 2) + " of $10,000 · before tax");
    U.setText("t-payout", C.fmtMoney(m.grossPerPayment, 2));
    U.setText(
      "t-payout-note",
      "=" + C.fmtMoney(m.netPerPayment, 2) + " after " + C.fmtNumber(values.taxPct, 0) + "% tax · " +
        C.fmtNumber(PAYMENTS, 0) + "× a year"
    );
    U.setText("t-annual", C.fmtMoney(m.net));
    U.setText("t-annual-note", "after " + C.fmtNumber(values.taxPct, 0) + "% tax, before reinvestment");
    U.setText("t-frequency", FREQ_LABEL);
    U.setText("t-frequency-note", "trailing 12 months: " + C.fmtMoney(PER_SHARE, 2) + " per share");
  }

  /* --------------------------------------------------------------- render */

  function renderChart(result) {
    var rows = result.comparison;
    var series;
    if (metric === "income") {
      series = [
        {
          name: "DRIP",
          color: "#0fa968",
          area: true,
          points: [[0, 0]].concat(rows.map(function (r) { return [r.year, r.dripDividends]; }))
        },
        {
          name: "No DRIP",
          color: "#7d8b99",
          dash: true,
          points: [[0, 0]].concat(rows.map(function (r) { return [r.year, r.noDripDividends]; }))
        }
      ];
    } else {
      series = [
        {
          name: "DRIP",
          color: "#0fa968",
          area: true,
          points: [[0, result.input.initial]].concat(rows.map(function (r) { return [r.year, r.drip]; }))
        },
        {
          name: "No DRIP",
          color: "#7d8b99",
          dash: true,
          points: [[0, result.input.initial]].concat(rows.map(function (r) { return [r.year, r.noDrip]; }))
        }
      ];
    }

    var cfg = {
      series: series,
      height: 320,
      yFormat: C.fmtCompactMoney,
      yTooltipFormat: function (v) { return C.fmtMoney(v); },
      xFormat: function (v) { return "Yr " + Math.round(v); },
      xTooltipFormat: function (v) { return "Year " + Math.round(v); },
      ariaLabel: metric === "income" ? TICKER + " dividend income, DRIP versus no DRIP" : TICKER + " portfolio value, DRIP versus no DRIP"
    };

    if (!chart) chart = window.DiviCharts.line(D.getElementById("chart"), cfg);
    else chart.redraw(cfg);
  }

  function renderTable(result) {
    var rows = result.active.rows;
    var html = rows
      .map(function (r, i) {
        var isLast = i === rows.length - 1;
        return (
          "<tr" + (isLast ? ' class="hl"' : "") + ">" +
          "<td>Year " + r.year + "</td>" +
          "<td>" + C.fmtMoney(r.contributions) + "</td>" +
          "<td>" + C.fmtMoney(r.totalValue) + "</td>" +
          "<td>" + C.fmtMoney(r.dividendsNet) + "</td>" +
          "<td>" + C.fmtMoney(r.cumDividendsNet) + "</td>" +
          "<td>" + C.fmtMoney(r.monthlyDividendNet) + "</td>" +
          "</tr>"
        );
      })
      .join("");

    U.setHTML("year-body", html || '<tr><td colspan="6">Enter a horizon of at least one year.</td></tr>');
    U.setText("table-sub", result.input.drip ? "DRIP on" : "DRIP off · dividends kept as cash");
    U.setText("table-ticker", TICKER);
  }

  function render(notify) {
    var values = readAll();
    var result = C.snowball(values);
    last = result;
    var years = result.input.years;
    var active = result.active;

    U.setText("out-final-label", "Projected value in " + years + (years === 1 ? " year" : " years"));
    U.setText("out-final", C.fmtMoney(active.finalValue));
    /* The card's breakdown must add up: final value = contributions + after-tax
       dividends + price growth. Works with DRIP off too, where the cash held
       equals the after-tax dividends. */
    var priceGain = active.finalValue - active.totalContributions - active.totalDividendsNet;
    U.setText(
      "out-final-sub",
      C.fmtMoney(active.totalContributions) + " contributed + " +
        C.fmtMoney(active.totalDividendsNet) + " after-tax dividends " +
        (result.input.drip ? "reinvested" : "held as cash") +
        (priceGain >= -0.5 ? " + " : " − ") + C.fmtMoney(Math.abs(priceGain)) +
        (priceGain >= -0.5 ? " price growth" : " price decline")
    );

    U.setText("out-contrib", C.fmtMoney(active.totalContributions));
    U.setText("out-divs", C.fmtMoney(active.totalDividendsNet));
    U.setText("out-divs-note", "after " + C.fmtNumber(result.input.taxPct, 0) + "% tax · gross " + C.fmtMoney(active.totalDividendsGross));

    U.setText("out-monthly", C.fmtMoney(active.finalYearMonthlyNet));
    U.setText("out-annual-note", "annual: " + C.fmtMoney(active.finalYearDividendsNet) + " · " + C.fmtPct(active.finalNetYieldPct, 2) + " of value (after tax)");

    U.setText("out-drip-gain", C.fmtMoney(result.dripOn.finalValue - result.dripOff.finalValue));

    var firstMonthly = result.active.rows.length ? result.active.rows[0].monthlyDividendNet : 0;
    var lastMonthly = active.finalYearMonthlyNet;
    var multiple = firstMonthly > 0 ? lastMonthly / firstMonthly : 0;
    U.setText(
      "out-quick",
      multiple >= 1.05
        ? "Monthly income rises from " + C.fmtMoney(firstMonthly) + " to " + C.fmtMoney(lastMonthly) +
          " — about " + C.fmtNumber(multiple, 1) + "× across " + years + " years" +
          (result.input.drip ? ", with every dividend reinvested." : ", with dividends taken as cash.")
        : "Income stays near " + C.fmtMoney(lastMonthly) + " a month — raise the yield, growth or horizon to build a snowball."
    );

    U.setText(
      "drip-note",
      result.input.drip
        ? "On: dividends buy more shares every month"
        : "Off: dividends collect as cash and do not compound"
    );

    renderPayout(values);
    renderChart(result);
    renderTable(result);

    if (notify !== false) persist();
  }

  /* ---------------------------------------------------------- persistence */

  var persist = U.debounce(function () {
    U.saveState("ticker:" + (P.key || TICKER.toLowerCase()), readAll());
  }, 400);

  /* ------------------------------------------------------ worked example */
  /* The prose example quotes the preset scenario, so it is computed from the
     same model instead of being typed in by hand. */
  function fillExample() {
    var r = C.snowball(DEFAULTS);
    U.setText("ex-final", C.fmtMoney(r.dripOn.finalValue));
    U.setText("ex-divs", C.fmtMoney(r.dripOn.totalDividendsNet));
    U.setText("ex-monthly", C.fmtMoney(r.dripOn.finalYearMonthlyNet));
    U.setText("ex-monthly-1", C.fmtMoney(r.dripOn.rows[0].monthlyDividendNet));
    U.setText("ex-nodrip", C.fmtMoney(r.dripOff.finalValue));
    U.setText("ex-contrib", C.fmtMoney(r.dripOn.totalContributions));
  }

  /* ----------------------------------------------------- live market data */

  /* tools/update_market_data.py rewrites assets/data/market-data.json every
     weekday morning (GitHub Actions). When it loads, the preset price, the
     trailing payout and the yield field are replaced with the latest close and
     the calculator is redrawn. The figures written into this HTML stay as the
     fallback, so a failed fetch (offline, a deploy in flight) changes nothing. */
  var pairs = {};

  function applyMarket(data) {
    if (!data || !data.tickers) return;
    var t = data.tickers[TICKER];
    if (!t || !(t.price > 0) || !(t.annualDividend > 0)) return;

    var oldYield = DEFAULTS.yieldPct;
    PRICE = Math.round(t.price * 100) / 100;
    PER_SHARE = Math.round(t.annualDividend * 10000) / 10000;

    var liveYield = Math.round((PER_SHARE / PRICE) * 10000) / 100;
    DEFAULTS.yieldPct = liveYield;

    /* Move the yield field only when the visitor has not set their own.
       A returning visitor with a saved plan keeps exactly what they typed. */
    var input = node("yieldPct");
    var current = input ? parseFloat(String(input.value).replace(/,/g, "")) : NaN;
    if (input && (!isFinite(current) || Math.abs(current - oldYield) < 0.005)) {
      input.value = liveYield;
      var range = D.getElementById(RANGES.yieldPct);
      if (range) {
        range.value = Math.max(parseFloat(range.min), Math.min(parseFloat(range.max), liveYield));
      }
      if (pairs.yieldPct && pairs.yieldPct.paint) pairs.yieldPct.paint();
    }

    var badge = D.getElementById("t-price-date");
    var dateLabel = "";
    if (window.DiviMarket) {
      dateLabel = window.DiviMarket.formatDate(data.asOf || t.asOf, "en");
      if (badge) badge.textContent = dateLabel;
    }

    /* The hero snapshot and the hint under the yield field quote the same
       figures as the payout card; leaving them on the build-day price is what
       makes a live calculator look broken. */
    U.setText("snap-price", C.fmtMoney(PRICE, 2));
    U.setText("snap-per-share", C.fmtMoney(PER_SHARE, 2));
    U.setText("snap-yield", C.fmtPct(liveYield, 2));
    if (dateLabel) U.setText("snap-price-date", "close " + dateLabel);

    var hint = D.getElementById("yield-hint");
    if (hint) {
      hint.textContent =
        "Preset to the " + C.fmtPct(liveYield, 2) + " trailing yield at " + C.fmtMoney(PRICE, 2) +
        (dateLabel ? " (" + dateLabel + ")" : "") + ". Change it if you have a newer figure.";
    }

    render(false);
    fillExample();
  }

  /* ---------------------------------------------------------------- boot */

  U.ready(function () {
    var stored = U.loadState("ticker:" + (P.key || TICKER.toLowerCase()));
    if (stored) writeAll(stored);
    else writeAll(DEFAULTS);

    Object.keys(FIELDS).forEach(function (key) {
      pairs[key] = U.syncPair(node(key), D.getElementById(RANGES[key]), function () {
        render();
      });
    });

    U.on(D.getElementById("in-drip"), "change", function () {
      render();
    });

    U.$$("[data-metric]").forEach(function (btn) {
      U.on(btn, "click", function () {
        metric = btn.getAttribute("data-metric");
        U.$$("[data-metric]").forEach(function (b) {
          b.setAttribute("aria-pressed", b === btn ? "true" : "false");
        });
        if (last) renderChart(last);
      });
    });

    U.on(D.getElementById("btn-reset"), "click", function () {
      writeAll(DEFAULTS);
      render();
    });

    U.on(D.getElementById("btn-copy"), "click", function () {
      if (!last) return;
      var i = last.input;
      var a = last.active;
      var gain = a.finalValue - a.totalContributions - a.totalDividendsNet;
      var text = [
        "WebCalcHub — " + TICKER + " dividend projection",
        i.years + " years · " + C.fmtPct(i.yieldPct, 2) + " yield · " + C.fmtPct(i.divGrowthPct, 1) +
          " dividend growth · " + C.fmtPct(i.priceGrowthPct, 1) + " price growth · " +
          C.fmtPct(i.taxPct, 0) + " tax · DRIP " + (i.drip ? "on" : "off"),
        "Initial " + C.fmtMoney(i.initial) + " + " + C.fmtMoney(i.monthly) + "/month",
        "Projected value: " + C.fmtMoney(a.finalValue),
        "Contributions: " + C.fmtMoney(a.totalContributions),
        "Dividends (after tax): " + C.fmtMoney(a.totalDividendsNet),
        (gain >= 0 ? "Price growth: " : "Price decline: ") + C.fmtMoney(Math.abs(gain)),
        "Final-year monthly income: " + C.fmtMoney(a.finalYearMonthlyNet),
        "https://webcalchub.com/" + (P.slug || "")
      ].join("\n");

      var btn = D.getElementById("btn-copy");
      var done = function () {
        var old = btn.textContent;
        btn.textContent = "Copied";
        setTimeout(function () { btn.textContent = old; }, 1600);
      };

      if (navigator.clipboard && navigator.clipboard.writeText) {
        navigator.clipboard.writeText(text).then(done, done);
      } else {
        var ta = D.createElement("textarea");
        ta.value = text;
        D.body.appendChild(ta);
        ta.select();
        try { D.execCommand("copy"); } catch (e) { /* ignore */ }
        D.body.removeChild(ta);
        done();
      }
    });

    render(false);
    fillExample();

    if (window.DiviMarket) window.DiviMarket.whenReady(applyMarket);
  });
})();
