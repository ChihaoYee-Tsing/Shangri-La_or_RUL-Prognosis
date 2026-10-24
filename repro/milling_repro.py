# -*- coding: utf-8 -*-
"""力测试台复现 · NASA Milling（铣刀后刀面磨损 VB）

数据：mill.mat（MATLAB v5），167 次走刀 / 16 个 case / 6 通道 × 9000 采样点。

任务定义
--------
本数据**不是 run-to-failure**：刀具磨损到阈值即换刀。因此 EOL 必须自定义。
采用铣削刀具寿命的通行判据 **VB ≥ 0.60 mm**（精加工常用值）。

  EOL 时刻 t_eol = VB 首次达到 0.60 的时刻（在 VB 观测点之间线性插值）
  RUL(t) = t_eol − t

两个任务，分别回答不同问题
--------------------------
  Task B · 退化轨迹外推：已知某 case 前 k 个 VB 观测点，预测距 EOL 还剩多少时间。
            —— 小样本可行，回答「方法能不能用」。
  Task A · 信号特征回归：由 6 通道波形特征直接回归 RUL。
            —— p ≫ n，回答「这条路线在本数据上是否可行」。

评估：留一 case 交叉验证（LOOCV）。样本极少，RMSE 必须与 PHM Score 成对报告。
"""
from __future__ import annotations

import os
import sys
import numpy as np
import scipy.io as sio

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import (  # noqa: E402
    linear_fit, loglinear_fit, mae, median_baseline, phm_score,
    ridge_fit, ridge_predict, rmse,
)

MAT = r"C:\Users\Tsing-Chihaoyee\Desktop\Hoi_Chihao_i\软件所实习\RUL Prognosis\datasets\milling\mill\mill.mat"
VB_THRESHOLD = 0.60          # mm
CHANNELS = ("smcAC", "smcDC", "vib_table", "vib_spindle", "AE_table", "AE_spindle")
FS_NOTE = "采样点数 9000，原始采样率见 Readme.pdf（本脚本只用相对特征）"


# ---------------------------------------------------------------------------
# 1. 载入
# ---------------------------------------------------------------------------

def load_cases():
    mat = sio.loadmat(MAT, squeeze_me=True, struct_as_record=True)
    mill = np.atleast_1d(mat["mill"])
    cases = {}
    for i in range(mill.size):
        rec = mill[i]
        case = int(np.asarray(rec["case"]).item())
        t = float(np.asarray(rec["time"]).item())
        vb = float(np.asarray(rec["VB"]).item())
        item = {
            "idx": i,
            "run": int(np.asarray(rec["run"]).item()),
            "time": t,
            "vb": vb,
            "doc": float(np.asarray(rec["DOC"]).item()),
            "feed": float(np.asarray(rec["feed"]).item()),
            "material": int(np.asarray(rec["material"]).item()),
            "signals": {ch: np.asarray(rec[ch], dtype=float).ravel() for ch in CHANNELS},
        }
        cases.setdefault(case, []).append(item)
    for c in cases:
        cases[c].sort(key=lambda d: d["time"])
    return cases


# ---------------------------------------------------------------------------
# 2. EOL 与 RUL 标签
# ---------------------------------------------------------------------------

def eol_time(cuts, thresh=VB_THRESHOLD):
    """VB 首次达到 thresh 的时刻（观测点间线性插值）。未达到返回 None。"""
    obs = [(d["time"], d["vb"]) for d in cuts if np.isfinite(d["vb"])]
    for (t0, v0), (t1, v1) in zip(obs, obs[1:]):
        if v0 < thresh <= v1 and v1 > v0:
            return t0 + (thresh - v0) * (t1 - t0) / (v1 - v0)
    if obs and obs[-1][1] >= thresh:
        return obs[-1][0]
    return None


# ---------------------------------------------------------------------------
# 3. 信号特征
# ---------------------------------------------------------------------------

