/* ==========================================================================
   WebCalcHub — /ko/ page controller
   One controller for the Korean hub and the ten Korean ticker calculators.
   The page supplies window.DIVICALC_PAGE (ticker facts + presets) before this
   script runs; every number on screen is computed here from
   WebCalcHub.snowball(), the same model the English pages use.

   Korean-specific behaviour:
     * inputs and results are in 원 (KRW)
     * a 원/달러 rate field converts today's price/payout into 원
     * the payout cards show 1,000만 원 and 1억 원 positions
     * the tax preset is 15.0% — US withholding on US-listed dividends;
     * Korean stocks keep 15.4%; domestic-listed US-dividend ETFs have US tax
     * withheld at fund level first, with a partial foreign tax credit at
     * withholding from 2025 (actual burden varies by product/account/individual)
   ========================================================================== */
(function () {
  "use strict";

  var C = window.WebCalcHub;
  var K = window.DiviKO;
  var U = window.DiviUI;
  var D = document;

  var P = window.DIVICALC_PAGE || {};
  var TICKER = P.ticker || "포트폴리오";
  var PAYMENTS = Math.max(1, Math.round(P.paymentsPerYear || 4));
  var PRICE = P.price > 0 ? P.price : 0;
  var PER_SHARE = P.perShare > 0 ? P.perShare : PRICE * (P.yieldPct || 0) / 100;
  var FX_DATE = K.FX_DATE;

  var FREQ_LABEL = P.frequencyKo || (PAYMENTS === 12 ? "월배당" : PAYMENTS === 4 ? "분기배당" : "연 1회");

  var DEFAULTS = {
    initial: P.initial === undefined ? 10000000 : P.initial,
    monthly: P.monthly === undefined ? 300000 : P.monthly,
    yieldPct: P.yieldPct === undefined ? 3.14 : P.yieldPct,
    divGrowthPct: P.divGrowthPct === undefined ? 5 : P.divGrowthPct,
    priceGrowthPct: P.priceGrowthPct === undefined ? 5 : P.priceGrowthPct,
    taxPct: P.taxPct === undefined ? 15.0 : P.taxPct,
    years: P.years === undefined ? 20 : P.years,
    fx: P.fx === undefined ? K.FX_DEFAULT : P.fx,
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
    schd: { yieldPct: 3.14, divGrowthPct: 5, priceGrowthPct: 5 },
    jepi: { yieldPct: 8.41, divGrowthPct: 1.5, priceGrowthPct: 3 },
    voo: { yieldPct: 1.16, divGrowthPct: 5.5, priceGrowthPct: 6 },
    o: { yieldPct: 5.51, divGrowthPct: 2.5, priceGrowthPct: 3 }
  };

  /* 원화 금액 입력칸은 쉼표를 넣어 보여준다 (10,000,000). */
  var MONEY = { initial: true, monthly: true };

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
      if (input) input.value = MONEY[key] ? C.fmtNumber(v, 0) : v;
      if (range && isFinite(parseFloat(String(v).replace(/,/g, "")))) {
        var min = parseFloat(range.min);
        var max = parseFloat(range.max);
        range.value = Math.max(min, Math.min(max, parseFloat(String(v).replace(/,/g, ""))));
      }
    });
    var drip = D.getElementById("in-drip");
    if (drip) drip.checked = values.drip === undefined ? DEFAULTS.drip : !!values.drip;
  }

  /* --------------------------------------------------- 실수령액 카드 (원화) */

  function paintPayout(prefix, investWon, values) {
    if (!D.getElementById(prefix + "-shares")) return;
    var m = K.payout({
      investWon: investWon,
      price: PRICE,
      perShare: PER_SHARE,
      paymentsPerYear: PAYMENTS,
      taxPct: values.taxPct,
      fx: values.fx
    });
    U.setText(prefix + "-usd", "약 " + K.fmtUsd(m.usd, 0) + " (" + K.fmtKrw(values.fx) + "/$ 기준)");
    U.setText(prefix + "-shares", K.fmtShares(m.shares));
    U.setText(prefix + "-gross", K.fmtKrw(m.grossWon));
    U.setText(prefix + "-net", K.fmtKrw(m.netWon));
    U.setText(prefix + "-monthly", K.fmtKrw(m.monthlyNet));
    U.setText(prefix + "-pp", K.fmtKrw(m.netPerPayment) + " × " + PAYMENTS + "회");
    return m;
  }

  function paintSnapshot(values) {
    var fx = values.fx > 0 ? values.fx : K.FX_DEFAULT;
    U.setText("snap-price", K.fmtUsd(PRICE, 2));
    U.setText("snap-price-won", K.fmtKrw(PRICE * fx));
    U.setText("snap-per-share", K.fmtUsd(PER_SHARE, 2));
    U.setText("snap-per-share-won", K.fmtKrw(PER_SHARE * fx));
    if (PRICE > 0) U.setText("snap-yield", K.fmtPct((PER_SHARE / PRICE) * 100, 2));
    U.setText("snap-fx", K.fmtKrw(fx) + " / $1");
    U.setText("snap-fx-note", FX_DATE + " 종가 기준·직접 수정 가능");
  }

  /* --------------------------------------------------- 원화 금액 입력칸 */

  /**
   * Like DiviUI.syncPair, but keeps thousands separators in the text field.
   * The value is read through WebCalcHub.toNumber, which drops commas.
   */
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
      if (digits === "") {
        numberEl.value = "";
      } else {
        numberEl.value = C.fmtNumber(Number(digits), 0);
      }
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

  /* 결과 카드의 합계를 맞추는 주가 상승분 = 최종 평가액 − 총 투입 − 세후 배당.
     재투자를 꺼도 현금 보유분이 세후 배당 합계와 같으므로 같은 식이 성립한다. */
  function priceGainOf(active) {
    return active.finalValue - active.totalContributions - active.totalDividendsNet;
  }

  function renderChart(result) {
    var rows = result.comparison;
    var series;

    if (metric === "income") {
      series = [
        {
          name: "배당 재투자",
          color: "#0fa968",
          area: true,
          points: [[0, 0]].concat(rows.map(function (r) { return [r.year, r.dripDividends]; }))
        },
        {
          name: "배당 현금 수령",
          color: "#7d8b99",
          dash: true,
          points: [[0, 0]].concat(rows.map(function (r) { return [r.year, r.noDripDividends]; }))
        }
      ];
    } else {
      series = [
        {
          name: "배당 재투자",
          color: "#0fa968",
          area: true,
          points: [[0, result.input.initial]].concat(rows.map(function (r) { return [r.year, r.drip]; }))
        },
        {
          name: "배당 현금 수령",
          color: "#7d8b99",
          dash: true,
          points: [[0, result.input.initial]].concat(rows.map(function (r) { return [r.year, r.noDrip]; }))
        }
      ];
    }

    var cfg = {
      series: series,
      height: 320,
      yFormat: K.fmtKrwCompact,
      yTooltipFormat: K.fmtKrw,
      xFormat: function (v) { return Math.round(v) + "년"; },
      xTooltipFormat: function (v) { return Math.round(v) + "년차"; },
      ariaLabel: metric === "income"
        ? TICKER + " 연간 배당금, 재투자 대비 현금 수령"
        : TICKER + " 포트폴리오 평가액, 재투자 대비 현금 수령"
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
          "<td>" + r.year + "년</td>" +
          "<td>" + K.fmtKrw(r.contributions) + "</td>" +
          "<td>" + K.fmtKrw(r.totalValue) + "</td>" +
          "<td>" + K.fmtKrw(r.dividendsNet) + "</td>" +
          "<td>" + K.fmtKrw(r.cumDividendsNet) + "</td>" +
          "<td>" + K.fmtKrw(r.monthlyDividendNet) + "</td>" +
          "</tr>"
        );
      })
      .join("");

    U.setHTML("year-body", html || '<tr><td colspan="6">투자 기간을 1년 이상으로 입력해 주세요.</td></tr>');
    U.setText("table-sub", result.input.drip ? "배당 재투자" : "배당 현금 수령 · 재투자 안 함");
    U.setText("table-ticker", TICKER);
  }

  function render(notify) {
    var values = readAll();
    var result = C.snowball(values);
    last = result;

    var years = result.input.years;
    var active = result.active;

    U.setText("out-final-label", years + "년 후 예상 평가액");
    U.setText("out-final", K.fmtKrwCompact(active.finalValue));
    var priceGain = priceGainOf(active);
    U.setText(
      "out-final-sub",
      K.fmtKrw(active.finalValue) + " · 총 투입 " + K.fmtKrwCompact(active.totalContributions) +
        " + 세후 배당 " + K.fmtKrwCompact(active.totalDividendsNet) + " " +
        (result.input.drip ? "재투자" : "현금 보유") +
        (priceGain >= -0.5 ? " + 주가 상승분 " : " − 주가 하락분 ") + K.fmtKrwCompact(Math.abs(priceGain))
    );

    U.setText("out-contrib", K.fmtKrw(active.totalContributions));
    U.setText("out-divs", K.fmtKrw(active.totalDividendsNet));
    U.setText(
      "out-divs-note",
      "세율 " + K.fmtPct(result.input.taxPct, 1) + " 적용 · 세전 " + K.fmtKrwCompact(active.totalDividendsGross)
    );

    U.setText("out-monthly", K.fmtKrw(active.finalYearMonthlyNet));
    U.setText(
      "out-annual-note",
      "연 " + K.fmtKrwCompact(active.finalYearDividendsNet) + " · 평가액 대비 " + K.fmtPct(active.finalNetYieldPct, 2) + " (세후 기준)"
    );

    U.setText("out-drip-gain", K.fmtKrw(result.dripOn.finalValue - result.dripOff.finalValue));

    var firstMonthly = result.active.rows.length ? result.active.rows[0].monthlyDividendNet : 0;
    var lastMonthly = active.finalYearMonthlyNet;
    var multiple = firstMonthly > 0 ? lastMonthly / firstMonthly : 0;
    U.setText(
      "out-quick",
      multiple >= 1.05
        ? "월 배당금이 " + K.fmtKrw(firstMonthly) + "에서 " + K.fmtKrw(lastMonthly) + "으로 " + years +
          "년 동안 약 " + (Math.round(multiple * 10) / 10) + "배 늘어납니다" +
          (result.input.drip ? " — 배당을 계속 재투자했을 때 기준입니다." : " — 배당을 현금으로 받았을 때 기준입니다.")
        : "월 배당금이 " + K.fmtKrw(lastMonthly) + " 근처에 머뭅니다. 배당률·성장률·기간을 올려보세요."
    );

    U.setText(
      "drip-note",
      result.input.drip
        ? "켜짐: 받은 배당으로 매달 주식을 더 삽니다"
        : "꺼짐: 배당을 현금으로 모으고 재투자하지 않습니다"
    );

    paintSnapshot(values);
    paintPayout("p10m", 10000000, values);
    paintPayout("p1e", 100000000, values);
    renderChart(result);
    renderTable(result);

    if (notify !== false) persist();
  }

  /* ---------------------------------------------------------- persistence */

  var persist = U.debounce(function () {
    U.saveState("ko:" + (P.key || TICKER), readAll());
  }, 400);

  /* ------------------------------------------------------ worked example */
  function fillExample() {
    var r = C.snowball(DEFAULTS);
    var on = r.dripOn;
    U.setText("ex-final", K.fmtKrw(on.finalValue));
    U.setText("ex-final-compact", K.fmtKrwCompact(on.finalValue));
    U.setText("ex-divs", K.fmtKrw(on.totalDividendsNet));
    U.setText("ex-contrib", K.fmtKrw(on.totalContributions));
    U.setText("ex-monthly", K.fmtKrw(on.finalYearMonthlyNet));
    U.setText("ex-monthly-1", K.fmtKrw(on.rows.length ? on.rows[0].monthlyDividendNet : 0));
    U.setText("ex-nodrip", K.fmtKrw(r.dripOff.finalValue));
    var m = K.payout({
      investWon: DEFAULTS.initial,
      price: PRICE,
      perShare: PER_SHARE,
      paymentsPerYear: PAYMENTS,
      taxPct: DEFAULTS.taxPct,
      fx: DEFAULTS.fx
    });
    U.setText("ex-shares", K.fmtShares(m.shares));
    U.setText("ex-year1", K.fmtKrw(m.netWon));
  }

  /* ----------------------------------------------------- live market data */

  /* assets/data/market-data.json is refreshed every weekday morning by
     GitHub Actions (tools/update_market_data.py). It carries the latest close,
     the trailing payout and the 원/달러 rate, so the snapshot, the payout cards
     and the default yield follow the market instead of the day the page was
     built. Anything missing or unusable leaves the HTML values in place. */
  var pairs = {};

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

    /* 허브는 종목이 없어 SCHD(첫 프리셋) 지표를 따라간다. */
    if (liveYield === null && data.tickers && data.tickers.SCHD) {
      var s = data.tickers.SCHD;
      if (s.price > 0 && s.annualDividend > 0) {
        liveYield = Math.round((s.annualDividend / s.price) * 10000) / 100;
      }
    }

    /* 허브 프리셋 배당률도 최신 값으로 — 버튼을 봤을 때 숫자가 살아 있게. */
    Object.keys(PRESETS).forEach(function (key) {
      var m = data.tickers ? data.tickers[key.toUpperCase()] : null;
      if (m && m.price > 0 && m.annualDividend > 0) {
        PRESETS[key].yieldPct = Math.round((m.annualDividend / m.price) * 10000) / 100;
      }
    });

    /* 허브 프리셋 칩에 보이는 배당률 숫자도 최신값으로. */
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
        }
        if (pairs.yieldPct && pairs.yieldPct.paint) pairs.yieldPct.paint();
      }
    }

    /* 환율: 직접 고친 방문자는 그대로, 아니면 최신 고시값으로. */
    if (data.usdkrw > 0) {
      var oldFx = DEFAULTS.fx;
      DEFAULTS.fx = Math.round(data.usdkrw);
      var fxInput = node("fx");
      var fxCurrent = fxInput ? parseFloat(String(fxInput.value).replace(/,/g, "")) : NaN;
      if (fxInput && (!isFinite(fxCurrent) || Math.abs(fxCurrent - oldFx) < 0.5)) {
        fxInput.value = String(DEFAULTS.fx);
        var fxRange = D.getElementById(RANGES.fx);
        if (fxRange) {
          fxRange.value = Math.max(parseFloat(fxRange.min), Math.min(parseFloat(fxRange.max), DEFAULTS.fx));
          fxRange.style.setProperty(
            "--fill",
            Math.max(0, Math.min(100, ((DEFAULTS.fx - parseFloat(fxRange.min)) / (parseFloat(fxRange.max) - parseFloat(fxRange.min))) * 100)) + "%"
          );
        }
      }
      FX_DATE = data.fxAsOf || FX_DATE;
    }

    var priceDate = D.getElementById("snap-price-date");
    if (priceDate) {
      priceDate.textContent = (data.asOf || (t && t.asOf) || "") + " 종가";
    }

    render(false);
    fillExample();
  }

  /* ---------------------------------------------------------------- boot */

  U.ready(function () {
    var stored = U.loadState("ko:" + (P.key || TICKER));
    if (stored) writeAll(stored);
    else writeAll(DEFAULTS);

    Object.keys(FIELDS).forEach(function (key) {
      var range = D.getElementById(RANGES[key]);
      var rerender = function () { render(); };
      if (MONEY[key]) {
        syncMoney(node(key), range, rerender);
      } else {
        var pair = U.syncPair(node(key), range, rerender);
        if (pair && pair.paint) pairs[key] = pair;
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
        "WebCalcHub — " + TICKER + " 배당금 계산",
        i.years + "년 · 배당률 " + K.fmtPct(i.yieldPct, 2) + " · 배당성장 " + K.fmtPct(i.divGrowthPct, 1) +
          " · 주가상승 " + K.fmtPct(i.priceGrowthPct, 1) + " · 배당세 " + K.fmtPct(i.taxPct, 1) +
          " · 재투자 " + (i.drip ? "켜짐" : "꺼짐") + " · 환율 " + K.fmtKrw(i.fx) + "/$",
        "초기 " + K.fmtKrw(i.initial) + " + 매월 " + K.fmtKrw(i.monthly),
        "예상 평가액: " + K.fmtKrw(a.finalValue),
        "총 투입금: " + K.fmtKrw(a.totalContributions),
        "세후 배당 합계: " + K.fmtKrw(a.totalDividendsNet),
        (gain >= 0 ? "주가 상승분: " : "주가 하락분: ") + K.fmtKrw(Math.abs(gain)),
        "마지막 해 월 세후 배당: " + K.fmtKrw(a.finalYearMonthlyNet),
        "https://webcalchub.com/ko/" + (P.slug || "")
      ].join("\n");

      var btn = D.getElementById("btn-copy");
      var done = function () {
        var old = btn.textContent;
        btn.textContent = "복사됨";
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
