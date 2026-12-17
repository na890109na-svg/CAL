/* ==========================================================================
   WebCalcHub — live market data bridge

   assets/data/market-data.json is refreshed every weekday morning by
   .github/workflows/update-market-data.yml (tools/update_market_data.py).
   One file, same origin, so there is no CORS, no third-party script and no
   API key on the page.

   The page controllers call DiviMarket.load(function (data) { ... }) once.
   The file carries the last close, the trailing distribution, the 원/달러 rate
   (usdkrw) and the 円/ドル rate (usdjpy).
   If the fetch fails — offline visitor, a Cloudflare hiccup, a deploy in
   flight — the callback gets null and the calculator keeps the values that
   were baked into the HTML, so nothing on the page breaks.
   ========================================================================== */
(function (root) {
  "use strict";

  var SRC = "/assets/data/market-data.json";
  var TIMEOUT_MS = 5000;
  var MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun",
                "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];

  var pending = null;

  function clean(src) {
    if (!src || typeof src !== "object" || !src.tickers) return null;
    var out = {
      asOf: src.asOf || null,
      usdkrw: 0,
      fxAsOf: src.fxAsOf || null,
      usdjpy: 0,
      jpyAsOf: src.jpyAsOf || null,
      tickers: {}
    };
    var fx = Number(src.usdkrw);
    if (isFinite(fx) && fx > 0) out.usdkrw = fx;
    /* 円/ドル — the /ja/ pages convert with it; 70〜250 is a sanity band. */
    var jpy = Number(src.usdjpy);
    if (isFinite(jpy) && jpy >= 70 && jpy <= 250) out.usdjpy = jpy;
    Object.keys(src.tickers).forEach(function (symbol) {
      var t = src.tickers[symbol] || {};
      var price = Number(t.price);
      var div = Number(t.annualDividend);
      var yld = Number(t.yieldPct);
      if (!isFinite(price) || price <= 0 || !isFinite(div) || div <= 0) return;
      out.tickers[symbol] = {
        price: price,
        annualDividend: div,
        yieldPct: isFinite(yld) && yld > 0 ? yld : (div / price) * 100,
        asOf: t.asOf || src.asOf || null,
        paymentsPerYear: Number(t.paymentsPerYear) || 0
      };
    });
    return Object.keys(out.tickers).length ? out : null;
  }

  function load() {
    if (pending) return pending;

    /* file:// previews cannot fetch — the page keeps its baked-in numbers. */
    if (typeof root.fetch !== "function" || (root.location && root.location.protocol === "file:")) {
      pending = Promise.resolve(null);
      return pending;
    }

    pending = new Promise(function (resolve) {
      var settled = false;
      var finish = function (data) {
        if (settled) return;
        settled = true;
        resolve(data);
      };
      var timer = setTimeout(function () { finish(null); }, TIMEOUT_MS);
      var opts = { cache: "no-store", credentials: "omit" };

      if (typeof root.AbortController === "function") {
        var ctrl = new root.AbortController();
        opts.signal = ctrl.signal;
        setTimeout(function () { try { ctrl.abort(); } catch (e) { /* ignore */ } }, TIMEOUT_MS);
      }

      root.fetch(SRC, opts)
        .then(function (res) {
          if (!res || !res.ok) throw new Error("HTTP " + (res && res.status));
          return res.json();
        })
        .then(function (json) {
          clearTimeout(timer);
          finish(clean(json));
        })
        .catch(function () {
          clearTimeout(timer);
          finish(null);
        });
    });

    return pending;
  }

  /** load(cb) — cb(data | null) once the file is read. */
  function whenReady(cb) {
    load().then(function (data) {
      try {
        cb(data);
      } catch (e) {
        /* a controller error must not break the page */
        if (root.console && root.console.error) root.console.error(e);
      }
    });
  }

  /** 2026-12-16 → "Dec 16, 2026" (en), "2026-12-16" (ko), "2026年12月16日" (ja). */
  function formatDate(iso, style) {
    if (!iso || typeof iso !== "string") return "";
    var parts = iso.split("-");
    if (parts.length !== 3) return iso;
    if (style === "ko") return iso;
    var m = parseInt(parts[1], 10);
    var d = parseInt(parts[2], 10);
    if (style === "ja") {
      if (!m || !d) return iso;
      return parts[0] + "年" + m + "月" + d + "日";
    }
    if (!m || !d || !MONTHS[m - 1]) return iso;
    return MONTHS[m - 1] + " " + d + ", " + parts[0];
  }

  root.DiviMarket = {
    SRC: SRC,
    load: load,
    whenReady: whenReady,
    formatDate: formatDate
  };
})(window);
