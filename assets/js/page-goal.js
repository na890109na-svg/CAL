/* ==========================================================================
   WebCalcHub — page controller: Monthly Dividend Goal
   ========================================================================== */
(function () {
  "use strict";

  var C = window.WebCalcHub;
  var U = window.DiviUI;
  var D = document;

  var DEFAULTS = {
    targetMonthly: 1000,
    yieldPct: 3.5,
    taxPct: 15,
    currentValue: 0,
    monthlyContribution: 500
  };

  var FIELDS = {
    targetMonthly: "in-target",
    yieldPct: "in-yield",
    taxPct: "in-tax",
    currentValue: "in-current",
    monthlyContribution: "in-monthly"
  };

  var RANGES = {
    targetMonthly: "in-target-range",
    yieldPct: "in-yield-range",
    monthlyContribution: "in-monthly-range"
  };

  var chart = null;
  var last = null;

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

  function duration(months) {
    if (!isFinite(months)) return "100+ yrs";
    if (months <= 0) return "Reached";
    var y = Math.floor(months / 12);
    var m = Math.round(months % 12);
    if (m === 12) {
      y += 1;
      m = 0;
    }
    if (y === 0) return m + " mo";
    return y + " yr" + (m ? " " + m + " mo" : "");
  }

  function renderChart(g) {
    if (!g.feasible) {
      var wrap = D.getElementById("chart");
      wrap.innerHTML = '<div class="chart-empty">Enter a yield above 0% and a monthly income goal to plot the path.</div>';
      chart = null;
      return;
    }

    var points = g.series.map(function (p) {
      return [p.month / 12, p.value];
    });
    if (!points.length) points.push([0, 0]);

    var cfg = {
      series: [
        { name: "Balance", color: "#0fa968", area: true, points: points }
      ],
      annotations: [
        { y: g.requiredValue, label: "Goal " + C.fmtCompactMoney(g.requiredValue), color: "#d98b23" }
      ],
      height: 300,
      yFormat: C.fmtCompactMoney,
      yTooltipFormat: function (v) { return C.fmtMoney(v); },
      xFormat: function (v) { return "Yr " + Math.round(v); },
      xTooltipFormat: function (v) { return "Year " + Math.round(v * 10) / 10; },
      ariaLabel: "Projected balance versus required capital"
    };

    if (!chart) chart = window.DiviCharts.line(D.getElementById("chart"), cfg);
    else chart.redraw(cfg);
  }

  function renderRoutes(g) {
    var rows = [];
    if (!g.feasible) {
      rows.push('<tr><td colspan="4">Add a yield above 0% to see the timeline.</td></tr>');
    } else {
      var withContrib = g.months;
      var contributed = isFinite(withContrib) ? withContrib * g.input.monthlyContribution + g.input.currentValue : 0;
      var fromDividends = isFinite(withContrib) ? Math.max(0, g.requiredValue - contributed) : 0;
      rows.push(
        "<tr><td><strong>Keep contributing</strong> " + C.fmtMoney(g.input.monthlyContribution) + "/mo</td>" +
        "<td>" + duration(withContrib) + "</td>" +
        "<td>" + C.fmtMoney(contributed) + "</td>" +
        "<td>" + C.fmtMoney(fromDividends) + "</td></tr>"
      );
      var noContrib = g.monthsNoContribution;
      rows.push(
        "<tr><td><strong>Stop contributing</strong> — let the balance work</td>" +
        "<td>" + duration(noContrib) + "</td>" +
        "<td>" + C.fmtMoney(g.input.currentValue) + "</td>" +
        "<td>" + C.fmtMoney(Math.max(0, g.requiredValue - g.input.currentValue)) + "</td></tr>"
      );
    }
    U.setHTML("routes-body", rows.join(""));
  }

  function renderMilestones(g) {
    var html = g.milestones
      .map(function (m) {
        return (
          "<li><span class=\"m-label\">" + C.fmtMoney(m.monthlyIncome) + "/mo</span>" +
          "<span class=\"m-val\">" + duration(m.months) + "</span></li>"
        );
      })
      .join("");
    U.setHTML("milestones", html);
  }

  var persist = U.debounce(function () {
    U.saveState("goal", readAll());
  }, 400);

  function render(notify) {
    var values = readAll();
    var g = C.monthlyGoal(values);
    last = g;

    if (!g.feasible) {
      U.setText("out-required", "—");
      U.setText("out-required-sub", "A yield above 0% is needed to calculate the capital.");
      U.setText("out-years", "—");
      U.setText("out-months-note", "—");
      U.setText("out-income-now", "—");
      U.setText("out-deposits", "—");
      U.setText("out-deposits-note", "—");
      U.setText("out-netyield", "—");
      U.setText("out-progress-bar", "");
      D.getElementById("out-progress-bar").style.width = "0%";
    } else {
      U.setText("out-required", C.fmtMoney(g.requiredValue));
      U.setText(
        "out-required-sub",
        "to pay " + C.fmtMoney(g.input.targetMonthly) + "/mo after a " +
        C.fmtNumber(g.input.taxPct, 0) + "% dividend tax at a " + C.fmtPct(g.input.yieldPct, 1) + " yield"
      );

      U.setText("out-years", duration(g.months));
      U.setText(
        "out-months-note",
        isFinite(g.months)
          ? Math.round(g.months) + " months · " + (g.months === 0 ? "goal already met" : C.fmtMoney(g.input.monthlyContribution) + "/mo")
          : "not reachable within 100 years"
      );

      U.setText("out-netyield", C.fmtPct(g.netYieldPct, 2));
      U.setText("out-gross-note", "gross " + C.fmtPct(g.input.yieldPct, 1) + " after " + C.fmtNumber(g.input.taxPct, 0) + "% tax");

      U.setText("out-income-now", C.fmtMoney(g.incomeNowMonthly) + "/mo");
      var deposits = isFinite(g.months) ? g.months * g.input.monthlyContribution : 0;
      U.setText("out-deposits", C.fmtMoney(deposits));
      U.setText(
        "out-deposits-note",
        isFinite(g.months)
          ? Math.round(g.months) + " deposits of " + C.fmtMoney(g.input.monthlyContribution)
          : "goal not reachable at this rate"
      );

      var pct = Math.max(0, Math.min(100, g.progressPct));
      D.getElementById("out-progress-bar").style.width = pct + "%";
      U.setText("out-progress-label", C.fmtPct(g.progressPct, 1) + " of the way");
      U.setText("out-today", C.fmtMoney(g.input.currentValue));
    }

    renderChart(g);
    renderMilestones(g);
    renderRoutes(g);

    if (notify !== false) persist();
  }

  /* The prose quotes the default scenario, so it is calculated live. */
  function fillExample() {
    var g = C.monthlyGoal(DEFAULTS);
    U.setText("ex-required", C.fmtMoney(g.requiredValue));
    U.setText("ex-monthly", C.fmtMoney(DEFAULTS.monthlyContribution));
    U.setText("ex-years", duration(g.months));
    U.setText("ex-contrib",
      C.fmtMoney(isFinite(g.months) ? g.months * DEFAULTS.monthlyContribution : 0)
    );
  }

  U.ready(function () {
    var stored = U.loadState("goal");
    writeAll(stored || DEFAULTS);

    Object.keys(FIELDS).forEach(function (key) {
      U.syncPair(node(key), D.getElementById(RANGES[key]), function () {
        render();
      });
    });

    U.on(D.getElementById("btn-reset"), "click", function () {
      writeAll(DEFAULTS);
      render();
    });

    render(false);
    fillExample();
  });
})();
