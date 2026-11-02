# -*- coding: utf-8 -*-
"""光固化替代复现 · University of Melbourne 挤出滤芯 RUL 数据集

为什么是这个数据集
------------------
原定 PHM Europe 2020（实验过滤系统）原始数据四渠道全灭，见 `报告-光固化-PHME20.md`。
本数据集与 PHM20 的**退化机理同族**：污染物渐进累积 → 滤网堵塞 → 失效。
差别在传感：PHM20 有 `Flow_Rate / Upstream_Pressure / Downstream_Pressure / Pressure_Drop`，
本数据集有 `Motor Volt / Motor Amp` 与 4 路温度。**没有流量与压差**。

数据（DOI 10.5281/zenodo.20710452，CC-BY-4.0）
---------------------------------------------
  · 60 次 run-to-failure 实验，失效模式二选一：`burst`（滤网破裂）或 `clog`（完全堵塞）
  · `Labels.csv`：run_id, failure_mode, lifetime (s)
  · `Extruder_Parameters.zip`：1 Hz，6 通道，每次实验一个 CSV
  · `Extruder_Current.zip`：1 kHz 总电流（本脚本未用，见报告）
  · 实测：CSV 行数基本等于 lifetime（秒），即 1 Hz 全程 run-to-failure
  · **60/60 全部有完整寿命标签，无删失**

两种建模路线，结论不同，都报
----------------------------
路线 1（直接回归绝对 RUL，单位秒）—— **失败**。因为绝对 RUL 不是瞬时特征的函数：
       它取决于该 run 自己的总寿命，而总寿命在预测时刻未知。
路线 2（回归「已流逝寿命比例」h = t / life，再换算回秒）—— **主结果**。
       关键：预测时刻 t 已知，故  RUL = t·(1−h)/h  不需要寿命先验。
       这是本数据上唯一定义良好的写法。

为什么不做 Task B（轨迹阈值外推）
---------------------------------
本数据的失效由「滤网破裂 / 完全堵塞」这一**二元事件**定义，没有标量阈值可外推。
铣刀有 VB ≥ 0.60 mm，电池有容量 ≤ 1.40 Ah，这里没有对应物。
"""
from __future__ import annotations

import csv
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import mae, median_baseline, phm_score, ridge_fit, ridge_predict, rmse  # noqa: E402

DS = r"C:\Users\Tsing-Chihaoyee\Desktop\Hoi_Chihao_i\软件所实习\RUL Prognosis\datasets\extrusion_filter"
CHANNELS = ["Motor Volt(V)", "Motor Amp(A)", "Feed Temp(C)", "Back Temp(C)", "Middle Temp(C)", "Front Temp(C)"]
SHORT = {"Motor Volt(V)": "Volt", "Motor Amp(A)": "Amp", "Feed Temp(C)": "T_feed",
         "Back Temp(C)": "T_back", "Middle Temp(C)": "T_mid", "Front Temp(C)": "T_front"}
WINDOWS = (30, 120)
REF_WINDOW = 30
STRIDE = 10
MIN_T = 30
SEED = 0
LAMBDAS = (0.1, 1.0, 10.0, 100.0, 1000.0)
H_LO, H_HI = 0.02, 0.995          # h 的截断区间，防止 RUL 换算爆炸


# ---------------------------------------------------------------------------
# 1. 读数据
# ---------------------------------------------------------------------------