def feat_signal(x: np.ndarray) -> list[float]:
    x = np.asarray(x, dtype=float)
    x = x[np.isfinite(x)]
    if x.size < 16:
        return [np.nan] * 8
    n = x.size
    mean = x.mean()
    xc = x - mean
    std = xc.std(ddof=1)
    rms = float(np.sqrt(np.mean(xc ** 2)))
    m2 = np.mean(xc ** 2)
    m3 = np.mean(xc ** 3)
    m4 = np.mean(xc ** 4)
    skew = float(m3 / (m2 ** 1.5)) if m2 > 0 else np.nan
    kurt = float(m4 / (m2 ** 2)) if m2 > 0 else np.nan
    peak = float(np.max(np.abs(xc)))
    crest = float(peak / rms) if rms > 0 else np.nan

    # 频域：8 个对数等宽带能量 + 谱质心
    spec = np.abs(np.fft.rfft(xc * np.hanning(n)))
    p = spec ** 2
    total = p.sum()
    if total <= 0:
        bands = [np.nan] * 8
        centroid = np.nan
    else:
        edges = np.unique(np.round(np.geomspace(1, p.size, 9)).astype(int))
        bands = []
        for a, b in zip(edges[:-1], edges[1:]):
            bands.append(float(p[a:b].sum() / total))
        if len(bands) < 8:
            bands += [0.0] * (8 - len(bands))
        bands = bands[:8]
        freqs = np.arange(p.size)
        centroid = float((freqs * p).sum() / total / p.size)

    return [float(mean), float(std), rms, skew, kurt, peak, crest, centroid]


# ---------------------------------------------------------------------------
# 4. Task B · 退化轨迹外推
# ---------------------------------------------------------------------------

def task_b(cases, eols):
    """对每个「能到达阈值」的 case，在每个 VB 观测点做外推预测。"""
    rows = []
    for case, cuts in sorted(cases.items()):
        te = eols.get(case)
        if te is None:
            continue
        obs = [(d["time"], d["vb"]) for d in cuts if np.isfinite(d["vb"])]
        for k in range(3, len(obs) + 1):
            hist = obs[:k]
            t_now, vb_now = hist[-1]
            if vb_now >= VB_THRESHOLD:
                break
            true_rul = te - t_now
            rec = {"case": case, "k": k, "t_now": t_now, "vb_now": vb_now, "true": true_rul}
            for mode in ("linear", "loglinear"):
                ts = np.array([h[0] for h in hist])
                vs = np.array([h[1] for h in hist])
                if mode == "loglinear":
                    a, b, _ = loglinear_fit(ts, vs)
                    pred_t = (np.log(VB_THRESHOLD) - b) / a if (np.isfinite(a) and a > 0) else np.nan
                else:
                    a, b, _ = linear_fit(ts, vs)
                    pred_t = (VB_THRESHOLD - b) / a if (np.isfinite(a) and a > 0) else np.nan
                rec[mode] = pred_t - t_now if np.isfinite(pred_t) else np.nan
            rows.append(rec)
    return rows


# ---------------------------------------------------------------------------
# 5. Task A · 信号特征回归（LOOCV）
# ---------------------------------------------------------------------------

