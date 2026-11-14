"""RUL 预测与特征评价指标.

参考文献
--------
[1] Saxena A, Celaya J, Saha B, Saha S, Goebel K. On applying the prognostic performance
    metrics. Annual Conference of the PHM Society, 2009, 1(1).
    —— NASA PHM08 非对称评分函数、α-λ 精度。
[2] Saxena A, Celaya J, Balaban E, Goebel K, Saha B, Saha S, Schwabacher M.
    Metrics for offline evaluation of prognostic performance.
    International Journal of Prognostics and Health Management, 2010, 1(1): 4-23.
[3] Coble J B, Hines J W. Applying the general path model to estimation of remaining
    useful life. PHM Society Annual Conference, 2009（无 DOI）.
    http://www.papers.phmsociety.org/index.php/phmconf/article/view/1404
    —— 单调性(Monotonicity)、趋势性(Trendability)、鲁棒性(Robustness) 三个特征评价准则。
    （注：该文的 IJPHM 期刊版本未被本次检索核实，故只引用已核实的 PHM Society 会议版本。）
[4] Javed K, Gouriveau R, Zerhouni N, Nectoux P. A feature extraction procedure based on
    trigonometric functions and a feature selection algorithm for prognostics.
    IEEE Transactions on Instrumentation and Measurement, 2015, 64(11): 2871-2882.
    —— 特征筛选综合准则 crit = w1*Mon + w2*Tre + w3*Rob。

说明：NASA PHM08 评分函数对**滞后预测**（预测 RUL 偏大，即该修没修）的惩罚远大于
超前预测，工程上更安全；本模块同时输出 RMSE/MAE/Score/PICP 以便论文对照。
"""
from __future__ import annotations

from typing import Optional, Sequence

import numpy as np

__all__ = [
    "rmse", "mae", "mse", "nasa_score", "picp", "mpiw", "alpha_lambda_accuracy",
    "monotonicity", "trendability", "robustness", "feature_criterion",
    "evaluate_rul", "evaluate_health_index",
]


# ---------------------------------------------------------------------------
# 基础误差指标
# ---------------------------------------------------------------------------
def rmse(y_true, y_pred) -> float:
    """均方根误差 RMSE = sqrt(mean((y-ŷ)^2))，RUL 预测最常用指标[1][2]."""
    y_true = np.asarray(y_true, dtype=float)
    y_pred = np.asarray(y_pred, dtype=float)
    return float(np.sqrt(np.mean((y_true - y_pred) ** 2)))


def mae(y_true, y_pred) -> float:
    """平均绝对误差 MAE = mean(|y-ŷ|)."""
    y_true = np.asarray(y_true, dtype=float)
    y_pred = np.asarray(y_pred, dtype=float)
    return float(np.mean(np.abs(y_true - y_pred)))


def mse(y_true, y_pred) -> float:
    y_true = np.asarray(y_true, dtype=float)
    y_pred = np.asarray(y_pred, dtype=float)
    return float(np.mean((y_true - y_pred) ** 2))


def nasa_score(y_true, y_pred) -> float:
    """NASA PHM08 非对称评分函数[1][2].

    令 ``d = ŷ - y``（正数表示预测剩余寿命偏大、即"过度乐观"）::

        S = Σ  exp(-d/13) - 1,   d < 0    （超前预测，惩罚较小）
        S = Σ  exp( d/10) - 1,   d >= 0   （滞后预测，惩罚较大）

    分值越小越好，0 为完美预测。
    """
    y_true = np.asarray(y_true, dtype=float)
    y_pred = np.asarray(y_pred, dtype=float)
    d = y_pred - y_true
    # P0 修复：单点误差先截断，避免 exp 溢出（真实数据曾出现 1e172/1e243）。
    # 截断会改变极端样本的 Score，因此调用方应同时报告被截断样本数；
    # 这里保持返回标量以兼容既有调用。
    d = np.clip(d, -300.0, 300.0)
    s = np.where(d < 0, np.exp(-d / 13.0) - 1.0, np.exp(d / 10.0) - 1.0)
    return float(np.sum(s))


# ---------------------------------------------------------------------------
# 区间预测指标
# ---------------------------------------------------------------------------
def picp(y_true, lower, upper) -> float:
    """Prediction Interval Coverage Probability：真值落入区间的比例（越大越好）[2]."""
    y_true = np.asarray(y_true, dtype=float)
    lower = np.asarray(lower, dtype=float)
    upper = np.asarray(upper, dtype=float)
    return float(np.mean((y_true >= lower) & (y_true <= upper)))


def mpiw(lower, upper) -> float:
    """Mean Prediction Interval Width：平均区间宽度（同覆盖率下越小越好）."""
    return float(np.mean(np.asarray(upper, dtype=float) - np.asarray(lower, dtype=float)))