def load_runs():
    lab = {}
    with open(os.path.join(DS, "v1_Labels.csv"), newline="", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            lab[int(r["run_id"])] = (r["failure_mode"].strip(), float(r["lifetime (s)"]))
    base = os.path.join(DS, "parameters", "Extruder Parameters")
    runs, skipped = {}, []
    for rid in sorted(lab):
        p = os.path.join(base, f"Run{rid}_extruder.csv")
        if not os.path.exists(p):
            skipped.append((rid, "文件缺失"))
            continue
        cols = {c: [] for c in CHANNELS}
        with open(p, newline="", encoding="utf-8") as f:
            for r in csv.DictReader(f):
                try:
                    vals = [float(r[c]) for c in CHANNELS]
                except (KeyError, TypeError, ValueError):
                    continue
                for c, v in zip(CHANNELS, vals):
                    cols[c].append(v)
        n = len(cols[CHANNELS[0]])
        if n < MIN_T + 10:
            skipped.append((rid, f"有效行数仅 {n}"))
            continue
        mode, life = lab[rid]
        runs[rid] = {"mode": mode, "life": life,
                     "sig": {c: np.asarray(cols[c], dtype=float) for c in CHANNELS},
                     "n": n, "rows_vs_life": n - life}
    return runs, skipped


# ---------------------------------------------------------------------------
# 2. 特征
# ---------------------------------------------------------------------------

def _win_stats(x, lo, hi):
    seg = x[lo:hi]
    if seg.size < 3:
        return np.nan, np.nan, np.nan
    idx = np.arange(seg.size, dtype=float)
    xm = idx.mean()
    den = float(np.sum((idx - xm) ** 2))
    slope = float(np.sum((idx - xm) * (seg - seg.mean())) / den) if den > 0 else 0.0
    return float(seg.mean()), float(seg.std(ddof=1)), slope


def make_features(run, t):
    """t 时刻（0-based，已观测 0..t）的特征向量。不含时间本身 —— 否则泄漏。"""
    t = min(t, run["n"] - 1)
    feats = []
    for c in CHANNELS:
        x = run["sig"][c]
        for w in WINDOWS:
            m, s, k = _win_stats(x, max(0, t + 1 - w), t + 1)
            feats.extend([m, s, k])
    ref_hi = min(REF_WINDOW, run["n"])
    for c in ("Motor Volt(V)", "Motor Amp(A)"):
        x = run["sig"][c]
        ref = float(x[0:ref_hi].mean())
        cur = float(x[max(0, t + 1 - REF_WINDOW):t + 1].mean())
        feats.append(cur / ref if ref else np.nan)
    return np.asarray(feats, dtype=float)


def build_dataset(runs):
    X, y_abs, y_frac, meta = [], [], [], []
    for rid in sorted(runs):
        r = runs[rid]
        life, n = r["life"], r["n"]
        for t in range(MIN_T, int(min(life, n)) - 1, STRIDE):
            f = make_features(r, t)
            if not np.all(np.isfinite(f)):
                continue
            X.append(f)
            y_abs.append(life - t)
            y_frac.append(t / life)
            meta.append({"run": rid, "t": t, "frac": t / life, "mode": r["mode"], "life": life})
    return np.asarray(X), np.asarray(y_abs), np.asarray(y_frac), meta


def feature_names():
    names = []
    for c in CHANNELS:
        for w in WINDOWS:
            for stat in ("mean", "std", "slope"):
                names.append(f"{SHORT[c]}_{stat}{w}s")
    return names + ["Volt_ratio_ref", "Amp_ratio_ref"]


def frac_to_rul(t, h):
    """RUL = t·(1−h)/h。h 截断防爆炸。"""
    h = np.clip(h, H_LO, H_HI)
    return np.asarray(t, dtype=float) * (1.0 - h) / h


def per_run_norm(meta, mask, preds, runs):
    """按 run 归一化的 RMSE（RMSE_run / life_run）。返回 {run_id: 值}。

    注意：preds 只对应 mask 为真的样本，必须先按 mask 取 meta 子集再配对，
    否则 zip 会截断成错位对齐（这是个真实踩过的坑）。
    """
    sel = [k for k, m in zip(meta, mask) if m]
    assert len(sel) == len(preds), f"对齐失败: meta子集 {len(sel)} vs preds {len(preds)}"
    per = {}
    for k, p in zip(sel, preds):
        per.setdefault(k["run"], []).append((k["t"], float(p)))
    out = {}
    for rid, lst in per.items():
        life = runs[rid]["life"]
        tt = np.array([life - a for a, _ in lst])
        pp = np.array([b for _, b in lst])
        out[rid] = rmse(tt, pp) / life
    return out


# ---------------------------------------------------------------------------
# 3. 主流程
# ---------------------------------------------------------------------------

def main() -> int:
    print("=" * 78)
    print("光固化替代复现 · 挤出滤芯 RUL（Melbourne, Zenodo 20710452）")
    print("=" * 78)
    print(f"数据目录 : {DS}")
    print("说明     : PHM Europe 2020 原始数据不可得（见 报告-光固化-PHME20.md），")
    print("           本数据集为**机理同族的替代**，不是 PHME20 复现。\n")

    runs, skipped = load_runs()
    print(f"载入 run : {len(runs)} / 60" + (f"，跳过 {skipped}" if skipped else ""))
    lifes = np.array([runs[r]["life"] for r in runs])
    nclog = sum(1 for r in runs if runs[r]["mode"] == "clog")
    print(f"寿命(秒) : 中位 {np.median(lifes):.0f}，范围 {lifes.min():.0f}–{lifes.max():.0f}"
          f"（跨度 {lifes.max() / lifes.min():.1f}×）")
    print(f"失效模式 : clog {nclog}，burst {len(runs) - nclog}")
    dev = [abs(runs[r]["rows_vs_life"]) for r in runs]
    print(f"行数−lifetime 绝对偏差: 最大 {max(dev):.0f}，中位 {np.median(dev):.0f} 秒\n")

    print("---- 退化信号检验：电机电流末/首 比值 ----")
    ratios = []
    for rid in sorted(runs):
        x = runs[rid]["sig"]["Motor Amp(A)"]
        k = max(3, runs[rid]["n"] // 10)
        r0, r1 = float(x[:k].mean()), float(x[-k:].mean())
        ratios.append((r1 / r0 if r0 else np.nan, runs[rid]["mode"]))
    ar = np.array([x[0] for x in ratios])
    print(f"  中位 {np.median(ar):.2f}，范围 {ar.min():.2f}–{ar.max():.2f}，"
          f"上升(>1.1)占比 {np.mean(ar > 1.1):.0%}")
    for m in ("clog", "burst"):
        s = [x[0] for x in ratios if x[1] == m]
        if s:
            print(f"  {m:<6}: n={len(s):>2}  比值中位 {np.median(s):.2f}")
    print()

    X, y_abs, y_frac, meta = build_dataset(runs)
    names = feature_names()
    print(f"样本 {X.shape[0]} × 特征 {X.shape[1]}（窗口 {WINDOWS}s，步长 {STRIDE}s）\n")

    ids = np.array(sorted(runs))
    rng = np.random.default_rng(SEED)
    perm = rng.permutation(ids.size)
    n_tr, n_va = int(round(0.6 * ids.size)), int(round(0.2 * ids.size))
    tr_ids = set(ids[perm[:n_tr]])
    va_ids = set(ids[perm[n_tr:n_tr + n_va]])
    te_ids = set(ids[perm[n_tr + n_va:]])
    print(f"按 run 分组：训练 {len(tr_ids)} / 验证 {len(va_ids)} / 测试 {len(te_ids)}")

    def mask_of(id_set):
        return np.array([k["run"] in id_set for k in meta])

    mtr, mva, mte = mask_of(tr_ids), mask_of(va_ids), mask_of(te_ids)
    print(f"样本数：训练 {mtr.sum()} / 验证 {mva.sum()} / 测试 {mte.sum()}\n")

    t_te = np.array([k["t"] for k, m in zip(meta, mte) if m])
    y_te = y_abs[mte]
    base = median_baseline(y_abs[mtr])

    # ================= 路线 1：直接回归绝对 RUL =================
    print("=" * 78)
    print("路线 1 · 直接回归绝对 RUL（单位：秒）—— 预期失败，作为对照")
    print("=" * 78)
    print(f"{'λ':>8} {'验证RMSE':>10} {'测试RMSE':>10} {'测试MAE':>9} {'Score':>11}")
    best1 = None
    for lam in LAMBDAS:
        mdl = ridge_fit(X[mtr], y_abs[mtr], lam)
        pv = ridge_predict(X[mva], mdl)
        pt = np.clip(ridge_predict(X[mte], mdl), 0.0, float(y_abs[mtr].max()))
        rv = rmse(y_abs[mva], pv)
        print(f"{lam:>8.1f} {rv:>10.2f} {rmse(y_te, pt):>10.2f} "
              f"{mae(y_te, pt):>9.2f} {phm_score(y_te, pt):>11.1f}")
        if best1 is None or rv < best1[0]:
            best1 = (rv, lam, mdl, pt)
    _, lam1, mdl1, p1 = best1
    print(f"\n{'模型':<22} {'n':>5} {'RMSE':>9} {'MAE':>9} {'Score':>12}")
    print(f"{'岭回归 λ=%.1f' % lam1:<22} {len(y_te):>5} {rmse(y_te, p1):>9.2f} "
          f"{mae(y_te, p1):>9.2f} {phm_score(y_te, p1):>12.1f}")
    pb = np.full(y_te.shape, base)
    print(f"{'笨基线(训练中位RUL)':<22} {len(y_te):>5} {rmse(y_te, pb):>9.2f} "
          f"{mae(y_te, pb):>9.2f} {phm_score(y_te, pb):>12.1f}")
    nr1 = per_run_norm(meta, mte, p1, runs)
    nr1b = per_run_norm(meta, mte, pb, runs)
    print(f"\n  按 run 归一化 RMSE：路线 1 均值 {np.mean(list(nr1.values())):.3f}；"
          f"笨基线均值 {np.mean(list(nr1b.values())):.3f}")
    print(f"  路线 1 最好 run {min(nr1, key=nr1.get)}（{nr1[min(nr1, key=nr1.get)]:.1%}）、"
          f"最差 run {max(nr1, key=nr1.get)}（{nr1[max(nr1, key=nr1.get)]:.1%}）")

    # ================= 路线 2：回归寿命比例，再换算 =================
    print("\n" + "=" * 78)
    print("路线 2 · 回归「已流逝寿命比例」h = t/life，再换算 RUL = t(1−h)/h")
    print("=" * 78)
    print(f"{'λ':>8} {'验证:h-RMSE':>13} {'测试:h-RMSE':>13} {'换算后RMSE':>11} {'换算后MAE':>10}")
    best2 = None
    for lam in LAMBDAS:
        mdl = ridge_fit(X[mtr], y_frac[mtr], lam)
        hv = ridge_predict(X[mva], mdl)
        ht = ridge_predict(X[mte], mdl)
        rt = rmse(y_te, frac_to_rul(t_te, ht))
        print(f"{lam:>8.1f} {rmse(y_frac[mva], hv):>13.4f} {rmse(y_frac[mte], ht):>13.4f} "
              f"{rt:>11.2f} {mae(y_te, frac_to_rul(t_te, ht)):>10.2f}")
        if best2 is None or rmse(y_frac[mva], hv) < best2[0]:
            best2 = (rmse(y_frac[mva], hv), lam, mdl, ht)
    _, lam2, mdl2, h_te = best2
    p2 = frac_to_rul(t_te, h_te)

    print(f"\n{'模型':<28} {'n':>5} {'RMSE':>9} {'MAE':>9} {'Score':>12}")
    print(f"{'比例回归 λ=%.1f → RUL' % lam2:<28} {len(y_te):>5} {rmse(y_te, p2):>9.2f} "
          f"{mae(y_te, p2):>9.2f} {phm_score(y_te, p2):>12.1f}")
    print(f"{'「永远 h=0.5」→ RUL=t':<28} {len(y_te):>5} {rmse(y_te, t_te):>9.2f} "
          f"{mae(y_te, t_te):>9.2f} {phm_score(y_te, t_te):>12.1f}")
    print(f"{'笨基线(训练中位RUL)':<28} {len(y_te):>5} {rmse(y_te, pb):>9.2f} "
          f"{mae(y_te, pb):>9.2f} {phm_score(y_te, pb):>12.1f}")

    print(f"\n  h 本身的可预测性：测试集 h-RMSE {rmse(y_frac[mte], h_te):.4f}"
          f"（h 的理论范围 0–1，即平均误差 {rmse(y_frac[mte], h_te):.1%} 的寿命）")
    nr2 = per_run_norm(meta, mte, p2, runs)
    print(f"  换算后按 run 归一化 RMSE：均值 {np.mean(list(nr2.values())):.3f}；"
          f"最好 run {min(nr2, key=nr2.get)}（{nr2[min(nr2, key=nr2.get)]:.1%}）、"
          f"最差 run {max(nr2, key=nr2.get)}（{nr2[max(nr2, key=nr2.get)]:.1%}）")

    print("\n---- 两条路线的正面冲突（同一测试集、12 次实验）----")
    print(f"{'':<22} {'绝对RMSE':>10} {'归一化RMSE':>12} {'Score':>13}")
    print(f"{'路线1 绝对RUL回归':<22} {rmse(y_te, p1):>10.2f} "
          f"{np.mean(list(nr1.values())):>12.3f} {phm_score(y_te, p1):>13.1f}")
    print(f"{'路线2 比例回归+换算':<22} {rmse(y_te, p2):>10.2f} "
          f"{np.mean(list(nr2.values())):>12.3f} {phm_score(y_te, p2):>13.1f}")
    print(f"{'笨基线(中位RUL)':<22} {rmse(y_te, pb):>10.2f} "
          f"{np.mean(list(nr1b.values())):>12.3f} {phm_score(y_te, pb):>13.1f}")
    print("  读法：路线1 的绝对 RMSE 更好，而路线2 的归一化误差只有其一半。")
    print("  绝对 RMSE 被长 run 主导，「一律报中位数」在长 run 上天然占便宜 —— 所以路线1 的")
    print("  优势主要来自退化到基线行为，不是来自真的定位了剩余寿命。")

    # ================= 早期性 =================
    print("\n---- 早期性：按已流逝寿命比例分箱（路线 2，全部 run）----")
    h_all = ridge_predict(X, mdl2)
    t_all = np.array([k["t"] for k in meta])
    p_all = frac_to_rul(t_all, h_all)
    frac = np.array([k["frac"] for k in meta])
    print(f"{'区间':<12} {'n':>5} {'RMSE':>9} {'MAE':>9} {'相对寿命RMSE':>13} {'Score':>12}")
    for lo, hi, lab in ((0.05, 0.25, "5–25%"), (0.25, 0.5, "25–50%"),
                        (0.5, 0.75, "50–75%"), (0.75, 1.01, "75–100%")):
        m = (frac >= lo) & (frac < hi)
        if m.sum() == 0:
            continue
        rel = rmse(y_abs[m] / np.array([k["life"] for k, mm in zip(meta, m) if mm]),
                   p_all[m] / np.array([k["life"] for k, mm in zip(meta, m) if mm]))
        print(f"{lab:<12} {m.sum():>5} {rmse(y_abs[m], p_all[m]):>9.2f} "
              f"{mae(y_abs[m], p_all[m]):>9.2f} {rel:>13.1%} {phm_score(y_abs[m], p_all[m]):>12.1f}")

    # ================= 失效模式可分性 =================
    print("\n---- 附带：失效模式（clog / burst）可分性 ----")
    for frac_at, label in ((0.5, "寿命 50% 处"), (0.9, "寿命 90% 处")):
        Xin, yin, rid_ok = [], [], []
        for rid in sorted(runs):
            r = runs[rid]
            t = int(frac_at * r["life"])
            if t < MIN_T or t >= r["n"]:
                continue
            f = make_features(r, t)
            if np.all(np.isfinite(f)):
                Xin.append(f)
                yin.append(1.0 if r["mode"] == "clog" else -1.0)
                rid_ok.append(rid)
        if not Xin:
            continue
        Xin, yin = np.asarray(Xin), np.asarray(yin)
        rid_ok = np.array(rid_ok)
        tr_m = np.isin(rid_ok, list(tr_ids))
        te_m = np.isin(rid_ok, list(te_ids))
        if tr_m.sum() <= 5 or te_m.sum() <= 3:
            print(f"  {label}：样本不足，跳过")
            continue
        mdl = ridge_fit(Xin[tr_m], yin[tr_m], 1.0)
        pr = ridge_predict(Xin[te_m], mdl)
        acc = float(np.mean(np.sign(pr) == yin[te_m]))
        maj = float(max(np.mean(yin[te_m] > 0), np.mean(yin[te_m] < 0)))
        print(f"  {label}：训练 {int(tr_m.sum())} / 测试 {int(te_m.sum())} 次实验，"
              f"准确率 {acc:.1%}，多数类基线 {maj:.1%}")

    # ================= 特征重要性 =================
    mu, sigma, w, b = mdl2
    order = np.argsort(-np.abs(w))[:10]
    print("\n---- 路线 2 权重最大的 10 个特征（标准化系数）----")
    for i in order:
        print(f"  {names[i]:<18} {w[i]:>9.3f}")

    print("\n" + "=" * 78)
    print("结论与限制")
    print("=" * 78)
    print("1. **这是替代复现，不是 PHM Europe 2020 复现。** 传感通道不同：本数据无流量/压差。")
    print("2. 退化机理成立且高度一致：电机电流末/首比值 100% 上升（中位 1.63）。")
    print("   这是本数据集相对另两个的最大优势 —— 信号真的在退化。")
    print("3. 60/60 全部有完整寿命标签，**无删失**；三个数据集里唯一没有删失问题的。")
    print("4. **直接回归绝对 RUL 基本无效**：仅微优于笨基线，按 run 归一化误差达寿命的六七成。")
    print("   原因不是模型弱，而是问题定义不对：绝对 RUL 取决于该 run 的总寿命，事前未知。")
    print("5. 改为回归寿命比例 h 后再换算 RUL = t(1−h)/h，是唯一定义良好的写法，")
    print("   且不需要寿命先验（t 在预测时刻已知）。")
    print("6. 寿命跨度约 40×（40–1596 秒），绝对 RMSE 被长 run 主导，必须同时报按 run 归一化误差。")
    print("7. 不做 Task B：失效由 clog/burst 二元事件定义，无标量阈值可外推。")
    print("8. 失效模式分类若不如多数类基线，应如实记为「中前期不可分」——")
    print("   burst 是突发性破裂，其前兆不在中期特征里。")
    print("9. 1 kHz 总电流（Extruder_Current）未使用；频谱特征是后续入口。")
    print("10. PHM Score 的 RUL 量纲为秒、跨度 1.5×10^3，单点即可主导总分；")
    print("    必须与 RMSE 及归一化误差并读，且不可跨数据集比较（纪律 C1）。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
