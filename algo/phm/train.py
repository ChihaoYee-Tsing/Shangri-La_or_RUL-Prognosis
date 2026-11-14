"""训练与评测流水线（CLI）.

用法示例::

    # 离线自检：用仿真数据跑通全部模型（含 numpy CNN-LSTM）
    python -m phm.train --dataset synthetic --model all --epochs 30 --out artifacts/synth-all

    # 用真实 NASA C-MAPSS 数据（把官方文件放到 algo/datasets/CMAPSS/ 下）
    python -m phm.train --dataset cmapss --data-dir datasets/CMAPSS --subset FD001 --model all

    # 只跑统计模型（秒级）
    python -m phm.train --dataset synthetic --model wiener,pf,similarity,mean

评测协议（与 docs/03-数据集与评测协议.md 一致）
------------------------------------------------
* 训练单元：run-to-failure 轨迹；测试单元：在最后一个观测周期预测其 RUL，与 ``RUL_*.txt`` 比较；
* RUL 标签按工程惯例做**分段线性截断**（``--clip`` 默认 125，见 phm.config.RUL_CLIP）：
  早期退化不可辨识，标签饱和在 125 可避免网络把"早期健康"当成无限寿命；
* 所有标准化统计量只用训练集计算，避免信息泄漏；
* 报告 RMSE / MAE / NASA PHM08 Score / α-λ 精度；概率模型额外报告 PICP 与 MPIW；
* **点估计用中位数而非均值**：Wiener 的 RUL 分布为重尾分布（RUL=d/μ，μ 在 0 附近概率
  被放大），均值不稳健；这一点在 docs/01 有推导说明。
"""
from __future__ import annotations

import argparse
import json
import math
import time
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

import numpy as np

from phm import config as C
from phm.dataio import compose_degradation, compose_degradation_ex, preprocess_slice, load_cmapss
from phm.metrics import (alpha_lambda_accuracy, evaluate_rul, mae, nasa_score, picp, rmse)
from phm.models.particle_filter import ParticleFilterModel
from phm.models.similarity import SimilarityRulModel
from phm.models.wiener import RandomEffectsWiener, lambda_of_t, t_of_lambda
from phm.simulate import CmapssDataset, cmapss_like


# ---------------------------------------------------------------------------
# 数据准备
# ---------------------------------------------------------------------------
def load_dataset(args) -> CmapssDataset:
    if args.dataset == "synthetic":
        return cmapss_like(n_train=args.n_train, n_test=args.n_test, seed=args.seed)
    if args.dataset == "cmapss":
        if not args.data_dir:
            raise SystemExit("--dataset cmapss 需要 --data-dir 指向 CMAPSS 数据目录")
        return load_cmapss(args.data_dir, subset=args.subset)
    raise SystemExit(f"未知数据集: {args.dataset}")


def build_series(ds: CmapssDataset, fit_units=None):
    """构造退化序列（训练/测试）与失效阈值；``fit_units`` 指定拟合用单元."""
    tr, te, thr, _stats = compose_degradation_ex(ds, train_units=fit_units)
    return tr, te, thr


def split_train_units(train_units, cal_ratio: float = 0.3, seed: int = 1):
    """把训练单元划分为**拟合集 / 校准集**（校准集完全不参与任何拟合）.

    这是标准 split conformal 的前提：校准数据必须独立于训练数据。此前实现是先
    用全部训练单元拟合模型、再从中抽一部分当校准集，模型已经"见过"校准设备，
    覆盖保证不成立。
    """
    n = len(train_units)
    if n < 8:
        raise SystemExit(f"训练单元过少（{n}），无法做独立的拟合/校准划分")
    rng = np.random.default_rng(seed)
    n_cal = max(3, int(round(n * float(cal_ratio))))
    n_cal = min(n_cal, n - 5)
    idx = rng.choice(n, size=n_cal, replace=False)
    cal_set = set(int(i) for i in idx)
    fit_units = [u for i, u in enumerate(train_units) if i not in cal_set]
    cal_units = [u for i, u in enumerate(train_units) if i in cal_set]
    return fit_units, cal_units


def cycle_axis(X: np.ndarray) -> np.ndarray:
    return np.arange(1, X.shape[0] + 1, dtype=float)