def alpha_lambda_accuracy(y_true, y_pred, alpha: float = 0.10) -> float:
    """α-λ 精度[1]：判定 |ŷ-y| / y ≤ α 的比例，即区间 [(1-α)·y, (1+α)·y] 的覆盖率。

    等价于区间 [ (1-α)·y , (1+α)·y ] 的覆盖率；α 越小要求越严。
    """
    y_true = np.asarray(y_true, dtype=float)
    y_pred = np.asarray(y_pred, dtype=float)
    ok = (y_pred <= (1.0 + alpha) * y_true) & (y_pred >= (1.0 - alpha) * y_true)
    return float(np.mean(ok))


# ---------------------------------------------------------------------------
# 退化特征评价准则（Coble & Hines 2009, PHM Society[3]）
# ---------------------------------------------------------------------------
def monotonicity(x: Sequence[float]) -> float:
    """单调性 Mon = |(#正增量 - #负增量) / (n-1)| ∈ [0,1]，越大越单调."""
    x = np.asarray(x, dtype=float)
    if x.size < 2:
        return 0.0
    d = np.diff(x)
    pos = float(np.sum(d > 0))
    neg = float(np.sum(d < 0))
    return abs(pos - neg) / (x.size - 1)


def trendability(t: Sequence[float], x: Sequence[float]) -> float:
    """趋势性 Tre = |corr(t, x)| ∈ [0,1]，衡量与时间的线性相关强度[3]."""
    t = np.asarray(t, dtype=float)
    x = np.asarray(x, dtype=float)
    if t.size < 3 or np.std(t) < 1e-12 or np.std(x) < 1e-12:
        return 0.0
    return float(abs(np.corrcoef(t, x)[0, 1]))


def robustness(t: Sequence[float], x: Sequence[float], model: str = "linear") -> float:
    """鲁棒性 Rob = (1/n)·Σ exp(-|x_k - x̂_k| / |x_k|) ∈ (0,1]，越大越平滑[3].

    ``x̂`` 由通用路径模型(general path model)拟合得到，这里取线性/指数趋势拟合，
    残差越小说明该特征受噪声干扰越小。
    """
    t = np.asarray(t, dtype=float)
    x = np.asarray(x, dtype=float)
    if x.size < 3:
        return 0.0
    if model == "exp":
        y = np.log(np.clip(x, 1e-9, None))
        k, b = np.polyfit(t, y, 1)
        x_hat = np.exp(k * t + b)
    else:
        k, b = np.polyfit(t, x, 1)
        x_hat = k * t + b
    denom = np.clip(np.abs(x), 1e-9, None)
    return float(np.mean(np.exp(-np.abs(x - x_hat) / denom)))


def feature_criterion(t, x, w=(0.5, 0.3, 0.2), model: str = "linear") -> dict:
    """特征筛选综合准则 crit = w1·Mon + w2·Tre + w3·Rob[4]，越大越适合做退化指标."""
    mon = monotonicity(x)
    tre = trendability(t, x)
    rob = robustness(t, x, model=model)
    crit = w[0] * mon + w[1] * tre + w[2] * rob
    return {"monotonicity": mon, "trendability": tre, "robustness": rob, "criterion": crit}


# ---------------------------------------------------------------------------
# 汇总
# ---------------------------------------------------------------------------
def evaluate_rul(y_true, y_pred, lower=None, upper=None, alpha: float = 0.10) -> dict:
    """RUL 预测统一评价（论文表格直接用这个 dict）."""
    out = {
        "rmse": rmse(y_true, y_pred),
        "mae": mae(y_true, y_pred),
        "score": nasa_score(y_true, y_pred),
        f"alpha_lambda@{alpha:g}": alpha_lambda_accuracy(y_true, y_pred, alpha),
        "n": int(np.asarray(y_true).size),
        "bias": float(np.mean(np.asarray(y_pred, float) - np.asarray(y_true, float))),
    }
    if lower is not None and upper is not None:
        out["picp"] = picp(y_true, lower, upper)
        out["mpiw"] = mpiw(lower, upper)
    return out


def evaluate_health_index(hi_pred, hi_true) -> dict:
    """健康指数评价：RMSE/MAE/相关系数（有真值 HI 时使用，例如仿真数据）."""
    hi_pred = np.asarray(hi_pred, dtype=float)
    hi_true = np.asarray(hi_true, dtype=float)
    r = 0.0
    if hi_pred.size > 2 and np.std(hi_pred) > 1e-12 and np.std(hi_true) > 1e-12:
        r = float(np.corrcoef(hi_pred, hi_true)[0, 1])
    return {"rmse": rmse(hi_true, hi_pred), "mae": mae(hi_true, hi_pred), "pearson_r": r}
