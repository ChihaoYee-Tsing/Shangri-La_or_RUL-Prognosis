"""退化特征提取与特征筛选.

理论依据
--------
[1] Randall R B, Antoni J. Rolling element bearing diagnostics - A tutorial.
    Mechanical Systems and Signal Processing, 2011, 25(2): 485-520.
    —— 时域统计量（RMS/峭度/峰值因子/裕度因子）与包络谱的工程含义。
[2] Coble J B, Hines J W. Applying the general path model to estimation of remaining
    useful life. PHM Society Annual Conference, 2009.   —— 单调性/趋势性/鲁棒性三准则。
[3] Javed K, Gouriveau R, Zerhouni N, Nectoux P. A feature extraction procedure based on
    trigonometric functions and a feature selection algorithm for prognostics.
    IEEE Trans. on Instrumentation and Measurement, 2015, 64(11): 2871-2882.
    —— 特征筛选综合准则 crit = w1·Mon + w2·Tre + w3·Rob。
[4] 严彤彤, 王冬, 彭志科, 雷亚国. 基于谱幅融合广义健康指数的可解释装备退化评估研究进展.
    机械工程学报, 2024, 60(18): 1-16.  DOI: 10.3901/JME.2024.18.001
    —— 频谱幅值融合构造可解释健康指数。

说明：本模块仅用于**具备高频采样**的设备（振动/电流信号）；实验室大量低频设备
走 :mod:`phm.health_index` 的维度评分路线，两者最终都产出 0~100 的健康指数。
"""
from __future__ import annotations

import math
from typing import Dict, Iterable, List, Optional, Sequence, Tuple

import numpy as np

from phm.metrics import monotonicity, robustness, trendability

__all__ = [
    "time_domain_features", "freq_domain_features", "sliding_windows",
    "extract_feature_table", "screen_features", "FEATURE_NAMES",
]

#: 时域特征名称（顺序固定，便于落库与跨模块复用）
FEATURE_NAMES = ["mean", "std", "rms", "peak", "p2p", "skewness", "kurtosis",
                 "crest", "shape", "impulse", "clearance", "energy"]


def time_domain_features(x: Sequence[float]) -> Dict[str, float]:
    """时域统计量.

    ============  ==========================================
    特征          公式
    ============  ==========================================
    mean          :math:`\\bar x = \\frac1N\\sum x_i`
    std           :math:`\\sqrt{\\frac1{N-1}\\sum (x_i-\\bar x)^2}`
    rms           :math:`\\sqrt{\\frac1N\\sum x_i^2}`（能量型指标，最常用退化指示量）
    peak          :math:`\\max|x_i|`
    p2p           :math:`\\max x_i-\\min x_i`
    skewness      :math:`\\frac{1}{N}\\sum (x_i-\\bar x)^3/\\sigma^3`（偏度，不对称性）
    kurtosis      :math:`\\frac{1}{N}\\sum (x_i-\\bar x)^4/\\sigma^4`（峭度，冲击成分，正常≈3）
    crest         :math:`\\text{peak}/\\text{rms}`（峰值因子，冲击敏感）
    shape         :math:`\\text{rms}/\\overline{|x|}`（波形因子）
    impulse       :math:`\\text{peak}/\\overline{|x|}`（脉冲因子）
    clearance     :math:`\\text{peak}/\\left(\\frac1N\\sum\\sqrt{|x_i|}\\right)^2`（裕度因子）
    energy        :math:`\\sum x_i^2`
    ============  ==========================================
    """
    x = np.asarray(x, dtype=float)
    n = x.size
    if n == 0:
        return {k: 0.0 for k in FEATURE_NAMES}
    mean = float(np.mean(x))
    std = float(np.std(x, ddof=1)) if n > 1 else 0.0
    rms = float(np.sqrt(np.mean(x ** 2)))
    peak = float(np.max(np.abs(x)))
    p2p = float(np.max(x) - np.min(x))
    s = std if std > 1e-12 else 1e-12
    skew = float(np.mean((x - mean) ** 3) / s ** 3)
    kurt = float(np.mean((x - mean) ** 4) / s ** 4)
    absmean = float(np.mean(np.abs(x)))
    sqrt_abs_mean = float(np.mean(np.sqrt(np.abs(x))))
    return {
        "mean": mean, "std": std, "rms": rms, "peak": peak, "p2p": p2p,
        "skewness": skew, "kurtosis": kurt,
        "crest": peak / rms if rms > 1e-12 else 0.0,
        "shape": rms / absmean if absmean > 1e-12 else 0.0,
        "impulse": peak / absmean if absmean > 1e-12 else 0.0,
        "clearance": peak / (sqrt_abs_mean ** 2) if sqrt_abs_mean > 1e-12 else 0.0,
        "energy": float(np.sum(x ** 2)),
    }


