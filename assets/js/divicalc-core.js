/* ==========================================================================
   WebCalcHub — calculation core
   Pure functions only: no DOM, no globals. Loaded by every page as
   window.WebCalcHub, and required directly by the Node test suite
   (tests/core.test.js), so the numbers on the site and the numbers the
   tests check are produced by exactly the same code.
   ========================================================================== */
(function (root, factory) {
  if (typeof module === "object" && module.exports) {
    module.exports = factory();
  } else {
    root.WebCalcHub = factory();
  }
})(typeof self !== "undefined" ? self : this, function () {
  "use strict";

  /* ---------------------------------------------------------------- utils */

  function clamp(value, min, max) {
    if (min > max) {
      var t = min;
      min = max;
      max = t;
    }
    return Math.min(Math.max(value, min), max);
  }

  /** Parse a user-entered number. Empty / invalid text yields the fallback. */
  function toNumber(value, fallback) {
    if (value === null || value === undefined || value === "") return fallback;
    if (typeof value === "number") return isFinite(value) ? value : fallback;
    var cleaned = String(value).replace(/[,\s$%]/g, "");
    if (cleaned === "" || cleaned === "-" || cleaned === ".") return fallback;
    var n = Number(cleaned);
    return isFinite(n) ? n : fallback;
  }

  /** Parse and clamp in one step. */
  function inputNumber(value, fallback, min, max) {
    var n = toNumber(value, fallback);
    return clamp(n, typeof min === "number" ? min : -Infinity, typeof max === "number" ? max : Infinity);
  }

  /* ----------------------------------------------------------- formatting */

  function roundTo(value, digits) {
    var f = Math.pow(10, digits);
    return Math.round((value + Number.EPSILON) * f) / f;
  }

  function fmtNumber(value, digits) {
    var d = typeof digits === "number" ? digits : 0;
    if (!isFinite(value)) return "—";
    return Number(value).toLocaleString("en-US", {
      minimumFractionDigits: d,
      maximumFractionDigits: d
    });
  }

  function fmtMoney(value, digits) {
    var d = typeof digits === "number" ? digits : 0;
    if (!isFinite(value)) return "—";
    var sign = value < 0 ? "-" : "";
    return sign + "$" + fmtNumber(Math.abs(value), d);
  }

  function fmtCompactMoney(value) {
    if (!isFinite(value)) return "—";
    var sign = value < 0 ? "-" : "";
    var v = Math.abs(value);
    if (v >= 1e9) return sign + "$" + (v / 1e9).toFixed(2) + "B";
    if (v >= 1e6) return sign + "$" + (v / 1e6).toFixed(2) + "M";
    if (v >= 1e3) {
      var k = v / 1e3;
      return sign + "$" + (Number.isInteger(Math.round(k * 10) / 10) ? k.toFixed(0) : k.toFixed(1)) + "K";
    }
    return sign + "$" + fmtNumber(v, 0);
  }

  function fmtPct(value, digits) {
    var d = typeof digits === "number" ? digits : 2;
    if (!isFinite(value)) return "—";
    return fmtNumber(value, d) + "%";
  }

  /* ======================================================================
     1. Dividend snowball simulation (index page)
     Model: a notional share price starts at $100. Dividends are paid
     monthly (1/12 of the annual dividend per share) on the shares held at
     the start of the month; each month's contribution buys shares at that
     month's price. With DRIP on, net dividends buy more shares. With DRIP
     off, they accumulate as cash and never compound.
     ====================================================================== */

  var BASE_PRICE = 100;

  function simulateSnowball(cfg) {
    var years = Math.floor(clamp(cfg.years, 0, 60));
    var initial = Math.max(0, cfg.initial);
    var monthly = Math.max(0, cfg.monthly);
    var yield0 = clamp(cfg.yieldPct, 0, 30) / 100;
    var divGrowth = clamp(cfg.divGrowthPct, 0, 50) / 100;
    var priceGrowth = clamp(cfg.priceGrowthPct, -20, 30) / 100;
    var tax = clamp(cfg.taxPct, 0, 90) / 100;
    var drip = !!cfg.drip;

    var shares = initial > 0 ? initial / BASE_PRICE : 0;
    var cash = 0;
    var contributions = initial;
    var cumGross = 0;
    var cumNet = 0;
    var rows = [];

    for (var y = 1; y <= years; y++) {
      var dps = BASE_PRICE * yield0 * Math.pow(1 + divGrowth, y - 1);
      var yearGross = 0;
      var yearNet = 0;

      for (var m = 1; m <= 12; m++) {
        var t = (y - 1) * 12 + m;
        var price = BASE_PRICE * Math.pow(1 + priceGrowth, t / 12);
        var gross = (shares * dps) / 12;
        var net = gross * (1 - tax);
        yearGross += gross;
        yearNet += net;

        if (drip) {
          if (price > 0) shares += net / price;
        } else {
          cash += net;
        }

        if (monthly > 0 && price > 0) {
          shares += monthly / price;
          contributions += monthly;
        }
      }

      var yearEndPrice = BASE_PRICE * Math.pow(1 + priceGrowth, y);
      cumGross += yearGross;
      cumNet += yearNet;

      rows.push({
        year: y,
        contributions: contributions,
        price: yearEndPrice,
        shares: shares,
        portfolioValue: shares * yearEndPrice,
        cash: cash,
        totalValue: shares * yearEndPrice + cash,
        dividendsGross: yearGross,
        dividendsNet: yearNet,
        cumDividendsGross: cumGross,
        cumDividendsNet: cumNet,
        monthlyDividendGross: yearGross / 12,
        monthlyDividendNet: yearNet / 12
      });
    }

    var last = rows.length ? rows[rows.length - 1] : null;
    var finalValue = last ? last.totalValue : initial;
    var finalPortfolio = last ? last.portfolioValue : initial;

    return {
      rows: rows,
      finalValue: finalValue,
      finalPortfolio: finalPortfolio,
      finalCash: last ? last.cash : 0,
      totalContributions: contributions,
      totalDividendsGross: cumGross,
      totalDividendsNet: cumNet,
      taxPaid: cumGross - cumNet,
      finalYearDividendsGross: last ? last.dividendsGross : 0,
      finalYearDividendsNet: last ? last.dividendsNet : 0,
      finalYearMonthlyGross: last ? last.monthlyDividendGross : 0,
      finalYearMonthlyNet: last ? last.monthlyDividendNet : 0,
      finalYieldPct: last && last.totalValue > 0 ? (last.dividendsGross / last.totalValue) * 100 : 0,
      /* The card above it prints after-tax dividends, so the ratio beside them
         must be after tax too — otherwise the two numbers do not agree. */
      finalNetYieldPct: last && last.totalValue > 0 ? (last.dividendsNet / last.totalValue) * 100 : 0,
      totalReturn: finalValue - contributions,
      growthMultiple: contributions > 0 ? finalValue / contributions : 0,
      years: years
    };
  }

  /**
   * Full snowball result: the mode the visitor selected, plus a DRIP-on /
   * DRIP-off pair for the comparison chart and table.
   */
  function snowball(cfg) {
    var base = {
      initial: inputNumber(cfg.initial, 10000, 0, 1e9),
      monthly: inputNumber(cfg.monthly, 500, 0, 1e6),
      yieldPct: inputNumber(cfg.yieldPct, 3.5, 0, 30),
      divGrowthPct: inputNumber(cfg.divGrowthPct, 10, 0, 50),
      priceGrowthPct: inputNumber(cfg.priceGrowthPct, 6, -20, 30),
      years: Math.round(inputNumber(cfg.years, 20, 0, 60)),
      taxPct: inputNumber(cfg.taxPct, 15, 0, 90),
      drip: cfg.drip === undefined ? true : !!cfg.drip
    };

    var withDrip = simulateSnowball(Object.assign({}, base, { drip: true }));
    var noDrip = simulateSnowball(Object.assign({}, base, { drip: false }));
    var active = base.drip ? withDrip : noDrip;

    return {
      input: base,
      active: active,
      dripOn: withDrip,
      dripOff: noDrip,
      // Handy for the chart: year + both total values.
      comparison: withDrip.rows.map(function (row, i) {
        return {
          year: row.year,
          drip: row.totalValue,
          noDrip: noDrip.rows[i] ? noDrip.rows[i].totalValue : 0,
          contributions: row.contributions,
          dripDividends: row.dividendsNet,
          noDripDividends: noDrip.rows[i] ? noDrip.rows[i].dividendsNet : 0
        };
      })
    };
  }

  /* ======================================================================
     2. Monthly dividend goal (monthly-dividend-goal.html)
     ====================================================================== */

  function monthsToReach(startValue, monthlyReturn, contribution, targetValue, maxMonths) {
    var cap = maxMonths || 1200;
    var value = Math.max(0, startValue);
    if (value >= targetValue) return 0;
    if (monthlyReturn <= 0 && contribution <= 0) return Infinity;
    for (var m = 1; m <= cap; m++) {
      value = value * (1 + monthlyReturn) + contribution;
      if (value >= targetValue) return m;
    }
    return Infinity;
  }

  function monthlyGoal(cfg) {
    var targetMonthly = inputNumber(cfg.targetMonthly, 1000, 0, 1e7);
    var yieldPct = inputNumber(cfg.yieldPct, 3.5, 0, 30);
    var taxPct = inputNumber(cfg.taxPct, 15, 0, 90);
    var currentValue = inputNumber(cfg.currentValue, 0, 0, 1e9);
    var monthlyContribution = inputNumber(cfg.monthlyContribution, 500, 0, 1e6);
    var maxYears = 100;

    var tax = taxPct / 100;
    var grossYield = yieldPct / 100;
    var netYield = grossYield * (1 - tax);
    var feasible = grossYield > 0 && targetMonthly > 0;

    var requiredValue = feasible ? (targetMonthly * 12) / netYield : Infinity;
    var monthlyReturn = netYield > 0 ? Math.pow(1 + netYield, 1 / 12) - 1 : 0;

    var months = feasible
      ? monthsToReach(currentValue, monthlyReturn, monthlyContribution, requiredValue, maxYears * 12)
      : Infinity;
    var monthsNoContribution = feasible
      ? monthsToReach(currentValue, monthlyReturn, 0, requiredValue, maxYears * 12)
      : Infinity;

    var incomeNowMonthly = (currentValue * netYield) / 12;
    var gap = feasible ? Math.max(0, requiredValue - currentValue) : 0;

    // Milestones: how long until 25 / 50 / 75 / 100 % of the income goal.
    var milestones = [0.25, 0.5, 0.75, 1].map(function (pct) {
      var value = requiredValue * pct;
      var m = feasible
        ? monthsToReach(currentValue, monthlyReturn, monthlyContribution, value, maxYears * 12)
        : Infinity;
      return {
        pct: pct,
        monthlyIncome: targetMonthly * pct,
        portfolioValue: feasible ? value : Infinity,
        months: m
      };
    });

    // Chart series: portfolio value, sampled yearly until the goal is met.
    var horizonMonths = isFinite(months) ? Math.max(months, 12) : 360;
    horizonMonths = Math.min(horizonMonths, 1200);
    var series = [{ month: 0, value: currentValue }];
    var v = currentValue;
    var step = Math.max(1, Math.ceil(horizonMonths / 48));
    for (var m = 1; m <= horizonMonths; m++) {
      v = v * (1 + monthlyReturn) + monthlyContribution;
      if (m % step === 0 || m === horizonMonths) series.push({ month: m, value: v });
    }

    return {
      input: {
        targetMonthly: targetMonthly,
        yieldPct: yieldPct,
        taxPct: taxPct,
        currentValue: currentValue,
        monthlyContribution: monthlyContribution
      },
      feasible: feasible,
      requiredValue: requiredValue,
      requiredGrossAnnual: feasible ? targetMonthly * 12 : Infinity,
      netYieldPct: netYield * 100,
      monthlyReturnPct: monthlyReturn * 100,
      months: months,
      years: isFinite(months) ? months / 12 : Infinity,
      monthsNoContribution: monthsNoContribution,
      incomeNowMonthly: incomeNowMonthly,
      progressPct: feasible && requiredValue > 0 ? clamp((currentValue / requiredValue) * 100, 0, 200) : 0,
      gap: gap,
      milestones: milestones,
      series: series,
      targetValue: requiredValue
    };
  }

  /* ======================================================================
     3. Stock average down (stock-average-calculator.html)
     ====================================================================== */

  function averageDown(cfg) {
    var lots = (cfg.lots || [])
      .map(function (lot, i) {
        return {
          index: i,
          shares: inputNumber(lot.shares, 0, 0, 1e9),
          price: inputNumber(lot.price, 0, 0, 1e7)
        };
      })
      .filter(function (lot) {
        return lot.shares > 0 && lot.price > 0;
      });

    var currentPrice = inputNumber(cfg.currentPrice, 0, 0, 1e7);

    var totalShares = 0;
    var totalCost = 0;
    var legs = lots.map(function (lot) {
      totalShares += lot.shares;
      totalCost += lot.shares * lot.price;
      return {
        shares: lot.shares,
        price: lot.price,
        cost: lot.shares * lot.price,
        cumShares: totalShares,
        cumCost: totalCost,
        avgAfter: totalCost / totalShares
      };
    });

    var average = totalShares > 0 ? totalCost / totalShares : 0;
    var first = legs.length ? legs[0] : null;
    var addedShares = legs.length > 1 ? totalShares - first.cumShares : 0;
    var addedCapital = legs.length > 1 ? totalCost - first.cumCost : 0;

    var breakEvenPct = currentPrice > 0 && average > 0 ? (average / currentPrice - 1) * 100 : null;
    var marketValue = totalShares * currentPrice;
    var unrealized = currentPrice > 0 ? marketValue - totalCost : 0;
    var unrealizedPct = totalCost > 0 && currentPrice > 0 ? (unrealized / totalCost) * 100 : 0;
    var avgCutPct = first && first.price > 0 ? (average / first.price - 1) * 100 : 0;

    return {
      lots: legs,
      currentPrice: currentPrice,
      totalShares: totalShares,
      totalCost: totalCost,
      average: average,
      firstAverage: first ? first.price : 0,
      avgCutPct: avgCutPct,
      addedShares: addedShares,
      addedCapital: addedCapital,
      breakEvenPct: breakEvenPct,
      marketValue: marketValue,
      unrealized: unrealized,
      unrealizedPct: unrealizedPct,
      // Price at which the position breaks even is just the average cost.
      breakEvenPrice: average,
      hasPosition: totalShares > 0
    };
  }

  /**
   * Reverse question: how many extra shares at `price` are needed to pull the
   * average down to `targetAverage`?  n = S0 (A0 - target) / (target - price)
   */
  function sharesToTargetAverage(existingShares, existingAvg, targetAverage, price) {
    var s0 = Math.max(0, existingShares);
    var p = Math.max(0, price);
    if (s0 <= 0 || p <= 0) return 0;
    if (!(targetAverage > p) || !(existingAvg > targetAverage)) return 0;
    var n = (s0 * (existingAvg - targetAverage)) / (targetAverage - p);
    return isFinite(n) && n > 0 ? n : 0;
  }

  /* ======================================================================
     4. Yield on cost (yield-on-cost.html)
     ====================================================================== */

  function yieldOnCost(cfg) {
    var avgCost = inputNumber(cfg.avgCost, 50, 0, 1e6);
    var currentPrice = inputNumber(cfg.currentPrice, 75, 0, 1e6);
    var dps = inputNumber(cfg.dps, 2, 0, 1e5);
    var growthPct = inputNumber(cfg.growthPct, 6, 0, 40);
    var years = Math.round(inputNumber(cfg.years, 10, 0, 50));

    var g = growthPct / 100;
    var currentYieldPct = currentPrice > 0 ? (dps / currentPrice) * 100 : 0;
    var yocPct = avgCost > 0 ? (dps / avgCost) * 100 : 0;

    var horizon = Math.max(years, 10);
    var byYear = [];
    for (var k = 0; k <= horizon; k++) {
      var dpsK = dps * Math.pow(1 + g, k);
      byYear.push({
        year: k,
        dps: dpsK,
        yocPct: avgCost > 0 ? (dpsK / avgCost) * 100 : 0,
        yieldPct: currentPrice > 0 ? (dpsK / currentPrice) * 100 : 0
      });
    }

    var at = function (n) {
      return byYear[Math.min(n, byYear.length - 1)];
    };

    /* Total dividends per share over the holding period — the same sum as the
       year-by-year table, which starts at Year 1 (dps × (1 + g)) and runs to
       Year n (dps × (1 + g)^n):
         dps × (1 + g) + … + dps × (1 + g)^n
         = dps × (1 + g) × ((1 + g)^n − 1) ÷ g.
       The closed form divides by g, so at g = 0 every year pays dps and the
       sum is dps × n instead (no division by zero, no extra (1 + g) factor). */
    var totalDividendsPerShare;
    if (Math.abs(g) < 1e-9) {
      totalDividendsPerShare = dps * years;
    } else {
      totalDividendsPerShare = (dps * (1 + g) * (Math.pow(1 + g, years) - 1)) / g;
    }

    var doublingYears = g > 0 ? Math.log(2) / Math.log(1 + g) : Infinity;

    return {
      input: {
        avgCost: avgCost,
        currentPrice: currentPrice,
        dps: dps,
        growthPct: growthPct,
        years: years
      },
      currentYieldPct: currentYieldPct,
      yocPct: yocPct,
      yoc5Pct: at(5).yocPct,
      yoc10Pct: at(10).yocPct,
      yocAtHorizonPct: at(years).yocPct,
      dpsAtHorizon: at(years).dps,
      capitalGainPct: avgCost > 0 ? (currentPrice / avgCost - 1) * 100 : 0,
      totalReturnPct: avgCost > 0 ? ((currentPrice - avgCost + totalDividendsPerShare) / avgCost) * 100 : 0,
      totalDividendsPerShare: totalDividendsPerShare,
      incomePer100SharesNow: dps * 100,
      incomePer100SharesAtHorizon: at(years).dps * 100,
      doublingYears: doublingYears,
      yocPremiumPct: yocPct - currentYieldPct,
      byYear: byYear,
      years: years
    };
  }

  /* ------------------------------------------------------------- exports */

  return {
    version: "1.0.0",
    BASE_PRICE: BASE_PRICE,
    clamp: clamp,
    toNumber: toNumber,
    inputNumber: inputNumber,
    roundTo: roundTo,
    fmtNumber: fmtNumber,
    fmtMoney: fmtMoney,
    fmtCompactMoney: fmtCompactMoney,
    fmtPct: fmtPct,
    simulateSnowball: simulateSnowball,
    snowball: snowball,
    monthlyGoal: monthlyGoal,
    monthsToReach: monthsToReach,
    averageDown: averageDown,
    sharesToTargetAverage: sharesToTargetAverage,
    yieldOnCost: yieldOnCost
  };
});
