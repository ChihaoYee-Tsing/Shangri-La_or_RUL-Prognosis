# -*- coding: utf-8 -*-
"""多 seed 聚合与配对 bootstrap 显著性（评审 R-02）.

设计要点
--------
1. 每个 seed 独立生成数据、划分拟合/校准/测试、训练与预测；
2. 均值±std 只在**同一指标、同一模型**的跨 seed 上统计；
3. 配对 bootstrap 在**测试单元**上重采样（每个 seed 内独立重采样后取 seed 平均），
   比较两个模型在同一批单元上的 RMSE/MAE 差异；CI 不跨 0 才可称"显著"；
4. 同时支持 clip 真值与未截断真值（``yTrueRaw``）两套口径。

注意：本模块只做统计聚合，不做任何"自动选最优 seed"之类的操作。
"""
from __future__ import annotations

import json
import pathlib
from typing import Dict, List, Optional, Sequence, Tuple

import numpy as np

#: 需要聚合的指标（存在才聚合）
METRIC_KEYS = ("rmse", "mae", "score", "alpha_lambda@0.1", "bias",
               "rmse_raw", "mae_raw", "score_raw", "bias_raw", "picp", "mpiw")


def mean_std(values: Sequence[float]) -> Dict[str, Optional[float]]:
    """跨 seed 的均值/标准差（样本标准差，n-1）；忽略非有限值."""
    a = np.asarray([v for v in values if v is not None], dtype=float)
    a = a[np.isfinite(a)]
    if a.size == 0:
        return {"mean": None, "std": None, "n": 0}
    return {"mean": float(a.mean()),
            "std": float(a.std(ddof=1)) if a.size > 1 else 0.0,
            "n": int(a.size)}


def _errors(pred: np.ndarray, truth: np.ndarray) -> Tuple[np.ndarray, np.ndarray]:
    pred = np.asarray(pred, dtype=float).ravel()
    truth = np.asarray(truth, dtype=float).ravel()
    if pred.size != truth.size:
        raise ValueError(f"预测长度({pred.size}) 与真值长度({truth.size}) 不一致")
    return (pred - truth) ** 2, np.abs(pred - truth)


def paired_bootstrap(runs: List[dict], model: str, ref: str,
                     n_boot: int = 2000, seed: int = 0,
                     use_raw: bool = False) -> Dict[str, object]:
    """配对 bootstrap：同一测试单元上 model vs ref 的 RMSE/MAE 差异及 95%CI.

    ``runs`` 为 :func:`load_run` 的返回值列表（每个 seed 一个）。
    delta = model - ref，负值表示 model 误差更小（更好）。
    """
    per_seed = []
    for r in runs:
        truth = r.get("yTrueRaw") if use_raw and r.get("yTrueRaw") is not None else r.get("yTrue")
        if truth is None:
            raise ValueError("run 缺少 yTrue/yTrueRaw")
        pa = r["predictions"][model]
        pb = r["predictions"][ref]
        se_a, ae_a = _errors(pa, truth)
        se_b, ae_b = _errors(pb, truth)
        per_seed.append((se_a, se_b, ae_a, ae_b))

    # 点估计：每个 seed 的 RMSE/MAE，再对 seed 取平均
    point_rmse = float(np.mean([np.sqrt(a.mean()) - np.sqrt(b.mean())
                                for a, b, _, _ in per_seed]))
    point_mae = float(np.mean([x.mean() - y.mean()
                               for _, _, x, y in per_seed]))

    rng = np.random.default_rng(seed)
    d_rmse: List[float] = []
    d_mae: List[float] = []
    for _ in range(int(n_boot)):
        rs, ms = [], []
        for se_a, se_b, ae_a, ae_b in per_seed:
            n = se_a.size
            idx = rng.integers(0, n, n)
            rs.append(float(np.sqrt(se_a[idx].mean()) - np.sqrt(se_b[idx].mean())))
            ms.append(float(ae_a[idx].mean() - ae_b[idx].mean()))
        d_rmse.append(float(np.mean(rs)))
        d_mae.append(float(np.mean(ms)))

    def _ci(xs: List[float]) -> List[float]:
        return [float(np.quantile(xs, 0.025)), float(np.quantile(xs, 0.975))]

    ci_rmse = _ci(d_rmse)
    ci_mae = _ci(d_mae)
    return {
        "model": model, "reference": ref,
        "deltaRmse": round(point_rmse, 4),
        "ci95Rmse": [round(ci_rmse[0], 4), round(ci_rmse[1], 4)],
        "rmseSignificant": bool(ci_rmse[0] > 0 or ci_rmse[1] < 0),
        "deltaMae": round(point_mae, 4),
        "ci95Mae": [round(ci_mae[0], 4), round(ci_mae[1], 4)],
        "maeSignificant": bool(ci_mae[0] > 0 or ci_mae[1] < 0),
        "nSeeds": len(per_seed), "nBoot": int(n_boot),
        "truth": "raw" if use_raw else "clip",
    }