def freq_domain_features(x: Sequence[float], fs: float = 1.0) -> Dict[str, float]:
    """频域特征（单边幅值谱）.

    ==================  =========================================================
    特征                公式 / 含义
    ==================  =========================================================
    dominant_freq       幅值谱峰值对应频率
    spectral_centroid   :math:`f_c=\\sum f_k A_k / \\sum A_k`（谱重心，频率升高预示磨损）
    spectral_spread     :math:`\\sqrt{\\sum (f_k-f_c)^2 A_k/\\sum A_k}`
    spectral_entropy    :math:`-\\sum p_k\\ln p_k`，:math:`p_k=A_k/\\sum A`（谱熵，越乱越大）
    band_low/mid/high   三个频带的能量占比（低/中/高频带能量比常用于轴承退化）
    ==================  =========================================================
    """
    x = np.asarray(x, dtype=float)
    n = x.size
    if n < 4:
        return {"dominant_freq": 0.0, "spectral_centroid": 0.0, "spectral_spread": 0.0,
                "spectral_entropy": 0.0, "band_low": 0.0, "band_mid": 0.0, "band_high": 0.0}
    x = x - np.mean(x)
    spec = np.abs(np.fft.rfft(x)) / n
    freqs = np.fft.rfftfreq(n, d=1.0 / fs)
    a = spec[1:]
    f = freqs[1:]
    total = float(np.sum(a)) + 1e-12
    centroid = float(np.sum(f * a) / total)
    spread = float(math.sqrt(np.sum(((f - centroid) ** 2) * a) / total))
    p = a / total
    p = p[p > 1e-12]
    entropy = float(-np.sum(p * np.log(p)))
    e_total = float(np.sum(a ** 2)) + 1e-12
    f_max = float(freqs[-1]) if freqs.size > 1 else 1.0
    low = float(np.sum(a[f <= f_max / 3] ** 2)) / e_total
    mid = float(np.sum(a[(f > f_max / 3) & (f <= 2 * f_max / 3)] ** 2)) / e_total
    high = float(np.sum(a[f > 2 * f_max / 3] ** 2)) / e_total
    return {
        "dominant_freq": float(f[int(np.argmax(a))]) if a.size else 0.0,
        "spectral_centroid": centroid, "spectral_spread": spread,
        "spectral_entropy": entropy, "band_low": low, "band_mid": mid, "band_high": high,
    }


def sliding_windows(x: Sequence[float], window: int, step: int) -> Tuple[np.ndarray, np.ndarray]:
    """滑窗切分，返回 (窗口矩阵 (n_win, window), 各窗起点索引)."""
    x = np.asarray(x, dtype=float)
    if window <= 0 or x.size < window:
        return np.zeros((0, max(window, 0))), np.zeros(0, dtype=int)
    starts = np.arange(0, x.size - window + 1, max(step, 1))
    return np.stack([x[s:s + window] for s in starts]), starts


def extract_feature_table(signal: Sequence[float], fs: float = 1.0, window: int = 1024,
                          step: Optional[int] = None) -> Tuple[np.ndarray, Dict[str, np.ndarray]]:
    """滑窗提取时域+频域特征表.

    Returns
    -------
    centers : np.ndarray
        每个窗口的中心时刻（以样本点为单位，便于与时间轴对齐）。
    features : dict[str, np.ndarray]
        特征名 → 各窗口取值序列（后续送入 :func:`screen_features` 做筛选）。
    """
    step = step or max(window // 2, 1)
    wins, starts = sliding_windows(signal, window, step)
    names = list(FEATURE_NAMES) + list(freq_domain_features([0, 1, 0, -1], fs=fs).keys())
    out: Dict[str, List[float]] = {n: [] for n in names}
    for w in wins:
        td = time_domain_features(w)
        fd = freq_domain_features(w, fs=fs)
        for k, v in td.items():
            out[k].append(v)
        for k, v in fd.items():
            out[k].append(v)
    centers = starts + window / 2.0
    return centers, {k: np.asarray(v, dtype=float) for k, v in out.items()}


def screen_features(t: Sequence[float], features: Dict[str, Sequence[float]],
                    top_k: Optional[int] = None, weights: Tuple[float, float, float] = (0.5, 0.3, 0.2),
                    min_std_ratio: float = 1e-6) -> List[Dict[str, float]]:
    """按单调性/趋势性/鲁棒性综合准则筛选退化特征[2][3].

    Parameters
    ----------
    t : 时间轴（与 features 等长）
    features : 特征字典
    top_k : 只保留前 k 个（None 表示全部返回）
    min_std_ratio : 变异系数低于该值的特征直接剔除（近似常量，无退化信息）

    Returns
    -------
    list[dict]
        按 ``criterion`` 降序的候选列表，每项含
        ``name / monotonicity / trendability / robustness / criterion / cv``。
    """
    t = np.asarray(t, dtype=float)
    rows: List[Dict[str, float]] = []
    for name, series in features.items():
        x = np.asarray(series, dtype=float)
        if x.size != t.size or x.size < 3:
            continue
        mu = float(np.mean(x))
        cv = float(np.std(x) / abs(mu)) if abs(mu) > 1e-12 else float(np.std(x))
        if cv < min_std_ratio:
            continue
        mon = monotonicity(x)
        tre = trendability(t, x)
        rob = robustness(t, x)
        rows.append({"name": name, "monotonicity": mon, "trendability": tre,
                     "robustness": rob, "cv": cv,
                     "criterion": weights[0] * mon + weights[1] * tre + weights[2] * rob})
    rows.sort(key=lambda r: -r["criterion"])
    return rows[:top_k] if top_k else rows
