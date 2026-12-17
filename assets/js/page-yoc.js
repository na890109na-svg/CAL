/* ==========================================================================
   WebCalcHub — page controller: Yield on Cost
   ========================================================================== */
(function () {
  "use strict";

  var C = window.WebCalcHub;
  var U = window.DiviUI;
  var D = document;

  var DEFAULTS = {
    avgCost: 50,
    currentPrice: 75,
    dps: 2,
    growthPct: 6,
    years: 10
  };

  var FIELDS = {
    avgCost: "in-cost",
    currentPrice: "in-price",
    dps: "in-dps",
    growthPct: "in-growth",
    years: "in-years"
  };

  var RANGES = {
    growthPct: "in-growth-range",
    years: "in-years-range"
  };

  var chart = null;

  function node(key) {
    return D.getElementById(FIELDS[key]);
  }

  function readAll() {
    var out = {};
    Object.keys(FIELDS).forEach(function (key) {
      out[key] = U.readNumber(FIELDS[key], DEFAULTS[key]);
    });
    return out;
  }

  function writeAll(values) {
    Object.keys(FIELDS).forEach(function (key) {
      var input = node(key);
      if (!input) return;
      input.value = values[key] === undefined ? DEFAULTS[key] : values[key];
      var range = D.getElementById(RANGES[key]);
      if (range) {
        var min = parseFloat(range.min);
        var max = parseFloat(range.max);
        range.value = Math.max(min, Math.min(max, input.value));
        var pct = max > min ? ((range.value - min) / (max - min)) * 100 : 0;
        range.style.setProperty("--fill", Math.max(0, Math.min(100, pct)) + "%");
      }
    });
  }

  function renderChart(y) {
    var wrap = D.getElementById("chart");
    if (!(y.input.avgCost > 0) || !(y.input.currentPrice > 0)) {
      wrap.innerHTML = '<div class="chart-empty">Add an average cost and a current price to plot both yields.</div>';
      chart = null;
      return;
    }

    var maxYear = Math.max(y.years, 10);
    var yocPoints = y.byYear
      .filter(function (row) { return row.year <= maxYear; })
      .map(function (row) { return [row.year, row.yocPct]; });
    var pricePoints = y.byYear
      .filter(function (row) { return row.year <= maxYear; })
      .map(function (row) { return [row.year, row.yieldPct]; });

    var cfg = {
      series: [
        { name: "YoC", color: "#0fa968", area: true, points: yocPoints },
        { name: "Yield on price", color: "#7d8b99", dash: true, points: pricePoints }
      ],
      height: 300,
      yFormat: function (v) { return C.fmtNumber(v, 1) + "%"; },
      yTooltipFormat: function (v) { return C.fmtPct(v, 2); },
      xFormat: function (v) { return "Yr " + Math.round(v); },
      xTooltipFormat: function (v) { return "Year " + Math.round(v); },
      ariaLabel: "Yield on cost versus yield on today's price, by year"
    };

    if (!chart) chart = window.DiviCharts.line(wrap, cfg);
    else chart.redraw(cfg);
  }

  function renderTable(y) {
    var rows = y.byYear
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
      .join("");
    U.setHTML("yoc-body", rows || '<tr><td colspan="5">Set a holding period of at least one year.</td></tr>');
  }

  var persist = U.debounce(function () {
    U.saveState("yoc", readAll());
  }, 400);

  function render(notify) {
    var y = C.yieldOnCost(readAll());

    U.setText("out-yoc", C.fmtPct(y.yocPct, 2));
    U.setText(
      "out-yoc-sub",
      "on a cost of " + C.fmtMoney(y.input.avgCost, 2) + " with a " + C.fmtMoney(y.input.dps, 2) + " dividend"
    );

    U.setText("out-current", C.fmtPct(y.currentYieldPct, 2));
    U.setText(
      "out-current-note",
      y.yocPremiumPct >= 0
        ? C.fmtNumber(y.yocPremiumPct, 2) + " percentage points higher than current yield"
        : C.fmtNumber(Math.abs(y.yocPremiumPct), 2) + " percentage points lower than current yield"
    );

    U.setText("out-yoc5", C.fmtPct(y.yoc5Pct, 2));
    U.setText("out-yoc5-note", "dividend per share " + C.fmtMoney(y.byYear[5].dps, 2));

    U.setText("out-yoc10", C.fmtPct(y.yoc10Pct, 2));
    U.setText("out-yoc10-note", "dividend per share " + C.fmtMoney(y.byYear[10].dps, 2));

    U.setText("out-income-year", String(y.years));
    var gain = y.capitalGainPct;
    U.setText("out-gain", (gain >= 0 ? "+" : "−") + C.fmtPct(Math.abs(gain), 1));
    U.setText("out-gain-note", "price vs your " + C.fmtMoney(y.input.avgCost, 2) + " average");

    U.setText("out-income-now", C.fmtMoney(y.incomePer100SharesNow, 2));
    U.setText("out-income-horizon", C.fmtMoney(y.incomePer100SharesAtHorizon, 2));
    U.setText("out-total-dps", C.fmtMoney(y.totalDividendsPerShare, 2));
    U.setText(
      "out-doubling",
      isFinite(y.doublingYears) ? C.fmtNumber(y.doublingYears, 1) + " years" : "never at 0% growth"
    );

    renderChart(y);
    renderTable(y);

    if (notify !== false) persist();
  }

  /* The prose example uses the default scenario, calculated live. */
  function fillExample() {
    var y = C.yieldOnCost(DEFAULTS);
    U.setText("ex-current", C.fmtPct(y.currentYieldPct, 2));
    U.setText("ex-yoc", C.fmtPct(y.yocPct, 2));
    U.setText("ex-yoc5", C.fmtPct(y.yoc5Pct, 2));
    U.setText("ex-yoc10", C.fmtPct(y.yoc10Pct, 2));
    U.setText("ex-total", C.fmtMoney(y.totalDividendsPerShare, 2));
    U.setText("ex-gain", C.fmtPct(y.capitalGainPct, 1));
  }

  U.ready(function () {
    var stored = U.loadState("yoc");
    writeAll(stored || DEFAULTS);

    Object.keys(FIELDS).forEach(function (key) {
      U.syncPair(node(key), D.getElementById(RANGES[key]), function () {
        render();
      });
    });

    render(false);
    fillExample();
  });
})();