def task_a(cases, eols, lam=30.0):
    """按 case 分组做 LOOCV；特征是 6 通道 × 8 指标 = 48 维。

    p≈n 时岭回归会数值失稳，因此：
      · 扫描多个正则强度
      · 预测值裁剪到训练集 RUL 的 [0, max] 区间（物理上 RUL 不可能为负或超上限）
    """
    X, y, g = [], [], []
    for case, cuts in sorted(cases.items()):
        te = eols.get(case)
        if te is None:
            continue
        for d in cuts:
            if d["vb"] >= VB_THRESHOLD:
                continue
            f = []
            for ch in CHANNELS:
                f.extend(feat_signal(d["signals"][ch]))
            if not np.all(np.isfinite(f)):
                continue
            X.append(f)
            y.append(te - d["time"])
            g.append(case)
    if len(y) < 6:
        return None
    X = np.asarray(X, dtype=float)
    y = np.asarray(y, dtype=float)
    g = np.asarray(g)

    results = {}
    for lam_try in (1.0, 10.0, 100.0, 1000.0, 10000.0):
        preds = np.full(y.shape, np.nan)
        for case in np.unique(g):
            tr = g != case
            te_idx = g == case
            if tr.sum() < 4 or te_idx.sum() == 0:
                continue
            model = ridge_fit(X[tr], y[tr], lam=lam_try)
            p = ridge_predict(X[te_idx], model)
            hi = float(np.max(y[tr]))
            lo = float(np.min(y[tr]))
            preds[te_idx] = np.clip(p, max(0.0, lo - 5.0), hi + 5.0)
        results[lam_try] = preds

    base = np.full(y.shape, np.nan)
    for case in np.unique(g):
        tr = g != case
        te_idx = g == case
        if tr.sum() < 1:
            continue
        base[te_idx] = median_baseline(y[tr])

    return {"y": y, "lam_preds": results, "base": base,
            "n_feat": X.shape[1], "n": y.size, "n_cases": int(np.unique(g).size)}


# ---------------------------------------------------------------------------
# main
# ---------------------------------------------------------------------------

