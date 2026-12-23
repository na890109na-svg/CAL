/* ==========================================================================
   WebCalcHub — page controller: Dividend snowball & SCHD calculator (index)
   ========================================================================== */
(function () {
  "use strict";

  var C = window.WebCalcHub;
  var U = window.DiviUI;
  var D = document;

  var DEFAULTS = {
    initial: 10000,
    monthly: 500,
    yieldPct: 3.08,
    divGrowthPct: 5,
    priceGrowthPct: 5,
    years: 20,
    taxPct: 15,
    drip: true
  };

  var PRESETS = {
    schd: { yieldPct: 3.08, divGrowthPct: 5, priceGrowthPct: 5 },
    jepi: { yieldPct: 8.16, divGrowthPct: 1.5, priceGrowthPct: 3 },
    voo: { yieldPct: 1.15, divGrowthPct: 5.5, priceGrowthPct: 6 },
    o: { yieldPct: 5.52, divGrowthPct: 2.5, priceGrowthPct: 3 }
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

  function markPreset(key) {
    U.$$(".preset").forEach(function (btn) {
      btn.setAttribute("aria-pressed", btn.getAttribute("data-preset") === key ? "true" : "false");
    });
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
      ariaLabel: metric === "income" ? "Annual dividend income, DRIP versus no DRIP" : "Portfolio value, DRIP versus no DRIP"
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
  }

  function render(notify) {
    var values = readAll();
    var result = C.snowball(values);
    last = result;
    var years = result.input.years;
    var active = result.active;

    U.setText("out-final-label", "Projected value in " + years + (years === 1 ? " year" : " years"));
    U.setText("out-final", C.fmtMoney(active.finalValue));
    /* final value = contributions + after-tax dividends + price growth (the
       same identity holds with DRIP off: the cash held is the after-tax dividends) */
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

    var dripGain = result.dripOn.finalValue - result.dripOff.finalValue;
    U.setText("out-drip-gain", C.fmtMoney(dripGain));

    var firstMonthly = result.active.rows.length ? result.active.rows[0].monthlyDividendNet : 0;
    var lastMonthly = active.finalYearMonthlyNet;
    var multiple = firstMonthly > 0 ? lastMonthly / firstMonthly : 0;
    U.setText(
      "out-quick",
      multiple >= 1.05
        ? "Monthly dividend income rises from " + C.fmtMoney(firstMonthly) + " to " + C.fmtMoney(lastMonthly) +
          " — about " + C.fmtNumber(multiple, 1) + "× in " + years + " years" +
          (result.input.drip ? ", with every dividend reinvested." : ", with dividends taken as cash.")
        : "Your income stays near " + C.fmtMoney(lastMonthly) + " a month — raise the yield, dividend growth or horizon to build a snowball."
    );

    U.setText(
      "drip-note",
      result.input.drip
        ? "On: dividends buy more shares every month"
        : "Off: dividends collect as cash and do not compound"
    );

    renderChart(result);
    renderTable(result);

    if (notify !== false) persist();
  }

  /* ---------------------------------------------------------- persistence */

  var persist = U.debounce(function () {
    U.saveState("snowball", readAll());
  }, 400);

  /* ------------------------------------------------------ worked example */
  /* The prose example quotes the default scenario, so it is calculated from
     the same model instead of being typed in by hand. */
  function fillExample() {
    var r = C.snowball(DEFAULTS);
    U.setText("ex-final", C.fmtMoney(r.dripOn.finalValue));
    U.setText("ex-divs", C.fmtMoney(r.dripOn.totalDividendsNet));
    U.setText("ex-monthly", C.fmtMoney(r.dripOn.finalYearMonthlyNet));
    U.setText("ex-monthly-1", C.fmtMoney(r.dripOn.rows[0].monthlyDividendNet));
    U.setText("ex-nodrip", C.fmtMoney(r.dripOff.finalValue));
  }

  /* ----------------------------------------------------- live market data */

  /* assets/data/market-data.json is refreshed every weekday morning by
     tools/update_market_data.py. When it loads, the four preset yields and
     their chips move to the latest trailing yields; the growth assumptions
     stay. A failed fetch leaves the baked-in figures alone. */
  var HUB_TICKERS = { schd: "SCHD", jepi: "JEPI", voo: "VOO", o: "O" };

  function applyMarket(data) {
    if (!data || !data.tickers) return;
    var moved = {};
    Object.keys(HUB_TICKERS).forEach(function (key) {
      var t = data.tickers[HUB_TICKERS[key]];
      if (!t || !(t.price > 0) || !(t.annualDividend > 0)) return;
      var y = Math.round((t.annualDividend / t.price) * 10000) / 100;
      PRESETS[key].yieldPct = y;
      moved[key] = y;
    });
    U.$$(".preset[data-preset]").forEach(function (btn) {
      var key = btn.getAttribute("data-preset");
      var meta = btn.querySelector(".p-meta");
      if (!meta || moved[key] === undefined) return;
      meta.textContent = moved[key].toFixed(2) + "% yield · " + PRESETS[key].divGrowthPct + "% div growth";
    });
  }

  /* ---------------------------------------------------------------- boot */

  U.ready(function () {
    var stored = U.loadState("snowball");
    if (stored) writeAll(stored);
    else writeAll(DEFAULTS);

    var pairs = {};
    Object.keys(FIELDS).forEach(function (key) {
      pairs[key] = U.syncPair(node(key), D.getElementById(RANGES[key]), function () {
        markPreset(null);
        render();
      });
    });

    U.on(D.getElementById("in-drip"), "change", function () {
      render();
    });

    U.$$(".preset").forEach(function (btn) {
      U.on(btn, "click", function () {
        var preset = PRESETS[btn.getAttribute("data-preset")];
        if (!preset) return;
        Object.keys(preset).forEach(function (key) {
          var input = node(key);
          var range = D.getElementById(RANGES[key]);
          if (input) input.value = preset[key];
          if (range) range.value = preset[key];
          if (pairs[key] && pairs[key].paint) pairs[key].paint();
        });
        markPreset(btn.getAttribute("data-preset"));
        render();
      });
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
      markPreset("schd");
      render();
    });

    U.on(D.getElementById("btn-copy"), "click", function () {
      if (!last) return;
      var i = last.input;
      var a = last.active;
      var gain = a.finalValue - a.totalContributions - a.totalDividendsNet;
      var text = [
        "WebCalcHub — dividend snowball projection",
        i.years + " years · " + C.fmtPct(i.yieldPct, 1) + " yield · " + C.fmtPct(i.divGrowthPct, 1) + " dividend growth · " +
          C.fmtPct(i.priceGrowthPct, 1) + " price growth · " + C.fmtPct(i.taxPct, 0) + " tax · DRIP " + (i.drip ? "on" : "off"),
        "Initial " + C.fmtMoney(i.initial) + " + " + C.fmtMoney(i.monthly) + "/month",
        "Projected value: " + C.fmtMoney(a.finalValue),
        "Contributions: " + C.fmtMoney(a.totalContributions),
        "Dividends (after tax): " + C.fmtMoney(a.totalDividendsNet),
        (gain >= 0 ? "Price growth: " : "Price decline: ") + C.fmtMoney(Math.abs(gain)),
        "Final-year monthly income: " + C.fmtMoney(a.finalYearMonthlyNet),
        "No-DRIP alternative: " + C.fmtMoney(last.dripOff.finalValue),
        "https://webcalchub.com/"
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
