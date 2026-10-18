/* =============================================================================
 * 实验室中控系统 · 健康管理演示看板
 * 零依赖 / 完全离线 / 原生 JavaScript + Canvas
 *
 * 代码结构：
 *   0. 通用工具      —— 空值安全、格式化、DOM 小助手、提示条
 *   1. api 层        —— 全部请求封装（相对路径 + try/catch + 明确错误）
 *   2. charts 层     —— Canvas 绘图（仪表盘 / 雷达图 / 折线 / 退化轨迹 / 生存函数）
 *   3. views 层      —— 五个视图 + 健康评分弹窗
 *   4. 路由与启动    —— location.hash 简易路由 + 服务健康状态轮询
 *
 * 约定：所有 fetch 均使用相对路径（如 'api/v1/demo/devices'），
 *       不写死 host / port，不使用 file:// 打开。
 * ========================================================================== */
(function () {
  'use strict';

  /* ======================================================================
   * 0. 通用工具
   * ==================================================================== */

  var DASH = '—';

  function $(sel, root) { return (root || document).querySelector(sel); }
  function $$(sel, root) {
    return Array.prototype.slice.call((root || document).querySelectorAll(sel));
  }

  /** 空值判断：null / undefined / '' 都视为缺失 */
  function isNil(v) { return v === null || v === undefined || v === ''; }

  /** HTML 转义，避免接口文本破坏结构 */
  function esc(v) {
    if (v === null || v === undefined) { return ''; }
    return String(v).replace(/[&<>"']/g, function (c) {
      return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c];
    });
  }

  /** 安全取数组 */
  function arr(v) { return Array.isArray(v) ? v : []; }

  /** 缺失显示 ——，否则原样输出 */
  function textOf(v) { return isNil(v) ? DASH : String(v); }

  /** 数值统一保留 1 位小数（分数类字段），缺失/非法显示 —— */
  function num1(v) {
    if (isNil(v)) { return DASH; }
    var n = Number(v);
    return isFinite(n) ? n.toFixed(1) : DASH;
  }

  /** 按量级自适应小数位（用于 mu=0.00042 这类跨量级参数，整数值不带小数点） */
  function numSmart(v) {
    if (isNil(v)) { return DASH; }
    var n = Number(v);
    if (!isFinite(n)) { return DASH; }
    if (Number.isInteger(n)) { return String(n); }
    var a = Math.abs(n);
    if (a >= 1000) { return n.toFixed(0); }
    if (a >= 100) { return n.toFixed(1); }
    if (a >= 1) { return n.toFixed(2); }
    return String(parseFloat(n.toPrecision(3)));
  }

  /** 百分比文本（入参为 0-1 小数） */
  function numPct(v, digits) {
    if (isNil(v)) { return DASH; }
    var n = Number(v);
    return isFinite(n) ? (n * 100).toFixed(digits === undefined ? 0 : digits) + '%' : DASH;
  }

  function clamp(v, lo, hi) { return v < lo ? lo : (v > hi ? hi : v); }

  function debounce(fn, wait) {
    var t = null;
    return function () {
      var self = this, args = arguments;
      clearTimeout(t);
      t = setTimeout(function () { fn.apply(self, args); }, wait);
    };
  }

  /** '2026-10-14 09:52:00' → '10-14 09:52' */
  function shortTime(s) {
    if (isNil(s)) { return DASH; }
    var str = String(s);
    var m = str.match(/^(\d{4})-(\d{2})-(\d{2})[ T](\d{2}):(\d{2})/);
    if (m) { return m[2] + '-' + m[3] + ' ' + m[4] + ':' + m[5]; }
    return str.length > 16 ? str.slice(0, 16) : str;
  }

  /** '2026-10-14 09:52:00' → '10-14' */
  function shortDate(s) {
    if (isNil(s)) { return DASH; }
    var str = String(s);
    var m = str.match(/^(\d{4})-(\d{2})-(\d{2})/);
    if (m) { return m[2] + '-' + m[3]; }
    return str.length > 10 ? str.slice(0, 10) : str;
  }

  /** 接口可能返回裸数组，也可能返回 {list:[...]} / {data:[...]}，统一取数组 */
  function unwrapList(res) {
    if (Array.isArray(res)) { return res; }
    if (res && Array.isArray(res.list)) { return res.list; }
    if (res && Array.isArray(res.data)) { return res.data; }
    return [];
  }

  /** 按分数给颜色：≥90 绿 ≥75 蓝 ≥60 橙 <60 红 */
  function scoreColor(s) {
    var n = Number(s);
    if (!isFinite(n)) { return '#9ca3af'; }
    if (n >= 90) { return '#22c55e'; }
    if (n >= 75) { return '#3b82f6'; }
    if (n >= 60) { return '#f59e0b'; }
    return '#ef4444';
  }

  /** 分数 → 胶囊标签样式 */
  function scoreTagClass(s) {
    var n = Number(s);
    if (!isFinite(n)) { return 'tag-gray'; }
    if (n >= 90) { return 'tag-green'; }
    if (n >= 75) { return 'tag-blue'; }
    if (n >= 60) { return 'tag-orange'; }
    return 'tag-red';
  }

  /** 等级/状态 → 胶囊标签样式（先看名称语义，其次看等级数值） */
  function tagClass(level, name) {
    var s = String(name === null || name === undefined ? '' : name);
    if (/故障|报警|紧急|严重|失效|离线|异常报警/.test(s)) { return 'tag-red'; }
    if (/停用|报废|未知|已下线|未处理|已忽略/.test(s)) { return 'tag-gray'; }
    if (/预警|告警|关注|警告|待处理/.test(s)) { return 'tag-orange'; }
    if (/正常|优|已发布|在线|启用|已处理|成功|平稳/.test(s)) { return 'tag-green'; }
    if (/良|训练|处理中|运行|评估|中/.test(s)) { return 'tag-blue'; }
    var n = Number(level);
    if (!isFinite(n)) { return 'tag-gray'; }
    if (n <= 1) { return 'tag-green'; }
    if (n <= 3) { return 'tag-orange'; }
    return 'tag-red';
  }

  var METHOD_NAMES = {
    ENTROPY: '熵权法', AHP: '层次分析法', COMBINED_WEIGHT: '组合赋权法',
    MAHALANOBIS: '马氏距离', PCA_FUSION: 'PCA 融合'
  };
  var STAGE_NAMES = { NORMAL: '平稳', DEGRADING: '退化', CRITICAL: '临界' };
  var RUL_MODEL_NAMES = {
    WIENER: 'Wiener 线性退化', WIENER_NONLINEAR: 'Wiener 非线性退化', GAMMA: 'Gamma 过程',
    IG: '逆高斯过程', PF: '粒子滤波', CNN_LSTM: 'CNN-LSTM', SIMILARITY: '相似性匹配',
    WEIBULL: 'Weibull 寿命分布'
  };

  /** 轻提示 */
  function toast(msg, type) {
    var layer = $('#toastLayer');
    if (!layer) { return; }
    var div = document.createElement('div');
    div.className = 'toast' + (type ? ' toast-' + type : '');
    div.textContent = String(msg);
    layer.appendChild(div);
    setTimeout(function () {
      div.style.transition = 'opacity .25s';
      div.style.opacity = '0';
      setTimeout(function () { if (div.parentNode) { div.parentNode.removeChild(div); } }, 280);
    }, 4200);
  }

  /** 红色错误提示条（不占整页，可放在任意容器内） */
  function errorBannerHtml(title, detail) {
    return '<div class="banner banner-danger">' +
      '<span class="banner-icon">!</span><div>' +
      '<div><b>' + esc(title) + '</b></div>' +
      (detail ? '<div class="banner-detail">' + esc(detail) + '</div>' : '') +
      '</div></div>';
  }

  /** 整块错误态（可带重试按钮） */
  function renderErrorBox(container, title, detail, onRetry) {
    if (!container) { return; }
    container.innerHTML = '<section class="panel">' +
      errorBannerHtml(title, detail) +
      (onRetry ? '<div style="margin-top:12px"><button class="btn btn-primary" data-retry>重新加载</button></div>' : '') +
      '</section>';
    var btn = $('[data-retry]', container);
    if (btn && onRetry) { btn.addEventListener('click', onRetry); }
  }

  /* ======================================================================
   * 1. api 层 —— 全部相对路径请求
   * ==================================================================== */

  // 相对路径基址（题目要求不得写死 host/port）。首次请求若在子目录下 404，
  // 会自动回退一次站点根 '/api/v1'，兼容页面被托管在 /demo/ 的情况。
  var API_BASE = 'api/v1';

  function rawFetch(url, opt) {
    try {
      return fetch(url, opt).catch(function (e) {
        throw new Error('无法连接算法服务：' + (e && e.message ? e.message : String(e)));
      });
    } catch (e) {
      return Promise.reject(new Error('无法连接算法服务：' + (e && e.message ? e.message : String(e))));
    }
  }

  /**
   * 统一请求封装：
   * - 自动 JSON 序列化 / 反序列化
   * - 网络异常、HTTP 非 2xx、非法 JSON 都抛出带中文说明的 Error
   */
  function request(path, options) {
    var opt = Object.assign({ method: 'GET' }, options || {});
    opt.headers = Object.assign({ 'Accept': 'application/json' }, opt.headers || {});
    if (opt.body !== undefined && opt.body !== null && typeof opt.body !== 'string') {
      opt.body = JSON.stringify(opt.body);
      opt.headers['Content-Type'] = 'application/json';
    }

    return rawFetch(API_BASE + '/' + path, opt).then(function (res) {
      if (res.status === 404 && API_BASE === 'api/v1') {
        // 页面在子目录时的兜底：改用站点根路径再试一次
        var alt = '/api/v1/' + path;
        return rawFetch(alt, opt).then(function (res2) {
          if (res2.status !== 404) { API_BASE = '/api/v1'; return res2; }
          return res;
        });
      }
      return res;
    }).then(function (res) {
      return res.text().catch(function () { return ''; }).then(function (raw) {
        var data = null;
        if (raw) { try { data = JSON.parse(raw); } catch (e) { data = null; } }
        if (!res.ok) {
          var d = data && (data.error || data.message || data.msg);
          throw new Error('接口 ' + path + ' 返回 HTTP ' + res.status + (d ? '：' + d : ''));
        }
        if (data === null && raw) {
          throw new Error('接口 ' + path + ' 返回内容不是合法 JSON');
        }
        return data;
      });
    });
  }

  var api = {
    /** 服务健康状态 */
    health: function () { return request('health'); },
    /** 设备列表（演示数据） */
    devices: function () { return request('demo/devices'); },
    /** 健康指数计算 */
    calcHealthIndex: function (deviceId, method, windowDays) {
      return request('health-index/calculate', {
        method: 'POST',
        body: { deviceId: deviceId, method: method, windowDays: windowDays }
      });
    },
    /** 健康指数趋势（可选 windowDays，口径与评分一致） */
    healthTrend: function (deviceId, windowDays) {
      var q = 'health-index/trend?deviceId=' + encodeURIComponent(deviceId);
      if (windowDays) { q += '&windowDays=' + encodeURIComponent(windowDays); }
      return request(q);
    },
    /** 剩余寿命预测 */
    rulPredict: function (deviceId, confidence) {
      return request('rul/predict', { method: 'POST', body: { deviceId: deviceId, confidence: confidence } });
    },
    /** 告警列表 */
    alarmList: function (deviceId) {
      var q = (deviceId === null || deviceId === undefined || deviceId === '')
        ? '' : encodeURIComponent(deviceId);
      return request('alarm/list?deviceId=' + q);
    },
    /** 模型清单 */
    modelList: function () { return request('model/list'); },
    /** Weibull 可靠性分析 */
    weibull: function (deviceId) {
      return request('reliability/weibull', { method: 'POST', body: { deviceId: deviceId } });
    },
    /** 参数级标准化偏离度（热图数据；契约 docs/05 §8.1） */
    healthDeviations: function (deviceId) {
      return request('health/deviations?deviceId=' + encodeURIComponent(deviceId));
    },
    /** 首次预测时刻 FPT + 多阶段划分（契约 docs/05 §8.2） */
    healthDegradation: function (deviceId) {
      return request('health/degradation?deviceId=' + encodeURIComponent(deviceId));
    }
  };

  /** 设备列表缓存，避免多视图重复请求 */
  var deviceCache = null;
  function loadDevices(force) {
    if (!force && deviceCache) { return Promise.resolve(deviceCache); }
    return api.devices().then(function (res) {
      deviceCache = unwrapList(res);
      return deviceCache;
    });
  }

  /* ======================================================================
   * 2. charts 层 —— Canvas 绘图
   * ==================================================================== */

  var FONT = '"Segoe UI", system-ui, -apple-system, "Microsoft YaHei", "PingFang SC", sans-serif';
  function f(size, weight) { return (weight ? weight + ' ' : '') + size + 'px ' + FONT; }

  var COLORS = {
    axis: '#232a38', grid: '#1e2534', text2: '#9ca3af', text3: '#5b667a',
    primary: '#3b82f6', success: '#22c55e', warning: '#f59e0b', danger: '#ef4444', text: '#e5e7eb'
  };

  var charts = [];   // 图表注册表：窗口 resize / 容器尺寸变化时统一重绘

  /**
   * 注册一张 canvas 图表：
   * - 按 devicePixelRatio 放大画布，保证高分屏不模糊
   * - 按 CSS 像素尺寸绘制，保证不拉伸
   * - 窗口 resize / 容器 resize 自动重绘
   */
  function mountChart(canvas, draw) {
    if (!canvas) { return null; }
    var entry = { canvas: canvas, draw: draw };
    entry.run = function () {
      if (!canvas.isConnected) { return; }
      var rect = canvas.getBoundingClientRect();
      var w = Math.round(rect.width), h = Math.round(rect.height);
      if (w < 8 || h < 8) { return; }        // 隐藏状态不绘制，避免 0 尺寸报错
      var dpr = window.devicePixelRatio || 1;
      canvas.width = Math.round(w * dpr);
      canvas.height = Math.round(h * dpr);
      var ctx = canvas.getContext('2d');
      if (!ctx) { return; }
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
      ctx.clearRect(0, 0, w, h);
      try {
        draw(ctx, w, h);
      } catch (err) {
        console.error('[chart] 绘制失败', err);
        ctx.clearRect(0, 0, w, h);
        drawCenterText(ctx, w, h, '图表绘制失败', COLORS.danger);
      }
    };
    charts.push(entry);
    if (typeof ResizeObserver === 'function') {
      var ro = new ResizeObserver(function () { entry.run(); });
      ro.observe(canvas);
      entry.observer = ro;
    }
    requestAnimationFrame(function () { entry.run(); });
    return entry;
  }

  // 全局 resize：重绘所有仍挂在文档上的图表
  window.addEventListener('resize', debounce(function () {
    charts = charts.filter(function (c) { return c.canvas.isConnected; });
    charts.forEach(function (c) { c.run(); });
  }, 120));

  function drawCenterText(ctx, w, h, msg, color) {
    ctx.save();
    ctx.fillStyle = color || COLORS.text3;
    ctx.font = f(13);
    ctx.textAlign = 'center';
    ctx.textBaseline = 'middle';
    ctx.fillText(msg, w / 2, h / 2);
    ctx.restore();
  }

  /** 空数据占位 */
  function drawEmpty(ctx, w, h, msg) {
    ctx.save();
    ctx.strokeStyle = COLORS.grid;
    ctx.lineWidth = 1;
    ctx.setLineDash([4, 4]);
    ctx.strokeRect(0.5, 0.5, w - 1, h - 1);
    ctx.restore();
    drawCenterText(ctx, w, h, msg || '暂无数据');
  }

  /** 线性映射 */
  function createScale(d0, d1, r0, r1) {
    var span = (d1 - d0) || 1;
    return function (v) { return r0 + (v - d0) / span * (r1 - r0); };
  }

  /** 取“好看”的刻度步长 */
  function niceStep(range, target) {
    var raw = Math.abs(range) / Math.max(1, target || 4);
    if (!isFinite(raw) || raw <= 0) { return 1; }
    var mag = Math.pow(10, Math.floor(Math.log(raw) / Math.LN10));
    var norm = raw / mag;
    var step = norm <= 1 ? 1 : (norm <= 2 ? 2 : (norm <= 5 ? 5 : 10));
    return step * mag;
  }

  /** 生成刻度值数组 */
  function calcTicks(min, max, target) {
    if (!isFinite(min) || !isFinite(max)) { return [0, 1]; }
    if (min === max) { min -= 1; max += 1; }
    var step = niceStep(max - min, target || 4);
    var lo = Math.floor(min / step) * step;
    var hi = Math.ceil(max / step) * step;
    var out = [];
    for (var v = lo, i = 0; v <= hi + step * 1e-6 && i < 200; v += step, i++) {
      out.push(parseFloat(v.toFixed(10)));
    }
    return out.length ? out : [min, max];
  }

  /** 数值区间（过滤 NaN），无有效值时返回 fallback */
  function extent(values, fallback) {
    var nums = arr(values).map(Number).filter(function (v) { return isFinite(v); });
    if (!nums.length) { return fallback || [0, 1]; }
    return [Math.min.apply(null, nums), Math.max.apply(null, nums)];
  }

  /** 轴标签数值格式 */
  function axisNum(v) {
    var a = Math.abs(v);
    if (a === 0) { return '0'; }
    if (a >= 1000) { return String(Math.round(v)); }
    if (a >= 1) { return String(parseFloat(v.toFixed(2))); }
    if (a >= 0.01) { return String(parseFloat(v.toFixed(3))); }
    return String(parseFloat(v.toPrecision(2)));
  }

  /** 横向网格线 + Y 轴刻度值 */
  function drawYGrid(ctx, box, values, sy, labelFn) {
    ctx.save();
    ctx.font = f(11);
    ctx.textAlign = 'right';
    ctx.textBaseline = 'middle';
    values.forEach(function (v) {
      var y = sy(v);
      if (y < box.y0 - 1 || y > box.y1 + 1) { return; }
      var yy = Math.round(y) + 0.5;
      ctx.strokeStyle = COLORS.grid;
      ctx.lineWidth = 1;
      ctx.beginPath();
      ctx.moveTo(box.x0, yy);
      ctx.lineTo(box.x1, yy);
      ctx.stroke();
      ctx.fillStyle = COLORS.text3;
      ctx.fillText(labelFn ? labelFn(v) : axisNum(v), box.x0 - 7, y);
    });
    ctx.restore();
  }

  /** X 轴刻度文字 */
  function drawXLabels(ctx, box, xs, labels, sx) {
    ctx.save();
    ctx.font = f(11);
    ctx.fillStyle = COLORS.text3;
    ctx.textAlign = 'center';
    ctx.textBaseline = 'top';
    for (var i = 0; i < xs.length; i++) {
      var x = sx(xs[i]);
      if (!isFinite(x) || x < box.x0 - 6 || x > box.x1 + 6) { continue; }
      ctx.fillText(labels[i], x, box.y1 + 7);
    }
    ctx.restore();
  }

  /** 坐标轴外框 */
  function drawAxes(ctx, box) {
    ctx.save();
    ctx.strokeStyle = COLORS.axis;
    ctx.lineWidth = 1;
    ctx.beginPath();
    ctx.moveTo(Math.round(box.x0) + 0.5, box.y0);
    ctx.lineTo(Math.round(box.x0) + 0.5, Math.round(box.y1) + 0.5);
    ctx.lineTo(box.x1, Math.round(box.y1) + 0.5);
    ctx.stroke();
    ctx.restore();
  }

  // ---------------------------- 2.1 健康指数仪表盘 ----------------------------
  /**
   * 0-100 半圆仪表盘：底轨 + 按分数的着色弧 + 指针 + 刻度
   */
  function drawGauge(ctx, w, h, scoreRaw) {
    var score = Number(scoreRaw);
    var has = isFinite(score);
    var s = has ? clamp(score, 0, 100) : 0;

    var cx = w / 2;
    var cy = h * 0.86;
    var r = Math.max(24, Math.min(w * 0.42, h * 0.74));
    var lw = Math.max(9, r * 0.17);
    var A0 = Math.PI, A1 = Math.PI * 2;   // 上半圆：180° → 360°

    ctx.save();
    ctx.lineCap = 'butt';

    // 底轨
    ctx.beginPath();
    ctx.lineWidth = lw;
    ctx.strokeStyle = COLORS.axis;
    ctx.arc(cx, cy, r, A0, A1);
    ctx.stroke();

    // 分值弧（按分数着色）
    if (has && s > 0.8) {
      ctx.beginPath();
      ctx.lineWidth = lw;
      ctx.strokeStyle = scoreColor(s);
      ctx.arc(cx, cy, r, A0, A0 + (s / 100) * Math.PI);
      ctx.stroke();
    }

    // 刻度 + 刻度值（每 20 分一条主刻度）
    ctx.lineWidth = 1;
    ctx.font = f(10);
    ctx.textAlign = 'center';
    ctx.textBaseline = 'middle';
    for (var i = 0; i <= 10; i++) {
      var a = A0 + (i / 10) * Math.PI;
      var major = (i % 2 === 0);
      var rOut = r - lw / 2 - 2;
      var rIn = major ? rOut - 8 : rOut - 4;
      ctx.strokeStyle = major ? '#3a4459' : '#2b3346';
      ctx.beginPath();
      ctx.moveTo(cx + Math.cos(a) * rIn, cy + Math.sin(a) * rIn);
      ctx.lineTo(cx + Math.cos(a) * rOut, cy + Math.sin(a) * rOut);
      ctx.stroke();
      if (major) {
        var rt = rOut - 20;
        ctx.fillStyle = COLORS.text3;
        ctx.fillText(String(i * 10), cx + Math.cos(a) * rt, cy + Math.sin(a) * rt);
      }
    }

    // 指针
    var an = A0 + (s / 100) * Math.PI;
    ctx.lineCap = 'round';
    ctx.beginPath();
    ctx.lineWidth = 3;
    ctx.strokeStyle = has ? COLORS.text : COLORS.text3;
    ctx.moveTo(cx, cy);
    ctx.lineTo(cx + Math.cos(an) * r * 0.80, cy + Math.sin(an) * r * 0.80);
    ctx.stroke();

    // 轴心
    ctx.beginPath();
    ctx.fillStyle = has ? COLORS.text : COLORS.text3;
    ctx.arc(cx, cy, 6, 0, Math.PI * 2);
    ctx.fill();
    ctx.beginPath();
    ctx.fillStyle = '#12161f';
    ctx.arc(cx, cy, 2.6, 0, Math.PI * 2);
    ctx.fill();

    ctx.restore();
  }

  // ------------------------------ 2.2 维度雷达图 ------------------------------
  /**
   * 维度雷达图，维度取 subScores[].name，0-100 固定量程
   *
   * ⚠️ 修复记录（真实缺陷）：原实现写 `score: Number(d.score)`，而后端对**无数据的维度**
   * 返回 `"score": null`——`Number(null) === 0`，于是缺失维度既没被 `isFinite` 过滤掉，
   * 又被画成了 **0 分**，看起来像"性能趋势得了 0 分"。实际上后端是把它排除在加权之外
   * （权重重新归一化，接口里该维度 weight=0.0、detail 写"缺少该类数据，未参与评分"）。
   * 现改为：null/undefined → NaN → 被过滤掉，雷达图只画**真实有数据**的维度。
   */
  function drawRadar(ctx, w, h, dims) {
    var items = arr(dims).map(function (d) {
      d = d || {};
      return {
        name: String(isNil(d.name) ? (isNil(d.key) ? '-' : d.key) : d.name),
        score: isNil(d.score) ? NaN : Number(d.score)
      };
    }).filter(function (d) { return isFinite(d.score); });

    if (items.length < 3) {
      drawEmpty(ctx, w, h, '维度数据不足（至少需要 3 个维度）');
      return;
    }

    var n = items.length;
    var cx = w / 2;
    var cy = h / 2 + 2;
    var LINE_H = 15;          // 名称 / 数值两行文字的行高
    var OUT = 12;             // 标签相对网格向外的偏移

    // ⚠️ 修复记录（真实缺陷）：原实现 R 只按固定边距 54/28 预留，
    // 4 维时"顶部维度"的数值被画到 (ly-14) 即画布外，左右两侧较长维度名也会溢出被裁，
    // 表现为「数字被遮挡/看不见」。现在先量出最长维度名，按"名称+数值两行"真实占位预留，
    // 再由下面的标签排版把文字框整体夹在画布内。
    ctx.save();
    ctx.font = f(11);
    var maxNameW = 0;
    for (var ti = 0; ti < n; ti++) {
      maxNameW = Math.max(maxNameW, ctx.measureText(items[ti].name).width);
    }
    ctx.restore();

    var needW = OUT + maxNameW + 8;
    var needH = OUT + 2 * LINE_H + 6;
    var R = Math.max(16, Math.min(w / 2 - needW, h / 2 - needH));
    if (R < 16) { drawEmpty(ctx, w, h, '画布过小'); return; }

    function ang(i) { return -Math.PI / 2 + i * 2 * Math.PI / n; }

    // 网格：4 圈多边形
    ctx.save();
    ctx.strokeStyle = COLORS.axis;
    ctx.lineWidth = 1;
    for (var ring = 1; ring <= 4; ring++) {
      var rr = R * ring / 4;
      ctx.beginPath();
      for (var i = 0; i < n; i++) {
        var a = ang(i);
        var px = cx + Math.cos(a) * rr, py = cy + Math.sin(a) * rr;
        if (i === 0) { ctx.moveTo(px, py); } else { ctx.lineTo(px, py); }
      }
      ctx.closePath();
      ctx.stroke();
    }
    // 轴线
    ctx.strokeStyle = COLORS.grid;
    for (var j = 0; j < n; j++) {
      var aj = ang(j);
      ctx.beginPath();
      ctx.moveTo(cx, cy);
      ctx.lineTo(cx + Math.cos(aj) * R, cy + Math.sin(aj) * R);
      ctx.stroke();
    }

    // 数据多边形
    ctx.beginPath();
    for (var k = 0; k < n; k++) {
      var ak = ang(k);
      var rk = R * clamp(items[k].score, 0, 100) / 100;
      var xk = cx + Math.cos(ak) * rk, yk = cy + Math.sin(ak) * rk;
      if (k === 0) { ctx.moveTo(xk, yk); } else { ctx.lineTo(xk, yk); }
    }
    ctx.closePath();
    ctx.fillStyle = 'rgba(59,130,246,.24)';
    ctx.fill();
    ctx.strokeStyle = COLORS.primary;
    ctx.lineWidth = 1.6;
    ctx.stroke();

    // 顶点
    for (var m = 0; m < n; m++) {
      var am = ang(m);
      var rm = R * clamp(items[m].score, 0, 100) / 100;
      ctx.beginPath();
      ctx.fillStyle = scoreColor(items[m].score);
      ctx.arc(cx + Math.cos(am) * rm, cy + Math.sin(am) * rm, 2.8, 0, Math.PI * 2);
      ctx.fill();
    }

    // 维度名称 + 分值：按顶点方位排两行，并把文字框整体夹在画布内（防裁切/互相压盖）
    ctx.textBaseline = 'middle';
    for (var q = 0; q < n; q++) {
      var aq = ang(q);
      var ux = Math.cos(aq), uy = Math.sin(aq);
      var align = Math.abs(ux) < 0.25 ? 'center' : (ux > 0 ? 'left' : 'right');
      var bx = cx + ux * (R + OUT);
      var by = cy + uy * (R + OUT);
      // 左右两侧：把整块文字推回画布内，避免长维度名溢出
      if (align === 'left') { bx = Math.min(bx, w - maxNameW - 6); }
      else if (align === 'right') { bx = Math.max(bx, maxNameW + 6); }

      var nameY, valY;
      if (Math.abs(uy) < 0.5) {          // 左右两侧：名称在上、数值在下
        nameY = by - LINE_H / 2;
        valY = by + LINE_H / 2;
      } else if (uy < 0) {               // 顶部：名称在最上、数值放内侧（原实现放外侧被裁）
        nameY = by;
        valY = by + LINE_H;
      } else {                           // 底部：名称在内侧、数值在最下
        nameY = by - LINE_H;
        valY = by;
      }
      nameY = clamp(nameY, LINE_H / 2 + 2, h - LINE_H / 2 - 2);
      valY = clamp(valY, LINE_H / 2 + 2, h - LINE_H / 2 - 2);

      ctx.textAlign = align;
      ctx.font = f(11);
      ctx.fillStyle = COLORS.text2;
      ctx.fillText(items[q].name, bx, nameY);
      ctx.font = f(11, '600');
      ctx.fillStyle = scoreColor(items[q].score);
      ctx.fillText(num1(items[q].score), bx, valY);
    }
    ctx.restore();
  }

  // ---------------------------- 2.3 健康趋势折线图 ----------------------------
  /**
   * 健康指数趋势：面积 + 折线 + 按分数着色的数据点
   * points: [{calcTime, hiScore, healthLevel}]
   */
  function drawTrendChart(ctx, w, h, points) {
    var pts = arr(points).map(function (p) {
      p = p || {};
      return { label: shortDate(p.calcTime), v: Number(p.hiScore) };
    }).filter(function (p) { return isFinite(p.v); });

    if (!pts.length) { drawEmpty(ctx, w, h, '暂无健康趋势数据'); return; }

    var box = { x0: 42, y0: 20, x1: w - 16, y1: h - 28 };
    if (box.x1 - box.x0 < 30 || box.y1 - box.y0 < 30) { return; }

    var e = extent(pts.map(function (p) { return p.v; }), [60, 100]);
    var lo = Math.max(0, Math.floor((Math.min(e[0], 60) - 4) / 5) * 5);
    var hi = Math.min(100, Math.ceil((e[1] + 4) / 5) * 5);
    if (hi - lo < 10) { hi = Math.min(100, lo + 10); }
    if (hi - lo < 10) { lo = Math.max(0, hi - 10); }

    var ticks = calcTicks(lo, hi, 4);
    var sy = createScale(ticks[0], ticks[ticks.length - 1], box.y1, box.y0);
    var total = pts.length;
    var sx = total > 1
      ? createScale(0, total - 1, box.x0, box.x1)
      : function () { return (box.x0 + box.x1) / 2; };

    drawYGrid(ctx, box, ticks, sy);
    drawAxes(ctx, box);

    // X 轴标签（最多 6 个）
    var step = Math.max(1, Math.ceil(total / 6));
    var lxs = [], lts = [];
    for (var i = 0; i < total; i += step) { lxs.push(i); lts.push(pts[i].label); }
    if (lxs[lxs.length - 1] !== total - 1) { lxs.push(total - 1); lts.push(pts[total - 1].label); }
    drawXLabels(ctx, box, lxs, lts, sx);

    // 面积
    ctx.save();
    var grad = ctx.createLinearGradient(0, box.y0, 0, box.y1);
    grad.addColorStop(0, 'rgba(59,130,246,.30)');
    grad.addColorStop(1, 'rgba(59,130,246,0)');
    ctx.beginPath();
    ctx.moveTo(sx(0), box.y1);
    for (var a = 0; a < total; a++) { ctx.lineTo(sx(a), sy(pts[a].v)); }
    ctx.lineTo(sx(total - 1), box.y1);
    ctx.closePath();
    ctx.fillStyle = grad;
    ctx.fill();
    ctx.restore();

    // 折线
    ctx.save();
    ctx.strokeStyle = COLORS.primary;
    ctx.lineWidth = 2;
    ctx.lineJoin = 'round';
    ctx.beginPath();
    for (var b = 0; b < total; b++) {
      var bx = sx(b), by = sy(pts[b].v);
      if (b === 0) { ctx.moveTo(bx, by); } else { ctx.lineTo(bx, by); }
    }
    ctx.stroke();

    // 数据点
    for (var c = 0; c < total; c++) {
      var cxp = sx(c), cyp = sy(pts[c].v);
      ctx.beginPath();
      ctx.fillStyle = scoreColor(pts[c].v);
      ctx.arc(cxp, cyp, c === total - 1 ? 4 : 2.8, 0, Math.PI * 2);
      ctx.fill();
      if (c === total - 1) {
        ctx.beginPath();
        ctx.strokeStyle = '#0b0e14';
        ctx.lineWidth = 1.5;
        ctx.arc(cxp, cyp, 4, 0, Math.PI * 2);
        ctx.stroke();
      }
    }

    // 末点数值标注
    var lastV = pts[total - 1].v;
    ctx.font = f(11, '600');
    ctx.fillStyle = scoreColor(lastV);
    ctx.textAlign = 'right';
    ctx.textBaseline = 'bottom';
    ctx.fillText(num1(lastV), sx(total - 1), sy(lastV) - 7);
    ctx.restore();
  }

  // -------------------------- 2.4 RUL 退化轨迹图 --------------------------
  /** 把 x/y 数组合并成有效点对 */
  function toPairs(xs, ys) {
    var out = [];
    var ax = arr(xs), ay = arr(ys);
    var n = Math.min(ax.length, ay.length);
    for (var i = 0; i < n; i++) {
      var x = Number(ax[i]), y = Number(ay[i]);
      if (isFinite(x) && isFinite(y)) { out.push([x, y]); }
    }
    return out;
  }

  /**
   * 退化轨迹 + 预测均值虚线 + 上下界半透明带 + 失效阈值红线
   * curve: {historyX, historyY, predictX, predictY, lowerY, upperY, threshold}
   */
  function drawRulChart(ctx, w, h, curve, unit) {
    var c = curve || {};
    var hist = toPairs(c.historyX, c.historyY);
    var pred = toPairs(c.predictX, c.predictY);
    var low = toPairs(c.predictX, c.lowerY);
    var up = toPairs(c.predictX, c.upperY);
    var th = Number(c.threshold);
    var hasTh = isFinite(th);

    if (!hist.length && !pred.length) { drawEmpty(ctx, w, h, '暂无退化轨迹数据'); return; }

    var box = { x0: 50, y0: 36, x1: w - 18, y1: h - 34 };
    if (box.x1 - box.x0 < 40 || box.y1 - box.y0 < 40) { return; }

    var allX = hist.map(function (p) { return p[0]; }).concat(pred.map(function (p) { return p[0]; }));
    var allY = hist.map(function (p) { return p[1]; })
      .concat(pred.map(function (p) { return p[1]; }))
      .concat(low.map(function (p) { return p[1]; }))
      .concat(up.map(function (p) { return p[1]; }));
    if (hasTh) { allY.push(th); }

    var ex = extent(allX, [0, 1]);
    var ey = extent(allY, [0, 1]);
    var xPad = (ex[1] - ex[0]) * 0.03 || 1;
    var yPad = (ey[1] - ey[0]) * 0.12 || 0.05;
    var sx = createScale(ex[0] - xPad, ex[1] + xPad, box.x0, box.x1);
    var sy = createScale(ey[0] - yPad, ey[1] + yPad, box.y1, box.y0);

    var yTicks = calcTicks(ey[0] - yPad, ey[1] + yPad, 4);
    drawYGrid(ctx, box, yTicks, sy);

    // 置信区间半透明带
    if (up.length >= 2 && low.length === up.length) {
      ctx.save();
      ctx.beginPath();
      for (var i = 0; i < up.length; i++) {
        var ux = sx(up[i][0]), uy = sy(up[i][1]);
        if (i === 0) { ctx.moveTo(ux, uy); } else { ctx.lineTo(ux, uy); }
      }
      for (var j = low.length - 1; j >= 0; j--) {
        ctx.lineTo(sx(low[j][0]), sy(low[j][1]));
      }
      ctx.closePath();
      ctx.fillStyle = 'rgba(59,130,246,.16)';
      ctx.fill();
      ctx.restore();
    }

    // 失效阈值红色虚线
    if (hasTh) {
      var ty = sy(th);
      if (ty >= box.y0 - 2 && ty <= box.y1 + 2) {
        ctx.save();
        ctx.strokeStyle = COLORS.danger;
        ctx.lineWidth = 1.4;
        ctx.setLineDash([6, 5]);
        ctx.beginPath();
        ctx.moveTo(box.x0, ty);
        ctx.lineTo(box.x1, ty);
        ctx.stroke();
        ctx.setLineDash([]);
        ctx.font = f(11, '600');
        ctx.fillStyle = COLORS.danger;
        ctx.textAlign = 'right';
        ctx.textBaseline = 'bottom';
        ctx.fillText('失效阈值 ' + numSmart(th), box.x1, ty - 4);
        ctx.restore();
      }
    }

    // 历史轨迹（实线）
    if (hist.length) {
      ctx.save();
      ctx.strokeStyle = COLORS.success;
      ctx.lineWidth = 2;
      ctx.lineJoin = 'round';
      ctx.beginPath();
      for (var a = 0; a < hist.length; a++) {
        var hx = sx(hist[a][0]), hy = sy(hist[a][1]);
        if (a === 0) { ctx.moveTo(hx, hy); } else { ctx.lineTo(hx, hy); }
      }
      ctx.stroke();
      if (hist.length <= 60) {
        for (var b = 0; b < hist.length; b++) {
          ctx.beginPath();
          ctx.fillStyle = COLORS.success;
          ctx.arc(sx(hist[b][0]), sy(hist[b][1]), 2, 0, Math.PI * 2);
          ctx.fill();
        }
      }
      ctx.restore();
    }

    // 预测均值（虚线）
    if (pred.length) {
      ctx.save();
      ctx.strokeStyle = COLORS.primary;
      ctx.lineWidth = 2;
      ctx.setLineDash([7, 5]);
      ctx.lineJoin = 'round';
      ctx.beginPath();
      for (var d = 0; d < pred.length; d++) {
        var px = sx(pred[d][0]), py = sy(pred[d][1]);
        if (d === 0) { ctx.moveTo(px, py); } else { ctx.lineTo(px, py); }
      }
      ctx.stroke();
      ctx.setLineDash([]);
      ctx.restore();
    }

    drawAxes(ctx, box);

    // X 轴刻度
    var xTicks = calcTicks(ex[0], ex[1], 5);
    var txs = [], tts = [];
    xTicks.forEach(function (v) {
      if (v < ex[0] - 1e-9 || v > ex[1] + 1e-9) { return; }
      txs.push(v); tts.push(axisNum(v));
    });
    drawXLabels(ctx, box, txs, tts, sx);

    // X 轴单位说明
    var unitTxt = unit === 'HOUR' ? '运行小时 (h)' : (unit === 'CYCLE' ? '循环次数' : '运行时间 (天)');
    ctx.save();
    ctx.font = f(11);
    ctx.fillStyle = COLORS.text3;
    ctx.textAlign = 'right';
    ctx.textBaseline = 'top';
    ctx.fillText(unitTxt, box.x1, box.y0 - 20);
    ctx.restore();

    // 图例
    var legends = [
      { t: '历史退化', c: COLORS.success, dash: false },
      { t: '预测均值', c: COLORS.primary, dash: true },
      { t: '90% 置信区间', c: 'rgba(59,130,246,.5)', band: true }
    ];
    ctx.save();
    ctx.font = f(11);
    ctx.textBaseline = 'middle';
    ctx.textAlign = 'left';
    var lx = box.x0;
    legends.forEach(function (lg) {
      if (lg.band) {
        ctx.fillStyle = 'rgba(59,130,246,.30)';
        ctx.fillRect(lx, box.y0 - 24, 18, 8);
      } else {
        ctx.strokeStyle = lg.c;
        ctx.lineWidth = 2;
        if (lg.dash) { ctx.setLineDash([5, 4]); } else { ctx.setLineDash([]); }
        ctx.beginPath();
        ctx.moveTo(lx, box.y0 - 20);
        ctx.lineTo(lx + 18, box.y0 - 20);
        ctx.stroke();
        ctx.setLineDash([]);
      }
      ctx.fillStyle = COLORS.text2;
      ctx.fillText(lg.t, lx + 24, box.y0 - 20);
      lx += 24 + ctx.measureText(lg.t).width + 18;
    });
    ctx.restore();
  }

  // -------------------------- 2.5 Weibull 生存函数 --------------------------
  /**
   * 生存函数 R(t) 曲线，并标出 B10 / B50 参考线
   */
  function drawSurvivalChart(ctx, w, h, curveX, curveY, opts) {
    var o = opts || {};
    var pts = toPairs(curveX, curveY);
    if (pts.length < 2) { drawEmpty(ctx, w, h, '暂无生存函数数据'); return; }

    var box = { x0: 46, y0: 18, x1: w - 18, y1: h - 32 };
    if (box.x1 - box.x0 < 40 || box.y1 - box.y0 < 40) { return; }

    var ex = extent(pts.map(function (p) { return p[0]; }), [0, 1]);
    var sx = createScale(ex[0], ex[1], box.x0, box.x1);
    var sy = createScale(0, 1, box.y1, box.y0);

    drawYGrid(ctx, box, [0, 0.25, 0.5, 0.75, 1], sy, function (v) { return v.toFixed(2); });

    // R=0.9（B10）与 R=0.5（B50）参考线
    ctx.save();
    ctx.strokeStyle = 'rgba(156,163,175,.35)';
    ctx.lineWidth = 1;
    ctx.setLineDash([3, 4]);
    [0.9, 0.5].forEach(function (r) {
      var y = sy(r);
      ctx.beginPath();
      ctx.moveTo(box.x0, y);
      ctx.lineTo(box.x1, y);
      ctx.stroke();
      ctx.font = f(10);
      ctx.fillStyle = COLORS.text3;
      ctx.textAlign = 'left';
      ctx.textBaseline = 'bottom';
      ctx.fillText('R=' + r.toFixed(1), box.x0 + 3, y - 2);
    });
    ctx.setLineDash([]);
    ctx.restore();

    // B10 / B50 竖线
    ctx.save();
    ctx.setLineDash([4, 4]);
    [['B10', Number(o.b10)], ['B50', Number(o.b50)]].forEach(function (it) {
      var v = it[1];
      if (!isFinite(v) || v < ex[0] || v > ex[1]) { return; }
      var x = sx(v);
      ctx.strokeStyle = 'rgba(59,130,246,.42)';
      ctx.beginPath();
      ctx.moveTo(x, box.y0);
      ctx.lineTo(x, box.y1);
      ctx.stroke();
      ctx.setLineDash([]);
      ctx.font = f(10, '600');
      ctx.fillStyle = '#93c5fd';
      ctx.textAlign = 'center';
      ctx.textBaseline = 'top';
      ctx.fillText(it[0] + '=' + numSmart(v), x, box.y0 + 2);
      ctx.setLineDash([4, 4]);
    });
    ctx.setLineDash([]);
    ctx.restore();

    // 面积
    ctx.save();
    var grad = ctx.createLinearGradient(0, box.y0, 0, box.y1);
    grad.addColorStop(0, 'rgba(34,197,94,.28)');
    grad.addColorStop(1, 'rgba(34,197,94,0)');
    ctx.beginPath();
    ctx.moveTo(sx(pts[0][0]), box.y1);
    for (var i = 0; i < pts.length; i++) { ctx.lineTo(sx(pts[i][0]), sy(pts[i][1])); }
    ctx.lineTo(sx(pts[pts.length - 1][0]), box.y1);
    ctx.closePath();
    ctx.fillStyle = grad;
    ctx.fill();
    ctx.restore();

    // R(t) 曲线
    ctx.save();
    ctx.strokeStyle = COLORS.success;
    ctx.lineWidth = 2;
    ctx.lineJoin = 'round';
    ctx.beginPath();
    for (var j = 0; j < pts.length; j++) {
      var x = sx(pts[j][0]), y = sy(pts[j][1]);
      if (j === 0) { ctx.moveTo(x, y); } else { ctx.lineTo(x, y); }
    }
    ctx.stroke();
    ctx.restore();

    drawAxes(ctx, box);

    var xTicks = calcTicks(ex[0], ex[1], 5);
    var txs = [], tts = [];
    xTicks.forEach(function (v) {
      if (v < ex[0] - 1e-9 || v > ex[1] + 1e-9) { return; }
      txs.push(v); tts.push(axisNum(v));
    });
    drawXLabels(ctx, box, txs, tts, sx);

    ctx.save();
    ctx.font = f(11);
    ctx.fillStyle = COLORS.text2;
    ctx.textAlign = 'left';
    ctx.textBaseline = 'top';
    ctx.fillText('生存函数 R(t)', box.x0, 2);
    ctx.textAlign = 'right';
    ctx.fillStyle = COLORS.text3;
    ctx.fillText('时间 t', box.x1, box.y1 + 20);
    ctx.restore();
  }

  /* ======================================================================
   * 3. views 层
   * ==================================================================== */

  // ------------------------------ 3.0 弹窗壳 ------------------------------
  var activeModal = null;

  function openModal(opts) {
    var o = opts || {};
    closeModal();

    var mask = document.createElement('div');
    mask.className = 'modal-mask';
    mask.innerHTML =
      '<div class="modal" style="max-width:' + esc(o.maxWidth || '720px') + '">' +
        '<div class="modal-header">' +
          '<span class="modal-title">' + esc(o.title || '') + '</span>' +
          '<button class="modal-close" type="button" aria-label="关闭">×</button>' +
        '</div>' +
        '<div class="modal-body"></div>' +
        '<div class="modal-footer">' + (o.footerHtml || '<button class="btn" data-close>关闭</button>') + '</div>' +
      '</div>';

    var body = $('.modal-body', mask);
    body.innerHTML = o.bodyHtml || '';

    var handle = {
      root: mask,
      body: body,
      isAlive: function () { return activeModal === handle; },
      close: closeModal
    };

    mask.addEventListener('click', function (e) {
      if (e.target === mask) { closeModal(); return; }
      var t = e.target;
      if (t && t.closest && t.closest('[data-close]')) { closeModal(); }
    });
    $('.modal-close', mask).addEventListener('click', closeModal);

    $('#modalRoot').appendChild(mask);
    document.body.style.overflow = 'hidden';
    activeModal = handle;
    return handle;
  }

  function closeModal() {
    if (!activeModal) { return; }
    var el = activeModal.root;
    activeModal = null;
    if (el && el.parentNode) { el.parentNode.removeChild(el); }
    document.body.style.overflow = '';
    // 丢弃已卸载图表，避免 resize 时对游离节点重绘
    charts = charts.filter(function (c) { return c.canvas.isConnected; });
  }

  // --------------------------- 3.1 设备健康管理 ---------------------------
  function renderHealthView(root) {
    var st = { devices: [], filtered: [], page: 1, pageSize: 10, name: '', code: '', windowDays: 180 };

    root.innerHTML =
      '<section class="panel">' +
        '<div class="toolbar">' +
          '<div class="field"><span class="field-label">设备名称</span>' +
            '<input class="input" id="qName" type="text" placeholder="请输入设备名称" autocomplete="off"></div>' +
          '<div class="field"><span class="field-label">设备编码</span>' +
            '<input class="input" id="qCode" type="text" placeholder="请输入设备编码" autocomplete="off"></div>' +
          '<button class="btn btn-primary" id="btnSearch">搜索</button>' +
          '<button class="btn" id="btnReset">重置</button>' +
          '<div class="field"><span class="field-label">评估窗口</span>' +
            '<select class="select" id="qWindow">' +
              [30, 90, 180, 365].map(function (d) {
                return '<option value="' + d + '"' + (d === 180 ? ' selected' : '') + '>' +
                  d + ' 天</option>';
              }).join('') +
            '</select></div>' +
          '<span class="view-hint">GET api/v1/demo/devices</span>' +
        '</div>' +
      '</section>' +
      '<section class="panel pad-0" id="tablePanel">' +
        '<div class="loading"><div class="spinner"></div><div>正在加载设备台账…</div></div>' +
      '</section>';

    var tablePanel = $('#tablePanel', root);

    // ---- 表格 + 分页渲染 ----
    function paint() {
      var total = st.filtered.length;
      var pageSize = st.pageSize;
      var pageCount = Math.max(1, Math.ceil(total / pageSize));
      if (st.page > pageCount) { st.page = pageCount; }
      if (st.page < 1) { st.page = 1; }
      var start = (st.page - 1) * pageSize;
      var rows = st.filtered.slice(start, start + pageSize);

      var bodyHtml = rows.length ? rows.map(function (d, i) {
        return '<tr>' +
          '<td class="col-idx">' + (start + i + 1) + '</td>' +
          '<td>' + esc(textOf(d.deviceCode)) + '</td>' +
          '<td>' + esc(textOf(d.deviceName)) + '</td>' +
          '<td>' + esc(textOf(d.category)) + '</td>' +
          '<td><span class="tag ' + tagClass(d.status, d.statusName) + '">' + esc(textOf(d.statusName)) + '</span></td>' +
          '<td><span class="tag tag-blue">' + esc(textOf(d.lifecycleStageName)) + '</span></td>' +
          '<td class="actions">' +
            '<button class="link" type="button" data-act="detail" data-id="' + esc(d.deviceId) + '">详情</button>' +
            '<button class="link" type="button" data-act="score" data-id="' + esc(d.deviceId) + '">健康评分</button>' +
          '</td>' +
        '</tr>';
      }).join('') : '<tr><td colspan="7"><div class="empty">未查询到匹配的设备</div></td></tr>';

      var pagerHtml = '';
      if (total > 0) {
        pagerHtml =
          '<div class="pager">' +
            '<span class="pager-total">共 ' + total + ' 条</span>' +
            '<select class="pager-size" id="pageSize">' +
              '<option value="5"' + (pageSize === 5 ? ' selected' : '') + '>5条/页</option>' +
              '<option value="10"' + (pageSize === 10 ? ' selected' : '') + '>10条/页</option>' +
            '</select>' +
            '<button class="pager-btn" type="button" data-page="' + (st.page - 1) + '"' +
              (st.page <= 1 ? ' disabled' : '') + '>上一页</button>' +
            pageButtons(st.page, pageCount) +
            '<button class="pager-btn" type="button" data-page="' + (st.page + 1) + '"' +
              (st.page >= pageCount ? ' disabled' : '') + '>下一页</button>' +
            '<span class="pager-jump">前往' +
              '<input class="input" id="jumpInput" type="text" inputmode="numeric" value="' + st.page + '">页</span>' +
          '</div>';
      }

      tablePanel.innerHTML =
        '<div class="table-wrap"><table class="tbl">' +
          '<thead><tr>' +
            '<th class="col-idx">序号</th><th>设备编码</th><th>设备名称</th><th>设备类别</th>' +
            '<th>状态</th><th>生命周期阶段</th><th>操作</th>' +
          '</tr></thead>' +
          '<tbody>' + bodyHtml + '</tbody>' +
        '</table></div>' + pagerHtml;
    }

    function pageButtons(page, count) {
      var out = [];
      function push(p) {
        out.push('<button class="pager-btn' + (p === page ? ' active' : '') +
          '" type="button" data-page="' + p + '">' + p + '</button>');
      }
      if (count <= 7) {
        for (var i = 1; i <= count; i++) { push(i); }
      } else {
        push(1);
        if (page > 3) { out.push('<span class="pager-dots">…</span>'); }
        for (var j = Math.max(2, page - 1); j <= Math.min(count - 1, page + 1); j++) { push(j); }
        if (page < count - 2) { out.push('<span class="pager-dots">…</span>'); }
        push(count);
      }
      return out.join('');
    }

    function applyFilter() {
      var k1 = st.name.trim().toLowerCase();
      var k2 = st.code.trim().toLowerCase();
      st.filtered = st.devices.filter(function (d) {
        var nm = String(isNil(d.deviceName) ? '' : d.deviceName).toLowerCase();
        var cd = String(isNil(d.deviceCode) ? '' : d.deviceCode).toLowerCase();
        return (!k1 || nm.indexOf(k1) >= 0) && (!k2 || cd.indexOf(k2) >= 0);
      });
      st.page = 1;
      paint();
    }

    function findDevice(id) {
      for (var i = 0; i < st.devices.length; i++) {
        if (String(st.devices[i].deviceId) === String(id)) { return st.devices[i]; }
      }
      return null;
    }

    // ---- 事件绑定 ----
    $('#btnSearch', root).addEventListener('click', function () {
      st.name = $('#qName', root).value || '';
      st.code = $('#qCode', root).value || '';
      applyFilter();
    });
    $('#btnReset', root).addEventListener('click', function () {
      $('#qName', root).value = '';
      $('#qCode', root).value = '';
      st.name = '';
      st.code = '';
      applyFilter();
    });
    var winSel = $('#qWindow', root);
    if (winSel) {
      winSel.addEventListener('change', function () {
        st.windowDays = parseInt(winSel.value, 10) || 180;
        toast('评估窗口已切换为 ' + st.windowDays + ' 天，打开「健康评分」即按新口径计算');
      });
    }
    [$('#qName', root), $('#qCode', root)].forEach(function (inp) {
      inp.addEventListener('keydown', function (e) { if (e.key === 'Enter') { $('#btnSearch', root).click(); } });
    });

    tablePanel.addEventListener('click', function (e) {
      var t = e.target;
      if (!t || !t.closest) { return; }

      var actBtn = t.closest('button[data-act]');
      if (actBtn) {
        var dev = findDevice(actBtn.getAttribute('data-id'));
        if (!dev) { return; }
        if (actBtn.getAttribute('data-act') === 'score') { openHealthScoreDialog(dev, st.windowDays); }
        else { openDeviceDetailDialog(dev); }
        return;
      }

      var pageBtn = t.closest('button[data-page]');
      if (pageBtn && !pageBtn.disabled) {
        st.page = parseInt(pageBtn.getAttribute('data-page'), 10) || 1;
        paint();
      }
    });

    tablePanel.addEventListener('change', function (e) {
      if (e.target && e.target.id === 'pageSize') {
        st.pageSize = parseInt(e.target.value, 10) || 10;
        st.page = 1;
        paint();
      }
    });

    tablePanel.addEventListener('keydown', function (e) {
      if (e.target && e.target.id === 'jumpInput' && e.key === 'Enter') {
        var pageCount = Math.max(1, Math.ceil(st.filtered.length / st.pageSize));
        var p = parseInt(e.target.value, 10);
        if (!isFinite(p) || p < 1) { p = 1; }
        if (p > pageCount) { p = pageCount; }
        st.page = p;
        paint();
      }
    });

    // ---- 拉取数据 ----
    return loadDevices(true).then(function (list) {
      st.devices = list;
      if (!st.devices.length) {
        tablePanel.innerHTML = '<div class="empty">暂无设备数据</div>';
        return;
      }
      st.filtered = st.devices.slice();
      paint();
    }).catch(function (e) {
      tablePanel.innerHTML = '<div class="pad-16">' +
        errorBannerHtml('设备列表加载失败', (e && e.message ? e.message : String(e)) +
          '（请确认 127.0.0.1:9100 算法服务已启动）') +
        '<div style="margin-top:12px"><button class="btn btn-primary" id="tblRetry">重新加载</button></div>' +
      '</div>';
      var rb = $('#tblRetry', tablePanel);
      if (rb) {
        rb.addEventListener('click', function () { renderHealthView(root); });
      }
    });
  }

  // -------------------------- 3.1.1 设备详情弹窗 --------------------------
  function openDeviceDetailDialog(device) {
    var acc = Number(device.accumulatedHours);
    var des = Number(device.designLifeHours);
    var remain = (isFinite(acc) && isFinite(des) && des > 0)
      ? ((1 - acc / des) * 100).toFixed(1) + '%' : DASH;

    var rows = [
      ['设备ID', textOf(device.deviceId)],
      ['设备编码', textOf(device.deviceCode)],
      ['设备名称', textOf(device.deviceName)],
      ['设备型号', textOf(device.deviceModel)],
      ['设备类别', textOf(device.category)],
      ['使用部门', textOf(device.deptName)],
      ['生命周期阶段', textOf(device.lifecycleStageName)],
      ['设备状态', textOf(device.statusName)],
      ['重要度', textOf(device.importanceLevel)],
      ['累计运行(h)', numSmart(device.accumulatedHours)],
      ['设计寿命(h)', numSmart(device.designLifeHours)],
      ['剩余寿命占比', remain]
    ];

    var html = '<div class="kv-grid">' + rows.map(function (r) {
      return '<div class="kv-cell"><div class="kv-key">' + esc(r[0]) + '</div>' +
        '<div class="kv-val">' + esc(r[1]) + '</div></div>';
    }).join('') + '</div>';

    openModal({ title: '设备详情 · ' + textOf(device.deviceName), maxWidth: '880px', bodyHtml: html });
  }

  // -------------------------- 3.1.2 健康评分弹窗 --------------------------
  function openHealthScoreDialog(device, windowDays) {
    var deviceId = device.deviceId;
    var wd = parseInt(windowDays, 10) || 180;

    var modal = openModal({
      title: '设备健康评分',
      maxWidth: '1080px',
      bodyHtml: '<div class="loading"><div class="spinner"></div><div>正在计算健康指数…</div></div>',
      footerHtml: '<button class="btn btn-primary" id="hsExport" type="button">导出报告 PNG</button>' +
        '<button class="btn" data-close>关闭</button>'
    });

    // 趋势与评分并行请求，互不影响
    var trendPromise = api.healthTrend(deviceId, wd).then(function (r) {
      return { ok: true, data: unwrapList(r) };
    }, function (e) {
      return { ok: false, error: e && e.message ? e.message : String(e) };
    });

    return api.calcHealthIndex(deviceId, null, wd).then(function (calc) {
      return { calc: calc, error: null };
    }, function (e) {
      return { calc: null, error: e && e.message ? e.message : String(e) };
    }).then(function (r) {
      if (!modal.isAlive()) { return; }

      var calc = r.calc;
      var usable = !r.error && calc && !calc.error && !isNil(calc.hiScore) && isFinite(Number(calc.hiScore));

      if (!usable) {
        var detail = r.error || (calc && calc.error) || '';
        modal.body.innerHTML =
          '<div class="banner banner-warn"><span class="banner-icon">!</span><div>' +
            '<div><b>数据不足，无法评分，请先接入运行/维保/故障数据</b></div>' +
            (detail ? '<div class="banner-detail">接口返回：' + esc(detail) + '</div>' : '') +
          '</div></div>';
        return;
      }

      modal.body.innerHTML = healthScoreHtml(device, calc);

      // #3 维度依据可展开
      bindDimDetails(modal);
      // #6 相关告警（失败只影响本面板）
      fillAlarmPanel(deviceId, modal);
      // #8 导出 PNG 报告
      var exportBtn = $('#hsExport', modal.root);
      if (exportBtn) {
        exportBtn.addEventListener('click', function () {
          exportBtn.disabled = true;
          exportScoreReportPng(device, calc, wd).then(function () {
            exportBtn.disabled = false;
          });
        });
      }

      mountChart($('#hsGauge', modal.body), function (ctx, w, h) {
        drawGauge(ctx, w, h, calc.hiScore);
      });
      mountChart($('#hsRadar', modal.body), function (ctx, w, h) {
        drawRadar(ctx, w, h, calc.subScores);
      });

      // 参数级诊断（可选增强；失败只影响该面板）
      loadDeviationPanels(deviceId, modal);

      // 趋势图异步填充
      return trendPromise.then(function (trend) {
        if (!modal.isAlive()) { return; }
        var box = $('#hsTrendBox', modal.body);
        if (!box) { return; }
        if (trend.ok && trend.data.length) {
          var last = trend.data[trend.data.length - 1] || {};
          box.innerHTML =
            '<div class="mini-stats" style="margin-bottom:8px">' +
              '<span>最新：<b style="color:' + scoreColor(last.hiScore) + '">' + esc(num1(last.hiScore)) + '</b></span>' +
              '<span>样本数：<b>' + trend.data.length + '</b></span>' +
              '<span>最新时间：<b>' + esc(shortTime(last.calcTime)) + '</b></span>' +
            '</div>' +
            '<canvas class="trend" id="hsTrend"></canvas>';
          mountChart($('#hsTrend', box), function (ctx, w, h) {
            drawTrendChart(ctx, w, h, trend.data);
          });
        } else {
          box.innerHTML = '<div class="empty">' +
            (trend.ok ? '暂无健康趋势数据' : '趋势加载失败：' + esc(trend.error)) + '</div>';
        }
      });
    });
  }

  /** 健康评分弹窗主体 HTML */
  function healthScoreHtml(device, calc) {
    var info = calc.deviceInfo || {};
    function pick(a, b) { return !isNil(a) ? a : b; }

    var kv = [
      ['设备名称', pick(info.deviceName, device.deviceName)],
      ['设备编码', pick(info.deviceCode, device.deviceCode)],
      ['设备型号', pick(info.deviceModel, device.deviceModel)],
      ['使用部门', pick(info.deptName, device.deptName)],
      ['生命周期阶段', pick(info.lifecycleStageName, device.lifecycleStageName)]
    ];
    // 2 行 × 4 列：最后一项跨满整行，保证带边框网格不留空洞
    var kvHtml = kv.map(function (item, i) {
      var full = (i === kv.length - 1 && kv.length % 4 !== 0) ? ' kv-full' : '';
      return '<div class="kv-cell' + full + '">' +
        '<div class="kv-key">' + esc(item[0]) + '</div>' +
        '<div class="kv-val">' + esc(textOf(item[1])) + '</div></div>';
    }).join('');

    var score = Number(calc.hiScore);
    var dims = arr(calc.subScores);
    var factors = arr(calc.topFactors);

    // 维度得分 / 权重列表（#3：点击行展开原始依据）
    var dimHtml = dims.length ? dims.map(function (d, di) {
      d = d || {};
      var s = Number(d.score);
      var w = clamp(isFinite(s) ? s : 0, 0, 100);
      var wTxt = isNil(d.weight) ? DASH : (Number(d.weight) * 100).toFixed(0) + '%';
      var name = isNil(d.name) ? textOf(d.key) : d.name;
      var detail = isNil(d.detail) ? '' : String(d.detail);
      return '<div class="dim-block">' +
        '<div class="dim-row" data-dim="' + di + '" title="点击展开原始依据">' +
          '<span class="dim-name"><i class="dim-caret">\u25b8</i>' + esc(name) + '</span>' +
          '<span class="dim-bar"><i style="width:' + w + '%;background:' + scoreColor(s) + '"></i></span>' +
          '<span class="dim-score">' + esc(num1(d.score)) + '</span>' +
          '<span class="dim-weight">' + esc(wTxt) + '</span>' +
        '</div>' +
        '<div class="dim-detail">' +
          (detail ? esc(detail) : '该维度无附加说明（后端未返回 detail）') +
        '</div>' +
      '</div>';
    }).join('') : '<div class="empty">无维度数据</div>';

    // 主要扣分项
    var factorHtml = factors.length ? factors.map(function (f) {
      f = f || {};
      return '<div class="factor">' +
        '<div class="factor-head">' +
          '<span class="factor-name">' + esc(textOf(f.name)) + '</span>' +
          '<span class="factor-contrib">贡献 ' + esc(num1(f.contribution)) + '</span>' +
        '</div>' +
        (isNil(f.suggestion) ? '' : '<div class="factor-sug">建议：' + esc(f.suggestion) + '</div>') +
      '</div>';
    }).join('') : '<div class="empty">无扣分项</div>';

    // #3 配套：分数背后的样本量（口径可解释）
    var counts = calc.dataCounts || {};
    function countCell(label, v) {
      return '<div class="kv-cell"><div class="kv-key">' + esc(label) + '</div>' +
        '<div class="kv-val">' + esc(v) + '</div></div>';
    }
    var countsHtml = '<div class="kv-grid">' +
      countCell('运行记录', isNil(counts.runLogs) ? DASH : counts.runLogs + ' 条') +
      countCell('维保记录', isNil(counts.maintenances) ? DASH : counts.maintenances + ' 条') +
      countCell('故障记录', isNil(counts.faults) ? DASH : counts.faults + ' 条') +
      countCell('评估窗口', isNil(counts.windowDays) ? DASH : counts.windowDays + ' 天') +
      '</div>';

    var levelName = isNil(calc.healthLevelName)
      ? '等级 ' + textOf(calc.healthLevel) : calc.healthLevelName;
    var methodName = METHOD_NAMES[calc.method] || textOf(calc.method);
    var stageName = STAGE_NAMES[calc.degradationStage] || textOf(calc.degradationStage);

    return '<div class="kv-grid">' + kvHtml + '</div>' +

      '<div class="grid-2">' +
        '<section class="panel">' +
          '<div class="panel-title">健康指数仪表盘</div>' +
          '<div class="gauge-flex">' +
            '<div class="gauge-canvas-wrap"><canvas class="gauge" id="hsGauge"></canvas></div>' +
            '<div class="gauge-info">' +
              '<div class="score-big" style="color:' + scoreColor(score) + '">' +
                esc(num1(calc.hiScore)) + '<span class="score-unit">分</span></div>' +
              '<div><span class="tag ' + scoreTagClass(score) + '">' + esc(textOf(levelName)) + '</span>' +
                ' <span class="tag tag-gray">' + esc(stageName) + '</span></div>' +
              '<div class="meta-list">' +
                '<div><span>计算时间</span><b>' + esc(textOf(calc.calcTime)) + '</b></div>' +
                '<div><span>评估方法</span><b>' + esc(methodName) + '</b></div>' +
                '<div><span>模型版本</span><b>' + esc(textOf(calc.modelVersion)) + '</b></div>' +
                '<div><span>评估窗口</span><b>' + esc(isNil(calc.windowDays) ? DASH : calc.windowDays + ' 天') + '</b></div>' +
                '<div><span>单调性</span><b>' + esc(numSmart(calc.monotonicity)) + '</b></div>' +
                '<div><span>趋势性</span><b>' + esc(numSmart(calc.trendability)) + '</b></div>' +
                '<div><span>鲁棒性</span><b>' + esc(numSmart(calc.robustness)) + '</b></div>' +
              '</div>' +
            '</div>' +
          '</div>' +
        '</section>' +

        '<section class="panel">' +
          '<div class="panel-title">维度雷达图' +
            '<span class="panel-title-extra">得分 / 权重 · 点击行看依据</span></div>' +
          '<canvas class="radar" id="hsRadar"></canvas>' +
          '<div class="dim-list">' + dimHtml + '</div>' +
        '</section>' +
      '</div>' +

      '<div class="grid-2">' +
        '<section class="panel">' +
          '<div class="panel-title">主要扣分项</div>' +
          '<div class="factor-list">' + factorHtml + '</div>' +
        '</section>' +
        '<section class="panel">' +
          '<div class="panel-title">健康趋势</div>' +
          '<div id="hsTrendBox"><div class="loading" style="padding:24px 0">' +
            '<div class="spinner"></div><div>正在加载趋势…</div></div></div>' +
        '</section>' +
      '</div>' +

      '<div class="grid-2">' +
        '<section class="panel">' +
          '<div class="panel-title">相关告警' +
            '<span class="panel-title-extra">该设备最近告警</span></div>' +
          '<div id="hsAlarmBox"><div class="loading" style="padding:18px 0">' +
            '<div class="spinner"></div><div>正在加载告警…</div></div></div>' +
        '</section>' +
        '<section class="panel">' +
          '<div class="panel-title">数据口径与样本量' +
            '<span class="panel-title-extra">当前数据集全量记录（窗口外也计入）</span></div>' +
          '<div id="hsCountsBox">' + countsHtml + '</div>' +
        '</section>' +
      '</div>' +

      '<section class="panel">' +
        '<div class="panel-title">参数级偏离度热图' +
          '<span class="panel-title-extra">红=偏高 · 蓝=偏低 · 越深越异常</span></div>' +
        '<div id="hsDevBox"><div class="loading" style="padding:18px 0">' +
          '<div class="spinner"></div><div>正在加载参数级诊断…</div></div></div>' +
      '</section>';
  }

  /**
   * 参数级诊断面板：偏离度热图 + FPT/阶段说明 + 偏离最大的参数。
   * 设计原则：任何失败都只落在本面板（不影响分数、雷达、趋势）。
   */
  function loadDeviationPanels(deviceId, modal) {
    var box = $('#hsDevBox', modal.body);
    if (!box) { return; }

    api.healthDeviations(deviceId).then(function (dev) {
      if (!modal.isAlive() || !box.isConnected) { return; }
      if (!dev || !arr(dev.z).length || !arr(dev.params).length) {
        box.innerHTML = '<div class="empty">算法服务未返回参数级数据</div>';
        return;
      }
      box.innerHTML = deviationHtml(dev);
      mountChart($('#hsDeviation', box), function (ctx, w, h) {
        drawDeviationHeatmap(ctx, w, h, dev);
      });
    }, function (e) {
      if (!modal.isAlive()) { return; }
      box.innerHTML = '<div class="empty">参数级诊断不可用：' +
        esc(e && e.message ? e.message : String(e)) + '</div>';
    });

    api.healthDegradation(deviceId).then(function (g) {
      if (!modal.isAlive()) { return; }
      var el = $('#hsFpt', modal.body);
      if (el) { el.innerHTML = fptHtml(g); }
    }, function () { /* 可选增强，失败静默 */ });
  }

  /** 热图面板主体 HTML */
  function deviationHtml(dev) {
    var params = arr(dev.params);
    var offenders = arr(dev.topOffenders);
    var vmax = Math.max(2, Math.min(8, Number(dev.maxAbsZ) * 0.85 || 4));
    var colorOf = (window.PHMDraw && window.PHMDraw.zColor)
      ? window.PHMDraw.zColor
      : function () { return '#3b82f6'; };

    var stat = '<div class="mini-stats" style="margin-bottom:8px">' +
      '<span>参数 <b>' + params.length + '</b> 个</span>' +
      '<span>样本 <b>' + esc(textOf(dev.sampleCount)) + '</b></span>' +
      '<span>基线 <b>' + esc(textOf(dev.baselineRows)) + '</b> 行</span>' +
      '<span>归一化 <b>' + (dev.scaleType === 'mad' ? '稳健 MAD' : '标准差') + '</b></span>' +
      (isNil(dev.familyName) ? '' : '<span>设备族 <b>' + esc(dev.familyName) + '</b></span>') +
      '</div>';

    var top = offenders.length ? offenders.map(function (o) {
      o = o || {};
      var z = Number(o.currentZ);
      var w = clamp(Math.abs(z) / vmax * 100, 4, 100);
      return '<div class="dev-top">' +
        '<span class="dev-top-name" title="' + esc(textOf(o.name) || textOf(o.code)) + '">' +
          esc(textOf(o.name) || textOf(o.code)) + '</span>' +
        '<span class="dev-top-bar"><i style="width:' + w + '%;background:' +
          colorOf(z, vmax) + '"></i></span>' +
        '<span class="dev-top-val">z=' + esc(numSmart(z)) + ' · ' +
          (z >= 0 ? '偏高' : '偏低') + '</span>' +
      '</div>';
    }).join('') : '<div class="empty">无明显偏离参数</div>';

    return stat +
      '<canvas class="deviation" id="hsDeviation"></canvas>' +
      '<div class="dev-note" id="hsFpt">正在读取退化阶段…</div>' +
      '<div class="dev-title">当前偏离最大的参数</div>' + top;
  }

  /** FPT / 阶段一行说明 */
  function fptHtml(g) {
    if (!g || !g.fpt) { return '退化阶段：接口未返回'; }
    var f = g.fpt, s = g.stages || {};
    if (!f.confirmed) {
      return '退化起点：未检出（连续 ' + esc(textOf(f.consecutive)) + ' 点越界未出现）' +
        ' · 告警阈值 ' + esc(numSmart(g.alarmThreshold));
    }
    var boundaries = arr(s.boundaries);
    return '退化起点 FPT ≈ 第 <b>' + esc(textOf(f.fptIndex)) + '</b> 步' +
      ' · 告警阈值 <b>' + esc(numSmart(g.alarmThreshold)) + '</b>' +
      ' · 当前阶段 <b>' + esc(textOf(s.currentStageName)) + '</b>' +
      ' · 阶段边界 <b>' + esc(boundaries.length ? boundaries.join(' / ') : '—') + '</b>';
  }

  /** 热图绘制（真正逻辑在 demo/deviation.js，可被 Node 单测覆盖） */
  function drawDeviationHeatmap(ctx, w, h, dev) {
    if (!window.PHMDraw || !window.PHMDraw.deviationHeatmap) { return; }
    window.PHMDraw.deviationHeatmap(ctx, w, h, dev, { maxRows: 14 });
  }

  // ------------------------------ 3.2 寿命预测 ------------------------------
  function renderRulView(root) {
    root.innerHTML =
      '<section class="panel">' +
        '<div class="toolbar">' +
          '<div class="field"><span class="field-label">设备</span>' +
            '<select class="select" id="rulDevice"><option value="">加载设备中…</option></select></div>' +
          '<button class="btn btn-primary" id="rulBtn" disabled>预测</button>' +
          '<span class="view-hint">POST api/v1/rul/predict（非线性 Wiener 退化模型）</span>' +
        '</div>' +
      '</section>' +
      '<section class="panel" id="rulResult"><div class="empty">请选择设备后点击「预测」</div></section>';

    var sel = $('#rulDevice', root);
    var btn = $('#rulBtn', root);
    var result = $('#rulResult', root);

    loadDevices().then(function (list) {
      if (!list.length) {
        sel.innerHTML = '<option value="">暂无设备</option>';
        return;
      }
      sel.innerHTML = list.map(function (d) {
        return '<option value="' + esc(d.deviceId) + '">' +
          esc(textOf(d.deviceName)) + '（' + esc(textOf(d.deviceCode)) + '）</option>';
      }).join('');
      btn.disabled = false;
    }).catch(function (e) {
      sel.innerHTML = '<option value="">设备加载失败</option>';
      result.innerHTML = errorBannerHtml('设备列表加载失败', e && e.message ? e.message : String(e));
    });

    btn.addEventListener('click', function () {
      var id = sel.value;
      if (!id) { toast('请先选择设备', 'error'); return; }
      btn.disabled = true;
      result.innerHTML = '<div class="loading"><div class="spinner"></div><div>正在执行寿命预测…</div></div>';

      api.rulPredict(id).then(function (res) {
        if (!res || res.error) {
          result.innerHTML = errorBannerHtml('预测失败',
            (res && res.error) ? res.error : '接口未返回有效结果');
          return;
        }
        result.innerHTML = rulResultHtml(res);
        mountChart($('#rulChart', result), function (ctx, w, h) {
          drawRulChart(ctx, w, h, res.curve, res.rulUnit);
        });
        loadRulExtras(id, result);
      }).catch(function (e) {
        result.innerHTML = errorBannerHtml('寿命预测请求失败', e && e.message ? e.message : String(e),
          null);
      }).then(function () {
        btn.disabled = false;
      });
    });
  }

  function rulResultHtml(res) {
    var unit = res.rulUnit === 'HOUR' ? '小时' : (res.rulUnit === 'CYCLE' ? '次' : '天');
    var curve = res.curve || {};
    var params = res.params || {};
    var metrics = res.metrics || {};

    var kpis = [
      { label: 'RUL 点估计', value: num1(res.rulValue), unit: unit },
      { label: 'RUL 中位数', value: num1(res.rulMedian), unit: unit },
      {
        label: (isNil(res.confidence) ? '90%' : (Number(res.confidence) * 100).toFixed(0) + '%') + ' 置信区间',
        value: num1(res.rulLower) + ' ~ ' + num1(res.rulUpper), unit: ''
      },
      {
        label: '预警等级',
        value: '<span class="tag ' + tagClass(res.warningLevel, res.warningLevelName) + '">' +
          esc(textOf(res.warningLevelName)) + '</span>', unit: '', raw: true
      },
      { label: '健康指数', value: num1(res.healthIndex), unit: '分' },
      { label: '失效阈值', value: numSmart(res.failureThreshold), unit: '' },
      { label: '退化模型', value: RUL_MODEL_NAMES[res.degradationModel] || textOf(res.degradationModel), unit: '' },
      { label: '模型编码', value: textOf(res.modelCode), unit: '' }
    ];

    var kpiHtml = kpis.map(function (k) {
      var v = k.raw ? k.value : esc(k.value);
      return '<div class="kpi"><div class="kpi-label">' + esc(k.label) + '</div>' +
        '<div class="kpi-value">' + v + (k.unit ? '<span class="kpi-unit">' + esc(k.unit) + '</span>' : '') +
        '</div></div>';
    }).join('');

    var paramKeys = Object.keys(params);
    var paramHtml = paramKeys.length ? paramKeys.map(function (k) {
      return '<span class="param-chip">' + esc(k) + ' = <b>' + esc(numSmart(params[k])) + '</b></span>';
    }).join('') : '<span class="view-hint">无模型参数</span>';

    var metricHtml = [
      ['RMSE', numSmart(metrics.rmse)],
      ['MAE', numSmart(metrics.mae)],
      ['Score', numSmart(metrics.score)],
      ['PICP', numSmart(metrics.picp)]
    ].map(function (m) {
      return '<div class="metric-cell"><div class="k">' + esc(m[0]) + '</div>' +
        '<div class="v">' + esc(m[1]) + '</div></div>';
    }).join('');

    var hasCurve = arr(curve.historyX).length || arr(curve.predictX).length;

    return '<div class="kpi-grid">' + kpiHtml + '</div>' +

      '<div class="panel" style="margin-top:14px">' +
        '<div class="panel-title">退化轨迹与剩余寿命预测' +
          '<span class="panel-title-extra">阈值 ' + esc(numSmart(curve.threshold)) + '</span></div>' +
        (hasCurve
          ? '<canvas class="rul" id="rulChart"></canvas>'
          : '<div class="empty">接口未返回 curve 退化轨迹数据</div>') +
      '</div>' +

      '<div class="panel" id="rulExtraBox">' +
        '<div class="panel-title">退化阶段与首次预测时刻（FPT）' +
          '<span class="panel-title-extra">GET api/v1/health/degradation</span></div>' +
        '<div class="loading" style="padding:18px 0"><div class="spinner"></div>' +
          '<div>正在加载退化阶段…</div></div>' +
      '</div>' +

      '<div class="panel">' +
        '<div class="panel-title">模型参数</div>' +
        '<div class="param-wrap">' + paramHtml + '</div>' +
      '</div>' +

      '<div class="panel">' +
        '<div class="panel-title">预测精度指标</div>' +
        '<div class="metrics-row">' + metricHtml + '</div>' +
      '</div>' +

      (isNil(res.suggestion) ? '' :
        '<div class="panel"><div class="panel-title">处置建议</div>' +
        '<div class="suggest-text">' + esc(res.suggestion) + '</div></div>');
  }


  // ------------------- 3.1.3 维度依据展开（#3）-------------------
  function bindDimDetails(modal) {
    if (!modal || !modal.body) { return; }
    modal.body.addEventListener('click', function (e) {
      var row = e.target && e.target.closest ? e.target.closest('.dim-row') : null;
      if (!row) { return; }
      var block = row.parentNode;
      if (block && block.classList) { block.classList.toggle('open'); }
    });
  }

  // ------------------- 3.1.4 相关告警面板（#6）-------------------
  function fillAlarmPanel(deviceId, modal) {
    var box = $('#hsAlarmBox', modal.body);
    if (!box) { return; }
    api.alarmList(deviceId).then(function (res) {
      if (!modal.isAlive() || !box.isConnected) { return; }
      var list = unwrapList(res);
      if (!list.length) { box.innerHTML = '<div class="empty">该设备暂无告警</div>'; return; }
      box.innerHTML = '<div class="mini-list">' + list.slice(0, 5).map(function (a) {
        a = a || {};
        var tm = isNil(a.triggerTime) ? (isNil(a.alarmTime) ? a.createTime : a.alarmTime) : a.triggerTime;
        return '<div class="mini-item">' +
          '<b>' + esc(textOf(isNil(a.levelName) ? a.level : a.levelName)) + '</b> · ' +
          esc(textOf(isNil(a.alarmTypeName) ? a.alarmType : a.alarmTypeName)) + ' · ' +
          esc(shortTime(tm)) + '<br>' + esc(textOf(a.message)) +
          '<div class="view-hint" style="margin-top:4px">触发值 ' + esc(numSmart(a.metricValue)) +
          ' / 阈值 ' + esc(numSmart(a.threshold)) + '</div>' +
        '</div>';
      }).join('') + '</div>' + (list.length > 5
        ? '<div class="view-hint" style="margin-top:6px">仅显示最近 5 条，共 ' + list.length + ' 条</div>' : '');
    }, function (e) {
      if (!modal.isAlive() || !box.isConnected) { return; }
      box.innerHTML = '<div class="empty">告警加载失败：' +
        esc(e && e.message ? e.message : String(e)) + '</div>';
    });
  }

  // ------------------- 3.1.5 导出评分报告 PNG（#8）-------------------
  function hexA(hex, alpha) {
    var m = /^#([0-9a-f]{6})$/i.exec(String(hex || ''));
    if (!m) { return 'rgba(59,130,246,' + alpha + ')'; }
    var v = parseInt(m[1], 16);
    return 'rgba(' + ((v >> 16) & 255) + ',' + ((v >> 8) & 255) + ',' + (v & 255) + ',' + alpha + ')';
  }

  function exportScoreReportPng(device, calc, windowDays) {
    var wd = parseInt(windowDays, 10) || calc && calc.windowDays || 180;
    toast('正在生成评分报告…');
    return api.healthTrend(device.deviceId, wd).then(function (res) {
      drawReportPng(device, calc, unwrapList(res), wd);
    }, function () {
      drawReportPng(device, calc, [], wd);
    });
  }

  function drawReportPng(device, calc, trend, wd) {
    try {
      var W = 1000, H = 1400;
      var cv = document.createElement('canvas');
      cv.width = W; cv.height = H;
      var ctx = cv.getContext('2d');
      ctx.fillStyle = '#0b0e14'; ctx.fillRect(0, 0, W, H);
      ctx.textBaseline = 'alphabetic';
      ctx.fillStyle = '#e5e7eb'; ctx.font = f(24, '700');
      ctx.fillText('设备健康评分报告', 40, 58);
      ctx.font = f(13); ctx.fillStyle = '#9ca3af';
      ctx.fillText('设备：' + textOf(device.deviceName) + '（' + textOf(device.deviceCode) + '）', 40, 88);
      ctx.fillText('评估窗口：' + wd + ' 天 · 生成时间：' + new Date().toLocaleString('zh-CN'), 40, 110);
      ctx.font = f(60, '700'); ctx.fillStyle = scoreColor(calc.hiScore);
      ctx.fillText(num1(calc.hiScore), 40, 200);
      ctx.font = f(14); ctx.fillStyle = '#9ca3af';
      ctx.fillText('分 · ' + textOf(calc.healthLevelName) + ' · ' +
        (STAGE_NAMES[calc.degradationStage] || textOf(calc.degradationStage)), 40, 226);
      ctx.save(); ctx.translate(30, 250);
      drawRadar(ctx, 380, 300, calc.subScores);
      ctx.restore();
      var dims = arr(calc.subScores);
      ctx.font = f(14, '600'); ctx.fillStyle = '#e5e7eb';
      ctx.fillText('维度得分（权重）', 460, 280);
      ctx.font = f(12);
      dims.forEach(function (d, i) {
        d = d || {};
        var y = 306 + i * 26;
        ctx.fillStyle = '#9ca3af';
        ctx.fillText(String(textOf(d.name || d.key)), 460, y);
        ctx.fillStyle = scoreColor(d.score);
        ctx.fillText(num1(d.score), 700, y);
        ctx.fillStyle = '#5b667a';
        ctx.fillText(isNil(d.weight) ? DASH : (Number(d.weight) * 100).toFixed(0) + '%', 760, y);
      });
      var factors = arr(calc.topFactors);
      var fy = 300 + dims.length * 26 + 40;
      ctx.font = f(14, '600'); ctx.fillStyle = '#e5e7eb';
      ctx.fillText('主要扣分项', 460, fy);
      ctx.font = f(12);
      factors.forEach(function (fc, i) {
        fc = fc || {};
        ctx.fillStyle = '#9ca3af';
        ctx.fillText('· ' + String(textOf(fc.name)) + '  贡献 ' + num1(fc.contribution), 460, fy + 24 + i * 22);
      });
      var trendY = Math.max(900, fy + 24 + factors.length * 22 + 40);
      ctx.font = f(14, '600'); ctx.fillStyle = '#e5e7eb';
      ctx.fillText('健康趋势', 40, trendY - 16);
      ctx.save(); ctx.translate(30, trendY);
      drawTrendChart(ctx, W - 60, 300, trend);
      ctx.restore();
      ctx.font = f(11); ctx.fillStyle = '#5b667a';
      ctx.fillText('数据来源：内置仿真数据集（非真实设备采集），仅用于功能演示。', 40, H - 24);
      var a = document.createElement('a');
      a.download = '健康评分报告_' + textOf(device.deviceCode) + '.png';
      a.href = cv.toDataURL('image/png');
      document.body.appendChild(a);
      a.click();
      document.body.removeChild(a);
      toast('评分报告已导出');
    } catch (e) {
      toast('报告导出失败：' + (e && e.message ? e.message : String(e)));
    }
  }

  // ------------------- 3.1.6 多序列图表（#5 对比视图）-------------------
  function drawMultiRadar(ctx, w, h, series) {
    var list = arr(series).filter(function (s) { return s && arr(s.dims).length >= 3; });
    if (!list.length) { drawEmpty(ctx, w, h, '维度数据不足'); return; }
    var labels = arr(list[0].dims).map(function (d) {
      return String(isNil(d.name) ? (isNil(d.key) ? '-' : d.key) : d.name);
    });
    var n = labels.length, cx = w / 2, cy = h / 2 - 6;
    var LINE_H = 15, OUT = 10;
    ctx.save(); ctx.font = f(11);
    var maxNameW = 0;
    labels.forEach(function (s) { maxNameW = Math.max(maxNameW, ctx.measureText(s).width); });
    ctx.restore();
    var R = Math.max(14, Math.min(w / 2 - (OUT + maxNameW + 8), h / 2 - (OUT + LINE_H + 8)));
    function ang(i) { return -Math.PI / 2 + i * 2 * Math.PI / n; }
    ctx.save();
    for (var ring = 1; ring <= 4; ring++) {
      ctx.beginPath(); ctx.strokeStyle = COLORS.axis;
      for (var i = 0; i < n; i++) {
        var rr = R * ring / 4, a = ang(i);
        var px = cx + Math.cos(a) * rr, py = cy + Math.sin(a) * rr;
        if (i === 0) { ctx.moveTo(px, py); } else { ctx.lineTo(px, py); }
      }
      ctx.closePath(); ctx.stroke();
    }
    ctx.strokeStyle = COLORS.grid;
    for (var j = 0; j < n; j++) {
      var aj = ang(j);
      ctx.beginPath(); ctx.moveTo(cx, cy);
      ctx.lineTo(cx + Math.cos(aj) * R, cy + Math.sin(aj) * R); ctx.stroke();
    }
    list.forEach(function (s) {
      var map = {};
      arr(s.dims).forEach(function (d) {
        map[String(isNil(d.name) ? d.key : d.name)] = Number(d.score);
      });
      ctx.beginPath();
      for (var k = 0; k < n; k++) {
        var a2 = ang(k);
        var sc = map[labels[k]];
        var r = R * clamp(isFinite(sc) ? sc : 0, 0, 100) / 100;
        var x = cx + Math.cos(a2) * r, y = cy + Math.sin(a2) * r;
        if (k === 0) { ctx.moveTo(x, y); } else { ctx.lineTo(x, y); }
      }
      ctx.closePath();
      ctx.fillStyle = hexA(s.color || COLORS.primary, 0.12); ctx.fill();
      ctx.strokeStyle = s.color || COLORS.primary; ctx.lineWidth = 1.8; ctx.stroke();
    });
    ctx.textBaseline = 'middle';
    labels.forEach(function (name, q) {
      var a3 = ang(q), ux = Math.cos(a3), uy = Math.sin(a3);
      var align = Math.abs(ux) < 0.25 ? 'center' : (ux > 0 ? 'left' : 'right');
      var bx = cx + ux * (R + OUT), by = cy + uy * (R + OUT);
      if (align === 'left') { bx = Math.min(bx, w - maxNameW - 6); }
      else if (align === 'right') { bx = Math.max(bx, maxNameW + 6); }
      ctx.textAlign = align; ctx.font = f(11); ctx.fillStyle = COLORS.text2;
      ctx.fillText(name, bx, clamp(by, 12, h - 14));
    });
    ctx.restore();
  }

  function drawMultiTrend(ctx, w, h, series) {
    var list = arr(series).filter(function (s) { return s && arr(s.points).length; });
    if (!list.length) { drawEmpty(ctx, w, h, '暂无趋势数据'); return; }
    var box = { x: 46, y: 18, w: Math.max(20, w - 64), h: Math.max(20, h - 52) };
    ctx.save();
    for (var g = 0; g <= 4; g++) {
      var y = box.y + box.h * (1 - g / 4);
      ctx.strokeStyle = COLORS.grid; ctx.lineWidth = 1;
      ctx.beginPath(); ctx.moveTo(box.x, y); ctx.lineTo(box.x + box.w, y); ctx.stroke();
      ctx.fillStyle = COLORS.text3; ctx.font = f(10);
      ctx.textAlign = 'right'; ctx.textBaseline = 'middle';
      ctx.fillText(String(g * 25), box.x - 6, y);
    }
    list.forEach(function (s) {
      var pts = arr(s.points);
      var stepX = pts.length > 1 ? box.w / (pts.length - 1) : 0;
      ctx.beginPath();
      pts.forEach(function (p, i) {
        var v = clamp(Number(p.hiScore), 0, 100);
        var x = box.x + stepX * i;
        var y = box.y + box.h * (1 - v / 100);
        if (i === 0) { ctx.moveTo(x, y); } else { ctx.lineTo(x, y); }
      });
      ctx.strokeStyle = s.color || COLORS.primary; ctx.lineWidth = 1.8; ctx.stroke();
    });
    var p0 = arr(list[0].points);
    var first = p0[0] || {}, last = p0[p0.length - 1] || {};
    ctx.fillStyle = COLORS.text3; ctx.font = f(10);
    ctx.textAlign = 'left'; ctx.textBaseline = 'alphabetic';
    ctx.fillText(shortDate(first.calcTime), box.x, box.y + box.h + 18);
    ctx.textAlign = 'right';
    ctx.fillText(shortDate(last.calcTime), box.x + box.w, box.y + box.h + 18);
    ctx.restore();
  }

  // ------------------- 3.1.7 设备对比视图（#5）-------------------
  function renderCompareView(root) {
    root.innerHTML =
      '<section class="panel">' +
        '<div class="toolbar">' +
          '<span class="field-label">选择 2–3 台设备</span>' +
          '<span class="cmp-devices" id="cmpList"><span class="view-hint">加载设备中…</span></span>' +
          '<button class="btn btn-primary" id="cmpBtn" disabled>开始对比</button>' +
          '<span class="view-hint">health-index/calculate + trend</span>' +
        '</div>' +
      '</section>' +
      '<section id="cmpResult"><div class="empty">勾选设备后点击「开始对比」</div></section>';

    var listBox = $('#cmpList', root);
    var btn = $('#cmpBtn', root);
    var result = $('#cmpResult', root);

    loadDevices().then(function (list) {
      if (!list.length) { listBox.innerHTML = '<span class="view-hint">暂无设备</span>'; return; }
      listBox.innerHTML = list.map(function (d) {
        return '<label class="cmp-dev"><input type="checkbox" value="' + esc(d.deviceId) + '">' +
          esc(textOf(d.deviceName)) + '</label>';
      }).join('');
      btn.disabled = false;
    }).catch(function (e) {
      listBox.innerHTML = '<span class="view-hint">设备加载失败：' +
        esc(e && e.message ? e.message : String(e)) + '</span>';
    });

    function nameOf(id) {
      var list = deviceCache || [];
      for (var i = 0; i < list.length; i++) {
        if (String(list[i].deviceId) === String(id)) {
          return list[i].deviceName || list[i].deviceCode || id;
        }
      }
      return '设备 ' + id;
    }

    btn.addEventListener('click', function () {
      var ids = $$('#cmpList input:checked', root).map(function (i) { return i.value; });
      if (ids.length < 2) { toast('请至少勾选 2 台设备'); return; }
      if (ids.length > 3) { toast('最多对比 3 台设备'); return; }
      btn.disabled = true;
      result.innerHTML = '<div class="loading"><div class="spinner"></div><div>正在对比…</div></div>';
      Promise.all(ids.map(function (id) {
        return Promise.all([
          api.calcHealthIndex(id).catch(function () { return null; }),
          api.healthTrend(id).catch(function () { return []; })
        ]).then(function (r) { return { id: id, calc: r[0], trend: unwrapList(r[1]) }; });
      })).then(function (rows) {
        var good = rows.filter(function (x) {
          return x.calc && !x.calc.error && isFinite(Number(x.calc.hiScore));
        });
        if (!good.length) {
          result.innerHTML = '<div class="empty">所选设备评分均不可用</div>';
          btn.disabled = false;
          return;
        }
        var colors = ['#3b82f6', '#22c55e', '#f59e0b'];
        var series = good.map(function (g, i) {
          return {
            id: g.id, label: nameOf(g.id), color: colors[i % colors.length],
            dims: arr(g.calc.subScores), points: arr(g.trend), calc: g.calc
          };
        });
        var legend = series.map(function (s) {
          return '<span><i style="background:' + s.color + '"></i>' + esc(s.label) + '</span>';
        }).join('');
        var rowsHtml = series.map(function (s) {
          var c = s.calc || {};
          return '<tr><td>' + esc(s.label) + '</td>' +
            '<td style="color:' + scoreColor(c.hiScore) + '">' + esc(num1(c.hiScore)) + '</td>' +
            '<td>' + esc(textOf(c.healthLevelName)) + '</td>' +
            '<td>' + esc(STAGE_NAMES[c.degradationStage] || textOf(c.degradationStage)) + '</td>' +
            '<td>' + esc(numSmart(c.monotonicity)) + ' / ' + esc(numSmart(c.trendability)) + '</td></tr>';
        }).join('');
        result.innerHTML =
          '<div class="cmp-legend">' + legend + '</div>' +
          '<div class="grid-2">' +
            '<section class="panel"><div class="panel-title">维度雷达对比</div>' +
              '<canvas class="radar" id="cmpRadar"></canvas></section>' +
            '<section class="panel"><div class="panel-title">健康趋势对比' +
              '<span class="panel-title-extra">逐月</span></div>' +
              '<canvas class="trend" id="cmpTrend"></canvas></section>' +
          '</div>' +
          '<section class="panel"><div class="panel-title">对比明细</div>' +
            '<div class="table-wrap"><table class="tbl cmp-table"><thead><tr>' +
              '<th>设备</th><th>健康指数</th><th>等级</th><th>退化阶段</th><th>单调性 / 趋势性</th>' +
            '</tr></thead><tbody>' + rowsHtml + '</tbody></table></div></section>';
        mountChart($('#cmpRadar', result), function (ctx, w, h) {
          drawMultiRadar(ctx, w, h, series);
        });
        mountChart($('#cmpTrend', result), function (ctx, w, h) {
          drawMultiTrend(ctx, w, h, series);
        });
        btn.disabled = false;
      }).catch(function (e) {
        result.innerHTML = errorBannerHtml('对比失败', e && e.message ? e.message : String(e));
        btn.disabled = false;
      });
    });
  }

  // ------------------- 3.1.8 RUL 页：退化阶段 + FPT + 健康趋势（#7）-------------------
  function loadRulExtras(deviceId, root) {
    var box = $('#rulExtraBox', root);
    if (!box) { return; }
    api.healthDegradation(deviceId).then(function (deg) {
      if (!box.isConnected) { return; }
      var fpt = (deg && deg.fpt) || {};
      var seg = (deg && deg.stages) || {};
      var bounds = arr(seg.boundaries);
      var names = arr(seg.stageNames);
      var stageNames = names.length ? names : ['稳定期', '退化期', '失效期'];
      var total = Math.max(1, arr(deg && deg.t).length);
      var fptIdx = isNil(fpt.fptIndex) ? null : Number(fpt.fptIndex);
      var edges = [0];
      if (bounds.length) {
        bounds.forEach(function (b) { edges.push(clamp(Number(b), 0, total)); });
      } else {
        for (var i = 1; i < stageNames.length; i++) { edges.push(total * i / stageNames.length); }
      }
      edges.push(total);
      var cols = ['#22c55e', '#f59e0b', '#ef4444', '#7c3aed'];
      var segHtml = '';
      for (var s = 0; s < stageNames.length; s++) {
        var from = edges[s] || 0, to = edges[s + 1] || total;
        var wpx = Math.max(0, to - from);
        if (wpx <= 0) { continue; }
        segHtml += '<div class="stage-seg" style="width:' + (wpx / total * 100).toFixed(1) +
          '%;background:' + cols[s % 4] + '" title="' + esc(stageNames[s]) + '：' +
          Math.round(from) + '–' + Math.round(to) + ' 采样点">' + esc(stageNames[s]) + '</div>';
      }
      box.innerHTML =
        '<div class="mini-stats">' +
          '<span>首次预测时刻 FPT：<b style="color:' + (fptIdx === null ? '#9ca3af' : '#f59e0b') + '">' +
            (fptIdx === null ? '未检测到' : '第 ' + fptIdx + ' 点') + '</b></span>' +
          '<span>当前阶段：<b>' + esc(textOf(seg.currentStageName)) + '</b></span>' +
          '<span>采样点：<b>' + total + '</b></span>' +
          (bounds.length ? '<span>阶段分界：<b>' + esc(bounds.join(' / ')) + '</b></span>' : '') +
        '</div>' +
        '<div class="stage-bar">' + (segHtml || '<div class="stage-seg" ' +
          'style="width:100%;background:#2b3444;color:#9ca3af">无阶段数据</div>') + '</div>' +
        '<div class="stage-legend">' + stageNames.map(function (nm, i) {
          return '<span><i style="background:' + cols[i % 4] + '"></i>' + esc(nm) + '</span>';
        }).join('') + '</div>' +
        '<div id="rulTrendBox" style="margin-top:10px"><div class="view-hint">正在加载健康趋势…</div></div>' +
        '<div class="view-hint" style="margin-top:6px">' + esc(textOf(deg && deg.note)) + '</div>';
      api.healthTrend(deviceId).then(function (res) {
        var pts = unwrapList(res);
        var tb = $('#rulTrendBox', box);
        if (!tb || !tb.isConnected) { return; }
        if (!pts.length) { tb.innerHTML = '<div class="empty">暂无健康趋势数据</div>'; return; }
        tb.innerHTML = '<canvas class="trend" id="rulTrend"></canvas>';
        mountChart($('#rulTrend', tb), function (ctx, w, h) { drawTrendChart(ctx, w, h, pts); });
      }, function () { /* 趋势失败不影响阶段信息 */ });
    }, function (e) {
      if (!box.isConnected) { return; }
      box.innerHTML = '<div class="empty">退化阶段加载失败：' +
        esc(e && e.message ? e.message : String(e)) + '</div>';
    });
  }

  // ------------------------------ 3.3 健康告警 ------------------------------
  function renderAlarmView(root) {
    root.innerHTML =
      '<section class="panel">' +
        '<div class="toolbar">' +
          '<div class="field"><span class="field-label">设备</span>' +
            '<select class="select" id="alarmDevice"><option value="">全部设备</option></select></div>' +
          '<button class="btn" id="alarmReload">刷新</button>' +
          '<span class="view-hint">GET api/v1/alarm/list?deviceId=</span>' +
        '</div>' +
      '</section>' +
      '<section class="panel pad-0" id="alarmPanel">' +
        '<div class="loading"><div class="spinner"></div><div>正在加载告警…</div></div>' +
      '</section>';

    var sel = $('#alarmDevice', root);
    var panel = $('#alarmPanel', root);

    // 设备下拉（失败不影响告警列表）
    loadDevices().then(function (list) {
      sel.innerHTML = '<option value="">全部设备</option>' + list.map(function (d) {
        return '<option value="' + esc(d.deviceId) + '">' + esc(textOf(d.deviceName)) + '</option>';
      }).join('');
    }).catch(function () { /* 忽略：仍可查询全部告警 */ });

    function load() {
      panel.innerHTML = '<div class="loading"><div class="spinner"></div><div>正在加载告警…</div></div>';
      api.alarmList(sel.value).then(function (res) {
        var list = unwrapList(res);
        if (!list.length) {
          panel.innerHTML = '<div class="empty">暂无告警数据</div>';
          return;
        }
        panel.innerHTML =
          '<div class="table-wrap"><table class="tbl"><thead><tr>' +
            '<th>时间</th><th>设备</th><th>类型</th><th>等级</th><th>内容</th>' +
            '<th>触发值</th><th>阈值</th><th>状态</th>' +
          '</tr></thead><tbody>' +
          list.map(function (a) {
            a = a || {};
            var t = isNil(a.triggerTime) ? (isNil(a.alarmTime) ? a.createTime : a.alarmTime) : a.triggerTime;
            return '<tr class="alarm-row" data-device-id="' + esc(textOf(a.deviceId)) + '"' +
              ' title="点击查看该设备健康评分">' +
              '<td>' + esc(textOf(t)) + '</td>' +
              '<td>' + esc(textOf(a.deviceName)) + '</td>' +
              '<td>' + esc(textOf(isNil(a.alarmTypeName) ? a.alarmType : a.alarmTypeName)) + '</td>' +
              '<td><span class="tag ' + tagClass(a.level, a.levelName) + '">' + esc(textOf(a.levelName)) + '</span></td>' +
              '<td title="' + esc(textOf(a.message)) + '">' + esc(textOf(a.message)) + '</td>' +
              '<td class="num">' + esc(numSmart(a.metricValue)) + '</td>' +
              '<td class="num">' + esc(numSmart(a.threshold)) + '</td>' +
              '<td><span class="tag ' + tagClass(a.status, a.statusName) + '">' + esc(textOf(a.statusName)) + '</span></td>' +
            '</tr>';
          }).join('') +
          '</tbody></table></div>' +
          '<div class="pager"><span class="pager-total">共 ' + list.length + ' 条</span></div>';
      }).catch(function (e) {
        panel.innerHTML = '<div class="pad-16">' +
          errorBannerHtml('告警列表加载失败', e && e.message ? e.message : String(e)) +
          '<div style="margin-top:12px"><button class="btn btn-primary" id="alarmRetry">重新加载</button></div></div>';
        var rb = $('#alarmRetry', panel);
        if (rb) { rb.addEventListener('click', load); }
      });
    }

    sel.addEventListener('change', load);
    $('#alarmReload', root).addEventListener('click', load);
    // #6 告警 → 评分联动：点击任意告警行打开该设备健康评分
    panel.addEventListener('click', function (e) {
      var tr = e.target && e.target.closest ? e.target.closest('tr[data-device-id]') : null;
      if (!tr) { return; }
      var devId = tr.getAttribute('data-device-id');
      if (isNil(devId)) { return; }
      loadDevices().then(function (list) {
        var dev = null;
        for (var i = 0; i < list.length; i++) {
          if (String(list[i].deviceId) === String(devId)) { dev = list[i]; break; }
        }
        if (dev) { openHealthScoreDialog(dev); }
        else { toast('未找到设备 ' + devId + ' 的台账信息'); }
      });
    });
    load();
  }

  // ------------------------------ 3.4 模型管理 ------------------------------
  function renderModelView(root) {
    root.innerHTML = '<section class="panel pad-0">' +
      '<div class="loading"><div class="spinner"></div><div>正在加载模型清单…</div></div></section>';

    function load() {
      api.modelList().then(function (res) {
        var list = unwrapList(res);
        if (!list.length) {
          root.innerHTML = '<section class="panel"><div class="empty">暂无模型数据</div></section>';
          return;
        }
        root.innerHTML =
          '<section class="panel pad-0">' +
            '<div class="panel-title" style="padding:14px 16px 0;margin-bottom:10px">已加载模型' +
              '<span class="panel-title-extra">GET api/v1/model/list · 共 ' + list.length + ' 条</span></div>' +
            '<div class="table-wrap"><table class="tbl"><thead><tr>' +
              '<th>模型编码</th><th>模型名称</th><th>算法类型</th><th>适用类别</th><th>数据集</th>' +
              '<th>版本</th><th>状态</th><th>RMSE</th><th>MAE</th><th>Score</th>' +
            '</tr></thead><tbody>' +
            list.map(function (m) {
              m = m || {};
              return '<tr>' +
                '<td>' + esc(textOf(m.modelCode)) + '</td>' +
                '<td>' + esc(textOf(m.modelName)) + '</td>' +
                '<td>' + esc(textOf(isNil(m.algorithmType) ? m.algorithm : m.algorithmType)) + '</td>' +
                '<td>' + esc(textOf(m.deviceCategory)) + '</td>' +
                '<td>' + esc(textOf(m.datasetCode)) + '</td>' +
                '<td><span class="tag tag-gray">' + esc(textOf(m.version)) + '</span></td>' +
                '<td><span class="tag ' + tagClass(m.status, m.statusName) + '">' + esc(textOf(m.statusName)) + '</span></td>' +
                '<td class="num">' + esc(numSmart(m.rmse)) + '</td>' +
                '<td class="num">' + esc(numSmart(m.mae)) + '</td>' +
                '<td class="num">' + esc(numSmart(m.score)) + '</td>' +
              '</tr>';
            }).join('') +
            '</tbody></table></div>' +
          '</section>';
      }).catch(function (e) {
        root.innerHTML = '';
        renderErrorBox(root, '模型清单加载失败', e && e.message ? e.message : String(e), load);
      });
    }

    load();
  }

  // ---------------------------- 3.5 可靠性分析 ----------------------------
  function renderReliabilityView(root) {
    root.innerHTML =
      '<section class="panel">' +
        '<div class="toolbar">' +
          '<div class="field"><span class="field-label">设备</span>' +
            '<select class="select" id="relDevice"><option value="">加载设备中…</option></select></div>' +
          '<button class="btn btn-primary" id="relBtn" disabled>分析</button>' +
          '<span class="view-hint">POST api/v1/reliability/weibull</span>' +
        '</div>' +
      '</section>' +
      '<section class="panel" id="relResult"><div class="empty">请选择设备后点击「分析」</div></section>';

    var sel = $('#relDevice', root);
    var btn = $('#relBtn', root);
    var result = $('#relResult', root);

    loadDevices().then(function (list) {
      if (!list.length) { sel.innerHTML = '<option value="">暂无设备</option>'; return; }
      sel.innerHTML = list.map(function (d) {
        return '<option value="' + esc(d.deviceId) + '">' +
          esc(textOf(d.deviceName)) + '（' + esc(textOf(d.deviceCode)) + '）</option>';
      }).join('');
      btn.disabled = false;
    }).catch(function (e) {
      sel.innerHTML = '<option value="">设备加载失败</option>';
      result.innerHTML = errorBannerHtml('设备列表加载失败', e && e.message ? e.message : String(e));
    });

    btn.addEventListener('click', function () {
      var id = sel.value;
      if (!id) { toast('请先选择设备', 'error'); return; }
      btn.disabled = true;
      result.innerHTML = '<div class="loading"><div class="spinner"></div><div>正在执行 Weibull 参数估计…</div></div>';

      api.weibull(id).then(function (res) {
        if (!res || res.error) {
          result.innerHTML = errorBannerHtml('可靠性分析失败', (res && res.error) ? res.error : '接口未返回有效结果');
          return;
        }
        result.innerHTML = reliabilityHtml(res);
        mountChart($('#relChart', result), function (ctx, w, h) {
          drawSurvivalChart(ctx, w, h, res.curveX, res.curveY, { b10: res.b10, b50: res.b50 });
        });
      }).catch(function (e) {
        result.innerHTML = errorBannerHtml('可靠性分析请求失败', e && e.message ? e.message : String(e));
      }).then(function () {
        btn.disabled = false;
      });
    });
  }

  function reliabilityHtml(res) {
    var beta = Number(res.beta);
    var early = isFinite(beta) && beta < 1;

    var kpis = [
      { label: '形状参数 β', value: numSmart(res.beta) },
      { label: '尺度参数 η', value: numSmart(res.eta) },
      { label: 'MTBF', value: numSmart(res.mtbf) },
      { label: 'B10 寿命', value: numSmart(res.b10) },
      { label: 'B50 寿命', value: numSmart(res.b50) },
      { label: '失效样本数', value: textOf(res.nFailures) },
      { label: '删失样本数', value: textOf(res.censored) }
    ];
    var kpiHtml = kpis.map(function (k) {
      return '<div class="kpi"><div class="kpi-label">' + esc(k.label) + '</div>' +
        '<div class="kpi-value">' + esc(k.value) + '</div></div>';
    }).join('');

    var hasCurve = arr(res.curveX).length >= 2 && arr(res.curveY).length >= 2;

    return '<div class="kpi-grid">' + kpiHtml + '</div>' +

      (early
        ? '<div class="banner banner-warn" style="margin-top:14px">' +
            '<span class="banner-icon">!</span><div><b>β &lt; 1 处于早期失效/随机失效期，' +
            '不具备耗损性退化特征，不建议做寿命预测</b>' +
            '<div class="banner-detail">当前 β = ' + esc(numSmart(res.beta)) +
            '，失效率随时间是递减或恒定的，说明失效由随机因素主导而非耗损累积。</div></div></div>'
        : '<div class="banner banner-info" style="margin-top:14px">' +
            '<span class="banner-icon">i</span><div>' +
            (isFinite(beta)
              ? 'β = ' + esc(numSmart(res.beta)) + '，&gt; 1 表明失效率随运行时间递增，存在耗损性退化特征，可开展寿命预测。'
              : '未获取到有效的形状参数 β。') +
          '</div></div>') +

      '<div class="panel" style="margin-top:14px">' +
        '<div class="panel-title">生存函数 R(t)' +
          '<span class="panel-title-extra">R(t)=exp(−(t/η)^β)</span></div>' +
        (hasCurve
          ? '<canvas class="survival" id="relChart"></canvas>'
          : '<div class="empty">接口未返回 curveX / curveY 曲线数据</div>') +
      '</div>' +

      (isNil(res.note) ? '' :
        '<div class="panel"><div class="panel-title">备注</div>' +
        '<div class="suggest-text">' + esc(res.note) + '</div></div>');
  }

  /* ======================================================================
   * 4. 路由与启动
   * ==================================================================== */

  var VIEWS = {
    '#/health': { title: '设备健康管理', sub: '健康管理 / 设备健康管理', render: renderHealthView },
    '#/compare': { title: '设备对比', sub: '健康管理 / 设备对比', render: renderCompareView },
    '#/rul': { title: '寿命预测', sub: '健康管理 / 寿命预测', render: renderRulView },
    '#/alarm': { title: '健康告警', sub: '健康管理 / 健康告警', render: renderAlarmView },
    '#/model': { title: '模型管理', sub: '健康管理 / 模型管理', render: renderModelView },
    '#/reliability': { title: '可靠性分析', sub: '健康管理 / 可靠性分析', render: renderReliabilityView }
  };

  function route() {
    var hash = location.hash || '';
    if (!VIEWS[hash]) {
      hash = '#/health';
      if (location.hash !== hash) { location.hash = hash; return; }  // 交给下一次 hashchange
    }

    closeModal();
    charts = [];

    $$('#nav .nav-item').forEach(function (a) {
      a.classList.toggle('active', a.getAttribute('data-route') === hash);
    });

    var view = VIEWS[hash];
    $('#pageTitle').textContent = view.title;
    $('#pageSub').textContent = view.sub;
    document.title = view.title + ' · 实验室中控系统';

    var root = $('#view');
    root.innerHTML = '';
    try {
      var p = view.render(root);
      if (p && typeof p.catch === 'function') {
        p.catch(function (e) {
          console.error('[view]', e);
          renderErrorBox(root, '页面加载失败', e && e.message ? e.message : String(e), route);
        });
      }
    } catch (e) {
      console.error('[view]', e);
      renderErrorBox(root, '页面渲染失败', e && e.message ? e.message : String(e), route);
    }
  }

  // ------------------------- 算法服务健康状态 -------------------------
  function refreshServiceStatus() {
    var badge = $('#serviceBadge');
    var txt = $('#serviceText');
    if (!badge || !txt) { return; }
    return api.health().then(function (h) {
      var status = h && h.status;
      var up = status === 'UP' || status === 'up' || status === 'OK' || status === 'ok' || status === true;
      if (up) {
        badge.className = 'svc svc-up';
        badge.title = '算法服务运行中';
        txt.textContent = '算法服务正常 · v' + textOf(h.version) + ' · 模型 ' + arr(h.models).length;
      } else {
        badge.className = 'svc svc-down';
        badge.title = '服务返回 status = ' + textOf(status);
        txt.textContent = '算法服务异常（' + textOf(status) + '）';
      }
    }).catch(function (e) {
      badge.className = 'svc svc-down';
      badge.title = (e && e.message) ? e.message : '请求失败';
      txt.textContent = '算法服务未连接';
    });
  }

  function boot() {
    var badge = $('#serviceBadge');
    if (badge) { badge.addEventListener('click', refreshServiceStatus); }
    // #1 顶部数据来源徽标：明确告知这是仿真演示数据
    var right = $('.topbar-right');
    if (right && !$('#srcBadge')) {
      var sb = document.createElement('div');
      sb.className = 'src-badge';
      sb.id = 'srcBadge';
      sb.title = '当前页面数据来自内置仿真数据集（非真实设备采集），仅用于功能演示';
      sb.innerHTML = '<span class="src-dot"></span><span>演示数据 · 仿真</span>' +
        '<span class="src-time" id="srcTime">' + new Date().toLocaleDateString('zh-CN') + '</span>';
      right.insertBefore(sb, right.firstChild);
    }
    refreshServiceStatus();
    setInterval(refreshServiceStatus, 30000);   // 30s 轮询

    window.addEventListener('hashchange', route);
    document.addEventListener('keydown', function (e) {
      if (e.key === 'Escape') { closeModal(); }
    });

    // 兜底：任何未捕获异常都给出可见提示，避免白屏
    window.addEventListener('error', function (ev) {
      if (ev && ev.message) { toast('页面脚本错误：' + ev.message, 'error'); }
    });
    window.addEventListener('unhandledrejection', function (ev) {
      var r = ev && ev.reason;
      toast('请求异常：' + (r && r.message ? r.message : String(r)), 'error');
    });

    route();
  }

  // 便于静态审查 / 调试 / 自检（不参与页面逻辑）
  window.PHM_DEMO = {
    api: api,
    charts: function () { return charts; },
    redraw: function () { charts.forEach(function (c) { c.run(); }); },
    refreshServiceStatus: refreshServiceStatus,
    internals: {
      // 纯函数
      num1: num1, numSmart: numSmart, numPct: numPct, tagClass: tagClass, scoreColor: scoreColor,
      calcTicks: calcTicks, extent: extent, unwrapList: unwrapList, esc: esc, shortDate: shortDate,
      // 绘图函数
      drawGauge: drawGauge, drawRadar: drawRadar, drawTrendChart: drawTrendChart,
      drawRulChart: drawRulChart, drawSurvivalChart: drawSurvivalChart,
      // HTML 生成函数
      healthScoreHtml: healthScoreHtml, rulResultHtml: rulResultHtml, reliabilityHtml: reliabilityHtml,
      drawMultiRadar: drawMultiRadar, drawMultiTrend: drawMultiTrend,
      bindDimDetails: bindDimDetails, fillAlarmPanel: fillAlarmPanel,
      exportScoreReportPng: exportScoreReportPng, loadRulExtras: loadRulExtras,
      // 视图与弹窗（自检时可传入假 DOM 根节点）
      renderHealthView: renderHealthView, openHealthScoreDialog: openHealthScoreDialog,
      openDeviceDetailDialog: openDeviceDetailDialog, closeModal: closeModal,
      renderRulView: renderRulView, renderAlarmView: renderAlarmView, renderCompareView: renderCompareView,
      renderModelView: renderModelView, renderReliabilityView: renderReliabilityView,
      request: request
    }
  };

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', boot);
  } else {
    boot();
  }
})();
