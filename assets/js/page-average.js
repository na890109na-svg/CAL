/* ==========================================================================
   WebCalcHub — page controller: Stock Average Down
   ========================================================================== */
(function () {
  "use strict";

  var C = window.WebCalcHub;
  var U = window.DiviUI;
  var D = document;

  var MAX_LOTS = 4;

  var DEFAULTS = {
    lots: [
      { shares: 100, price: 100 },
      { shares: 50, price: 78 }
    ],
    currentPrice: 78,
    targetAverage: 85
  };

  var state = {
    lots: DEFAULTS.lots.map(function (l) { return { shares: l.shares, price: l.price }; }),
    currentPrice: DEFAULTS.currentPrice,
    targetAverage: DEFAULTS.targetAverage
  };

  var chart = null;

  function num(value, fallback) {
    var n = C.toNumber(value, fallback);
    return isFinite(n) ? n : fallback;
  }

  /* ------------------------------------------------------------- rendering */

  function renderLots() {
    var html = state.lots
      .map(function (lot, i) {
        var removable = i > 0;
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
            : '<span></span>') +
          "</div>"
        );
      })
      .join("");

    U.setHTML("lots", html);
    var addBtn = D.getElementById("btn-add-buy");
    if (addBtn) addBtn.disabled = state.lots.length >= MAX_LOTS;
  }

  function readLotsFromDom() {
    U.$$("#lots .lot-row").forEach(function (row) {
      var index = parseInt(row.getAttribute("data-index"), 10);
      if (!state.lots[index]) return;
      var sharesEl = row.querySelector('[data-field="shares"]');
      var priceEl = row.querySelector('[data-field="price"]');
      state.lots[index] = {
        shares: num(sharesEl.value, 0),
        price: num(priceEl.value, 0)
      };
    });
  }

  function renderChart(result) {
    var wrap = D.getElementById("chart");
    if (!result.hasPosition || result.lots.length === 0) {
      wrap.innerHTML = '<div class="chart-empty">Add shares and a price to see your average after each buy.</div>';
      chart = null;
      return;
    }

    var points = result.lots.map(function (leg, i) {
      return [i + 1, leg.avgAfter];
    });

    var cfg = {
      series: [
        { name: "Average cost", color: "#0fa968", area: false, showDots: true, points: points }
      ],
      annotations: result.currentPrice > 0
        ? [{ y: result.currentPrice, label: "Current " + C.fmtMoney(result.currentPrice, 2), color: "#d98b23" }]
        : [],
      height: 280,
      yFormat: function (v) { return "$" + C.fmtNumber(v, 0); },
      yTooltipFormat: function (v) { return C.fmtMoney(v, 2); },
      xFormat: function (v) { return v === 1 ? "Buy 1" : "Buy " + Math.round(v); },
      xTooltipFormat: function (v) { return "After buy " + Math.round(v); },
      ariaLabel: "Average price after each buy"
    };

    if (!chart) chart = window.DiviCharts.line(wrap, cfg);
    else chart.redraw(cfg);
  }

  function renderTable(result) {
    if (!result.hasPosition) {
      U.setHTML("legs-body", '<tr><td colspan="6">Enter shares and a price to see the breakdown.</td></tr>');
      return;
    }
    var rows = result.lots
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
    U.setHTML("legs-body", rows);
  }

  function renderTarget(result) {
    var target = state.targetAverage;
    if (!result.hasPosition || !(result.currentPrice > 0)) {
      U.setText("out-target", "Enter a position and a current price first.");
      return;
    }
    var shares = C.sharesToTargetAverage(result.totalShares, result.average, target, result.currentPrice);
    if (shares <= 0) {
      U.setText(
        "out-target",
        "A target of " + C.fmtMoney(target, 2) + " is not reachable by buying at " + C.fmtMoney(result.currentPrice, 2) +
        " — pick a target above the current price and below your average of " + C.fmtMoney(result.average, 2) + "."
      );
      return;
    }
    U.setText(
      "out-target",
      "Buy about " + C.fmtNumber(Math.ceil(shares), 0) + " more shares at " + C.fmtMoney(result.currentPrice, 2) +
      " (≈ " + C.fmtMoney(Math.ceil(shares) * result.currentPrice) + ") to bring your average to " + C.fmtMoney(target, 2) + "."
    );
  }

  var persist = U.debounce(function () {
    U.saveState("average", state);
  }, 400);

  function render(notify) {
    var result = C.averageDown({ lots: state.lots, currentPrice: state.currentPrice });

    if (!result.hasPosition) {
      U.setText("out-average", "—");
      U.setText("out-average-sub", "Add at least one buy with shares and a price.");
      U.setText("out-shares", "0");
      U.setText("out-shares-note", "no position yet");
      U.setText("out-cost", "$0");
      U.setText("out-breakeven", "—");
      U.setText("out-breakeven-note", "—");
      U.setText("out-pl", "—");
      U.setText("out-pl-note", "—");
    } else {
      U.setText("out-average", C.fmtMoney(result.average, 2));
      if (result.lots.length > 1) {
        U.setText(
          "out-average-sub",
          "was " + C.fmtMoney(result.firstAverage, 2) + " · " +
          (result.avgCutPct < 0 ? "down " + C.fmtPct(Math.abs(result.avgCutPct), 1) : "up " + C.fmtPct(result.avgCutPct, 1))
        );
      } else {
        U.setText("out-average-sub", "Add another buy to see the average move.");
      }

      U.setText("out-shares", C.fmtNumber(result.totalShares, 0));
      U.setText(
        "out-shares-note",
        result.addedShares > 0 ? "added " + C.fmtNumber(result.addedShares, 0) + " · " + C.fmtMoney(result.addedCapital) : "one buy only"
      );

      U.setText("out-cost", C.fmtMoney(result.totalCost));
      U.setText("out-cost-note", "avg " + C.fmtMoney(result.average, 2) + " per share");

      if (result.breakEvenPct === null) {
        U.setText("out-breakeven", "—");
        U.setText("out-breakeven-note", "enter the current price");
      } else {
        U.setText(
          "out-breakeven",
          (result.breakEvenPct >= 0 ? "+" : "") + C.fmtPct(result.breakEvenPct, 1)
        );
        U.setText(
          "out-breakeven-note",
          result.breakEvenPct >= 0
            ? "to " + C.fmtMoney(result.average, 2) + " from " + C.fmtMoney(result.currentPrice, 2)
            : "already above your average"
        );
      }

      if (result.currentPrice > 0) {
        U.setText("out-pl", (result.unrealized >= 0 ? "+" : "−") + C.fmtMoney(Math.abs(result.unrealized)));
        U.setText("out-pl-note", (result.unrealizedPct >= 0 ? "+" : "−") + C.fmtPct(Math.abs(result.unrealizedPct), 1) + " at the current price");
      } else {
        U.setText("out-pl", "—");
        U.setText("out-pl-note", "enter the current price");
      }
    }

    renderChart(result);
    renderTable(result);
    renderTarget(result);

    if (notify !== false) persist();
  }

  /* ------------------------------------------------------------------ boot */

  U.ready(function () {
    var stored = U.loadState("average");
    if (stored && Array.isArray(stored.lots) && stored.lots.length) {
      state.lots = stored.lots.slice(0, MAX_LOTS).map(function (l) {
        return { shares: num(l.shares, 0), price: num(l.price, 0) };
      });
      state.currentPrice = num(stored.currentPrice, DEFAULTS.currentPrice);
      state.targetAverage = num(stored.targetAverage, DEFAULTS.targetAverage);
    }

    var priceEl = D.getElementById("in-price");
    var targetEl = D.getElementById("in-target-avg");
    priceEl.value = state.currentPrice;
    targetEl.value = state.targetAverage;

    renderLots();

    // live edits inside the lot rows
    U.on(D.getElementById("lots"), "input", function () {
      readLotsFromDom();
      render();
    });

    U.on(D.getElementById("lots"), "click", function (event) {
      var btn = event.target.closest("[data-remove]");
      if (!btn) return;
      var index = parseInt(btn.getAttribute("data-remove"), 10);
      readLotsFromDom();
      state.lots.splice(index, 1);
      renderLots();
      render();
    });

    U.on(D.getElementById("btn-add-buy"), "click", function () {
      if (state.lots.length >= MAX_LOTS) return;
      readLotsFromDom();
      var lastPrice = state.lots.length ? state.lots[state.lots.length - 1].price : state.currentPrice;
      state.lots.push({ shares: 0, price: lastPrice || state.currentPrice || 0 });
      renderLots();
      render();
      var newIndex = state.lots.length - 1;
      var el = D.getElementById("lot-shares-" + newIndex);
      if (el) el.focus();
    });

    U.on(priceEl, "input", function () {
      state.currentPrice = num(priceEl.value, 0);
      render();
    });

    U.on(targetEl, "input", function () {
      state.targetAverage = num(targetEl.value, 0);
      renderTarget(C.averageDown({ lots: state.lots, currentPrice: state.currentPrice }));
    });

    U.on(D.getElementById("btn-reset"), "click", function () {
      state.lots = DEFAULTS.lots.map(function (l) { return { shares: l.shares, price: l.price }; });
      state.currentPrice = DEFAULTS.currentPrice;
      state.targetAverage = DEFAULTS.targetAverage;
      priceEl.value = state.currentPrice;
      targetEl.value = state.targetAverage;
      renderLots();
      render();
    });

    render(false);
  });
})();