# ---------------------------------------------------------------------------
# 基线：训练集均值
# ---------------------------------------------------------------------------
def predict_mean(ds: CmapssDataset, clip: float, seed: int = 0) -> Dict[str, np.ndarray]:
    """公平的"均值基线"：预测训练单元**按测试截断协议构造的 RUL 标签均值**.

    ⚠️ 修复记录（真实缺陷）：原实现用 ``mean(min(完整寿命, clip))``，而仿真寿命
    最短也 > clip，于是基线恒等于 125 —— 等于用一个"永远预测截断上限"的弱基线
    夸大模型提升。现在按与测试单元相同的截断分布（``U(0.40, 0.95)``，至少 10 点）
    构造训练标签，再取均值，才是 RUL 任务上可比的朴素基线。
    """
    rng = np.random.default_rng(seed)
    labels = []
    for _uid, _T, X in ds.train_units:
        life = int(X.shape[0])
        cut = int(max(10, min(life - 1, round(life * rng.uniform(0.40, 0.95)))))
        labels.append(float(min(life - cut, clip)))
    mu = float(np.mean(labels)) if labels else float(clip)
    pred = np.full(len(ds.test_units), mu)
    return {"pred": pred, "lower": pred, "upper": pred,
            "note": f"训练集按测试截断协议构造的 RUL 标签均值 {mu:.1f}（{len(labels)} 台）"}


# ---------------------------------------------------------------------------
# 随机效应 Wiener（总体先验 + 在线贝叶斯更新）
# ---------------------------------------------------------------------------
def predict_wiener(ds: CmapssDataset, tr: Dict[int, np.ndarray], te: Dict[int, np.ndarray],
                   thr: float, clip: float, conf: float = C.DEFAULT_CONFIDENCE,
                   nonlinear: bool = True, fit_units=None
                   ) -> Tuple[Dict[str, np.ndarray], RandomEffectsWiener]:
    units = list(fit_units) if fit_units is not None else list(ds.train_units)
    trajs = []
    for uid, T, _X in units:
        t = cycle_axis(_X)
        x = tr[uid]
        if x.size >= 5:
            trajs.append((t, x))
    re_model = RandomEffectsWiener.fit(trajs, beta=None if nonlinear else 1.0)
    preds, lows, ups, meds = [], [], [], []
    for uid, T, X in ds.test_units:
        t = cycle_axis(X)
        x = te[uid]
        t_now, x_now = float(t[-1]), float(x[-1])
        if x_now >= thr or re_model.beta <= 0:
            prev = max(0.0, thr - x_now) / max(re_model.mu0, 1e-9)
            preds.append(min(prev, clip)); meds.append(min(prev, clip))
            lows.append(min(prev * 0.8, clip)); ups.append(min(prev * 1.2, clip))
            continue
        res = re_model.rul_distribution(t_now, x_now, threshold=thr, conf=conf, seed=0)
        med = float(res["median"])
        preds.append(min(med, clip)); meds.append(min(med, clip))
        lows.append(min(float(res["lower"]), clip)); ups.append(min(float(res["upper"]), clip))
    return ({"pred": np.asarray(meds), "lower": np.asarray(lows), "upper": np.asarray(ups),
             "params": re_model.params(),
             "note": f"β={re_model.beta:.3f}, μ0={re_model.mu0:.3e}, σμ={re_model.sigma_mu:.3e}, σ={re_model.sigma:.3e}"},
            re_model)


# ---------------------------------------------------------------------------
# 粒子滤波
# ---------------------------------------------------------------------------
def predict_pf(ds: CmapssDataset, te: Dict[int, np.ndarray], thr: float, clip: float,
               re_model: RandomEffectsWiener, conf: float = C.DEFAULT_CONFIDENCE,
               n_particles: int = C.PF_PARTICLES) -> Dict[str, np.ndarray]:
    preds, lows, ups = [], [], []
    for uid, T, X in ds.test_units:
        t = cycle_axis(X)
        x = te[uid]
        pf = ParticleFilterModel.from_population(re_model, n_particles=n_particles, seed=7)
        pf.initialize(x0=float(x[0]))
        pf.update_series(t, x)          # 观测量 = 融合退化量本身（观测噪声由 sigma_meas 建模）
        res = pf.rul_distribution(threshold=thr, conf=conf)
        preds.append(min(float(res["median"]), clip))
        lows.append(min(float(res["lower"]), clip))
        ups.append(min(float(res["upper"]), clip))
    return {"pred": np.asarray(preds), "lower": np.asarray(lows), "upper": np.asarray(ups),
            "note": f"{n_particles} 粒子，SIR + 系统重采样"}


