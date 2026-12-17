/* ==========================================================================
   WebCalcHub — tiny SVG chart library (no dependencies)
   Two renderers: DiviCharts.line() and DiviCharts.bars().
   Both are responsive (re-draw on resize), keyboard/screen-reader friendly
   (the data also lives in the table below each chart) and have a hover
   tooltip.
   ========================================================================== */
(function (root) {
  "use strict";

  var NS = "http://www.w3.org/2000/svg";

  function el(name, attrs) {
    var node = document.createElementNS(NS, name);
    if (attrs) {
      for (var k in attrs) {
        if (Object.prototype.hasOwnProperty.call(attrs, k)) node.setAttribute(k, attrs[k]);
      }
    }
    return node;
  }

  function niceTicks(min, max, count) {
    count = count || 5;
    if (!isFinite(min) || !isFinite(max)) return [0];
    if (min === max) {
      var pad = Math.abs(min) * 0.1 || 1;
      min -= pad;
      max += pad;
    }
    var span = max - min;
    var rawStep = span / count;
    var mag = Math.pow(10, Math.floor(Math.log10(rawStep)));
    var norm = rawStep / mag;
    var step;
    if (norm <= 1) step = 1;
    else if (norm <= 2) step = 2;
    else if (norm <= 2.5) step = 2.5;
    else if (norm <= 5) step = 5;
    else step = 10;
    step *= mag;

    var start = Math.floor(min / step) * step;
    var end = Math.ceil(max / step) * step;
    var ticks = [];
    for (var v = start; v <= end + step * 0.001; v += step) {
      ticks.push(Math.abs(v) < step * 1e-9 ? 0 : v);
    }
    return ticks;
  }

  function ensureTip(container) {
    var tip = container.querySelector(".chart-tip");
    if (!tip) {
      tip = document.createElement("div");
      tip.className = "chart-tip";
      container.appendChild(tip);
    }
    return tip;
  }

  function emptyState(container, message) {
    container.innerHTML = '<div class="chart-empty">' + message + "</div>";
  }

  /* ------------------------------------------------------------ line chart */

  function line(container, cfg) {
    if (!container) return null;
    cfg = cfg || {};
    var tip = ensureTip(container);
    var svg = null;
    var geom = null;

    function draw() {
      var width = Math.max(300, Math.floor(container.clientWidth || 620));
      var height = cfg.height || 300;
      var pad = { t: 14, r: 14, b: 34, l: 58 };
      if (width < 480) {
        pad.l = 48;
        pad.r = 10;
        pad.b = 30;
      }
      var innerW = width - pad.l - pad.r;
      var innerH = height - pad.t - pad.b;

      var series = (cfg.series || []).filter(function (s) {
        return s && s.points && s.points.length;
      });
      if (!series.length) {
        emptyState(container, cfg.emptyText || "Add some numbers to see the chart.");
        return;
      }

      var allX = [];
      var allY = [];
      series.forEach(function (s) {
        s.points.forEach(function (p) {
          allX.push(p[0]);
          allY.push(p[1]);
        });
      });
      (cfg.annotations || []).forEach(function (a) {
        if (isFinite(a.y)) allY.push(a.y);
      });

      var xMin = Math.min.apply(null, allX);
      var xMax = Math.max.apply(null, allX);
      if (xMin === xMax) xMax = xMin + 1;

      var yMaxData = Math.max.apply(null, allY);
      var yMinData = Math.min.apply(null, allY, 0);
      var yTicks = niceTicks(yMinData, yMaxData, 5);
      var yMin = Math.min(yTicks[0], yMinData);
      var yMax = Math.max(yTicks[yTicks.length - 1], yMaxData);

      var sx = function (x) {
        return pad.l + ((x - xMin) / (xMax - xMin)) * innerW;
      };
      var sy = function (y) {
        return pad.t + innerH - ((y - yMin) / (yMax - yMin || 1)) * innerH;
      };

      var root = el("svg", {
        viewBox: "0 0 " + width + " " + height,
        width: width,
        height: height,
        role: "img",
        "aria-label": cfg.ariaLabel || "Line chart"
      });

      // horizontal grid + y labels
      yTicks.forEach(function (tick) {
        if (tick < yMin || tick > yMax) return;
        var y = sy(tick);
        root.appendChild(
          el("line", {
            x1: pad.l, y1: y, x2: width - pad.r, y2: y,
            stroke: tick === 0 ? "#d4dde7" : "#eaeff5",
            "stroke-width": 1
          })
        );
        var label = el("text", {
          x: pad.l - 8, y: y + 3.5, "text-anchor": "end",
          fill: "#8a99a8", "font-size": width < 480 ? 9.5 : 10.5,
          "font-family": "inherit"
        });
        label.textContent = (cfg.yFormat || defaultFormat)(tick, true);
        root.appendChild(label);
      });

      // x labels
      var xTickCount = Math.min(cfg.maxXTicks || (width < 520 ? 4 : 7), series[0].points.length);
      var xStep = Math.max(1, Math.ceil((xMax - xMin) / Math.max(1, xTickCount - 1)));
      var usedX = {};
      for (var xv = xMin; xv <= xMax; xv += xStep) {
        var key = Math.round(xv);
        if (usedX[key]) continue;
        usedX[key] = true;
        var xp = sx(xv);
        var xt = el("text", {
          x: xp, y: height - pad.b + 18, "text-anchor": "middle",
          fill: "#8a99a8", "font-size": width < 480 ? 9.5 : 10.5, "font-family": "inherit"
        });
        xt.textContent = (cfg.xFormat || defaultXFormat)(xv);
        root.appendChild(xt);
      }

      // annotations (horizontal reference lines)
      (cfg.annotations || []).forEach(function (a) {
        if (!isFinite(a.y)) return;
        var ay = sy(a.y);
        root.appendChild(
          el("line", {
            x1: pad.l, y1: ay, x2: width - pad.r, y2: ay,
            stroke: a.color || "#d98b23", "stroke-width": 1.4,
            "stroke-dasharray": "5 4"
          })
        );
        var t = el("text", {
          x: width - pad.r - 2, y: ay - 6, "text-anchor": "end",
          fill: a.color || "#b4731a", "font-size": 10, "font-weight": 700, "font-family": "inherit"
        });
        t.textContent = a.label || "";
        root.appendChild(t);
      });

      // series
      series.forEach(function (s, si) {
        var d = "";
        s.points.forEach(function (p, i) {
          d += (i === 0 ? "M" : "L") + sx(p[0]).toFixed(2) + " " + sy(p[1]).toFixed(2) + " ";
        });

        if (s.area) {
          var gradId = "grad-" + Math.random().toString(36).slice(2, 9);
          var defs = el("defs");
          var lg = el("linearGradient", { id: gradId, x1: "0", y1: "0", x2: "0", y2: "1" });
          lg.appendChild(el("stop", { offset: "0%", "stop-color": s.color, "stop-opacity": "0.22" }));
          lg.appendChild(el("stop", { offset: "100%", "stop-color": s.color, "stop-opacity": "0.01" }));
          defs.appendChild(lg);
          root.appendChild(defs);
          var areaD =
            d +
            "L" + sx(s.points[s.points.length - 1][0]).toFixed(2) + " " + sy(yMin).toFixed(2) +
            " L" + sx(s.points[0][0]).toFixed(2) + " " + sy(yMin).toFixed(2) + " Z";
          root.appendChild(el("path", { d: areaD, fill: "url(#" + gradId + ")", stroke: "none" }));
        }

        root.appendChild(
          el("path", {
            d: d.trim(),
            fill: "none",
            stroke: s.color,
            "stroke-width": s.width || (si === 0 ? 2.6 : 2),
            "stroke-dasharray": s.dash ? "6 5" : "none",
            "stroke-linejoin": "round",
            "stroke-linecap": "round"
          })
        );

        if (s.showDots) {
          s.points.forEach(function (p) {
            root.appendChild(
              el("circle", {
                cx: sx(p[0]).toFixed(2),
                cy: sy(p[1]).toFixed(2),
                r: 4,
                fill: "#fff",
                stroke: s.color,
                "stroke-width": 2.2
              })
            );
          });
        }

      });

      // hover layer
      var hoverGroup = el("g", { opacity: "0" });
      var vLine = el("line", {
        y1: pad.t, y2: pad.t + innerH, stroke: "#9fb0c0", "stroke-width": 1, "stroke-dasharray": "3 3"
      });
      hoverGroup.appendChild(vLine);
      var dots = series.map(function (s) {
        var c = el("circle", { r: 4.5, fill: "#fff", stroke: s.color, "stroke-width": 2.5 });
        hoverGroup.appendChild(c);
        return c;
      });
      root.appendChild(hoverGroup);

      container.querySelectorAll("svg").forEach(function (old) {
        old.remove();
      });
      container.insertBefore(root, tip);

      geom = {
        sx: sx, sy: sy, pad: pad, width: width, height: height,
        xMin: xMin, xMax: xMax, series: series, hoverGroup: hoverGroup, vLine: vLine, dots: dots
      };
      svg = root;
    }

    function onMove(ev) {
      if (!geom) return;
      var rect = svg.getBoundingClientRect();
      var clientX = ev.touches ? ev.touches[0].clientX : ev.clientX;
      var px = ((clientX - rect.left) / rect.width) * geom.width;
      var first = geom.series[0].points;
      var xVal = geom.xMin + ((px - geom.pad.l) / (geom.width - geom.pad.l - geom.pad.r)) * (geom.xMax - geom.xMin);
      var bestIdx = 0;
      var bestDist = Infinity;
      first.forEach(function (p, i) {
        var d = Math.abs(p[0] - xVal);
        if (d < bestDist) {
          bestDist = d;
          bestIdx = i;
        }
      });

      var xAt = first[bestIdx][0];
      var xp = geom.sx(xAt);
      geom.hoverGroup.setAttribute("opacity", "1");
      geom.vLine.setAttribute("x1", xp);
      geom.vLine.setAttribute("x2", xp);

      var rows = [];
      geom.series.forEach(function (s, i) {
        var point = s.points[bestIdx] || s.points[s.points.length - 1];
        var yy = geom.sy(point[1]);
        geom.dots[i].setAttribute("cx", xp);
        geom.dots[i].setAttribute("cy", yy);
        rows.push(
          '<div class="row"><span>' + s.name + '</span><span>' +
          (cfg.yTooltipFormat || cfg.yFormat || defaultFormat)(point[1]) + "</span></div>"
        );
      });

      tip.innerHTML =
        "<b>" + (cfg.xTooltipFormat || cfg.xFormat || defaultXFormat)(xAt) + "</b>" + rows.join("");
      tip.classList.add("on");
      var scale = rect.width / geom.width;
      tip.style.left = xp * scale + "px";
      var topY = Math.min.apply(
        null,
        geom.series.map(function (s) {
          return geom.sy((s.points[bestIdx] || s.points[0])[1]);
        })
      );
      tip.style.top = Math.max(28, topY * scale - 10) + "px";
    }

    function onLeave() {
      if (geom) geom.hoverGroup.setAttribute("opacity", "0");
      tip.classList.remove("on");
    }

    draw();

    var ro = null;
    if (typeof ResizeObserver !== "undefined") {
      var lastW = container.clientWidth;
      ro = new ResizeObserver(function () {
        var w = container.clientWidth;
        if (Math.abs(w - lastW) > 8) {
          lastW = w;
          draw();
        }
      });
      ro.observe(container);
    }

    var svgEl = container.querySelector("svg");
    container.addEventListener("mousemove", onMove);
    container.addEventListener("mouseleave", onLeave);
    container.addEventListener("touchstart", onMove, { passive: true });
    container.addEventListener("touchmove", onMove, { passive: true });
    container.addEventListener("touchend", onLeave);

    return {
      redraw: function (next) {
        if (next) cfg = next;
        draw();
      }
    };
  }

  /* ------------------------------------------------------------ bar chart */

  function bars(container, cfg) {
    if (!container) return null;
    cfg = cfg || {};
    var items = (cfg.items || []).filter(function (i) {
      return isFinite(i.value);
    });
    if (!items.length) {
      emptyState(container, cfg.emptyText || "Nothing to chart yet.");
      return null;
    }

    container.querySelectorAll("svg").forEach(function (old) {
      old.remove();
    });

    var width = Math.max(300, Math.floor(container.clientWidth || 620));
    var rowH = cfg.rowHeight || 34;
    var pad = { t: 8, r: 16, b: 8, l: width < 480 ? 78 : 110 };
    var height = pad.t + pad.b + items.length * rowH;
    var maxV = Math.max.apply(
      null,
      items.map(function (i) {
        return Math.abs(i.value);
      })
    );
    if (!maxV) maxV = 1;
    var innerW = width - pad.l - pad.r;

    var root = el("svg", {
      viewBox: "0 0 " + width + " " + height,
      width: width,
      height: height,
      role: "img",
      "aria-label": cfg.ariaLabel || "Bar chart"
    });

    items.forEach(function (item, i) {
      var y = pad.t + i * rowH;
      var label = el("text", {
        x: pad.l - 10, y: y + rowH / 2 + 4, "text-anchor": "end",
        fill: "#5a6b7b", "font-size": width < 480 ? 10 : 11, "font-family": "inherit"
      });
      label.textContent = item.label;
      root.appendChild(label);

      var w = Math.max(2, (Math.abs(item.value) / maxV) * innerW);
      root.appendChild(
        el("rect", {
          x: pad.l, y: y + rowH / 2 - 9, width: w, height: 18, rx: 5,
          fill: item.color || "#0fa968"
        })
      );

      var val = el("text", {
        x: pad.l + w + 8, y: y + rowH / 2 + 4,
        fill: "#0f1b26", "font-size": width < 480 ? 10 : 11, "font-weight": 700, "font-family": "inherit"
      });
      val.textContent = (cfg.format || function (v) { return String(v); })(item.value);
      root.appendChild(val);
    });

    container.appendChild(root);
    return { redraw: function () { bars(container, cfg); } };
  }

  /* ------------------------------------------------------------ defaults */

  function defaultFormat(v, axis) {
    if (!isFinite(v)) return "—";
    var av = Math.abs(v);
    if (axis) {
      if (av >= 1e9) return "$" + (v / 1e9).toFixed(1) + "B";
      if (av >= 1e6) return "$" + (v / 1e6).toFixed(1) + "M";
      if (av >= 1e3) return "$" + (v / 1e3).toFixed(0) + "K";
      return "$" + Math.round(v);
    }
    return "$" + Math.round(v).toLocaleString("en-US");
  }

  function defaultXFormat(v) {
    return String(Math.round(v));
  }

  root.DiviCharts = { line: line, bars: bars, niceTicks: niceTicks };
})(typeof self !== "undefined" ? self : this);
