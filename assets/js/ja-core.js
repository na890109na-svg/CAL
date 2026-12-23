/* ==========================================================================
   WebCalcHub — Japanese layer (¥ formatting, 円/ドル rate, per-1,000,000円 math)

   Used only by the /ja/ pages. The projection itself comes from
   divicalc-core.js, which is currency-agnostic — it works in percentages, so
   feeding it yen amounts and printing them with 円 is exact.

   Japanese tax model used by the page:
     米国源泉徴収  10.0%      (日米租税条約、W-8BEN提出済みの前提)
     日本国内     20.315%     (所得税 15.315% + 住民税 5%)
     合計        28.284%     = 10% + 20.315% × 0.9
       日本の税は米国の源泉徴収後の金額(90%)に対して課されるため、
       受取時に引かれる合計は gross の 28.284% になる。
     確定申告で外国税額控除を申請すると米国分10%が戻り、実効は20%前後まで下がる。
       ただし控除には限度額があり、実際の負担率は所得・所得税額・他の外国税額で変わる。
       「20%前後」は目安として扱う。
     新NISA(成長投資枠)なら日本分0%、米国10%のみ → 手取り90%。
   ========================================================================== */
(function (root) {
  "use strict";

  /* 円/ドル基準値 — market-data.json の usdjpy・jpyAsOf（tools/sync_html_from_market_data.py が更新）。ページの入力欄から変更できる。 */
  var FX_DEFAULT = 161.71;
  var FX_DATE = "2026-12-23";

  var TAX_US = 10;           /* 米国源泉徴収 */
  var TAX_JP = 20.315;       /* 日本国内（所得税+住民税） */
  var TAX_SPECIFIC = 28.284; /* 特定口座（源泉徴収あり・申告不要）＝10%＋90%×20.315%＝28.2835%の表示値 */
  var TAX_NISA = 10;         /* 新NISA 成長投資枠（米国分のみ） */
  var TAX_GROSS = 0;         /* 税引前 */

  var TAX_PRESETS = [
    { key: "nisa", label: "新NISA", long: "新NISA（成長投資枠）", tax: TAX_NISA },
    { key: "specific", label: "特定口座", long: "特定口座（源泉徴収あり）", tax: TAX_SPECIFIC },
    { key: "gross", label: "税引前", long: "税引前（グロス）", tax: TAX_GROSS }
  ];

  function clamp(v, lo, hi) {
    return Math.min(Math.max(v, lo), hi);
  }

  function group(v, digits) {
    var d = typeof digits === "number" ? digits : 0;
    return Number(v).toLocaleString("ja-JP", {
      minimumFractionDigits: d,
      maximumFractionDigits: d
    });
  }

  function trimZeros(s) {
    return s.indexOf(".") === -1 ? s : s.replace(/0+$/, "").replace(/\.$/, "");
  }

  /** 1,234,567円 */
  function fmtJpy(v) {
    if (!isFinite(v)) return "—";
    var sign = v < 0 ? "-" : "";
    return sign + group(Math.round(Math.abs(v)), 0) + "円";
  }

  /** 1億2,340万円 / 3,450万円 / 1,234円 — chart axes and stat notes. */
  function fmtJpyCompact(v) {
    if (!isFinite(v)) return "—";
    var a = Math.abs(v);
    var s = v < 0 ? "-" : "";
    if (a >= 1e12) return s + trimZeros((a / 1e12).toFixed(2)) + "兆円";
    if (a >= 1e8) {
      var oku = Math.floor(a / 1e8);
      var man = Math.round((a - oku * 1e8) / 1e4);
      if (man >= 10000) { oku += 1; man = 0; }
      return s + (man ? group(oku, 0) + "億" + group(man, 0) + "万円" : group(oku, 0) + "億円");
    }
    if (a >= 1e4) return s + group(Math.round(a / 1e4), 0) + "万円";
    return s + group(Math.round(a), 0) + "円";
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

  /** 12.34株 / 12.34口 */
  function fmtShares(v, unit) {
    if (!isFinite(v)) return "—";
    return group(v, 2) + (unit || "株");
  }

  /** 例: 161.78 → "161.78円"（小数2桁） */
  function fmtFx(v) {
    if (!isFinite(v)) return "—";
    return group(v, 2) + "円";
  }

  /**
   * 今日のレートでの手取り。
   *   円の投資額 → ドルに換算 → 株数 → 年間分配金(ドル) → 円に戻す → 税引後
   * 為替は当日の1本に固定する（将来の為替変動はモデルに入れていない）。
   */
  function payout(o) {
    var fx = o.fx > 0 ? o.fx : FX_DEFAULT;
    var price = o.price > 0 ? o.price : 0;
    var perShare = o.perShare > 0 ? o.perShare : 0;
    var tax = clamp(o.taxPct, 0, 90) / 100;
    var pp = Math.max(1, Math.round(o.paymentsPerYear || 4));
    var usd = o.investJpy / fx;
    var shares = price > 0 ? usd / price : 0;
    var grossUsd = shares * perShare;
    var grossJpy = grossUsd * fx;
    var netJpy = grossJpy * (1 - tax);
    return {
      fx: fx,
      usd: usd,
      shares: shares,
      grossUsd: grossUsd,
      grossJpy: grossJpy,
      netJpy: netJpy,
      grossPerPayment: grossJpy / pp,
      netPerPayment: netJpy / pp,
      monthlyGross: grossJpy / 12,
      monthlyNet: netJpy / 12,
      yieldPct: price > 0 ? (perShare / price) * 100 : 0,
      paymentsPerYear: pp
    };
  }

  /** 新NISAの年間投資枠（成長投資枠）240万円を使い切るのに必要な分配金の円建て額は
      「分配金 ÷ 利回り」ではなく、単純に年間分配金そのもの。ここでは
      NISA枠240万円に対して年間分配金が何%まで許容されるかを返す。 */
  function nisaQuotaUsage(annualDividend, quota) {
    var q = quota || 2400000;
    return q > 0 ? (annualDividend / q) * 100 : 0;
  }

  root.DiviJA = {
    FX_DEFAULT: FX_DEFAULT,
    FX_DATE: FX_DATE,
    TAX_US: TAX_US,
    TAX_JP: TAX_JP,
    TAX_SPECIFIC: TAX_SPECIFIC,
    TAX_NISA: TAX_NISA,
    TAX_GROSS: TAX_GROSS,
    TAX_PRESETS: TAX_PRESETS,
    clamp: clamp,
    fmtJpy: fmtJpy,
    fmtJpyCompact: fmtJpyCompact,
    fmtUsd: fmtUsd,
    fmtPct: fmtPct,
    fmtShares: fmtShares,
    fmtFx: fmtFx,
    payout: payout,
    nisaQuotaUsage: nisaQuotaUsage
  };
})(typeof self !== "undefined" ? self : this);
