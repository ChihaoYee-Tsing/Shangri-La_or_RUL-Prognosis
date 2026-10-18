/* ==========================================================================
 * 参数级偏离度热图（独立绘制模块）
 * --------------------------------------------------------------------------
 * 为什么单独一个文件：绘制逻辑与 DOM 解耦后可以用 Node 直接做单元测试
 * （tools/demo_draw_check.js），不需要浏览器。app.js 只负责取数与挂载。
 *
 * 对外接口（浏览器）：window.PHMDraw = { zColor, deviationHeatmap, downsample }
 * 对外接口（Node）：  module.exports = 同上
 *
 * 数据契约见 docs/05-API契约.md §8.1（GET /api/v1/health/deviations）：
 *   { params:[{code,name,unit,degrades}], z:[[...]], t:[...], maxAbsZ, currentZ,
 *     topOffenders:[{code,name,unit,currentZ,trend}], scaleType, baselineRows }
 *
 * **z 的布局是 [样本][参数]**（行=时间，列=参数），与本项目 parameter_deviations
 * 的输出一致；绘制时把"行"解释为参数、"列"解释为降采样后的时间块。
 * ========================================================================== */
(function (root) {
  'use strict';

  var COL_BASE = [30, 37, 52];      // #1e2534 主题背景：z≈0 时接近底色
  var COL_LOW = [59, 130, 246];     // #3b82f6 偏低（蓝）
  var COL_HIGH = [239, 68, 68];     // #ef4444 偏高（红）
  var TEXT2 = '#9ca3af';
  var TEXT3 = '#5b667a';
  var FONT10 = '10px "Segoe UI", "Microsoft YaHei", sans-serif';

  function clamp(v, lo, hi) { return v < lo ? lo : (v > hi ? hi : v); }
  function isNum(v) { return typeof v === 'number' && isFinite(v); }

  /**
   * z 值 → 颜色。vmax 为色阶上限（正负对称）。
   * 采用 |v|^0.75 缓动：让 0~1σ 的细微变化也看得见，同时 4σ 以上饱和。
   */
  function zColor(z, vmax) {
    var m = isNum(vmax) && vmax > 0 ? vmax : 4;
    var v = isNum(z) ? clamp(z / m, -1, 1) : 0;
    var a = Math.pow(Math.abs(v), 0.75);
    var target = v < 0 ? COL_LOW : COL_HIGH;
    var r = Math.round(COL_BASE[0] + a * (target[0] - COL_BASE[0]));
    var g = Math.round(COL_BASE[1] + a * (target[1] - COL_BASE[1]));
    var b = Math.round(COL_BASE[2] + a * (target[2] - COL_BASE[2]));
    return 'rgb(' + r + ',' + g + ',' + b + ')';
  }

  /**
   * 沿"时间"方向按块平均压缩到 maxCols 列。
   * 输入/输出都是 [样本][参数] 布局；返回 { data, step }，data 为 [块][参数]。
   */
  function downsample(z, maxCols) {
    var n = z.length;
    if (n <= maxCols) { return { data: z, step: 1 }; }
    var step = Math.ceil(n / maxCols);
    var out = [];
    for (var i = 0; i < n; i += step) {
      var end = Math.min(n, i + step);
      var width = z[i].length;
      var acc = [];
      for (var j = 0; j < width; j++) {
        var s = 0, c = 0;
        for (var k = i; k < end; k++) {
          var v = z[k][j];
          if (isNum(v)) { s += v; c++; }
        }
        acc.push(c ? s / c : 0);
      }
      out.push(acc);
    }
    return { data: out, step: step };
  }

  /**
   * 绘制热图（行=参数，列=时间块）。
   * @returns {null|{rows:number, cols:number, cells:number, vmax:number,
   *                 step:number, truncated:number}}
   *          画布过小或数据为空时返回 null（不抛异常，调用方无需 try/catch）。
   */
  function deviationHeatmap(ctx, w, h, dev, opts) {
    opts = opts || {};
    if (!ctx || !isNum(w) || !isNum(h) || w < 80 || h < 60) { return null; }
    if (!dev || !Array.isArray(dev.z) || !dev.z.length) { return null; }

    // ---- 解包：z 是 [样本][参数] ----
    var samples = dev.z.length;
    if (!Array.isArray(dev.z[0]) || !dev.z[0].length) { return null; }
    var paramCount = dev.z[0].length;
    var params = Array.isArray(dev.params) ? dev.params : [];
    var names = [];
    for (var pi = 0; pi < paramCount; pi++) {
      var pp = params[pi] || {};
      names.push(String(pp.name || pp.code || ('参数' + (pi + 1))));
    }

    var maxRows = isNum(opts.maxRows) ? opts.maxRows : 14;
    // 参数多于 maxRows 时，按 |currentZ| 取最异常的若干个（保持列顺序稳定）
    var rowIdx = [];
    for (var i = 0; i < paramCount; i++) { rowIdx.push(i); }
    var truncated = 0;
    if (paramCount > maxRows) {
      var cz = Array.isArray(dev.currentZ) ? dev.currentZ : [];
      rowIdx.sort(function (a, b) {
        return Math.abs(isNum(cz[b]) ? cz[b] : 0) - Math.abs(isNum(cz[a]) ? cz[a] : 0);
      });
      truncated = paramCount - maxRows;
      rowIdx = rowIdx.slice(0, maxRows);
      rowIdx.sort(function (a, b) { return a - b; });
    }
    var rows = rowIdx.length;

    // ---- 布局 ----
    var padT = 8, padB = 16, padR = 54, padL = 4;
    var labelW = 0;
    if (opts.showLabels !== false) {
      var maxLen = 0;
      for (var r = 0; r < rows; r++) { maxLen = Math.max(maxLen, names[rowIdx[r]].length); }
      labelW = clamp(Math.round(maxLen * 11.5), 46, 118);
    }
    var plotW = w - labelW - padR - padL;
    var plotH = h - padT - padB;
    if (plotW < 40 || plotH < 20) { return null; }

    var maxCols = Math.max(8, Math.floor(plotW / 3));
    var ds = downsample(dev.z, maxCols);
    var cols = ds.data.length;                 // 时间块数
    if (!cols) { return null; }

    var vmax = isNum(dev.maxAbsZ) && dev.maxAbsZ > 0
      ? clamp(dev.maxAbsZ * 0.85, 2, 8)        // 略收一点，避免只有个别单元格有颜色
      : 4;

    var cellW = plotW / cols;
    var cellH = plotH / rows;

    ctx.save();
    ctx.clearRect(0, 0, w, h);

    // ---- 热力单元格：列=时间块，行=参数 ----
    for (var ci = 0; ci < cols; ci++) {
      var block = ds.data[ci];
      for (var ri = 0; ri < rows; ri++) {
        var val = block[rowIdx[ri]];
        ctx.fillStyle = zColor(val, vmax);
        ctx.fillRect(padL + ci * cellW, padT + ri * cellH,
                     Math.ceil(cellW) + 0.5, Math.ceil(cellH) + 0.5);
      }
    }

    // ---- 行标签（参数名，右对齐）----
    if (labelW > 0) {
      ctx.font = FONT10;
      ctx.textAlign = 'right';
      ctx.textBaseline = 'middle';
      ctx.fillStyle = TEXT2;
      for (var rj = 0; rj < rows; rj++) {
        if (cellH < 11 && rj % 2 === 1) { continue; }
        var label = names[rowIdx[rj]];
        if (cellH < 11 && label.length > 8) { label = label.slice(0, 8) + '…'; }
        ctx.fillText(label, labelW - 6, padT + rj * cellH + cellH / 2);
      }
    }

    // ---- 时间轴（首/中/末，映射回原始采样序号）----
    ctx.strokeStyle = 'rgba(156,163,175,0.22)';
    ctx.fillStyle = TEXT3;
    ctx.textAlign = 'center';
    ctx.textBaseline = 'top';
    ctx.font = FONT10;
    var tAll = Array.isArray(dev.t) ? dev.t : null;
    var ticks = [0, Math.floor(cols / 2), cols - 1];
    for (var ti = 0; ti < ticks.length; ti++) {
      var cix = ticks[ti];
      var x = padL + cix * cellW + cellW / 2;
      ctx.beginPath();
      ctx.moveTo(Math.round(x) + 0.5, h - padB);
      ctx.lineTo(Math.round(x) + 0.5, h - padB + 3);
      ctx.stroke();
      var labelTxt = tAll
        ? String(tAll[Math.min(tAll.length - 1, Math.floor((cix * samples) / cols))])
        : String(Math.floor((cix * samples) / cols));
      ctx.fillText(labelTxt, x, h - padB + 4);
    }

    // ---- 色阶图例（右侧竖条）----
    var lx = w - padR + 12, lw2 = 9;
    var steps = 24;
    for (var si = 0; si < steps; si++) {
      var zz = vmax - (2 * vmax) * (si / (steps - 1));
      ctx.fillStyle = zColor(zz, vmax);
      ctx.fillRect(lx, padT + (plotH * si) / steps, lw2, Math.ceil(plotH / steps) + 0.5);
    }
    ctx.strokeStyle = 'rgba(156,163,175,0.35)';
    ctx.strokeRect(lx + 0.5, padT + 0.5, lw2, plotH);
    ctx.fillStyle = TEXT2;
    ctx.textAlign = 'left';
    ctx.textBaseline = 'middle';
    ctx.font = FONT10;
    ctx.fillText('+' + vmax.toFixed(1), lx + lw2 + 5, padT + 6);
    ctx.fillText('0', lx + lw2 + 5, padT + plotH / 2);
    ctx.fillText('-' + vmax.toFixed(1), lx + lw2 + 5, padT + plotH - 6);

    ctx.restore();
    return { rows: rows, cols: cols, cells: rows * cols, vmax: vmax,
             step: ds.step, truncated: truncated };
  }

  var exported = { zColor: zColor, deviationHeatmap: deviationHeatmap, downsample: downsample };
  if (typeof module === 'object' && module && module.exports) {
    module.exports = exported;                                  // Node（单元测试）
  } else {
    root.PHMDraw = exported;                                    // 浏览器
  }
})(typeof self !== 'undefined' ? self : this);
