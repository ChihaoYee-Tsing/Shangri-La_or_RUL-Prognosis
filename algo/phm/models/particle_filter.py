"""粒子滤波（SIR）在线状态更新与 RUL 分布.

理论依据
--------
[1] Gordon N J, Salmond D J, Smith A F M. Novel approach to nonlinear/non-Gaussian
    Bayesian state estimation. IEE Proceedings F, 1993, 140(2): 107-113.
    —— 序贯重要性重采样(SIR)粒子滤波的原始文献。
[2] Arulampalam M S, Maskell S, Gordon N, Clapp T. A tutorial on particle filters for
    online nonlinear/non-Gaussian Bayesian tracking. IEEE Transactions on Signal
    Processing, 2002, 50(2): 174-188.       —— 重采样策略、有效样本数 ESS 的定义。
[3] Si X S, Wang W, Hu C H, Zhou D H. A Wiener-process-based degradation model with a
    recursive filter algorithm for remaining useful life estimation. MSSP, 2013,
    35(1-2): 219-237.  DOI: 10.1016/j.ymssp.2012.08.016
    —— 退化状态 + 漂移参数的联合递归滤波 RUL 框架（本实现的对照基线）。

状态空间模型
------------
状态向量 :math:`s_k = [x_k, \\mu_k]^{T}`（退化量 + 随机漂移），
:math:`\\Lambda_k=\\Lambda(t_k)`::

    x_k     = x_{k-1} + mu_{k-1} * dLam_k + sigma  * sqrt(dLam_k) * eps_x
    mu_k    = mu_{k-1}                + sigma_mu * sqrt(dLam_k) * eps_mu
    z_k     = x_k + nu_k,              nu_k ~ N(0, sigma_meas^2)          （观测方程）

权重重用高斯观测似然 :math:`w_k^{(i)} \\propto w_{k-1}^{(i)} N(z_k; x_k^{(i)}, \\sigma_{meas}^2)`；
当有效样本数 :math:`ESS = 1/\\sum (w^{(i)})^2 < N/2` 时做**系统重采样**。

RUL 由粒子外推得到：对每个粒子解 :math:`\\Delta\\Lambda^{(i)} = (w - x^{(i)})/\\mu^{(i)}`，
再经时间尺度反变换得到失效时刻，从而得到 RUL 的**经验分布**（无需高斯假设，
这是粒子滤波相对解析逆高斯的主要优势）。
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Dict, Optional, Tuple

import numpy as np

from phm.models.wiener import RandomEffectsWiener, lambda_of_t, t_of_lambda

__all__ = ["ParticleFilterModel"]


@dataclass
class ParticleFilterModel:
    """退化-漂移联合状态粒子滤波."""

    n_particles: int = 500
    sigma: float = 0.02            # 扩散系数（退化过程噪声）
    sigma_mu: float = 2e-4         # 漂移随机游走强度
    sigma_meas: float = 0.01       # 观测噪声
    beta: float = 1.0
    tscale: float = 1.0
    mu0: float = 0.0               # 漂移先验均值
    seed: Optional[int] = 0
    # 运行态
    particles: Optional[np.ndarray] = field(default=None, repr=False)   # (N,2) [x, mu]
    weights: Optional[np.ndarray] = field(default=None, repr=False)
    t_last: float = 0.0

    # ------------------------------------------------------------------
    @classmethod
    def from_population(cls, re_model: RandomEffectsWiener, n_particles: int = 500,
                        sigma_meas: float = 0.01, seed: Optional[int] = 0) -> "ParticleFilterModel":
        """用总体随机效应模型（EM 估计结果）配置粒子滤波先验."""
        return cls(n_particles=n_particles, sigma=re_model.sigma, sigma_mu=re_model.sigma_mu,
                   sigma_meas=sigma_meas, beta=re_model.beta, tscale=re_model.tscale,
                   mu0=re_model.mu0, seed=seed)

    # ------------------------------------------------------------------
    def initialize(self, x0: float = 0.0) -> None:
        """初始化粒子集：退化量在 x0 附近、漂移按先验 N(mu0, sigma_mu^2)."""
        rng = np.random.default_rng(self.seed)
        n = int(self.n_particles)
        x = np.full(n, float(x0)) + 0.02 * abs(x0) * rng.standard_normal(n)
        mu = rng.normal(max(self.mu0, 1e-9), max(self.sigma_mu, 1e-9), n)
        mu = np.clip(mu, 1e-9, None)
        self.particles = np.column_stack([x, mu])
        self.weights = np.full(n, 1.0 / n)
        self.t_last = 0.0

    # ------------------------------------------------------------------
    @staticmethod
    def systematic_resample(weights: np.ndarray, rng: np.random.Generator) -> np.ndarray:
        """系统重采样（低方差，Arulampalam et al. 2002 §III-B）."""
        n = weights.size
        positions = (rng.random() + np.arange(n)) / n
        cumulative = np.cumsum(weights)
        cumulative[-1] = 1.0
        return np.searchsorted(cumulative, positions)

    def _ess(self) -> float:
        return float(1.0 / np.sum(self.weights ** 2))

    # ------------------------------------------------------------------
    def update(self, t: float, z: float, resample_threshold: float = 0.5) -> Dict[str, float]:
        """一次观测更新：预测 → 权重 → （必要时）重采样."""
        if self.particles is None:
            self.initialize(x0=z)
        rng = np.random.default_rng(None if self.seed is None else int(self.seed) + int(t * 1000))
        dlam = float(lambda_of_t(t, self.beta, self.tscale) - lambda_of_t(self.t_last, self.beta, self.tscale))
        dlam = max(dlam, 0.0)
        parts = self.particles
        if dlam > 0:
            parts[:, 0] += parts[:, 1] * dlam + self.sigma * math.sqrt(dlam) * rng.standard_normal(parts.shape[0])
            parts[:, 1] += self.sigma_mu * math.sqrt(dlam) * rng.standard_normal(parts.shape[0])
            parts[:, 1] = np.clip(parts[:, 1], 1e-9, None)
        # 高斯观测似然（对数域，避免下溢）
        logw = -0.5 * ((z - parts[:, 0]) / self.sigma_meas) ** 2
        logw -= np.max(logw)
        w = self.weights * np.exp(logw)
        s = float(np.sum(w))
        w = w / s if s > 0 else np.full_like(w, 1.0 / w.size)
        self.weights = w
        self.t_last = float(t)
        ess = self._ess()
        if ess < resample_threshold * self.particles.shape[0]:
            idx = self.systematic_resample(w, rng)
            self.particles = self.particles[idx]
            # 重采样后加入微小抖动，避免粒子退化
            self.particles[:, 0] += 1e-4 * self.sigma * rng.standard_normal(self.particles.shape[0])
            self.weights = np.full(self.particles.shape[0], 1.0 / self.particles.shape[0])
        return {"ess": ess, "n": float(self.particles.shape[0]),
                "x_mean": float(np.sum(self.weights * self.particles[:, 0])),
                "mu_mean": float(np.sum(self.weights * self.particles[:, 1]))}

    def update_series(self, t: np.ndarray, z: np.ndarray) -> Dict[str, float]:
        """批量观测更新，返回最后一次的状态估计."""
        info = {}
        for ti, zi in zip(np.asarray(t, float), np.asarray(z, float)):
            info = self.update(float(ti), float(zi))
        return info

    # ------------------------------------------------------------------
    def rul_distribution(self, threshold: float, t_now: Optional[float] = None,
                         conf: float = 0.90) -> Dict[str, object]:
        """由粒子外推得到 RUL 经验分布（分位数 + 区间）."""
        if self.particles is None:
            raise ValueError("粒子滤波尚未初始化，请先调用 update/update_series")
        t_now = float(self.t_last if t_now is None else t_now)
        parts, w = self.particles, self.weights
        d = threshold - parts[:, 0]
        mu = np.clip(parts[:, 1], 1e-9, None)
        lam_now = float(lambda_of_t(t_now, self.beta, self.tscale))
        alive = d > 0
        if not np.any(alive):
            return {"median": 0.0, "mean": 0.0, "lower": 0.0, "upper": 0.0, "percentiles": {},
                    "params": {"threshold": threshold}}
        dlam = d[alive] / mu[alive]
        t_fail = t_of_lambda(lam_now + dlam, self.beta, self.tscale)
        rul = np.clip(t_fail - t_now, 0.0, None)
        ww = w[alive] / float(np.sum(w[alive]))
        order = np.argsort(rul)
        rul_s, w_s = rul[order], ww[order]
        cum = np.cumsum(w_s)

        def wq(q: float) -> float:
            return float(np.interp(q, cum, rul_s))

        lo_p, hi_p = (1 - conf) / 2, 1 - (1 - conf) / 2
        pct = {f"p{int(p * 100):02d}": wq(p) for p in (0.05, 0.10, 0.25, 0.50, 0.75, 0.90, 0.95)}
        return {
            "mean": float(np.sum(ww * rul)),
            "median": wq(0.5),
            "lower": wq(lo_p),
            "upper": wq(hi_p),
            "percentiles": pct,
            "confidence": conf,
            "x_mean": float(np.sum(w * parts[:, 0])),
            "mu_mean": float(np.sum(w * parts[:, 1])),
            "ess": self._ess(),
            "params": {"threshold": threshold, "beta": self.beta, "sigma": self.sigma,
                       "sigmaMu": self.sigma_mu, "sigmaMeas": self.sigma_meas,
                       "nParticles": int(self.n_particles)},
        }

    def predict(self, t_future: np.ndarray, threshold: float) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
        """外推未来时刻退化量的中位数与 90% 区间（用于前端画带）."""
        if self.particles is None:
            raise ValueError("粒子滤波尚未初始化")
        t_future = np.asarray(t_future, dtype=float)
        lam0 = float(lambda_of_t(self.t_last, self.beta, self.tscale))
        lamf = lambda_of_t(t_future, self.beta, self.tscale)
        dlam = (lamf - lam0)[None, :]
        x = self.particles[:, 0][:, None] + self.particles[:, 1][:, None] * dlam
        order = np.argsort(self.weights)
        w_sorted = self.weights[order]
        cum = np.cumsum(w_sorted)

        def wq(q):
            out = np.empty(x.shape[1])
            for j in range(x.shape[1]):
                col = x[order, j]
                out[j] = np.interp(q, cum, col)
            return out
        return wq(0.5), wq(0.05), wq(0.95)
