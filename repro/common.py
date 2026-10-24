# -*- coding: utf-8 -*-
"""复现用的公共工具：指标、基线、简单模型（仅依赖 numpy）。

指标口径与项目 `docs/01` §4 一致：
  - RMSE / MAE
  - NASA PHM08 非对称评分：d = 预测 RUL − 真实 RUL
        d < 0（偏早，安全）: exp(−d/13) − 1
        d ≥ 0（偏晚，危险）: exp( d/10) − 1
    注意：样本极少时单个离群点即可主导总分，必须与 RMSE 成对报告。
"""
from __future__ import annotations

from typing import Sequence

import numpy as np

__all__ = [
    "rmse", "mae", "phm_score", "phm_score_terms",
    "median_baseline", "ridge_fit", "ridge_predict",
    "loglinear_fit", "linear_fit", "extrapolate_to_threshold",
]


# ----------------------------------------------------------------------------
# 指标
# ----------------------------------------------------------------------------

def rmse(y_true: Sequence[float], y_pred: Sequence[float]) -> float:
    t = np.asarray(y_true, dtype=float)
    p = np.asarray(y_pred, dtype=float)
    ok = np.isfinite(t) & np.isfinite(p)
    if ok.sum() == 0:
        return float("nan")
    return float(np.sqrt(np.mean((p[ok] - t[ok]) ** 2)))


def mae(y_true: Sequence[float], y_pred: Sequence[float]) -> float:
    t = np.asarray(y_true, dtype=float)
    p = np.asarray(y_pred, dtype=float)
    ok = np.isfinite(t) & np.isfinite(p)
    if ok.sum() == 0:
        return float("nan")
    return float(np.mean(np.abs(p[ok] - t[ok])))


def phm_score_terms(y_true: Sequence[float], y_pred: Sequence[float]) -> np.ndarray:
    """逐样本 PHM08 评分项。d = pred − true。

    对 d 做 [-120, 120] 截断，避免 exp 溢出成 inf（截断点的分值已达 1e5 量级，
    再大也只是「极差」与「更差」的区别，不影响排序结论）。
    """
    t = np.asarray(y_true, dtype=float)
    p = np.asarray(y_pred, dtype=float)
    d = np.clip(p - t, -120.0, 120.0)
    out = np.where(d < 0, np.exp(-d / 13.0) - 1.0, np.exp(d / 10.0) - 1.0)
    out[~np.isfinite(np.asarray(y_true, dtype=float) - np.asarray(y_pred, dtype=float))] = np.nan
    out[~np.isfinite(d)] = np.nan
    return out


def phm_score(y_true: Sequence[float], y_pred: Sequence[float]) -> float:
    """PHM08 总分（求和，不是平均）。"""
    s = phm_score_terms(y_true, y_pred)
    if np.all(~np.isfinite(s)):
        return float("nan")
    return float(np.nansum(s))


# ----------------------------------------------------------------------------
# 基线
# ----------------------------------------------------------------------------

def median_baseline(y_train: Sequence[float]) -> float:
    """笨基线：一律预测训练集的中位 RUL。"""
    y = np.asarray(y_train, dtype=float)
    y = y[np.isfinite(y)]
    return float(np.median(y)) if y.size else float("nan")


# ----------------------------------------------------------------------------
# 线性 / 对数线性拟合（用于单条退化轨迹外推）
# ----------------------------------------------------------------------------

def linear_fit(x: Sequence[float], y: Sequence[float]):
    """最小二乘直线 y = a·x + b。返回 (a, b, r2)。"""
    x = np.asarray(x, dtype=float)
    y = np.asarray(y, dtype=float)
    ok = np.isfinite(x) & np.isfinite(y)
    x, y = x[ok], y[ok]
    n = x.size
    if n < 2 or np.ptp(x) == 0:
        return float("nan"), float("nan"), float("nan")
    A = np.column_stack([x, np.ones(n)])
    coef, *_ = np.linalg.lstsq(A, y, rcond=None)
    pred = A @ coef
    ss_res = float(np.sum((y - pred) ** 2))
    ss_tot = float(np.sum((y - y.mean()) ** 2))
    r2 = 1.0 - ss_res / ss_tot if ss_tot > 0 else float("nan")
    return float(coef[0]), float(coef[1]), r2


def loglinear_fit(x: Sequence[float], y: Sequence[float]):
    """对数线性：ln y = a·x + b（要求 y > 0）。返回 (a, b, r2)。"""
    x = np.asarray(x, dtype=float)
    y = np.asarray(y, dtype=float)
    ok = np.isfinite(x) & np.isfinite(y) & (y > 0)
    x, y = x[ok], y[ok]
    if x.size < 2:
        return float("nan"), float("nan"), float("nan")
    return linear_fit(x, np.log(y))


def extrapolate_to_threshold(
    x: Sequence[float],
    y: Sequence[float],
    threshold: float,
    mode: str = "loglinear",
    x_last: float | None = None,
    max_extrap: float = 1e4,
) -> float:
    """拟合退化轨迹并外推到阈值，返回「从 x_last 到穿越阈值还需多少 x」。

    返回 nan 表示：拟合失败、斜率方向不对（不会穿越）、或超出 max_extrap。
    """
    x = np.asarray(x, dtype=float)
    y = np.asarray(y, dtype=float)
    if x_last is None:
        x_last = float(x[np.isfinite(x)][-1]) if np.isfinite(x).any() else float("nan")

    if mode == "linear":
        a, b, _ = linear_fit(x, y)
        if not np.isfinite(a) or a <= 0:
            return float("nan")
        x_cross = (threshold - b) / a
    else:
        a, b, _ = loglinear_fit(x, y)
        if not np.isfinite(a) or a <= 0:
            return float("nan")
        x_cross = (np.log(threshold) - b) / a

    remain = x_cross - x_last
    if not np.isfinite(remain) or remain < 0 or remain > max_extrap:
        return float("nan")
    return float(remain)


# ----------------------------------------------------------------------------
# 极简岭回归（避免引入 sklearn）
# ----------------------------------------------------------------------------

def ridge_fit(X: np.ndarray, y: np.ndarray, lam: float = 1.0):
    """标准化 + 岭回归。返回 (mu, sigma, w, b)。"""
    X = np.asarray(X, dtype=float)
    y = np.asarray(y, dtype=float)
    mu = X.mean(axis=0)
    sigma = X.std(axis=0, ddof=1)
    sigma[sigma == 0] = 1.0
    Xs = (X - mu) / sigma
    n, d = Xs.shape
    A = Xs.T @ Xs + lam * np.eye(d)
    w = np.linalg.solve(A, Xs.T @ (y - y.mean()))
    b = float(y.mean())
    return mu, sigma, w, b


def ridge_predict(X: np.ndarray, model) -> np.ndarray:
    mu, sigma, w, b = model
    Xs = (np.asarray(X, dtype=float) - mu) / sigma
    return Xs @ w + b
