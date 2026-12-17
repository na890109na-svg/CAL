/* ==========================================================================
   WebCalcHub — shared UI helpers
   Mobile navigation, slider <-> number field syncing, local input memory,
   and small DOM utilities. Everything degrades gracefully without JS.
   ========================================================================== */
(function (root, document) {
  "use strict";

  /* ------------------------------------------------------------ utilities */

  function $(sel, scope) {
    return (scope || document).querySelector(sel);
  }

  function $$(sel, scope) {
    return Array.prototype.slice.call((scope || document).querySelectorAll(sel));
  }

  function debounce(fn, wait) {
    var timer = null;
    return function () {
      var args = arguments;
      var ctx = this;
      clearTimeout(timer);
      timer = setTimeout(function () {
        fn.apply(ctx, args);
      }, wait || 60);
    };
  }

  function on(el, evt, fn, opts) {
    if (el) el.addEventListener(evt, fn, opts || false);
  }

  /* ------------------------------------------------------------- navigation */

  function initNav() {
    var toggle = $(".nav-toggle");
    var nav = $(".site-nav");
    if (!toggle || !nav) return;

    on(toggle, "click", function () {
      var open = nav.classList.toggle("open");
      toggle.setAttribute("aria-expanded", open ? "true" : "false");
    });

    // Close the menu after a link is chosen (mobile).
    $$("a", nav).forEach(function (link) {
      on(link, "click", function () {
        nav.classList.remove("open");
        toggle.setAttribute("aria-expanded", "false");
      });
    });

    // Highlight the current page in the nav.
    var path = location.pathname.split("/").pop() || "index.html";
    $$("a", nav).forEach(function (link) {
      var href = (link.getAttribute("href") || "").split("/").pop();
      if (href === path) link.setAttribute("aria-current", "page");
    });
  }

  /* ---------------------------------------------------------------- fields */

  /**
   * Sync a number input with an optional range slider: moving one updates
   * the other and repaints the slider's filled track.
   */
  function syncPair(numberEl, rangeEl, onChange) {
    if (!numberEl) return { paint: function () {} };

    var paint = function () {
      if (!rangeEl) return;
      var min = parseFloat(rangeEl.min || "0");
      var max = parseFloat(rangeEl.max || "100");
      var val = parseFloat(rangeEl.value || "0");
      var pct = max > min ? ((val - min) / (max - min)) * 100 : 0;
      rangeEl.style.setProperty("--fill", Math.max(0, Math.min(100, pct)) + "%");
    };

    if (rangeEl) {
      on(rangeEl, "input", function () {
        numberEl.value = rangeEl.value;
        paint();
        if (onChange) onChange();
      });
    }

    on(numberEl, "input", function () {
      if (rangeEl) {
        var min = parseFloat(rangeEl.min || "0");
        var max = parseFloat(rangeEl.max || "100");
        var n = parseFloat(numberEl.value);
        if (isFinite(n)) {
          rangeEl.value = Math.max(min, Math.min(max, n));
          paint();
        }
      }
      if (onChange) onChange();
    });

    on(numberEl, "blur", function () {
      var min = parseFloat(numberEl.getAttribute("min") || "-Infinity");
      var max = parseFloat(numberEl.getAttribute("max") || "Infinity");
      var n = parseFloat(numberEl.value);
      if (!isFinite(n)) return;
      var clamped = Math.max(min, Math.min(max, n));
      if (clamped !== n) {
        numberEl.value = clamped;
        if (rangeEl) rangeEl.value = clamped;
        paint();
        if (onChange) onChange();
      }
    });

    if (rangeEl && numberEl.value !== "") {
      rangeEl.value = numberEl.value;
    }
    paint();

    return { paint: paint };
  }

  /* ----------------------------------------------------------- local memo */

  var STORE_PREFIX = "divicalc:v1:";

  function saveState(key, obj) {
    try {
      localStorage.setItem(STORE_PREFIX + key, JSON.stringify(obj));
    } catch (e) {
      /* private mode / storage full — calculators still work */
    }
  }

  function loadState(key) {
    try {
      var raw = localStorage.getItem(STORE_PREFIX + key);
      return raw ? JSON.parse(raw) : null;
    } catch (e) {
      return null;
    }
  }

  /**
   * Remember the values of a set of inputs so a returning visitor lands on
   * their own numbers. Everything stays in this browser.
   */
  function rememberInputs(key, getValues, setValues) {
    var stored = loadState(key);
    if (stored) {
      try {
        setValues(stored);
      } catch (e) {
        /* ignore malformed state */
      }
    }
    return function persist() {
      try {
        saveState(key, getValues());
      } catch (e) {
        /* ignore */
      }
    };
  }

  /* ------------------------------------------------------------ number fmt */

  function readNumber(id, fallback) {
    var node = typeof id === "string" ? document.getElementById(id) : id;
    if (!node) return fallback;
    return root.WebCalcHub.toNumber(node.value, fallback);
  }

  function readToggle(id, fallback) {
    var node = typeof id === "string" ? document.getElementById(id) : id;
    if (!node) return fallback;
    return !!node.checked;
  }

  function setText(id, text) {
    var node = typeof id === "string" ? document.getElementById(id) : id;
    if (node) node.textContent = text;
  }

  function setHTML(id, html) {
    var node = typeof id === "string" ? document.getElementById(id) : id;
    if (node) node.innerHTML = html;
  }

  /* -------------------------------------------------------------- boot-up */

  function ready(fn) {
    if (document.readyState === "loading") {
      document.addEventListener("DOMContentLoaded", fn);
    } else {
      fn();
    }
  }

  ready(function () {
    initNav();
    // Mobile browsers sometimes restore a half-typed state; nothing to do,
    // but this keeps the year in the footer current without a build step.
    $$("[data-year]").forEach(function (node) {
      node.textContent = String(new Date().getFullYear());
    });
  });

  root.DiviUI = {
    $: $,
    $$: $$,
    on: on,
    debounce: debounce,
    syncPair: syncPair,
    rememberInputs: rememberInputs,
    saveState: saveState,
    loadState: loadState,
    readNumber: readNumber,
    readToggle: readToggle,
    setText: setText,
    setHTML: setHTML,
    ready: ready
  };
})(window, document);
