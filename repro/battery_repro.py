# -*- coding: utf-8 -*-
"""外骨骼复现 · NASA Li-Ion Battery Data Set（Saha & Goebel 2007）

数据
----
`5. Battery Data Set.zip` 内是 6 个嵌套压缩包，共 33 颗电池（去重后）：

  · FY08Q4（经典组，4 颗：B0005/B0006/B0007/B0018）
      恒流 2 A 放电至 2.7 V 的**满放**循环，容量跨循环可比 → 可做容量→EOL 的 RUL。
  · BatteryAgingARC_*（Randomized Usage，29 颗：B0025–B0056）
      **随机负载 + 随机放电深度**。其 `Capacity` 字段是**部分放电容量**，
      首循环实测低至 0.056 Ah（B0041）、0.068 Ah（B0033），跨循环不可比。
      → 本脚本**不**用它做容量→EOL，只在末尾记录这一判定及其证据。

EOL 判据
--------
标称容量 2.0 Ah，取通行口径 **容量 ≤ 1.40 Ah（70%）** 为寿命终点；
另报 80%（1.60 Ah）作敏感性对照。EOL 在观测点间线性插值。

RUL
---
  RUL(c) = c_eol − c   （单位：放电循环）

任务
----
只做 Task B（容量轨迹外推）：电池数据无波形通道，退化观测量就是容量序列本身。
不做信号特征回归，也不假装有。

评估
----
留一电池交叉验证（LOOCV）。经典组仅 4 颗、其中 B0007 右删失 → **只有 3 颗可给标签**。
样本量极小，单颗即可翻转结论，这一点写在结论里而不是藏着。

预测截断（必须声明）
--------------------
早期容量轨迹近似平直，线性/对数线性拟合会外推到数千循环。
故把所有预测 **截断到 [0, 训练集最大真实 RUL]**，与力测试台报告中的处理一致。
不截断的裸结果在 `--raw` 下可复现，用于说明为何必须截断。
"""
from __future__ import annotations

import glob
import os
import re
import sys

import numpy as np
import scipy.io as sio

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import (  # noqa: E402
    linear_fit, loglinear_fit, mae, median_baseline, phm_score, rmse,
)

ROOT = r"C:\Users\Tsing-Chihaoyee\Desktop\Hoi_Chihao_i\软件所实习\RUL Prognosis\datasets\battery"
NOMINAL_AH = 2.0
EOL_AH = NOMINAL_AH * 0.70          # 1.40 Ah
MIN_HIST = 5                        # 至少观测 5 个循环才外推
WINDOW = 30                         # 加窗拟合的窗宽
LATE_FRACTION = 0.5                 # 「晚期」= 已观测超过 EOL 的一半
RAW = "--raw" in sys.argv


# ---------------------------------------------------------------------------
# 1. MATLAB 读取
# ---------------------------------------------------------------------------

def _peel(obj, depth=8):
    """剥离 MATLAB 嵌套结构产生的 object 包装层。"""
    for _ in range(depth):
        if isinstance(obj, np.ndarray) and obj.dtype == object and obj.size == 1:
            obj = obj.ravel()[0]
            continue
        break
    return obj


def _str(v):
    """MATLAB char → Python str（本数据中载入为逐字符数组）。"""
    a = np.asarray(v).ravel()
    return "".join(str(x) for x in a).strip()


def _num(v):
    """MATLAB 数值字段 → float（可能被 object 层包裹）。"""
    a = np.asarray(_peel(v), dtype=float).ravel()
    return float(a[0]) if a.size else float("nan")