# ---------------------------------------------------------------------------
# 相似度匹配
# ---------------------------------------------------------------------------
def predict_similarity(ds: CmapssDataset, tr: Dict[int, np.ndarray], te: Dict[int, np.ndarray],
                       clip: float, tail: int = 20, conf: float = C.DEFAULT_CONFIDENCE,
                       fit_units=None) -> Dict[str, np.ndarray]:
    units = list(fit_units) if fit_units is not None else list(ds.train_units)
    trajs = []
    for uid, T, X in units:
        t = cycle_axis(X)
        x = tr[uid]
        if x.size >= tail + 5:
            trajs.append((t, x))
    model = SimilarityRulModel.from_trajectories(trajs, tail=tail, metric="dtw")
    preds, lows, ups = [], [], []
    for uid, T, X in ds.test_units:
        t = cycle_axis(X)
        x = te[uid]
        try:
            res = model.predict(t, x, confidence=conf)
            preds.append(min(float(res["rulMedian"]), clip))
            lows.append(min(float(res["rulLower"]), clip))
            ups.append(min(float(res["rulUpper"]), clip))
        except ValueError:
            preds.append(float(clip)); lows.append(0.0); ups.append(float(clip))
    return {"pred": np.asarray(preds), "lower": np.asarray(lows), "upper": np.asarray(ups),
            "note": f"历史库 {len(trajs)} 条（仅拟合单元），尾长 {tail}，DTW + 高斯核加权"}


# ---------------------------------------------------------------------------
# 深度学习模型（numpy 手写，见 phm/models/nn_numpy.py）
# ---------------------------------------------------------------------------
def _standardize_channels(train_units):
    all_tr = np.vstack([X for _u, _T, X in train_units])
    mu = all_tr.mean(axis=0)
    sd = all_tr.std(axis=0)
    sd = np.where(sd > 1e-9, sd, 1.0)
    return mu, sd


def build_windows(X: np.ndarray, window: int, clip: float, mu, sd) -> Tuple[np.ndarray, np.ndarray]:
    """把单元的多通道数据切成 (n, window, F) 窗口，标签 = min(T - t, clip)."""
    Z = (X - mu) / sd
    T = X.shape[0]
    if T < window:
        pad = np.repeat(Z[:1], window - T, axis=0)
        Z = np.vstack([pad, Z])
        T = window
    feats, labels = [], []
    for end in range(window, T + 1):
        feats.append(Z[end - window:end])
        labels.append(min(float(T - end), clip))
    return np.asarray(feats, dtype=float), np.asarray(labels, dtype=float)


def predict_nn(ds: CmapssDataset, clip: float, window: int, epochs: int, lr: float,
               batch_size: int, hidden: int, dropout: float, arch: str, seed: int = 0,
               val_ratio: float = 0.2, fit_units=None) -> Dict[str, np.ndarray]:
    from phm.models import nn_numpy as nn          # 延迟导入：无该模块时给出清晰报错
    units = list(fit_units) if fit_units is not None else list(ds.train_units)
    mu, sd = _standardize_channels(units)
    # 按 unit 划分训练/验证，避免同一台设备同时出现在两侧
    uids = [u for u, _T, _X in units]
    rng = np.random.default_rng(seed)
    perm = rng.permutation(len(uids))
    n_val = max(1, int(round(len(uids) * val_ratio)))
    val_ids = {uids[i] for i in perm[:n_val]}
    Xtr, ytr, Xva, yva = [], [], [], []
    for uid, T, X in units:
        feats, labels = build_windows(X, window, clip, mu, sd)
        if uid in val_ids:
            Xva.append(feats); yva.append(labels)
        else:
            Xtr.append(feats); ytr.append(labels)
    Xtr = np.concatenate(Xtr); ytr = np.concatenate(ytr)
    Xva = np.concatenate(Xva); yva = np.concatenate(yva)
    ytr_n = ytr / clip; yva_n = yva / clip

    # 注意：nn_numpy 的参数名为 in_ch / T（不是 n_features / window），
    # 且模型工厂的键是 cnnlstm/cnn/lstm（无下划线）；本函数自行把 RUL 除以 clip
    # 归一化到 ~[0,1] 再训练，推理时再乘回 clip，量纲清晰。
    kind = {"cnn_lstm": "cnnlstm", "cnnlstm": "cnnlstm", "cnn": "cnn", "lstm": "lstm"}.get(arch, arch)
    model = nn.build_model(kind, in_ch=Xtr.shape[2], T=window, hidden=hidden,
                           dropout=dropout, head="regression", seed=seed)
    history = nn.fit(model, Xtr, ytr_n, Xva, yva_n, epochs=epochs, batch_size=batch_size,
                     lr=lr, seed=seed, verbose=False)
    val_rmse = float(history["val_rmse"][-1]) * clip if history.get("val_rmse") else float("nan")
    preds = []
    for uid, T, X in ds.test_units:
        feats, _labels = build_windows(X, window, clip, mu, sd)
        y = nn.predict(model, feats[-1:])           # 只用最后一个窗口（在线预测点）
        val = float(np.asarray(y[0], dtype=float).ravel()[0]) * clip
        preds.append(min(max(val, 0.0), clip))
    return {"pred": np.asarray(preds), "lower": np.asarray(preds), "upper": np.asarray(preds),
            "history": history,
            "note": f"arch={arch}, window={window}, epochs={epochs}, 训练窗口 {Xtr.shape[0]}，"
                    f"验证窗口 {Xva.shape[0]}，验证 RMSE={val_rmse:.2f}，"
                    f"参数量={history.get('n_params')}"}


