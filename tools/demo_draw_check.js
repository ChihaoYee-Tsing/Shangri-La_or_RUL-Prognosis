/* ==========================================================================
 * demo/deviation.js 的单元测试（Node，无需浏览器）
 * --------------------------------------------------------------------------
 * 用"记录调用的假 canvas ctx"驱动真实绘制函数，能抓到：
 *   空数据/超小画布不抛异常、颜色映射正确、降采样列数正确、超行数被截断、
 *   无 NaN 颜色、返回统计值自洽。
 *
 * 用法： node tools/demo_draw_check.js
 * 输出： [RESULT] PASS / FAIL（ASCII，供 .cmd 自检脚本过滤）
 * ========================================================================== */
'use strict';

const path = require('path');
const fs = require('fs');

const MOD = path.join(__dirname, '..', 'demo', 'deviation.js');
if (!fs.existsSync(MOD)) {
  console.log('[FAIL] 找不到 ' + MOD);
  console.log('[RESULT] FAIL');
  process.exit(1);
}
const D = require(MOD);

let fails = 0;
function ok(cond, msg) {
  if (!cond) { fails++; console.log('[FAIL] ' + msg); }
  else { console.log('[ok]   ' + msg); }
}
function eq(a, b, msg) { ok(a === b, msg + '（实际 ' + a + '，期望 ' + b + '）'); }

/** 记录调用的假 2D context */
function makeCtx() {
  const calls = { fillRect: 0, fillText: 0, strokeRect: 0 };
  const styles = [];
  return {
    calls, styles,
    fillStyle: '#000', strokeStyle: '#000', font: '', textAlign: '', textBaseline: '',
    save() {}, restore() {}, beginPath() {}, moveTo() {}, lineTo() {}, stroke() {},
    clearRect() {},
    fillRect() { calls.fillRect++; styles.push(this.fillStyle); },
    fillText() { calls.fillText++; },
    strokeRect() { calls.strokeRect++; },
    measureText(t) { return { width: String(t).length * 6 }; }
  };
}

// ---- 1. 颜色映射 ----
const c0 = D.zColor(0, 4);
const cPos = D.zColor(4, 4);
const cNeg = D.zColor(-4, 4);
ok(/^rgb\(\d+,\d+,\d+\)$/.test(c0), 'zColor 返回合法 rgb 字符串：' + c0);
eq(c0, 'rgb(30,37,52)', 'z=0 时接近底色');
eq(cPos, 'rgb(239,68,68)', 'z=+vmax 时为红');
eq(cNeg, 'rgb(59,130,246)', 'z=-vmax 时为蓝');
eq(D.zColor(99, 4), cPos, '超出上限被截断');
eq(D.zColor(-99, 4), cNeg, '超出下限被截断');
eq(D.zColor(null, 4), c0, '非数字按 0 处理（不产生 NaN）');
ok(!/NaN/.test(D.zColor(2, NaN)), 'vmax 非法时也不产生 NaN');

// ---- 2. 降采样 ----
const fakeZ = [];
for (let i = 0; i < 400; i++) { fakeZ.push([Math.sin(i / 20), Math.cos(i / 15)]); }
const ds = D.downsample(fakeZ, 100);
ok(ds.data.length <= 100, '降采样后列数 ≤ maxCols（' + ds.data.length + '）');
ok(ds.step >= 1, '降采样 step ≥ 1');
const ds2 = D.downsample(fakeZ.slice(0, 10), 100);
eq(ds2.data.length, 10, '样本少于 maxCols 时不压缩');
eq(ds2.step, 1, '未降采样时 step=1');

// ---- 3. 真实数据规模绘制 ----
function makeDev(nParams, nSamples) {
  const params = [];
  const z = [];
  for (let j = 0; j < nParams; j++) {
    params.push({ code: 'p' + j, name: '参数' + j, unit: 'x', degrades: j % 3 === 0 });
  }
  for (let i = 0; i < nSamples; i++) {
    const row = [];
    for (let j = 0; j < nParams; j++) {
      row.push(j % 3 === 0 ? (i / nSamples) * 12 : Math.sin(i / 10) * 0.5);
    }
    z.push(row);
  }
  const currentZ = z[z.length - 1];
  return {
    params, z, currentZ, t: Array.from({ length: nSamples }, (_, i) => i),
    maxAbsZ: Math.max(...currentZ.map(Math.abs)), scaleType: 'mad', baselineRows: 120,
    sampleCount: nSamples
  };
}

const dev10 = makeDev(10, 420);
let ctx = makeCtx();
let res = D.deviationHeatmap(ctx, 760, 210, dev10, { maxRows: 14 });
ok(res !== null, '10 参数 × 420 采样：正常返回统计');
eq(res.rows, 10, '行数 = 参数数');
ok(res.cols > 0 && res.cols <= 420, '列数在 (0, 420]');
eq(res.cells, res.rows * res.cols, 'cells = rows × cols');
ok(ctx.calls.fillRect >= res.cells, '实际填充矩形数 ≥ 单元格数（' + ctx.calls.fillRect + '）');
ok(ctx.calls.fillText > 0, '绘制了文字标签');
ok(ctx.styles.every((s) => !/NaN/.test(s)), '所有填充色合法（无 NaN）');
ok(res.step >= 1, '返回 step 供调用方核对');

// ---- 4. 参数多于 maxRows 时截断 ----
const dev20 = makeDev(20, 200);
ctx = makeCtx();
res = D.deviationHeatmap(ctx, 800, 220, dev20, { maxRows: 14 });
ok(res !== null && res.rows === 14, '20 参数按 maxRows=14 截断');
eq(res.truncated, 6, '记录被截断的参数数量');

// ---- 5. 边界与健壮性 ----
ok(D.deviationHeatmap(null, 800, 200, dev10) === null, 'ctx 为空返回 null（不抛异常）');
ok(D.deviationHeatmap(makeCtx(), 10, 10, dev10) === null, '画布过小返回 null');
ok(D.deviationHeatmap(makeCtx(), 800, 200, null) === null, 'dev 为空返回 null');
ok(D.deviationHeatmap(makeCtx(), 800, 200, { z: [] }) === null, 'z 为空数组返回 null');
ok(D.deviationHeatmap(makeCtx(), 800, 200, { z: [[]] }) === null, 'z 内层为空返回 null');
res = D.deviationHeatmap(makeCtx(), 800, 200, {
  params: [{ name: 'a' }], z: [[0], [0], [0]], currentZ: [0], maxAbsZ: 0
}, {});
ok(res !== null && res.vmax === 4, 'maxAbsZ=0 时色阶回退默认 4（不除零）');

// 全部零值：不应产生 NaN 颜色
ctx = makeCtx();
res = D.deviationHeatmap(ctx, 600, 160, {
  params: [{ name: 'a' }, { name: 'b' }],
  z: Array.from({ length: 50 }, () => [0, 0]),
  currentZ: [0, 0], maxAbsZ: 0
}, {});
ok(res !== null && ctx.styles.every((s) => !/NaN/.test(s)), '全零数据不产生 NaN 颜色');

console.log('');
console.log(fails === 0 ? '所有绘制断言通过' : fails + ' 项失败');
console.log('[RESULT] ' + (fails === 0 ? 'PASS' : 'FAIL'));
process.exit(fails === 0 ? 0 : 1);
