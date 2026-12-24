/* ==========================================================================
   WebCalcHub — Korean layer (₩ formatting, FX, per-10-million payout math)
   Used only by the /ko/ pages. The projection itself comes from
   divicalc-core.js, which is currency-agnostic: it works in percentages,
   so feeding it won amounts and printing them in 원 is exact.
   ========================================================================== */
(function (root) {
  "use strict";

  /* 원/달러 기준값 — market-data.json 의 usdkrw·fxAsOf 를 tools/sync_html_from_market_data.py 가
     반영한다. 페이지의 환율 입력칸에서 언제든 바꿀 수 있다. */
  var FX_DEFAULT = 1333;
  var FX_DATE = "2026-12-24";

  function clamp(v, lo, hi) {
    return Math.min(Math.max(v, lo), hi);
  }

  function group(v, digits) {
    var d = typeof digits === "number" ? digits : 0;
    return Number(v).toLocaleString("ko-KR", {
      minimumFractionDigits: d,
      maximumFractionDigits: d
    });
  }

  function trimZeros(s) {
    return s.indexOf(".") === -1 ? s : s.replace(/0+$/, "").replace(/\.$/, "");
  }

  /** 1,234,567원 */
  function fmtKrw(v) {
    if (!isFinite(v)) return "—";
    var sign = v < 0 ? "-" : "";
    return sign + group(Math.round(Math.abs(v)), 0) + "원";
  }

  /** 1억 2,340만원 / 3,450만원 / 1,234원 — chart axes and stat notes. */
  function fmtKrwCompact(v) {
    if (!isFinite(v)) return "—";
    var a = Math.abs(v);
    var s = v < 0 ? "-" : "";
    if (a >= 1e12) return s + trimZeros((a / 1e12).toFixed(2)) + "조원";
    if (a >= 1e8) return s + trimZeros((a / 1e8).toFixed(a < 1e9 ? 3 : 2)) + "억원";
    if (a >= 1e4) return s + group(Math.round(a / 1e4), 0) + "만원";
    return s + group(Math.round(a), 0) + "원";
  }

  /** $33.63 */
  function fmtUsd(v, digits) {
    if (!isFinite(v)) return "—";
    var d = typeof digits === "number" ? digits : 2;
    var sign = v < 0 ? "-" : "";
    return sign + "$" + group(Math.abs(v), d);
  }

  function fmtPct(v, digits) {
    if (!isFinite(v)) return "—";
    return group(v, typeof digits === "number" ? digits : 2) + "%";
  }

  /** 소수점 둘째 자리까지, 뒤의 0 은 남긴다 (주식 수 표기용). */
  function fmtShares(v) {
    if (!isFinite(v)) return "—";
    return group(v, 2) + "주";
  }

  /**
   * 오늘 기준 실수령액.
   *   원화 투자금 → 달러 환산 → 주식 수 → 연 배당(달러) → 원화 환산 → 세후
   * 환율은 오늘 값 하나로 고정한다(미래 환율 변동은 모델에 없다).
   */
  function payout(o) {
    var fx = o.fx > 0 ? o.fx : FX_DEFAULT;
    var price = o.price > 0 ? o.price : 0;
    var perShare = o.perShare > 0 ? o.perShare : 0;
    var tax = clamp(o.taxPct, 0, 90) / 100;
    var pp = Math.max(1, Math.round(o.paymentsPerYear || 4));
    var usd = o.investWon / fx;
    var shares = price > 0 ? usd / price : 0;
    var grossUsd = shares * perShare;
    var grossWon = grossUsd * fx;
    var netWon = grossWon * (1 - tax);
    return {
      fx: fx,
      usd: usd,
      shares: shares,
      grossUsd: grossUsd,
      grossWon: grossWon,
      netWon: netWon,
      grossPerPayment: grossWon / pp,
      netPerPayment: netWon / pp,
      monthlyGross: grossWon / 12,
      monthlyNet: netWon / 12,
      yieldPct: price > 0 ? (perShare / price) * 100 : 0,
      paymentsPerYear: pp
    };
  }

  /** 투자금이 금융소득종합과세 기준(2,000만 원)을 넘는 데 필요한 원화 자본 */
  function capitalForFinancialIncomeLimit(price, perShare, fx, limitWon) {
    if (!(price > 0) || !(perShare > 0) || !(fx > 0)) return Infinity;
    var yieldRate = perShare / price;
    var limit = (limitWon || 20000000) / fx; // USD of annual dividends allowed
    return (limit / yieldRate) * fx;
  }

  root.DiviKO = {
    FX_DEFAULT: FX_DEFAULT,
    FX_DATE: FX_DATE,
    clamp: clamp,
    fmtKrw: fmtKrw,
    fmtKrwCompact: fmtKrwCompact,
    fmtUsd: fmtUsd,
    fmtPct: fmtPct,
    fmtShares: fmtShares,
    payout: payout,
    capitalForFinancialIncomeLimit: capitalForFinancialIncomeLimit
  };
})(typeof self !== "undefined" ? self : this);