# ---------------------------------------------------------------------------
# 分裂共形校准（Split Conformal Prediction）
# ---------------------------------------------------------------------------
def _re_point(re_model: RandomEffectsWiener, t: np.ndarray, x: np.ndarray, thr: float,
              clip: float) -> float:
    """用随机效应 Wiener 对一条（可截断的）轨迹给出 RUL 中位数点估计."""
    if x[-1] >= thr or re_model.beta <= 0:
        return float(min(max(0.0, thr - x[-1]) / max(re_model.mu0, 1e-9), clip))
    res = re_model.rul_distribution(float(t[-1]), float(x[-1]), threshold=thr, conf=0.9, seed=0)
    return float(min(float(res["median"]), clip))


def conformal_calibration(cal_units, stats: dict, thr: float, clip: float,
                          re_model: RandomEffectsWiener, conf: float = 0.9,
                          seed: int = 1) -> Dict[str, float]:
    """标准 split conformal：校准集**完全不参与拟合**，且"先截断、再因果预处理".

    ⚠️ 修复记录（真实缺陷 ×2）：
    1. 此前从训练单元里抽校准集，但这些设备已参与模型/标准化/阈值拟合（非独立数据），
       不满足可交换性前提；现在校准集由 :func:`split_train_units` 独立留出。
    2. 此前先对**完整寿命轨迹**做居中平滑再截断，而在线只有截断后的历史（未来观测泄漏、
       卷积末端补零边界差异）；现在先截断原始数据，再用 :func:`preprocess_slice`
       做因果预处理，与真实在线预测完全一致。

    理论依据：Vovk et al. 的共形预测（conformal prediction）；在 RUL 上的应用见
    Javanmardi & Hüllermeier, arXiv:2212.14612（保形化的 RUL 预测，给出覆盖保证）。
    做法：把训练单元按 unit 分成"训练/校准"两部分，校准部分随机截断后按与测试完全相同的
    流程预测，得到非一致性分数 :math:`s_i=|y_i-\\hat y_i|`，取
    :math:`q=\\lceil (n+1)(1-\\alpha)\\rceil/n` 分位数，则测试集区间
    :math:`[\\hat y-q,\\ \\hat y+q]` 在可交换假设下有 ≈1-α 的边际覆盖。

    这一步解决了一个真实且常见的工程缺陷：解析/Wiener 区间通常只反映**参数不确定性**，
    不含模型误差，实测覆盖率常远低于名义置信水平（本项目在仿真数据上实测原始 PICP≈0.23）。
    """
    rng = np.random.default_rng(seed)
    scores = []
    for uid, _T, X in cal_units:
        life = int(X.shape[0])
        cut = int(max(10, min(life - 1, round(life * rng.uniform(0.40, 0.95)))))
        x_cut = preprocess_slice(X[:cut], stats)   # 先截断原始数据，再因果预处理
        t_cut = np.arange(1, cut + 1, dtype=float)
        pred = _re_point(re_model, t_cut, x_cut, thr, clip)
        y = float(min(life - cut, clip))           # 与测试标签同定义
        scores.append(abs(y - pred))
    scores = np.asarray(scores, dtype=float)
    n = scores.size
    level = min(1.0, math.ceil((n + 1) * conf) / n)
    q = float(np.quantile(scores, level, method="higher"))
    return {"q": q, "nCalibration": int(n), "level": level,
            "meanScore": float(np.mean(scores)), "medianScore": float(np.median(scores))}


