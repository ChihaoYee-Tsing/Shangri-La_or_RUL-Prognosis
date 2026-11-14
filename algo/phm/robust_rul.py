# -*- coding: utf-8 -*-
"""鲁棒单轨迹 RUL（低频、噪声大、非严格单调）.

旧实现的三个致命行为（对应 repro 图）：
1. μ = ΣΔx/ΣΔΛ 在锯齿噪声上会估成 0/负数，随后直接返回 RUL=0；
2. 用最后一个原始点当 x0，单点谷值会把距离阈值放大；
3. 非线性 β 在短序列/抖动上外推，区间爆炸甚至给出相反趋势。

策略：对「原始/中值滤波」×「线性/受约束非线性」四个候选做**尾段外推验证**，
选尾段误差最小的；若全部失败，退回稳健斜率；用趋势在 t_now 的值算距离；
漂移非正时返回封顶 RUL，绝不假装已失效返回 0。
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Dict, Optional, Sequence

import numpy as np

from phm.models.wiener import WienerModel, lambda_of_t, t_of_lambda


@dataclass
class RobustFit:
    mu: float
    sigma: float
    beta: float = 1.0
    tscale: float = 1.0
    x_last: float = 0.0
    x_raw_last: float = 0.0
    method: str = "mle"
    positive: bool = True
    slope_ols: float = 0.0
    slope_theil: float = 0.0
    params: Dict[str, float] = field(default_factory=dict)


def _median_filter(y: np.ndarray, k: int) -> np.ndarray:
    k = max(3, int(k) | 1)
    if y.size < 3:
        return y.copy()
    pad = k // 2
    yp = np.pad(y, (pad, pad), mode="edge")
    out = np.empty_like(y)
    for i in range(y.size):
        out[i] = float(np.median(yp[i:i + k]))
    return out


def _theil_sen(t: np.ndarray, y: np.ndarray) -> float:
    n = t.size
    if n < 3:
        return 0.0
    min_gap = max(1, n // 20)
    slopes = []
    for i in range(0, n - min_gap):
        dt = t[i + min_gap:] - t[i]
        ok = dt > 1e-12
        if np.any(ok):
            slopes.append((y[i + min_gap:][ok] - y[i]) / dt[ok])
    if not slopes:
        return 0.0
    return float(np.median(np.concatenate(slopes)))


def _ols(t: np.ndarray, y: np.ndarray) -> float:
    t0 = t - t.mean()
    den = float(np.sum(t0 * t0))
    return 0.0 if den <= 0 else float(np.sum(t0 * (y - y.mean())) / den)


def _candidate(t: np.ndarray, xs: np.ndarray, beta, penalty: float):
    """在 80% 点上拟合，外推最后 20% 打分；再全量重拟合."""
    n = t.size
    split = max(8, int(round(n * 0.8)))
    split = min(split, n - 3)
    if split < 6:
        return None
    try:
        m0 = WienerModel.fit(t[:split], xs[:split], beta=beta)
    except Exception:
        return None
    if not (m0.mu > 0):
        return None
    pred = m0.x0 + m0.mu * lambda_of_t(t[split:], m0.beta, m0.tscale)
    rmse = float(np.sqrt(np.mean((pred - xs[split:]) ** 2)))
    scale = float(np.std(xs)) or 1.0
    score = rmse / scale + penalty
    try:
        m = WienerModel.fit(t, xs, beta=beta)
    except Exception:
        return None
    if not (m.mu > 0):
        return None
    return score, m


def robust_fit(t: Sequence[float], x: Sequence[float], threshold: float,
               allow_nonlinear: bool = True) -> RobustFit:
    t = np.asarray(t, dtype=float).ravel()
    x = np.asarray(x, dtype=float).ravel()
    if t.size != x.size:
        raise ValueError("t 与 x 长度不一致")
    ok = np.isfinite(t) & np.isfinite(x)
    t, x = t[ok], x[ok]
    order = np.argsort(t, kind="stable")
    t, x = t[order], x[order]
    _, idx = np.unique(t, return_index=True)
    t, x = t[idx], x[idx]
    if t.size < 10:
        raise ValueError(f"退化序列过短（{t.size} < 10）")

    # 优先保留“原始序列上的 MLE”：单调/平滑场景（电池、线性磨损）这是最贴合论文的估计；
    # 只有 MLE 失效（μ≤0 或 β 越界）时才走平滑/稳健兜底。
    for beta_try in (None, 1.0):
        try:
            m = WienerModel.fit(t, x, beta=beta_try)
        except Exception:
            continue
        if m.mu > 0:
            if beta_try is None and not (0.8 <= m.beta <= 1.6):
                continue
            # 与 Java MLE 路径一致：当前水平用最后一个观测，保持论文公式一致
            x_trend = float(x[-1])
            return RobustFit(mu=float(m.mu), sigma=float(m.sigma), beta=float(m.beta),
                             tscale=float(m.tscale), x_last=x_trend, x_raw_last=float(x[-1]),
                             method="mle-raw" if beta_try != 1.0 else "mle-raw-linear",
                             positive=True, slope_ols=0.0, slope_theil=0.0,
                             params={"xTrend": x_trend, "data": "raw"})

    win = max(5, int(round(t.size * 0.10)))
    xs_smooth = _median_filter(x, win)
    slope_theil = _theil_sen(t, xs_smooth)
    slope_ols = _ols(t, xs_smooth)
    d = np.diff(xs_smooth)
    mono = float(np.mean(d >= -1e-9)) if d.size else 0.0

    cands = []
    for smooth, xs in ((False, x), (True, xs_smooth)):
        for beta, pen in ((1.0, 0.0), (None, 0.02)):
            if beta is None and (not allow_nonlinear or t.size < 20):
                continue
            c = _candidate(t, xs, beta, pen)
            if c is None:
                continue
            m = c[1]
            if beta is None and not (0.8 <= m.beta <= 1.6):
                continue
            cands.append((c[0], m, "raw" if not smooth else "smooth",
                          "lin" if beta == 1.0 else "nl"))
    if cands:
        cands.sort(key=lambda z: z[0])
        _, m, data, kind = cands[0]
        lam_now = float(lambda_of_t(t[-1], m.beta, m.tscale))
        x_trend = float(m.x0 + m.mu * lam_now)
        return RobustFit(mu=float(m.mu), sigma=float(m.sigma), beta=float(m.beta),
                         tscale=float(m.tscale), x_last=x_trend, x_raw_last=float(x[-1]),
                         method=f"mle-{kind}-{data}", positive=True,
                         slope_ols=slope_ols, slope_theil=slope_theil,
                         params={"slopeOLS": slope_ols, "slopeTheilSen": slope_theil,
                                 "monotonicity": mono, "xTrend": x_trend, "data": data})

    # 兜底：稳健斜率 + 整条趋势线在 t_now 的水平
    slope = slope_theil if abs(slope_theil) > 1e-12 else slope_ols
    if slope <= 0:
        slope = max(slope_ols, 0.0)
    if slope > 0:
        intercept = float(np.median(xs_smooth - slope * t))
        x_trend = intercept + slope * float(t[-1])
    else:
        x_trend = float(np.median(xs_smooth[-max(3, int(round(t.size * 0.10))):]))
    resid = xs_smooth - (x_trend + slope * (t - t[-1]))
    mad = float(np.median(np.abs(resid - np.median(resid))))
    sigma = max(1.4826 * mad, 1e-9)
    return RobustFit(mu=float(slope), sigma=float(sigma), beta=1.0,
                     tscale=float(max(t[-1], 1.0)), x_last=x_trend,
                     x_raw_last=float(x[-1]),
                     method="robust-slope" if slope > 0 else "no-trend",
                     positive=slope > 0, slope_ols=slope_ols, slope_theil=slope_theil,
                     params={"slopeOLS": slope_ols, "slopeTheilSen": slope_theil,
                             "monotonicity": mono, "xTrend": x_trend, "data": "smooth"})


def robust_rul(t: Sequence[float], x: Sequence[float], threshold: float,
               confidence: float = 0.9, allow_nonlinear: bool = True,
               max_cap: Optional[float] = None) -> dict:
    fit = robust_fit(t, x, threshold, allow_nonlinear=allow_nonlinear)
    t_now = float(np.max(t))
    d = float(threshold - fit.x_last)
    span = float(max(np.max(t) - np.min(t), 1.0))
    cap = float(max_cap if max_cap is not None else max(365.0, 5.0 * span))
    z = 1.6448536269514722 if abs(float(confidence) - 0.9) < 1e-9 else 1.959963984540054

    if d <= 0:
        rul, lo, hi = 0.0, 0.0, 0.0
        note = "趋势值已达到/超过失效阈值"
    elif fit.mu <= 0:
        rul, lo, hi = cap, 0.0, cap
        note = "未观测到正退化趋势（μ≤0）；返回封顶 RUL 与宽区间，需延长观测或核对阈值"
    else:
        lam_now = float(lambda_of_t(t_now, fit.beta, fit.tscale))
        lam_rem = d / fit.mu
        t_fail = float(t_of_lambda([lam_now + lam_rem], fit.beta, fit.tscale)[0])
        rul = max(t_fail - t_now, 0.0)
        var = d * fit.sigma ** 2 / (fit.mu ** 3)
        std_lam = math.sqrt(var) if math.isfinite(var) else math.inf
        dlam_dt = (fit.beta * (max(lam_now, 1e-9) / fit.tscale) ** (1.0 - 1.0 / fit.beta)
                   if lam_now > 0 else 1.0)
        std = std_lam / max(dlam_dt, 1e-9) if math.isfinite(std_lam) else math.inf
        lo = max(0.0, rul - z * std)
        hi = min(cap, rul + z * std) if math.isfinite(std) else cap
        if rul > cap:
            rul, hi = cap, cap
            note = "估计 RUL 超过封顶值，已截断；建议核对退化趋势/阈值"
        else:
            note = "鲁棒估计：MLE/稳健斜率 + 趋势值距离；漂移非正时封顶而非返回 0"

    return {
        "rulValue": round(rul, 1), "rulMedian": round(rul, 1),
        "rulLower": round(lo, 1), "rulUpper": round(hi, 1),
        "confidence": confidence,
        "degradationModel": "WIENER_ROBUST",
        "modelCode": "wiener-robust-v1",
        "params": {"mu": fit.mu, "sigma": fit.sigma, "beta": fit.beta,
                   "xTrend": fit.x_last, "xRawLast": fit.x_raw_last,
                   "method": fit.method, "threshold": threshold, **fit.params},
        "warning": note,
        "partial": False,
    }
