/* ==========================================================================
   WebCalcHub — /ja/ page controller
   One controller for the Japanese hub and the ten Japanese ticker calculators.
   The page supplies window.DIVICALC_PAGE (ticker facts + presets) before this
   script runs; every number on screen is computed here from
   WebCalcHub.snowball(), the same model the English and Korean pages use.

   Japanese-specific behaviour:
     * inputs and results are in 円 (JPY)
     * a ドル円レート field converts today's price/payout into 円
     * the payout cards show 100万円 and 1,000万円 positions
     * three tax presets: 新NISA 10% / 特定口座 28.284% / 税引前 0%
   ========================================================================== */
(function () {
  "use strict";

  var C = window.WebCalcHub;
  var J = window.DiviJA;
  var U = window.DiviUI;
  var D = document;

  var P = window.DIVICALC_PAGE || {};
  var TICKER = P.ticker || "ポートフォリオ";
  var UNIT = P.unit || "株";
  var PAYMENTS = Math.max(1, Math.round(P.paymentsPerYear || 4));
  var PRICE = P.price > 0 ? P.price : 0;
  var PER_SHARE = P.perShare > 0 ? P.perShare : PRICE * (P.yieldPct || 0) / 100;
  var FX_DATE = J.FX_DATE;

  var FREQ_LABEL = P.frequencyJa || (PAYMENTS === 12 ? "毎月分配" : PAYMENTS === 4 ? "四半期分配" : "年1回分配");

  var DEF_INITIAL = 1000000;   /* 100万円 */
  var DEF_MONTHLY = 30000;     /* 3万円 */
  var DEF_YEARS = 20;

  var DEFAULTS = {
    initial: P.initial === undefined ? DEF_INITIAL : P.initial,
    monthly: P.monthly === undefined ? DEF_MONTHLY : P.monthly,
    yieldPct: P.yieldPct === undefined ? 3.19 : P.yieldPct,
    divGrowthPct: P.divGrowthPct === undefined ? 4 : P.divGrowthPct,
    priceGrowthPct: P.priceGrowthPct === undefined ? 4 : P.priceGrowthPct,
    taxPct: P.taxPct === undefined ? J.TAX_SPECIFIC : P.taxPct,
    years: P.years === undefined ? DEF_YEARS : P.years,
    fx: P.fx === undefined ? J.FX_DEFAULT : P.fx,
    drip: true
  };

  var FIELDS = {
    initial: "in-initial",
    monthly: "in-monthly",
    yieldPct: "in-yield",
    divGrowthPct: "in-divgrowth",
    priceGrowthPct: "in-pricegrowth",
    taxPct: "in-tax",
    years: "in-years",
    fx: "in-fx"
  };

  var RANGES = {
    initial: "in-initial-range",
    monthly: "in-monthly-range",
    yieldPct: "in-yield-range",
    divGrowthPct: "in-divgrowth-range",
    priceGrowthPct: "in-pricegrowth-range",
    taxPct: "in-tax-range",
    years: "in-years-range",
    fx: "in-fx-range"
  };

  /* The hub's quick presets use the same trailing figures as the ticker pages. */
  var PRESETS = {
    vym: { yieldPct: 2.4, divGrowthPct: 5.5, priceGrowthPct: 5 },
    schd: { yieldPct: 3.19, divGrowthPct: 5, priceGrowthPct: 5 },
    jepi: { yieldPct: 8.44, divGrowthPct: 1.5, priceGrowthPct: 3 },
    jepq: { yieldPct: 13.34, divGrowthPct: 1.5, priceGrowthPct: 3 },
    voo: { yieldPct: 1.16, divGrowthPct: 5.5, priceGrowthPct: 6 },
    o: { yieldPct: 5.61, divGrowthPct: 2.5, priceGrowthPct: 3 }
  };

  /* 円の入力欄は3桁区切りで見せる (1,000,000)。 */
  var MONEY = { initial: true, monthly: true };

  var chart = null;
  var metric = "value";
  var last = null;
  var pairs = {};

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
      if (input) input.value = MONEY[key] ? C.fmtNumber(v, 0) : v;
      if (range && isFinite(parseFloat(String(v).replace(/,/g, "")))) {
        var min = parseFloat(range.min);
        var max = parseFloat(range.max);
        range.value = Math.max(min, Math.min(max, parseFloat(String(v).replace(/,/g, ""))));
        if (pairs[key] && pairs[key].paint) pairs[key].paint();
      }
    });
    var drip = D.getElementById("in-drip");
    if (drip) drip.checked = values.drip === undefined ? DEFAULTS.drip : !!values.drip;
    paintTaxPreset(values.taxPct === undefined ? DEFAULTS.taxPct : values.taxPct);
  }

  /* 税率プリセットの選択状態を、いまの税率に合わせる。 */
  function paintTaxPreset(taxPct) {
    var buttons = U.$$("[data-tax]");
    if (!buttons.length) return;
    var matched = false;
    buttons.forEach(function (btn) {
      var t = parseFloat(btn.getAttribute("data-tax"));
      var on = Math.abs(t - taxPct) < 0.001;
      if (on) matched = true;
      btn.setAttribute("aria-pressed", on ? "true" : "false");
    });
    if (!matched) {
      buttons.forEach(function (btn) { btn.setAttribute("aria-pressed", "false"); });
    }
    U.setText("tax-preset-note", taxNote(taxPct));
  }

  function taxNote(taxPct) {
    if (Math.abs(taxPct - J.TAX_NISA) < 0.001) {
      return "新NISA（成長投資枠）: 日本国内の税金は0%、米国の源泉徴収10%だけが引かれます。";
    }
    if (Math.abs(taxPct - J.TAX_SPECIFIC) < 0.001) {
      return "特定口座（源泉徴収あり）: 米国10%＋日本の20.315%（米国源泉後の90%に対して）＝実効" + J.fmtPct(J.TAX_SPECIFIC, 3) + "。申告は原則不要です。";
    }
    if (Math.abs(taxPct) < 0.001) {
      return "税引前: 税金を一切引かない金額です。実際の手取りはここから10〜28.3%減ります。";
    }
    return "税率 " + J.fmtPct(taxPct, 3) + " で計算しています。実際の税率は口座と申告方法で変わります。";
  }

  /* ------------------------------------------------- 手取りカード（円） */

  function paintPayout(prefix, investJpy, values) {
    if (!D.getElementById(prefix + "-shares")) return;
    var m = J.payout({
      investJpy: investJpy,
      price: PRICE,
      perShare: PER_SHARE,
      paymentsPerYear: PAYMENTS,
      taxPct: values.taxPct,
      fx: values.fx
    });
    U.setText(prefix + "-usd", "約 " + J.fmtUsd(m.usd, 0) + "（" + J.fmtFx(values.fx) + "/$）");
    U.setText(prefix + "-shares", J.fmtShares(m.shares, UNIT));
    U.setText(prefix + "-gross", J.fmtJpy(m.grossJpy));
    U.setText(prefix + "-net", J.fmtJpy(m.netJpy));
    U.setText(prefix + "-monthly", J.fmtJpy(m.monthlyNet));
    U.setText(prefix + "-pp", J.fmtJpy(m.netPerPayment) + " × " + PAYMENTS + "回");
    return m;
  }

  function paintSnapshot(values) {
    var fx = values.fx > 0 ? values.fx : J.FX_DEFAULT;
    U.setText("snap-price", J.fmtUsd(PRICE, 2));
    U.setText("snap-price-jpy", J.fmtJpy(PRICE * fx));
    U.setText("snap-per-share", J.fmtUsd(PER_SHARE, 2));
    U.setText("snap-per-share-jpy", J.fmtJpy(PER_SHARE * fx));
    if (PRICE > 0) U.setText("snap-yield", J.fmtPct((PER_SHARE / PRICE) * 100, 2));
    U.setText("snap-fx", J.fmtFx(fx) + " / $1（" + FX_DATE + "）");
  }

  /* ------------------------------------------------------ 円の入力欄 */

  function syncMoney(numberEl, rangeEl, onChange) {
    if (!numberEl) return;
    var min = rangeEl ? parseFloat(rangeEl.min) : 0;
    var max = rangeEl ? parseFloat(rangeEl.max) : Infinity;

    function paint() {
      if (!rangeEl) return;
      var lo = parseFloat(rangeEl.min || "0");
      var hi = parseFloat(rangeEl.max || "100");
      var val = parseFloat(rangeEl.value || "0");
      var pct = hi > lo ? ((val - lo) / (hi - lo)) * 100 : 0;
      rangeEl.style.setProperty("--fill", Math.max(0, Math.min(100, pct)) + "%");
    }

    function show(v) {
      numberEl.value = v === "" || v === null || v === undefined ? "" : C.fmtNumber(v, 0);
    }

    function push(v) {
      if (rangeEl) {
        rangeEl.value = Math.max(min, Math.min(max, v));
        paint();
      }
      onChange();
    }

    U.on(numberEl, "input", function () {
      var digits = String(numberEl.value).replace(/[^0-9]/g, "");
      var atEnd = numberEl.selectionStart === numberEl.value.length;
      numberEl.value = digits === "" ? "" : C.fmtNumber(Number(digits), 0);
      if (atEnd) {
        try { numberEl.setSelectionRange(numberEl.value.length, numberEl.value.length); } catch (e) { /* ignore */ }
      }
      push(C.toNumber(digits, 0));
    });

    U.on(numberEl, "blur", function () {
      var v = Math.max(min, Math.min(max, C.toNumber(numberEl.value, min)));
      show(v);
      push(v);
    });

    if (rangeEl) {
      U.on(rangeEl, "input", function () {
        var v = C.toNumber(rangeEl.value, min);
        show(v);
        paint();
        onChange();
      });
    }

    show(C.toNumber(numberEl.value, min));
    if (rangeEl) {
      rangeEl.value = C.toNumber(numberEl.value, min);
      paint();
    }
  }

  /* --------------------------------------------------------------- render */

  /* 結果カードの内訳を合わせる株価上昇分 ＝ 最終評価額 − 累計投資 − 税引後の分配金。
     再投資をオフにしても現金保有分が税引後の分配金と同じなので、同じ式が成り立つ。 */
  function priceGainOf(active) {
    return active.finalValue - active.totalContributions - active.totalDividendsNet;
  }

  function renderChart(result) {
    var rows = result.comparison;
    var series;

    if (metric === "income") {
      series = [
        {
          name: "再投資",
          color: "#0fa968",
          area: true,
          points: [[0, 0]].concat(rows.map(function (r) { return [r.year, r.dripDividends]; }))
        },
        {
          name: "現金で受け取り",
          color: "#7d8b99",
          dash: true,
          points: [[0, 0]].concat(rows.map(function (r) { return [r.year, r.noDripDividends]; }))
        }
      ];
    } else {
      series = [
        {
          name: "再投資",
          color: "#0fa968",
          area: true,
          points: [[0, result.input.initial]].concat(rows.map(function (r) { return [r.year, r.drip]; }))
        },
        {
          name: "現金で受け取り",
          color: "#7d8b99",
          dash: true,
          points: [[0, result.input.initial]].concat(rows.map(function (r) { return [r.year, r.noDrip]; }))
        }
      ];
    }

    var cfg = {
      series: series,
      height: 320,
      yFormat: J.fmtJpyCompact,
      yTooltipFormat: J.fmtJpy,
      xFormat: function (v) { return Math.round(v) + "年"; },
      xTooltipFormat: function (v) { return Math.round(v) + "年目"; },
      ariaLabel: metric === "income"
        ? TICKER + " の年間分配金、再投資と現金受け取りの比較"
        : TICKER + " の評価額、再投資と現金受け取りの比較"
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
          "<td>" + r.year + "年目</td>" +
          "<td>" + J.fmtJpy(r.contributions) + "</td>" +
          "<td>" + J.fmtJpy(r.totalValue) + "</td>" +
          "<td>" + J.fmtJpy(r.dividendsNet) + "</td>" +
          "<td>" + J.fmtJpy(r.cumDividendsNet) + "</td>" +
          "<td>" + J.fmtJpy(r.monthlyDividendNet) + "</td>" +
          "</tr>"
        );
      })
      .join("");

    U.setHTML("year-body", html || '<tr><td colspan="6">投資期間を1年以上で入力してください。</td></tr>');
    U.setText("table-sub", result.input.drip ? "分配金を再投資" : "分配金を現金で受け取り");
    U.setText("table-ticker", TICKER);
  }

  function render(notify) {
    var values = readAll();
    var result = C.snowball(values);
    last = result;

    var years = result.input.years;
    var active = result.active;

    U.setText("out-final-label", years + "年後の評価額（予想）");
    U.setText("out-final", J.fmtJpyCompact(active.finalValue));
    var priceGain = priceGainOf(active);
    U.setText(
      "out-final-sub",
      J.fmtJpy(active.finalValue) + " ・ 累計投資 " + J.fmtJpyCompact(active.totalContributions) +
        " ＋ 税引後の分配金 " + J.fmtJpyCompact(active.totalDividendsNet) + " " +
        (result.input.drip ? "を再投資" : "を現金で保有") +
        (priceGain >= -0.5 ? " ＋ 株価上昇分 " : " − 株価下落分 ") + J.fmtJpyCompact(Math.abs(priceGain))
    );

    U.setText("out-contrib", J.fmtJpy(active.totalContributions));
    U.setText("out-divs", J.fmtJpy(active.totalDividendsNet));
    U.setText(
      "out-divs-note",
      "税率 " + J.fmtPct(result.input.taxPct, 3) + " 適用 ・ 税引前 " + J.fmtJpyCompact(active.totalDividendsGross)
    );

    U.setText("out-monthly", J.fmtJpy(active.finalYearMonthlyNet));
    U.setText(
      "out-annual-note",
      "年 " + J.fmtJpyCompact(active.finalYearDividendsNet) + " ・ 評価額比 " + J.fmtPct(active.finalNetYieldPct, 2) + "（税引後ベース）"
    );

    U.setText("out-drip-gain", J.fmtJpy(result.dripOn.finalValue - result.dripOff.finalValue));

    var firstMonthly = result.active.rows.length ? result.active.rows[0].monthlyDividendNet : 0;
    var lastMonthly = active.finalYearMonthlyNet;
    var multiple = firstMonthly > 0 ? lastMonthly / firstMonthly : 0;
    U.setText(
      "out-quick",
      multiple >= 1.05
        ? "月平均の分配金は " + J.fmtJpy(firstMonthly) + " から " + J.fmtJpy(lastMonthly) + " へ、" + years +
          "年で約 " + (Math.round(multiple * 10) / 10) + "倍になります" +
          (result.input.drip ? "（分配金を再投資した場合）。" : "（分配金を現金で受け取った場合）。")
        : "月平均の分配金は " + J.fmtJpy(lastMonthly) + " 前後で推移します。利回り・成長率・期間を上げてみてください。"
    );

    U.setText(
      "drip-note",
      result.input.drip
        ? "オン: 受け取った分配金で毎月買い増します"
        : "オフ: 分配金は現金で積み立て、再投資しません"
    );

    paintTaxPreset(result.input.taxPct);
    paintSnapshot(values);
    paintPayout("p100", 1000000, values);
    paintPayout("p1000", 10000000, values);
    renderChart(result);
    renderTable(result);

    if (notify !== false) persist();
  }

  /* ---------------------------------------------------------- persistence */

  var persist = U.debounce(function () {
    U.saveState("ja:" + (P.key || TICKER), readAll());
  }, 400);

  /* ------------------------------------------------------ worked example */

  function fillExample() {
    var r = C.snowball(DEFAULTS);
    var on = r.dripOn;
    U.setText("ex-final", J.fmtJpy(on.finalValue));
    U.setText("ex-divs", J.fmtJpy(on.totalDividendsNet));
    U.setText("ex-contrib", J.fmtJpy(on.totalContributions));
    U.setText("ex-monthly", J.fmtJpy(on.finalYearMonthlyNet));
    U.setText("ex-monthly-1", J.fmtJpy(on.rows.length ? on.rows[0].monthlyDividendNet : 0));
    U.setText("ex-nodrip", J.fmtJpy(r.dripOff.finalValue));
    var m = J.payout({
      investJpy: DEFAULTS.initial,
      price: PRICE,
      perShare: PER_SHARE,
      paymentsPerYear: PAYMENTS,
      taxPct: DEFAULTS.taxPct,
      fx: DEFAULTS.fx
    });
    U.setText("ex-shares", J.fmtShares(m.shares, UNIT));
    U.setText("ex-year1", J.fmtJpy(m.netJpy));
  }

  /* ----------------------------------------------------- live market data */

  /* assets/data/market-data.json is refreshed every weekday morning by GitHub
     Actions (tools/update_market_data.py). It carries the latest close, the
     trailing payout and the 円/ドル rate, so the snapshot, the payout cards
     and the default yield follow the market instead of the day the page was
     built. Anything missing or unusable leaves the HTML values in place. */
  function applyMarket(data) {
    if (!data) return;
    var t = data.tickers ? data.tickers[TICKER] : null;
    var liveYield = null;

    if (t && t.price > 0 && t.annualDividend > 0) {
      PRICE = Math.round(t.price * 100) / 100;
      PER_SHARE = Math.round(t.annualDividend * 10000) / 10000;
      liveYield = Math.round((PER_SHARE / PRICE) * 10000) / 100;
    }

    if (liveYield === null && PRICE > 0) liveYield = DEFAULTS.yieldPct;

    /* ハブは銘柄を持たないので SCHD の指標に合わせる。 */
    if (liveYield === null && data.tickers && data.tickers.SCHD) {
      var s = data.tickers.SCHD;
      if (s.price > 0 && s.annualDividend > 0) {
        liveYield = Math.round((s.annualDividend / s.price) * 10000) / 100;
      }
    }

    Object.keys(PRESETS).forEach(function (key) {
      var m = data.tickers ? data.tickers[key.toUpperCase()] : null;
      if (m && m.price > 0 && m.annualDividend > 0) {
        PRESETS[key].yieldPct = Math.round((m.annualDividend / m.price) * 10000) / 100;
      }
    });

    /* ハブのプリセットチップに表示した利回りも最新値に。 */
    U.$$(".preset[data-preset]").forEach(function (btn) {
      var key = btn.getAttribute("data-preset");
      var meta = btn.querySelector(".p-meta");
      if (!meta || !PRESETS[key]) return;
      meta.textContent = meta.textContent.replace(/^[\d.]+%/, PRESETS[key].yieldPct.toFixed(2) + "%");
    });

    if (liveYield !== null) {
      var oldYield = DEFAULTS.yieldPct;
      DEFAULTS.yieldPct = liveYield;
      var yInput = node("yieldPct");
      var yCurrent = yInput ? parseFloat(String(yInput.value).replace(/,/g, "")) : NaN;
      if (yInput && (!isFinite(yCurrent) || Math.abs(yCurrent - oldYield) < 0.005)) {
        yInput.value = liveYield;
        var yRange = D.getElementById(RANGES.yieldPct);
        if (yRange) {
          yRange.value = Math.max(parseFloat(yRange.min), Math.min(parseFloat(yRange.max), liveYield));
          if (pairs.yieldPct && pairs.yieldPct.paint) pairs.yieldPct.paint();
        }
      }
    }

    /* ドル円: 自分で書き換えた訪問者はそのまま、そうでなければ最新値に。 */
    if (data.usdjpy > 0) {
      var oldFx = DEFAULTS.fx;
      DEFAULTS.fx = Math.round(data.usdjpy * 100) / 100;
      var fxInput = node("fx");
      var fxCurrent = fxInput ? parseFloat(String(fxInput.value).replace(/,/g, "")) : NaN;
      if (fxInput && (!isFinite(fxCurrent) || Math.abs(fxCurrent - oldFx) < 0.05)) {
        fxInput.value = String(DEFAULTS.fx);
        var fxRange = D.getElementById(RANGES.fx);
        if (fxRange) {
          fxRange.value = Math.max(parseFloat(fxRange.min), Math.min(parseFloat(fxRange.max), DEFAULTS.fx));
          if (pairs.fx && pairs.fx.paint) pairs.fx.paint();
        }
      }
      FX_DATE = data.jpyAsOf || FX_DATE;
    }

    var priceDate = D.getElementById("snap-price-date");
    if (priceDate) {
      priceDate.textContent = (data.asOf || (t && t.asOf) || "") + " 終値";
    }

    render(false);
    fillExample();
  }

  /* ---------------------------------------------------------------- boot */

  U.ready(function () {
    var stored = U.loadState("ja:" + (P.key || TICKER));
    if (stored) writeAll(stored);
    else writeAll(DEFAULTS);

    Object.keys(FIELDS).forEach(function (key) {
      var range = D.getElementById(RANGES[key]);
      var rerender = function () { render(); };
      if (MONEY[key]) {
        syncMoney(node(key), range, rerender);
      } else {
        var pair = U.syncPair(node(key), range, rerender);
        if (pair) pairs[key] = pair;
      }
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

    U.$$("[data-tax]").forEach(function (btn) {
      U.on(btn, "click", function () {
        var tax = parseFloat(btn.getAttribute("data-tax"));
        var input = node("taxPct");
        var range = D.getElementById(RANGES.taxPct);
        if (input) input.value = tax;
        if (range) {
          range.value = Math.max(parseFloat(range.min), Math.min(parseFloat(range.max), tax));
          if (pairs.taxPct && pairs.taxPct.paint) pairs.taxPct.paint();
        }
        render();
      });
    });

    U.$$("[data-preset]").forEach(function (btn) {
      U.on(btn, "click", function () {
        var key = btn.getAttribute("data-preset");
        var preset = PRESETS[key];
        if (!preset) return;
        U.$$("[data-preset]").forEach(function (b) {
          b.setAttribute("aria-pressed", b === btn ? "true" : "false");
        });
        writeAll(Object.assign({}, DEFAULTS, preset, { drip: true }));
        render();
      });
    });

    U.on(D.getElementById("btn-reset"), "click", function () {
      writeAll(DEFAULTS);
      U.$$("[data-preset]").forEach(function (b) {
        b.setAttribute("aria-pressed", b.getAttribute("data-preset") === "schd" ? "true" : "false");
      });
      render();
    });

    U.on(D.getElementById("btn-copy"), "click", function () {
      if (!last) return;
      var i = last.input;
      var a = last.active;
      var gain = priceGainOf(a);
      var text = [
        "WebCalcHub — " + TICKER + " の配当金計算",
        i.years + "年 ・ 利回り " + J.fmtPct(i.yieldPct, 2) + " ・ 分配金成長 " + J.fmtPct(i.divGrowthPct, 1) +
          " ・ 株価上昇 " + J.fmtPct(i.priceGrowthPct, 1) + " ・ 税率 " + J.fmtPct(i.taxPct, 3) +
          " ・ 再投資 " + (i.drip ? "オン" : "オフ") + " ・ " + J.fmtFx(i.fx) + "/$",
        "初期 " + J.fmtJpy(i.initial) + " ＋ 毎月 " + J.fmtJpy(i.monthly),
        "評価額（予想）: " + J.fmtJpy(a.finalValue),
        "累計投資額: " + J.fmtJpy(a.totalContributions),
        "税引後の分配金合計: " + J.fmtJpy(a.totalDividendsNet),
        (gain >= 0 ? "株価上昇分: " : "株価下落分: ") + J.fmtJpy(Math.abs(gain)),
        "最終年の月平均分配金（税引後）: " + J.fmtJpy(a.finalYearMonthlyNet),
        "https://webcalchub.com/ja/" + (P.slug || "")
      ].join("\n");

      var btn = D.getElementById("btn-copy");
      var done = function () {
        var old = btn.textContent;
        btn.textContent = "コピーしました";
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