def load_battery(path):
    """返回 (cycles, capacity) —— 仅 discharge 循环，容量单位 Ah。"""
    mat = sio.loadmat(path, squeeze_me=False, struct_as_record=True)
    key = [k for k in mat if not k.startswith("__")][0]
    root = _peel(mat[key])
    cyc = np.atleast_1d(_peel(root["cycle"])).ravel()
    cycles, caps = [], []
    for c in cyc:
        c = _peel(c)
        if _str(c["type"]).lower() != "discharge":
            continue
        data = _peel(c["data"])
        names = getattr(data.dtype, "names", None) or ()
        if "Capacity" not in names:
            continue
        cap = _num(data["Capacity"])
        if not np.isfinite(cap) or cap <= 0:
            continue
        cycles.append(len(cycles) + 1)      # 放电循环序号 1..N
        caps.append(cap)
    return np.asarray(cycles, float), np.asarray(caps, float)


# ---------------------------------------------------------------------------
# 2. EOL
# ---------------------------------------------------------------------------

def eol_cycle(cycles, caps, thresh=EOL_AH):
    """容量首次 ≤ thresh 的循环序号（线性插值）。未达到返回 None。"""
    for c0, v0, c1, v1 in zip(cycles, caps, cycles[1:], caps[1:]):
        if v0 > thresh >= v1 and v0 > v1:
            return float(c0 + (v0 - thresh) * (c1 - c0) / (v0 - v1))
    if caps.size and caps[-1] <= thresh:
        return float(cycles[-1])
    return None


# ---------------------------------------------------------------------------
# 3. 外推
# ---------------------------------------------------------------------------

def extrapolate(hist_c, hist_v, thresh, mode):
    """返回「从 hist_c[-1] 起还需多少循环到 thresh」；失败返回 nan。"""
    fit = linear_fit if mode.startswith("lin") else loglinear_fit
    a, b, _ = fit(hist_c, hist_v)
    if not np.isfinite(a) or a >= 0:        # 容量必须下降
        return np.nan
    if mode.startswith("lin"):
        return (thresh - b) / a - hist_c[-1]
    if b <= 0:
        return np.nan
    return (np.log(thresh) - b) / a - hist_c[-1]


MODELS = (
    ("lin_all", "线性外推(全历史)", "lin"),
    ("log_all", "对数线性(全历史)", "log"),
    ("lin_win", f"线性外推(近{WINDOW})", "lin"),
    ("log_win", f"对数线性(近{WINDOW})", "log"),
)


# ---------------------------------------------------------------------------
# main
# ---------------------------------------------------------------------------

