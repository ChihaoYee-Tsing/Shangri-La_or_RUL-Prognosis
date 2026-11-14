/* 企业看板使用现有 Yudao 管理接口与权限。凭证仅留在当前页面内存。 */
(function () {
  'use strict';

  var loopback = ['127.0.0.1', 'localhost', '[::1]'];
  var localPreview = location.protocol === 'http:' && loopback.includes(location.hostname) &&
    ['9100', '9119'].includes(location.port);
  var defaultOrigin = localPreview ? 'http://127.0.0.1:48080' : location.origin;
  var connection = { origin: defaultOrigin, tenant: localPreview ? '1' : '', token: '' };

  function configure(origin, tenant, token) {
    var url = new URL(origin || defaultOrigin);
    var local = loopback.includes(location.hostname) && loopback.includes(url.hostname);
    if (!['http:', 'https:'].includes(url.protocol) || url.username || url.password ||
        url.pathname !== '/' || url.search || url.hash || (url.origin !== location.origin && !local)) {
      throw new Error('请使用当前站点，或在本机看板中填写本机后端地址（仅协议、主机和端口）');
    }
    if (token && (location.protocol !== 'https:' || url.protocol !== 'https:') && !local) {
      throw new Error('请在 HTTPS 看板中使用访问令牌');
    }
    if (tenant && !/^\d+$/.test(tenant)) { throw new Error('租户编号应为数字'); }
    if (token && /\s/.test(token)) { throw new Error('请仅填写令牌内容，不含 Bearer 前缀或空格'); }
    connection = { origin: url.origin, tenant: tenant, token: token };
  }

  async function request(path, params, body) {
    var url = new URL('/admin-api/phm/' + path, connection.origin);
    Object.entries(params || {}).forEach(function (entry) {
      if (entry[1] !== undefined && entry[1] !== null && entry[1] !== '') {
        url.searchParams.set(entry[0], entry[1]);
      }
    });
    var headers = { Accept: 'application/json' };
    if (connection.tenant) { headers['tenant-id'] = connection.tenant; }
    if (connection.token) { headers.Authorization = 'Bearer ' + connection.token; }
    if (body) { headers['Content-Type'] = 'application/json'; }

    var abort = new AbortController();
    var timeout = setTimeout(function () { abort.abort(); }, body ? 60000 : 15000);
    try {
      var response = await fetch(url, {
        method: body ? 'POST' : 'GET', headers: headers, body: body ? JSON.stringify(body) : undefined,
        cache: 'no-store', credentials: 'same-origin', redirect: 'error', signal: abort.signal
      });
      var payload = await response.json().catch(function () { return null; });
      var code = payload && payload.code;
      if (response.status === 401 || code === 401) { throw new Error('企业会话未登录或已过期'); }
      if (response.status === 403 || code === 403) { throw new Error('当前账号没有该 PHM 操作权限'); }
      if (response.status === 404 || code === 404) {
        var hint = localPreview && url.origin === location.origin ? '。请在连接设置中改为 ' + defaultOrigin : '';
        throw new Error('在 ' + url.origin + ' 找不到 PHM 接口' + hint);
      }
      if (!response.ok || !payload || code !== 0) {
        throw new Error(payload && payload.msg || '企业接口响应异常（HTTP ' + response.status + '）');
      }
      return payload.data;
    } catch (error) {
      if (abort.signal.aborted) { throw new Error('企业接口请求超时'); }
      if (error instanceof TypeError) { throw new Error('无法连接企业后端，请检查网络、接口地址与登录网关'); }
      throw error;
    } finally {
      clearTimeout(timeout);
    }
  }

  function device(row) { return Object.assign({}, row, { deviceId: row.id }); }

  // Yudao 的 LocalDateTime 可能序列化为时间戳；同时支持标准日期文本。
  function dateText(value) {
    if (value == null) { return value; }
    if (typeof value === 'number' || /^\d{13}$/.test(value)) {
      return new Intl.DateTimeFormat('sv-SE', { dateStyle: 'short', timeStyle: 'medium' })
        .format(new Date(Number(value)));
    }
    if (Array.isArray(value)) {
      var parts = value.map(function (part) { return String(part).padStart(2, '0'); });
      return parts.slice(0, 3).join('-') + (parts.length > 3 ? ' ' + parts.slice(3, 6).join(':') : '');
    }
    return String(value).replace('T', ' ');
  }

  function normalizePrediction(row) {
    if (!row) { return null; }
    return Object.assign({}, row, {
      calcTime: dateText(row.calcTime),
      rulMedian: row.percentiles && row.percentiles.p50
    });
  }

  window.PHM_ENTERPRISE = {
    configure: configure,
    connection: function () { return { origin: connection.origin, tenant: connection.tenant }; },
    health: function () { return request('device/page', { pageNo: 1, pageSize: 1 }); },
    devices: async function () { return (await request('device/simple-list')).map(device); },
    device: async function (id) {
      var row = await request('device/get', { id: id });
      return row ? device(row) : null;
    },
    devicePage: async function (pageNo, pageSize, deviceName, deviceCode) {
      var data = await request('device/page', { pageNo: pageNo, pageSize: pageSize, deviceName: deviceName, deviceCode: deviceCode });
      return { list: data.list.map(device), total: data.total };
    },
    calcHealthIndex: async function (deviceId, method, windowDays) {
      var row = await request('health-index/calculate', null, { deviceId: deviceId, method: method, windowDays: windowDays, save: false });
      if (!row) { return null; }
      return Object.assign({}, row, { windowDays: windowDays, calcTime: dateText(row.calcTime),
        windowStart: dateText(row.windowStart), windowEnd: dateText(row.windowEnd) });
    },
    healthTrend: async function (deviceId, windowDays) {
      var start = new Date();
      start.setDate(start.getDate() - (windowDays || 180));
      var rows = await request('health-index/trend', { deviceId: deviceId, granularity: 'DAY', startTime: dateText(start.getTime()) });
      return rows.map(function (row) { return Object.assign({}, row, { calcTime: dateText(row.statDate) }); });
    },
    rulLatest: async function (deviceId) { return normalizePrediction(await request('rul/latest', { deviceId: deviceId })); },
    rulPredict: async function (deviceId) {
      return normalizePrediction(await request('rul/predict', null, { deviceId: deviceId, save: false }));
    },
    alarmList: async function (deviceId) {
      var data = await request('alarm/page', { pageNo: 1, pageSize: 50, deviceId: deviceId });
      return { total: data.total, list: data.list.map(function (row) {
        return Object.assign({}, row, { triggerTime: dateText(row.triggerTime) });
      }) };
    },
    modelList: function () { return request('model/page', { pageNo: 1, pageSize: 50 }); }
  };
})();