def load_run(path: str | pathlib.Path) -> dict:
    """读取一次 train.py 运行的 metrics.json."""
    p = pathlib.Path(path)
    if p.is_dir():
        p = p / "metrics.json"
    data = json.loads(p.read_text(encoding="utf-8"))
    if "metrics" not in data or "predictions" not in data:
        raise ValueError(f"{p} 不是 train.py 的输出（缺少 metrics/predictions）")
    return data


def aggregate_runs(run_dirs: Sequence[str | pathlib.Path],
                   compare_to: Sequence[str] = ("mean", "wiener"),
                   n_boot: int = 2000, seed: int = 0) -> dict:
    """聚合多个 seed 的运行结果：均值±std + 配对 bootstrap 显著性."""
    runs = [load_run(p) for p in run_dirs]
    if not runs:
        raise ValueError("没有可聚合的运行结果")

    model_sets = [set(r["metrics"].keys()) for r in runs]
    models = sorted(set.intersection(*model_sets))
    seeds: List[int] = [int(r.get("seed", i)) if r.get("seed") is not None else i
                        for i, r in enumerate(runs)]

    stats: Dict[str, Dict[str, object]] = {}
    for model in models:
        per_metric: Dict[str, dict] = {}
        for key in METRIC_KEYS:
            vals = [r["metrics"][model].get(key) for r in runs]
            if any(v is not None for v in vals):
                per_metric[key] = mean_std(vals)
        stats[model] = per_metric

    comparisons: List[dict] = []
    for ref in compare_to:
        if ref not in models:
            continue
        for model in models:
            if model == ref:
                continue
            for use_raw in (False, True):
                if use_raw and not any(r.get("yTrueRaw") is not None for r in runs):
                    continue
                try:
                    comparisons.append(paired_bootstrap(runs, model, ref,
                                                        n_boot=n_boot, seed=seed,
                                                        use_raw=use_raw))
                except (KeyError, ValueError):
                    continue

    return {
        "seeds": seeds, "nSeeds": len(runs),
        "models": models,
        "metrics": stats,
        "comparisons": comparisons,
        "note": ("均值±std 为跨 seed 统计；配对 bootstrap 在每个 seed 内重采样测试单元后取平均，"
                 "CI 跨 0 即不能声称显著。clip/raw 两种真值口径分别报告。"),
    }


def format_table(agg: dict) -> str:
    """把聚合结果格式化为控制台表格."""
    lines = [f"多 seed 聚合（nSeeds={agg['nSeeds']}，seeds={agg['seeds']}）",
             f"{'模型':<14}{'RMSE(mean±std)':>22}{'MAE(mean±std)':>22}{'PICP':>8}"]
    for model, ms in sorted(agg["metrics"].items()):
        def fmt(key: str) -> str:
            s = ms.get(key) or {}
            if s.get("mean") is None:
                return "—"
            return f"{s['mean']:.2f}±{s['std']:.2f}"
        picp = ms.get("picp") or {}
        lines.append(f"{model:<14}{fmt('rmse'):>22}{fmt('mae'):>22}"
                     f"{(picp.get('mean') or float('nan')):>8.3f}")
    if agg.get("comparisons"):
        lines.append("")
        lines.append("配对 bootstrap（delta = model - reference；负值=更好；CI 跨 0 即不显著）")
        for c in agg["comparisons"]:
            lines.append(
                f"  {c['model']:<14} vs {c['reference']:<7} [{c['truth']}] "
                f"dRMSE={c['deltaRmse']:+.2f} CI[{c['ci95Rmse'][0]:+.2f},{c['ci95Rmse'][1]:+.2f}] "
                f"{'显著' if c['rmseSignificant'] else '不显著'}")
    return "\n".join(lines)