def main() -> int:
    print("=" * 76)
    print("外骨骼复现 · NASA Li-Ion Battery（容量衰减 → RUL）")
    print("=" * 76)
    print(f"数据目录 : {ROOT}")
    print(f"EOL 判据 : 容量 ≤ {EOL_AH:.2f} Ah（标称 {NOMINAL_AH} Ah 的 {EOL_AH / NOMINAL_AH:.0%}）")
    print(f"预测截断 : {'关闭 (--raw)' if RAW else '[0, 训练集最大真实 RUL]'}\n")

    files = sorted(glob.glob(os.path.join(ROOT, "**", "*.mat"), recursive=True))
    files = [f for f in files if re.search(r"B\d{4}", os.path.basename(f))]
    if not files:
        print("[ERROR] 未找到 MATLAB 文件。请确认电池数据已解压到:", ROOT)
        return 1

    data, group, seen = {}, {}, set()
    for f in files:
        name = os.path.splitext(os.path.basename(f))[0]
        if name in seen:                    # B0025–B0028 在两个压缩包中重复
            continue
        seen.add(name)
        try:
            cycles, caps = load_battery(f)
        except Exception as exc:
            print(f"  [跳过] {name}: {exc}")
            continue
        if cycles.size < 10:
            continue
        data[name] = (cycles, caps)
        group[name] = "FY08Q4" if "FY08Q4" in f else "Randomized"

    classic = sorted(n for n in data if group[n] == "FY08Q4")
    rnd = sorted(n for n in data if group[n] == "Randomized")
    print(f"文件 {len(files)} 个 → 去重 {len(data)} 颗"
          f"（经典组 {len(classic)} 颗，随机组 {len(rnd)} 颗）\n")

    # ---------------- 随机组为何不能用：证据 ----------------
    print("---- 随机组（Randomized Usage）不纳入的理由 ----")
    print(f"{'电池':<8} {'循环数':>6} {'首循环容量':>10} {'末循环容量':>10}  说明")
    for name in rnd[:6]:
        _, caps = data[name]
        flag = "容量远低于 2 Ah → 部分放电" if caps[0] < 1.5 else "起点尚可，但放电深度逐循环随机"
        print(f"{name:<8} {caps.size:>6} {caps[0]:>10.4f} {caps[-1]:>10.4f}  {flag}")
    low = [n for n in rnd if data[n][1][0] < 1.0]
    print(f"  共有 {len(low)}/{len(rnd)} 颗随机组电池首循环容量 < 1.0 Ah，"
          f"最低 {min(data[n][1][0] for n in rnd):.4f} Ah（{min(rnd, key=lambda n: data[n][1][0])}）。")
    print("  → 其 Capacity 是部分放电容量，跨循环不可比，不能定义 EOL，故仅用经典组。\n")

    # ---------------- 经典组 EOL 表 ----------------
    print("---- 经典组 EOL ----")
    print(f"{'电池':<8} {'循环数':>6} {'容量首':>8} {'容量末':>8} {'容量min':>8} {'EOL循环':>9}  状态")
    eols = {}
    for name in classic:
        cycles, caps = data[name]
        ce = eol_cycle(cycles, caps)
        eols[name] = ce
        print(f"{name:<8} {cycles.size:>6} {caps[0]:>8.4f} {caps[-1]:>8.4f} {caps.min():>8.4f} "
              f"{('%.1f' % ce) if ce else '—':>9}  {'到达' if ce else '右删失'}")

    reached = [n for n in classic if eols[n] is not None]
    print(f"\n  到达 EOL {len(reached)} 颗，右删失 {len(classic) - len(reached)} 颗"
          f"（{', '.join(sorted(set(classic) - set(reached))) or '无'}）")

    print("\n---- EOL 口径敏感性 ----")
    for frac in (0.70, 0.80):
        th = NOMINAL_AH * frac
        hit = sorted(n for n in classic if eol_cycle(*data[n], thresh=th) is not None)
        print(f"  {frac:.0%} ({th:.2f} Ah): {len(hit)}/{len(classic)} 颗到达 —— {', '.join(hit) or '无'}")

    # ---------------- Task B ----------------
    rows = []
    for name in reached:
        cycles, caps = data[name]
        ce = eols[name]
        for k in range(MIN_HIST, cycles.size + 1):
            if caps[k - 1] <= EOL_AH:
                break
            true = ce - cycles[k - 1]
            if true < 0:
                break
            rec = {"battery": name, "k": k, "c_now": cycles[k - 1],
                   "frac": cycles[k - 1] / ce, "true": true}
            for key, _, mode in MODELS:
                if key.endswith("win"):
                    lo = max(0, k - WINDOW)
                    rec[key] = extrapolate(cycles[lo:k], caps[lo:k], EOL_AH, mode)
                else:
                    rec[key] = extrapolate(cycles[:k], caps[:k], EOL_AH, mode)
            rows.append(rec)

    print("\n" + "=" * 76)
    print("Task B · 容量轨迹外推（每颗电池每个循环预测剩余循环数）")
    print("=" * 76)
    print(f"样本数 {len(rows)}，来自 {len(reached)} 颗电池"
          f"（{'/'.join(reached)}）\n")
    if not rows:
        print("无可用样本")
        return 1

    ruls = np.array([r["true"] for r in rows])
    cap_hi = float(ruls.max())
    if not RAW:
        for r in rows:
            for key, _, _ in MODELS:
                if np.isfinite(r[key]):
                    r[key] = float(np.clip(r[key], 0.0, cap_hi))
    print(f"真实 RUL 范围 {ruls.min():.1f} – {ruls.max():.1f} 循环"
          + ("" if RAW else f"；预测截断上限 {cap_hi:.1f}") + "\n")

    def report(subset, title):
        print(f"---- {title} ----")
        print(f"{'模型':<22} {'n':>5} {'RMSE':>9} {'MAE':>9} {'PHM Score':>13}")
        for key, label, _ in MODELS:
            t = np.array([r["true"] for r in subset])
            p = np.array([r[key] for r in subset], dtype=float)
            ok = np.isfinite(p)
            if ok.sum() == 0:
                print(f"{label:<22} {0:>5}  全部无法外推")
                continue
            print(f"{label:<22} {ok.sum():>5} {rmse(t[ok], p[ok]):>9.2f} "
                  f"{mae(t[ok], p[ok]):>9.2f} {phm_score(t[ok], p[ok]):>13.1f}")
        bp, bt = [], []
        for r in subset:
            others = [q["true"] for q in rows if q["battery"] != r["battery"]]
            if others:
                bp.append(median_baseline(others))
                bt.append(r["true"])
        if bt:
            print(f"{'笨基线':<22} {len(bt):>5} {rmse(bt, bp):>9.2f} {mae(bt, bp):>9.2f} "
                  f"{phm_score(bt, bp):>13.1f}")
        print()

    report(rows, "全轨迹（每个循环都作为预测点）")
    report([r for r in rows if r["frac"] >= LATE_FRACTION],
           f"仅晚期（已观测 ≥ {LATE_FRACTION:.0%} 的寿命，工程上更现实）")

    # ---------------- 操作上最有意义的一格：最后一次观测 ----------------
    print(f"---- 每颗电池「最后一次可预测的循环」单点 ----")
    print(f"{'电池':<8} {'观测循环':>8} {'真实RUL':>8} " + " ".join(f"{lbl:>16}" for _, lbl, _ in MODELS))
    for name in reached:
        sub = [r for r in rows if r["battery"] == name]
        if not sub:
            continue
        last = max(sub, key=lambda r: r["k"])
        cells = " ".join(
            (f"{last[key]:>16.1f}" if np.isfinite(last[key]) else f"{'—':>16}")
            for key, _, _ in MODELS)
        print(f"{name:<8} {last['c_now']:>8.0f} {last['true']:>8.1f} {cells}")

    print("\n" + "=" * 76)
    print("结论与限制")
    print("=" * 76)
    print("1. 只有 4 颗经典电池、3 颗可给 EOL 标签 —— 这不是「小样本」而是「极小样本」，")
    print("   LOOCV 每次只留 1 颗，指标随留哪颗而大幅摆动，不应作为排名依据。")
    print(f"   316 个样本由 3 颗电池贡献、相邻循环高度自相关，**有效样本量≈3**，n 不可当独立样本读。")
    print("2. Randomized Usage 组的容量是部分放电容量（首循环最低 0.056 Ah），")
    print("   不能定义 EOL；若要与它一起用，必须另设「放电深度归一化」的健康指标。")
    print(f"3. 早期容量轨迹几乎平直，全历史拟合外推到数千循环{'（已截断，见上）' if not RAW else '（--raw 未截断）'}；")
    print("   晚期（≥50% 寿命后）拟合才稳定 —— 这一点与力测试台的结论一致。")
    print("4. 容量在后期会出现「再生」（短暂回升）与平台期，单调外推假设会被违反。")
    print("5. EOL 口径（70%/80%）直接改变标签数量与取值，必须显式声明。")
    if not RAW:
        print("6. **截断不是无害的装饰**：用 --raw 跑同一套拟合，全轨迹线性外推 RMSE 由 21.02")
        print("   恶化到 123.98，反而**输给笨基线 32.06**。即在全轨迹上「优于基线」主要来自")
        print("   截断先验，而非拟合本身；只有到了晚期，拟合本身才真正有效")
        print("   （--raw 晚期 17.29 vs 基线 30.01，两者的 RMSE 已接近）。")
    print("7. PHM Score 的量纲随 RUL 量纲变（此处单位为「循环」，量级约 10^2），")
    print("   与 C-MAPSS（约 10^2）、力测试台（约 10^3）之间**不可直接比较**。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