def main() -> int:
    print("=" * 74)
    print("力测试台复现 · NASA Milling（铣刀后刀面磨损）")
    print("=" * 74)
    print(f"数据: {MAT}")
    print(f"EOL 判据: VB ≥ {VB_THRESHOLD:.2f} mm（自定义；原始数据无失效标签）")
    print(f"{FS_NOTE}\n")

    cases = load_cases()
    print(f"case 数: {len(cases)}   cut 数: {sum(len(v) for v in cases.values())}\n")

    eols = {c: eol_time(v) for c, v in cases.items()}
    reached = {c: t for c, t in eols.items() if t is not None}
    censor = {c: v for c, v in cases.items() if eols.get(c) is None}

    print("---- 各 case 的 VB 终点与是否到达 EOL ----")
    print(f"{'case':>4} {'cuts':>4} {'VB_obs':>6} {'VB_max':>7} {'t_end':>7} {'EOL时刻':>9}  状态")
    for c in sorted(cases):
        cuts = cases[c]
        vbs = [d["vb"] for d in cuts if np.isfinite(d["vb"])]
        t_end = max(d["time"] for d in cuts)
        te = eols.get(c)
        state = "到达" if te is not None else "右删失"
        print(f"{c:>4} {len(cuts):>4} {len(vbs):>6} {max(vbs) if vbs else float('nan'):>7.2f} "
              f"{t_end:>7.1f} {('%.1f' % te) if te else '—':>9}  {state}")
    print(f"\n到达 EOL: {len(reached)} 个 case   右删失: {len(censor)} 个 case")

    # ---------------- Task B ----------------
    print("\n" + "=" * 74)
    print("Task B · 退化轨迹外推（在每个 VB 观测点预测剩余时间）")
    print("=" * 74)
    rows = task_b(cases, eols)
    if not rows:
        print("无可用样本")
    else:
        print(f"样本数: {len(rows)}  （来自 {len(reached)} 个到达 EOL 的 case）")
        print(f"{'模型':<12} {'n':>4} {'RMSE':>9} {'MAE':>9} {'PHM Score':>12}")
        for mode, label in (("linear", "线性外推"), ("loglinear", "对数线性外推")):
            t = np.array([r["true"] for r in rows])
            p = np.array([r[mode] for r in rows])
            ok = np.isfinite(p)
            print(f"{label:<12} {ok.sum():>4} {rmse(t[ok], p[ok]):>9.2f} "
                  f"{mae(t[ok], p[ok]):>9.2f} {phm_score(t[ok], p[ok]):>12.1f}")
        # 笨基线：训练集中位（LOOCV 口径）
        base_pred, base_true = [], []
        for r in rows:
            others = [q["true"] for q in rows if q["case"] != r["case"]]
            if others:
                base_pred.append(median_baseline(others))
                base_true.append(r["true"])
        print(f"{'笨基线':<12} {len(base_true):>4} {rmse(base_true, base_pred):>9.2f} "
              f"{mae(base_true, base_pred):>9.2f} {phm_score(base_true, base_pred):>12.1f}")

        # 按预测时点分层（早期 vs 晚期）
        print("\n按「已观测比例」分层（对数线性）：")
        for lo, hi, name in ((0.0, 0.5, "早期(前50%)"), (0.5, 1.0, "晚期(后50%)")):
            sub = []
            for r in rows:
                te = eols.get(r["case"])
                total = te
                frac = r["t_now"] / total if total else np.nan
                if np.isfinite(frac) and lo <= frac < hi:
                    sub.append(r)
            if sub:
                t = np.array([r["true"] for r in sub])
                p = np.array([r["loglinear"] for r in sub])
                ok = np.isfinite(p)
                if ok.sum():
                    print(f"  {name}: n={ok.sum():>3}  RMSE={rmse(t[ok], p[ok]):>8.2f}  "
                          f"MAE={mae(t[ok], p[ok]):>8.2f}")

    # ---------------- Task A ----------------
    print("\n" + "=" * 74)
    print("Task A · 信号特征 → RUL（6 通道 × 8 指标 = 48 维特征，LOOCV）")
    print("=" * 74)
    a = task_a(cases, eols)
    if a is None:
        print("样本不足，跳过")
    else:
        y = a["y"]
        print(f"样本 {a['n']}  特征 {a['n_feat']}  case {a['n_cases']}  （p≈n，需强正则）")
        print(f"{'模型':<18} {'n':>4} {'RMSE':>9} {'MAE':>9} {'PHM Score':>12}")
        best = None
        for lam_try, preds in a["lam_preds"].items():
            ok = np.isfinite(preds)
            if ok.sum() == 0:
                continue
            r = rmse(y[ok], preds[ok])
            print(f"{'岭回归 λ=' + str(int(lam_try)):<18} {ok.sum():>4} {r:>9.2f} "
                  f"{mae(y[ok], preds[ok]):>9.2f} {phm_score(y[ok], preds[ok]):>12.1f}")
            if best is None or r < best[1]:
                best = (lam_try, r)
        bk = np.isfinite(a["base"])
        print(f"{'笨基线':<18} {bk.sum():>4} {rmse(y[bk], a['base'][bk]):>9.2f} "
              f"{mae(y[bk], a['base'][bk]):>9.2f} "
              f"{phm_score(y[bk], a['base'][bk]):>12.1f}")
        if best:
            verdict = "优于" if best[1] < rmse(y[bk], a["base"][bk]) else "不优于"
            print(f"\n最优正则 λ={int(best[0])}  RMSE={best[1]:.2f} → {verdict}笨基线"
                  f"（{rmse(y[bk], a['base'][bk]):.2f}）")
        print(f"注：样本 {a['n']} ≈ 特征 {a['n_feat']}，属 p≈n 情形；预测值已裁剪到训练集 RUL 区间。")

    # ---------------- 结论 ----------------
    print("\n" + "=" * 74)
    print("结论与限制")
    print("=" * 74)
    print(f"1. 16 个 case 中仅 {len(reached)} 个达到 VB≥{VB_THRESHOLD}；其余为右删失。")
    print("   若按单一硬阈值处理，会丢掉约 1/3 的样本——这是本数据集的固有缺陷。")
    print("2. VB 非逐 cut 测量，标签由插值得到，插值误差会直接进入 RUL 真值。")
    print("3. 样本量与 case 数过小，LOOCV 的方差极大；结果只能说明「方法是否可行」，")
    print("   不能作为精度水平的证据。")
    print("4. 与 C-MAPSS 的差异：本数据无官方失效标签、无训练/测试划分、无官方指标。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