# ---------------------------------------------------------------------------
# 主流程
# ---------------------------------------------------------------------------
def main(argv: Optional[Sequence[str]] = None) -> int:
    ap = argparse.ArgumentParser(description="PHM 训练与评测流水线")
    ap.add_argument("--dataset", default="synthetic", choices=["synthetic", "cmapss"])
    ap.add_argument("--data-dir", default=None, help="CMAPSS 数据目录")
    ap.add_argument("--subset", default="FD001")
    ap.add_argument("--n-train", type=int, default=100)
    ap.add_argument("--n-test", type=int, default=100)
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--model", default="all",
                    help="all 或逗号分隔: mean,wiener,pf,similarity,cnn,lstm,cnn_lstm")
    ap.add_argument("--clip", type=float, default=C.RUL_CLIP, help="RUL 分段线性截断上限")
    ap.add_argument("--window", type=int, default=30)
    ap.add_argument("--epochs", type=int, default=30)
    ap.add_argument("--lr", type=float, default=1e-3)
    ap.add_argument("--batch-size", type=int, default=64)
    ap.add_argument("--hidden", type=int, default=32)
    ap.add_argument("--dropout", type=float, default=0.3)
    ap.add_argument("--confidence", type=float, default=C.DEFAULT_CONFIDENCE)
    ap.add_argument("--calibrate", action="store_true", default=True,
                    help="对 Wiener 区间做分裂共形校准（默认开启）")
    ap.add_argument("--no-calibrate", dest="calibrate", action="store_false")
    ap.add_argument("--cal-ratio", type=float, default=0.3,
                    help="校准集占训练单元比例（校准集不参与任何拟合）")
    ap.add_argument("--quick", action="store_true", help="快速模式（小样本 + 少 epoch）")
    ap.add_argument("--out", default=None, help="结果输出目录（默认 artifacts/<时间戳>）")
    ap.add_argument("--no-nn", action="store_true", help="跳过深度学习模型（无对应模块时自动跳过）")
    # ---- 双线 RUL：Python 线的监督学习训练入口 ----
    ap.add_argument("--mode", default="benchmark", choices=["benchmark", "supervised"],
                    help="benchmark=统计/深度模型评测（对应 Java 线的对照口径）；"
                         "supervised=训练 Python 线监督学习 RUL 模型（HI 由 Java 提供）")
    ap.add_argument("--sup-units", type=int, default=80, help="监督学习：HI 轨迹单元数")
    ap.add_argument("--sup-out", default=None, help="监督学习：输出目录")
    ap.add_argument("--hi-csv", default=None,
                    help="监督学习：外部真实 HI 轨迹 CSV（device_id,t,hi[,hs]）")
    args = ap.parse_args(argv)

    if args.mode == "supervised":
        from phm.supervised import load_hi_csv, train_supervised
        units = None
        if args.hi_csv:
            units = load_hi_csv(Path(args.hi_csv))
            print(f"[数据] 外部 HI 轨迹 {len(units)} 台：{args.hi_csv}")
        meta = train_supervised(units=units, seed=args.seed,
                                n_units=args.sup_units,
                                out_dir=Path(args.sup_out) if args.sup_out else None,
                                threshold_hi=C.FAILURE_THRESHOLD_HI)
        print(json.dumps({k: meta[k] for k in ("modelName", "selected", "units", "rows",
                                               "metrics", "interval", "outDir", "trainedAt")},
                         ensure_ascii=False, indent=2))
        print(f"\n[输出] 监督学习模型已落盘：{meta['outDir']}；"
              f"服务端自动加载 artifacts/supervised/latest")
        return 0

    if args.quick:
        args.n_train, args.n_test, args.epochs = 40, 30, 8
    run_id = args.out or f"artifacts/{time.strftime('%Y%m%d-%H%M%S')}-{args.dataset}"
    outdir = Path(run_id)
    outdir.mkdir(parents=True, exist_ok=True)

    t0 = time.time()
    ds = load_dataset(args)
    # 三分：拟合 / 校准 / 测试。校准集不参与模型、标准化、方向、尺度与阈值拟合。
    fit_units, cal_units = split_train_units(ds.train_units, cal_ratio=args.cal_ratio,
                                             seed=args.seed + 1)
    tr, te, thr, fusion_stats = compose_degradation_ex(ds, train_units=fit_units)
    y_true = np.clip(np.asarray(ds.test_rul, dtype=float), 0, args.clip)
    # 评审 R-01：截断真值会夸大"模型提升"。保留标准口径（clip），同时用**未截断真值**
    # 再算一套指标，二者必须同时报告；预测值本身仍按工程上限 clip。
    y_true_raw = np.asarray(ds.test_rul, dtype=float)
    print(f"[数据] 训练单元 {len(ds.train_units)} = 拟合 {len(fit_units)} + 校准 {len(cal_units)}；"
          f"测试单元 {len(ds.test_units)}，通道 {ds.n_sensors}，阈值 w={thr:.3f}，"
          f"用时 {time.time() - t0:.1f}s")

    wanted = (["mean", "wiener", "pf", "similarity", "cnn", "lstm", "cnn_lstm"]
              if args.model == "all" else [m.strip() for m in args.model.split(",") if m.strip()])
    if args.no_nn:
        wanted = [m for m in wanted if m not in ("cnn", "lstm", "cnn_lstm")]

    results: Dict[str, dict] = {}
    predictions: Dict[str, list] = {}
    re_model = None

    if "mean" in wanted:
        r = predict_mean(ds, args.clip)
        results["mean"] = _score("mean", r, y_true, y_true_raw)
        predictions["mean"] = r["pred"].tolist()
    if "wiener" in wanted or "pf" in wanted:
        r, re_model = predict_wiener(ds, tr, te, thr, args.clip, conf=args.confidence,
                                     fit_units=fit_units)
        if "wiener" in wanted:
            results["wiener"] = _score("wiener", r, y_true, y_true_raw)
            predictions["wiener"] = r["pred"].tolist()
        if args.calibrate and re_model is not None:
            cal = conformal_calibration(cal_units, fusion_stats, thr, args.clip, re_model,
                                        conf=args.confidence)
            lo = np.clip(r["pred"] - cal["q"], 0.0, args.clip)
            up = np.clip(r["pred"] + cal["q"], 0.0, args.clip)
            r_cal = dict(r, lower=lo, upper=up,
                         note=(r.get("note", "") +
                               f" | 共形校准 q={cal['q']:.2f}（校准集 {cal['nCalibration']} 台，"
                               f"名义覆盖 {args.confidence:.0%}）"))
            results["wiener+conformal"] = _score("wiener+conformal", r_cal, y_true, y_true_raw)
            results["wiener+conformal"]["conformal"] = cal
            cal["nFitUnits"] = len(fit_units)
            cal["calibrationUnitsDisjoint"] = True
            cal["causalPreprocess"] = True
            predictions["wiener+conformal"] = r["pred"].tolist()
        if "pf" in wanted and re_model is not None:
            rp = predict_pf(ds, te, thr, args.clip, re_model, conf=args.confidence)
            results["pf"] = _score("pf", rp, y_true, y_true_raw)
            predictions["pf"] = rp["pred"].tolist()
    if "similarity" in wanted:
        r = predict_similarity(ds, tr, te, args.clip, conf=args.confidence, fit_units=fit_units)
        results["similarity"] = _score("similarity", r, y_true, y_true_raw)
        predictions["similarity"] = r["pred"].tolist()
    for arch in ("cnn", "lstm", "cnn_lstm"):
        if arch not in wanted:
            continue
        try:
            r = predict_nn(ds, args.clip, args.window, args.epochs, args.lr, args.batch_size,
                           args.hidden, args.dropout, arch, seed=args.seed, fit_units=fit_units)
        except ImportError as exc:
            print(f"[跳过] {arch}: {exc}")
            continue
        results[arch] = _score(arch, r, y_true, y_true_raw)
        predictions[arch] = r["pred"].tolist()

    # ---------------- 输出 ----------------
    print("\n=== 评测结果（点估计=中位数；RUL 截断上限 %.0f）===" % args.clip)
    header = f"{'模型':<12}{'RMSE':>9}{'MAE':>9}{'Score':>12}{'α-λ@0.1':>10}{'PICP':>8}{'MPIW':>9}"
    print(header)
    print("-" * len(header))
    for name, m in results.items():
        print(f"{name:<12}{m['rmse']:>9.2f}{m['mae']:>9.2f}{m['score']:>12.1f}"
              f"{m.get('alpha_lambda@0.1', float('nan')):>10.3f}"
              f"{m.get('picp', float('nan')):>8.3f}{m.get('mpiw', float('nan')):>9.1f}")

    # R-01：未截断真值口径（同一预测值，只换评估真值）——用于检验"提升"是否来自截断
    print("\n--- 未截断真值口径（同一预测，仅评估真值不截断；预测仍受 clip 上限）---")
    h2 = f"{'模型':<12}{'RMSE_raw':>10}{'MAE_raw':>9}{'Score_raw':>12}{'Bias_raw':>10}"
    print(h2)
    print("-" * len(h2))
    for name, m in results.items():
        if "rmse_raw" not in m:
            continue
        print(f"{name:<12}{m['rmse_raw']:>10.2f}{m['mae_raw']:>9.2f}"
              f"{m['score_raw']:>12.1f}{m['bias_raw']:>10.2f}")

    payload = {
        "runId": Path(run_id).name,
        "dataset": args.dataset, "subset": args.subset if args.dataset == "cmapss" else None,
        "nTrain": len(ds.train_units), "nTest": len(ds.test_units),
        "sensorCount": ds.n_sensors, "clip": args.clip, "window": args.window,
        "epochs": args.epochs, "threshold": thr,
        "yTrue": y_true.tolist(), "yTrueRaw": y_true_raw.tolist(),
        "metrics": results,
        "metricsRaw": {k: {kk: v[kk] for kk in ("rmse_raw", "mae_raw", "score_raw", "bias_raw")
                           if kk in v} for k, v in results.items()},
        "evalNote": ("metrics=按 clip 截断真值（标准基准口径）；metricsRaw=未截断真值口径。"
                     "两者必须同时报告，禁止只报对模型有利的口径。"),
        "predictions": predictions,
        "seed": args.seed,
        "timestamp": time.strftime("%Y-%m-%d %H:%M:%S"),
        "elapsedSec": round(time.time() - t0, 1),
        "note": ("仿真数据仅用于流水线验证；论文精度必须用真实 C-MAPSS/PRONOSTIA/XJTU-SY 数据复现"
                 if args.dataset == "synthetic" else "真实数据评测"),
    }
    (outdir / "metrics.json").write_text(json.dumps(payload, ensure_ascii=False, indent=2),
                                         encoding="utf-8")
    print(f"\n[输出] 结果已写入 {outdir / 'metrics.json'}（用时 {time.time() - t0:.1f}s）")
    return 0


