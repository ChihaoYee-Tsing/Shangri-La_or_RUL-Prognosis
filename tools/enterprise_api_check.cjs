// node tools/enterprise_api_check.cjs
const assert = require('node:assert/strict');
const http = require('node:http');
const { once } = require('node:events');
const { readFileSync } = require('node:fs');
const { join } = require('node:path');
const vm = require('node:vm');

const fixtures = {
  'device/page': { list: [{ id: '203' }], total: 21 },
  'device/simple-list': [{ id: 203 }],
  'device/get': { id: 204 },
  'health-index/calculate': { hiScore: 72, calcTime: [2026, 11, 8, 9, 5, 0] },
  'health-index/trend': [{ statDate: [2026, 11, 7], hiScore: 69 }],
  'rul/latest': null,
  'rul/predict': { rulValue: 20, rulUnit: 'MINUTE', percentiles: { p50: 21 },
    curve: { historyX: [0, 1], historyY: [2, 3] } },
  'alarm/page': { list: [{ triggerTime: '2026-11-08T09:10:00' }], total: 62 },
  'model/page': { list: [{ deviceCategory: 'fixture' }], total: 1 }
};

function loadBoardApi(origin, search = '') {
  const location = new URL(origin + '/' + search);
  const window = { addEventListener() {} };
  const context = vm.createContext({ location, window, URL, URLSearchParams, Intl,
    AbortController, setTimeout, clearTimeout, fetch: (url, options) => fetch(new URL(url, location), options),
    document: { readyState: 'loading', addEventListener() {} } });
  for (const file of ['enterprise.js', 'app.js']) {
    vm.runInContext(readFileSync(join(__dirname, '../dashboard', file), 'utf8'), context, { filename: file });
  }
  return window.PHM_DASHBOARD.api;
}

async function checkEnterpriseApi() {
  const local = loadBoardApi('http://127.0.0.1:9100').connection();
  assert.equal(local.origin, 'http://127.0.0.1:48080');
  assert.equal(local.tenant, '1');
  const deployed = loadBoardApi('https://phm.example.invalid').connection();
  assert.equal(deployed.origin, 'https://phm.example.invalid');
  assert.equal(deployed.tenant, '');
  const requests = [];
  let businessError = 0;
  const server = http.createServer(async (req, res) => {
    const url = new URL(req.url, 'http://127.0.0.1');
    const chunks = [];
    for await (const chunk of req) { chunks.push(chunk); }
    requests.push({ url, headers: req.headers, body: chunks.length ? JSON.parse(Buffer.concat(chunks)) : null });
    res.setHeader('Content-Type', 'application/json');
    const endpoint = url.pathname.replace(/^\/admin-api\/phm\//, '');
    res.end(JSON.stringify({ code: businessError || (Object.hasOwn(fixtures, endpoint) ? 0 : 404), data: fixtures[endpoint] }));
  });
  server.listen(0, '127.0.0.1');
  await once(server, 'listening');
  try {
    const origin = 'http://127.0.0.1:' + server.address().port;
    const api = loadBoardApi(origin);
    api.configure(origin, '8', 'test-token');
    assert.throws(() => api.configure('https://example.invalid', '8', 'test-token'), /当前站点/);
    const page = await api.devicePage(2, 10, 'a+b', 'EQ-1');
    assert.equal(page.list[0].deviceId, '203');
    assert.equal(page.total, 21);
    const first = requests.at(-1);
    assert.equal(first.url.searchParams.get('pageNo'), '2');
    assert.equal(first.url.searchParams.get('deviceName'), 'a+b');
    assert.equal(first.headers.authorization, 'Bearer test-token');
    assert.equal(first.headers['tenant-id'], '8');
    assert.equal((await api.devices())[0].deviceId, 203);
    assert.equal((await api.device('204')).deviceId, 204);
    assert.equal((await api.calcHealthIndex('203', null, 30)).calcTime, '2026-11-08 09:05:00');
    assert.deepEqual(requests.at(-1).body, { deviceId: '203', method: null, windowDays: 30, save: false });
    assert.equal((await api.healthTrend('203', 30))[0].calcTime, '2026-11-07');
    assert.match(requests.at(-1).url.searchParams.get('startTime'), /^\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}$/);
    assert.equal(await api.rulLatest('203'), null);
    const prediction = await api.rulPredict('203');
    assert.equal(prediction.rulMedian, 21);
    assert.equal(prediction.curve.historyY[1], 3);
    assert.equal(prediction.rulUnit, 'MINUTE');
    assert.equal(requests.at(-1).body.save, false);
    const alarms = await api.alarmList('203');
    assert.equal(alarms.list[0].triggerTime, '2026-11-08 09:10:00');
    assert.equal(alarms.total, 62);
    assert.equal((await api.modelList()).list[0].deviceCategory, 'fixture');
    businessError = 401;
    await assert.rejects(api.devices(), /会话未登录/);
    businessError = 403;
    await assert.rejects(api.devices(), /权限/);
    businessError = 404;
    await assert.rejects(api.devices(), { message: '在 ' + origin + ' 找不到 PHM 接口' });
    assert.equal(requests.some(request => request.url.pathname.startsWith('/api/v1/')), false);
    businessError = 0;
    assert.equal((await loadBoardApi(origin, '?mode=demo').devices())[0].deviceId, 203);
    assert.equal(requests.at(-1).url.pathname, '/admin-api/phm/device/simple-list');
    assert.equal(requests.at(-1).headers.authorization, undefined);
    console.log('PASS: enterprise API contract, credentials, enterprise-only routing');
  } finally {
    server.close();
  }
}

checkEnterpriseApi().catch(error => { console.error(error); process.exitCode = 1; });