def _score(name: str, r: Dict[str, np.ndarray], y_true: np.ndarray,
           y_true_raw: np.ndarray | None = None) -> dict:
    pred = np.asarray(r["pred"], dtype=float)
    lower = np.asarray(r.get("lower", pred), dtype=float)
    upper = np.asarray(r.get("upper", pred), dtype=float)
    m = evaluate_rul(y_true, pred, lower if np.any(upper > lower) else None,
                     upper if np.any(upper > lower) else None)
    out = {"rmse": round(rmse(y_true, pred), 3), "mae": round(mae(y_true, pred), 3),
           "score": round(nasa_score(y_true, pred), 2),
           "alpha_lambda@0.1": round(alpha_lambda_accuracy(y_true, pred, 0.10), 4),
           "bias": round(float(np.mean(pred - y_true)), 3),
           "note": r.get("note", "")}
    if y_true_raw is not None:
        out["rmse_raw"] = round(rmse(y_true_raw, pred), 3)
        out["mae_raw"] = round(mae(y_true_raw, pred), 3)
        out["score_raw"] = round(nasa_score(y_true_raw, pred), 2)
        out["bias_raw"] = round(float(np.mean(pred - y_true_raw)), 3)
    if np.any(upper > lower):
        out["picp"] = round(picp(y_true, lower, upper), 4)
        out["mpiw"] = round(float(np.mean(upper - lower)), 2)
    if "history" in r:
        out["history"] = r["history"]
    if "params" in r:
        out["params"] = r["params"]
    return out


if __name__ == "__main__":
    raise SystemExit(main())
