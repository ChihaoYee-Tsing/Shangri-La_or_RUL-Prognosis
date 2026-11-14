"""Wiener 过程退化建模与剩余寿命(RUL)预测.

理论依据
--------
[1] Si X S, Wang W, Hu C H, Zhou D H. Remaining useful life estimation - A review on the
    statistical data driven approaches. European Journal of Operational Research, 2011,
    213(1): 1-14.  DOI: 10.1016/j.ejor.2010.11.018
    —— 统计数据驱动 RUL 方法综述；Wiener/Gamma/逆高斯退化建模与首达时间(FHT)框架。
[2] Zhang Z, Si X, Hu C, Lei Y. Degradation data analysis and remaining useful life
    estimation: A review on Wiener-process-based methods. European Journal of Operational
    Research, 2018, 271(3): 775-796.  DOI: 10.1016/j.ejor.2018.02.033
    —— Wiener 过程退化建模与 RUL 预测的专门综述（含随机效应、非线性、测量误差）。
[3] Si X S, Wang W, Hu C H, Zhou D H. A Wiener-process-based degradation model with a
    recursive filter algorithm for remaining useful life estimation.
    Mechanical Systems and Signal Processing, 2013, 35(1-2): 219-237.
    DOI: 10.1016/j.ymssp.2012.08.016      —— 递归滤波/卡尔曼在线更新 RUL。
[4] Wang X. Wiener processes with random effects for degradation data.
    Journal of Multivariate Analysis, 2010, 101(2): 340-351.
    DOI: 10.1016/j.jmva.2008.12.007       —— 随机漂移项 μ~N(μ0,σμ²) 的 EM 估计。
[5] Cox D R, Miller H D. The Theory of Stochastic Processes. Chapman & Hall, 1965.
    —— 带漂移 Wiener 过程首达固定阈值的首达时间服从逆高斯(Inverse Gaussian)分布。
[6] Whitmore G A, Schenkelberg F. Modelling accelerated degradation data using Wiener
    diffusion with a time scale transformation. Lifetime Data Analysis, 1997, 3(1): 27-45.
    DOI: 10.1023/A:1009664101413   —— 时间尺度变换 Λ(t)=t^β 的非线性 Wiener 过程。

模型
----
令退化量 :math:`X(t)` 满足带漂移的 Wiener 过程（漂移 μ、扩散 σ、初值 x0）::

    X(t) = x0 + mu * Lambda(t) + sigma * B(Lambda(t)),   Lambda(t) = T_s * (t / T_s)^beta

- beta = 1 时退化为线性 Wiener 过程 ``X(t)=x0+mu*t+sigma*B(t)``；
- T_s 为时间归一化尺度（默认样本最大时间），使 Lambda(t) ≈ t，改善数值条件。

参数估计（极大似然）
--------------------
对增量 :math:`\\Delta x_i = x_i - x_{i-1}`、:math:`\\Delta\\Lambda_i`::

    \\Delta x_i ~ N(mu * \\Delta\\Lambda_i, sigma^2 * \\Delta\\Lambda_i)

对数似然::

    l(mu,sigma) = -1/2 * sum[ ln(2*pi*sigma^2*\\Delta\\Lambda_i)
                             + (\\Delta x_i - mu*\\Delta\\Lambda_i)^2 / (sigma^2*\\Delta\\Lambda_i) ]

对 mu 求导置零得 :math:`\\hat\\mu = \\sum\\Delta x_i / \\sum\\Delta\\Lambda_i`；
代回对 sigma² 求导置零得 :math:`\\hat\\sigma^2 = (1/n)\\sum (\\Delta x_i-\\hat\\mu\\Delta\\Lambda_i)^2/\\Delta\\Lambda_i`；
代回后似然只通过 :math:`\\sum \\ln(\\hat\\sigma^2 \\Delta\\Lambda_i)` 依赖 beta，故 beta 用一维黄金分割搜索。

剩余寿命（首达时间）
--------------------
阈值 w，当前时刻 t_now、退化量 x_now，剩余距离 :math:`d = w - x_{now}`，
在 Λ 空间的首达时间增量 :math:`\\Delta\\Lambda \\sim IG(d/\\mu, d^2/\\sigma^2)`（逆高斯），
密度与分布函数::

    f(\\Delta\\Lambda) = d / sqrt(2*pi*sigma^2*\\Delta\\Lambda^3)
                        * exp( -(d - mu*\\Delta\\Lambda)^2 / (2*sigma^2*\\Delta\\Lambda) )
    F(\\Delta\\Lambda) = Phi((mu*\\Delta\\Lambda-d)/(sigma*sqrt(\\Delta\\Lambda)))
                        + exp(2*mu*d/sigma^2) * Phi(-(mu*\\Delta\\Lambda+d)/(sigma*sqrt(\\Delta\\Lambda)))

再由 :math:`\\Lambda(t_f) = \\Lambda(t_{now})+\\Delta\\Lambda` 反解得到失效时刻
:math:`t_f = T_s (\\Lambda(t_f)/T_s)^{1/\\beta}`，:math:`RUL = t_f - t_{now}`。

随机效应与在线更新
------------------
单台设备的退化数据很短，直接用单条轨迹估计 μ 方差很大（Si et al.[1] §4 指出必须引入
总体先验）。故对 ``M`` 台设备设 :math:`\\mu_j \\sim N(\\mu_0,\\sigma_\\mu^2)`，
用 EM 估计超参数 (:math:`\\mu_0,\\sigma_\\mu,\\sigma`)，在线阶段用贝叶斯后验更新 :math:`\\mu_j`::

    先验 mu_j ~ N(mu0, sigma_mu^2)；观测充分统计量 S = x_now - x0 ~ N(mu_j*Lambda, sigma^2*Lambda)
    后验方差 V = 1 / (1/sigma_mu^2 + Lambda/sigma^2)
    后验均值 m = V * (mu0/sigma_mu^2 + S/sigma^2)

RUL 分布 = 对后验 μ 做蒙特卡洛积分后的逆高斯混合，同时体现**认知不确定性**(σ_μ)
与**偶然不确定性**(σ)，可输出置信区间。
"""
from __future__ import annotations

import math
from dataclasses import dataclass, asdict
from typing import Dict, List, Optional, Sequence, Tuple

import numpy as np

__all__ = [
    "norm_cdf", "norm_ppf", "lambda_of_t", "t_of_lambda",
    "WienerModel", "RandomEffectsWiener", "ig_cdf", "ig_ppf",
]

_SQRT_2PI = math.sqrt(2.0 * math.pi)

# --- A&S 7.1.26 erf 近似系数（最大绝对误差 1.5e-7，向量化） --------------------
_A1, _A2, _A3, _A4, _A5, _P = 0.254829592, -0.284496736, 1.421413741, -1.453152027, 1.061405429, 0.3275911


def _erf(z: np.ndarray) -> np.ndarray:
    """向量化误差函数（Abramowitz & Stegun 7.1.26，|误差|<1.5e-7）."""
    z = np.asarray(z, dtype=float)
    sign = np.sign(z)
    az = np.abs(z)
    t = 1.0 / (1.0 + _P * az)
    y = 1.0 - (((((_A5 * t + _A4) * t) + _A3) * t + _A2) * t + _A1) * t * np.exp(-az * az)
    return sign * y


def norm_cdf(z) -> np.ndarray:
    """标准正态分布函数 Φ(z) = 0.5*(1+erf(z/sqrt(2)))."""
    return 0.5 * (1.0 + _erf(np.asarray(z, dtype=float) / math.sqrt(2.0)))


def norm_ppf(p) -> np.ndarray:
    """标准正态分位函数 Φ⁻¹(p)，用 Acklam 有理逼近（相对误差 < 1.15e-9）."""
    p = np.asarray(p, dtype=float)
    p = np.clip(p, 1e-15, 1.0 - 1e-15)
    a = [-3.969683028665376e+01, 2.209460984245205e+02, -2.759285104469687e+02,
         1.383577518672690e+02, -3.066479806614716e+01, 2.506628277459239e+00]
    b = [-5.447609879822406e+01, 1.615858368580409e+02, -1.556989798598866e+02,
         6.680131188771972e+01, -1.328068155288572e+01]
    c = [-7.784894002430293e-03, -3.223964580411365e-01, -2.400758277161838e+00,
         -2.549732539343734e+00, 4.374664141464968e+00, 2.938163982698783e+00]
    d = [7.784695709041462e-03, 3.224671290700398e-01, 2.445134137142996e+00,
         3.754408661907416e+00]
    plow, phigh = 0.02425, 1 - 0.02425
    out = np.zeros_like(p)
    lo = p < plow
    hi = p > phigh
    mid = ~(lo | hi)
    if np.any(lo):
        q = np.sqrt(-2 * np.log(p[lo]))
        out[lo] = (((((c[0] * q + c[1]) * q + c[2]) * q + c[3]) * q + c[4]) * q + c[5]) / \
                  ((((d[0] * q + d[1]) * q + d[2]) * q + d[3]) * q + 1)
    if np.any(hi):
        q = np.sqrt(-2 * np.log(1 - p[hi]))
        out[hi] = -(((((c[0] * q + c[1]) * q + c[2]) * q + c[3]) * q + c[4]) * q + c[5]) / \
                   ((((d[0] * q + d[1]) * q + d[2]) * q + d[3]) * q + 1)
    if np.any(mid):
        q = p[mid] - 0.5
        r = q * q
        out[mid] = (((((a[0] * r + a[1]) * r + a[2]) * r + a[3]) * r + a[4]) * r + a[5]) * q / \
                   (((((b[0] * r + b[1]) * r + b[2]) * r + b[3]) * r + b[4]) * r + 1)
    return out if out.ndim else float(out)


# ---------------------------------------------------------------------------
# 时间尺度变换
# ---------------------------------------------------------------------------
def lambda_of_t(t, beta: float = 1.0, tscale: float = 1.0) -> np.ndarray:
    """Λ(t) = T_s·(t/T_s)^β；β=1 时 Λ(t)=t（保持时间量纲）."""
    t = np.asarray(t, dtype=float)
    ts = float(tscale) if tscale and tscale > 0 else 1.0
    return ts * np.power(np.clip(t, 0.0, None) / ts, float(beta))


def t_of_lambda(lam, beta: float = 1.0, tscale: float = 1.0) -> np.ndarray:
    """Λ(t) 的反函数 t = T_s·(Λ/T_s)^{1/β}."""
    lam = np.asarray(lam, dtype=float)
    ts = float(tscale) if tscale and tscale > 0 else 1.0
    return ts * np.power(np.clip(lam, 0.0, None) / ts, 1.0 / float(beta))


# ---------------------------------------------------------------------------
# 逆高斯分布（首达时间）
# ---------------------------------------------------------------------------
def ig_cdf(x, d: float, mu: float, sigma: float) -> np.ndarray:
    """首达时间(在 Λ 空间)的分布函数，d 为剩余距离、mu 漂移、sigma 扩散."""
    x = np.asarray(x, dtype=float)
    x = np.clip(x, 1e-12, None)
    if d <= 0:
        return np.ones_like(x)
    sx = sigma * np.sqrt(x)
    z1 = (mu * x - d) / sx
    z2 = -(mu * x + d) / sx
    return norm_cdf(z1) + math.exp(min(2.0 * mu * d / (sigma ** 2), 700.0)) * norm_cdf(z2)


def ig_ppf(q: float, d: float, mu: float, sigma: float, hi: Optional[float] = None) -> float:
    """逆高斯分位数（二分法求根，稳健且无需第三方库）."""
    if d <= 0:
        return 0.0
    lo = 1e-9
    if hi is None:
        hi = max(10.0 * d / mu, 10.0 * (d / mu + 5.0 * sigma * math.sqrt(d) / mu ** 1.5), 1e-6)
        while float(ig_cdf(hi, d, mu, sigma)) < q and hi < 1e12:
            hi *= 2.0
    for _ in range(200):
        mid = 0.5 * (lo + hi)
        if float(ig_cdf(mid, d, mu, sigma)) < q:
            lo = mid
        else:
            hi = mid
    return 0.5 * (lo + hi)


# ---------------------------------------------------------------------------
# 单条轨迹的 Wiener 模型
# ---------------------------------------------------------------------------
@dataclass
class WienerModel:
    """线性/非线性 Wiener 过程退化模型（单条轨迹 MLE）."""

    mu: float
    sigma: float
    beta: float = 1.0
    tscale: float = 1.0
    x0: float = 0.0
    neg_loglik: float = float("nan")
    n_obs: int = 0

    # -- 参数估计 ---------------------------------------------------------
    @staticmethod
    def _profile(t: np.ndarray, x: np.ndarray, beta: float, tscale: float):
        """给定 beta 的剖面似然（μ、σ² 解析最优）."""
        lam = lambda_of_t(t, beta, tscale)
        dlam = np.diff(lam)
        dx = np.diff(x)
        ok = dlam > 1e-12
        if np.sum(ok) < 2:
            return math.inf, math.nan, math.nan
        dlam, dx = dlam[ok], dx[ok]
        mu = float(np.sum(dx) / np.sum(dlam))
        resid = dx - mu * dlam
        s2 = float(np.mean(resid ** 2 / dlam))
        if not np.isfinite(s2) or s2 <= 0:
            return math.inf, math.nan, math.nan
        n = dlam.size
        nll = 0.5 * (n * math.log(2 * math.pi) + float(np.sum(np.log(s2 * dlam))) + n)
        return nll, mu, s2

    @classmethod
    def fit(cls, t: Sequence[float], x: Sequence[float], beta: Optional[float] = None,
            beta_range: Tuple[float, float] = (0.2, 3.0), n_grid: int = 60) -> "WienerModel":
        """极大似然拟合。``beta=None`` 时用网格+黄金分割搜索非线性指数."""
        t = np.asarray(t, dtype=float)
        x = np.asarray(x, dtype=float)
        if t.size < 3:
            raise ValueError("Wiener 参数估计至少需要 3 个观测点")
        order = np.argsort(t)
        t, x = t[order], x[order]
        tscale = float(max(t.max(), 1.0))
        x0 = float(x[0] - 0.0)  # 以首个观测为初值，退化量按增量建模
        # 以 x0 归零，保证 X(0)=0，后续 RUL 计算用 x - x0
        xn = x - x0

        if beta is not None:
            nll, mu, s2 = cls._profile(t, xn, float(beta), tscale)
            if not np.isfinite(nll):
                raise ValueError("Wiener 剖面似然不可用（时间序列退化或有效增量不足）")
            return cls(mu=mu, sigma=math.sqrt(s2), beta=float(beta), tscale=tscale,
                       x0=x0, neg_loglik=nll, n_obs=int(t.size))

        # 网格粗搜
        grid = np.linspace(beta_range[0], beta_range[1], n_grid)
        best = None
        for b in grid:
            nll, mu, s2 = cls._profile(t, xn, float(b), tscale)
            if np.isfinite(nll) and (best is None or nll < best[0]):
                best = (nll, float(b), mu, s2)
        if best is None:
            raise ValueError("Wiener 非线性指数搜索失败")
        # 黄金分割细搜（在最优网格点邻域）
        lo = max(beta_range[0], best[1] - (beta_range[1] - beta_range[0]) / (n_grid - 1))
        hi = min(beta_range[1], best[1] + (beta_range[1] - beta_range[0]) / (n_grid - 1))
        inv_phi = (math.sqrt(5.0) - 1.0) / 2.0
        c, d = hi - inv_phi * (hi - lo), lo + inv_phi * (hi - lo)
        fc = cls._profile(t, xn, c, tscale)[0]
        fd = cls._profile(t, xn, d, tscale)[0]
        for _ in range(60):
            if hi - lo < 1e-5:
                break
            if fc < fd:
                hi, d, fd = d, c, fc
                c = hi - inv_phi * (hi - lo)
                fc = cls._profile(t, xn, c, tscale)[0]
            else:
                lo, c, fc = c, d, fd
                d = lo + inv_phi * (hi - lo)
                fd = cls._profile(t, xn, d, tscale)[0]
        beta_hat = 0.5 * (lo + hi)
        nll, mu, s2 = cls._profile(t, xn, beta_hat, tscale)
        return cls(mu=mu, sigma=math.sqrt(s2), beta=beta_hat, tscale=tscale,
                   x0=x0, neg_loglik=nll, n_obs=int(t.size))

    # -- 预测 -------------------------------------------------------------
    def mean_path(self, t: Sequence[float]) -> np.ndarray:
        """均值退化轨迹 E[X(t)] = x0 + μ·Λ(t)."""
        return self.x0 + self.mu * lambda_of_t(t, self.beta, self.tscale)

    def rul_distribution(self, t_now: float, x_now: float, threshold: float) -> Dict[str, float]:
        """解析 RUL 分布（点估计 + 方差）.

        返回 ``mean``（期望剩余寿命）、``std``、``median``（逆高斯中位数近似）、
        ``lambda_increment``（Λ 空间首达增量）。
        """
        d = float(threshold - x_now)
        if d <= 0:
            return {"mean": 0.0, "std": 0.0, "median": 0.0, "lambda_increment": 0.0}
        mean_lam = d / self.mu if self.mu > 0 else math.inf
        var_lam = d * self.sigma ** 2 / (self.mu ** 3) if self.mu > 0 else math.inf
        lam_now = float(lambda_of_t(t_now, self.beta, self.tscale))
        t_fail_mean = float(t_of_lambda(lam_now + mean_lam, self.beta, self.tscale))
        t_fail_med = float(t_of_lambda(lam_now + ig_ppf(0.5, d, self.mu, self.sigma),
                                       self.beta, self.tscale))
        # 方差近似：t = T_s (Λ/T_s)^{1/β} 的一阶 delta 方法
        dlam_dt = self.beta * (max(lam_now, 1e-9) / self.tscale) ** (1 - 1.0 / self.beta) if lam_now > 0 else 1.0
        std_t = math.sqrt(var_lam) / max(dlam_dt, 1e-9) if math.isfinite(var_lam) else math.inf
        return {
            "mean": max(t_fail_mean - t_now, 0.0),
            "std": std_t,
            "median": max(t_fail_med - t_now, 0.0),
            "lambda_increment": mean_lam,
        }

    def rul_percentiles(self, t_now: float, x_now: float, threshold: float,
                        probs: Sequence[float] = (0.05, 0.10, 0.25, 0.50, 0.75, 0.90, 0.95)) -> Dict[str, float]:
        """RUL 分位数（逆高斯分位 → 时间尺度反变换，单调变换不改变分位）."""
        d = float(threshold - x_now)
        lam_now = float(lambda_of_t(t_now, self.beta, self.tscale))
        out = {}
        for p in probs:
            if d <= 0 or self.mu <= 0:
                out[f"p{int(p * 100):02d}"] = 0.0
                continue
            dl = ig_ppf(float(p), d, self.mu, self.sigma)
            out[f"p{int(p * 100):02d}"] = max(float(t_of_lambda(lam_now + dl, self.beta, self.tscale)) - t_now, 0.0)
        return out

    def rul_confidence_interval(self, t_now: float, x_now: float, threshold: float,
                                conf: float = 0.90) -> Tuple[float, float]:
        """给定置信水平的 RUL 区间（默认 90% → p05~p95）."""
        lo_p, hi_p = (1 - conf) / 2, 1 - (1 - conf) / 2
        q = self.rul_percentiles(t_now, x_now, threshold, probs=(lo_p, hi_p))
        ks = list(q.keys())
        return q[ks[0]], q[ks[1]]

    def params(self) -> Dict[str, float]:
        return {"mu": self.mu, "sigma": self.sigma, "beta": self.beta,
                "tscale": self.tscale, "x0": self.x0, "negLoglik": self.neg_loglik}


# ---------------------------------------------------------------------------
# 随机效应模型（总体 + 在线贝叶斯更新）
# ---------------------------------------------------------------------------
@dataclass
class RandomEffectsWiener:
    """带随机漂移的 Wiener 过程：μ_j ~ N(μ0, σ_μ²)，EM 估计超参数[2]."""

    mu0: float
    sigma_mu: float
    sigma: float
    beta: float = 1.0
    tscale: float = 1.0
    n_units: int = 0

    @classmethod
    def fit(cls, trajectories: Sequence[Tuple[Sequence[float], Sequence[float]]],
            beta: Optional[float] = None, beta_range: Tuple[float, float] = (0.2, 3.0),
            max_iter: int = 200, tol: float = 1e-9) -> "RandomEffectsWiener":
        """EM 估计 (μ0, σ_μ, σ)。``trajectories`` 为 ``[(t, x), ...]``（每条为完整退化轨迹，建议取到失效）."""
        trajs = []
        tmax = 1.0
        for t, x in trajectories:
            t = np.asarray(t, dtype=float)
            x = np.asarray(x, dtype=float)
            if t.size < 3:
                continue
            o = np.argsort(t)
            t, x = t[o], x[o]
            trajs.append((t, x - x[0]))
            tmax = max(tmax, float(t.max()))
        if len(trajs) < 2:
            raise ValueError("随机效应 Wiener 至少需要 2 条有效轨迹")
        tscale = tmax

        # beta 搜索：以总体剖面似然为目标（用所有轨迹的增量合并）
        def total_nll(b: float) -> float:
            tot = 0.0
            for t, x in trajs:
                nll, _mu, _s2 = WienerModel._profile(t, x, b, tscale)
                if not np.isfinite(nll):
                    return math.inf
                tot += nll
            return tot

        if beta is None:
            grid = np.linspace(beta_range[0], beta_range[1], 40)
            vals = [(total_nll(float(b)), float(b)) for b in grid]
            vals = [v for v in vals if np.isfinite(v[0])]
            if not vals:
                raise ValueError("无法估计非线性指数 beta")
            beta_hat = min(vals)[1]
        else:
            beta_hat = float(beta)

        lam = [lambda_of_t(t, beta_hat, tscale) for t, _ in trajs]
        dx = [np.diff(x) for _, x in trajs]
        dlam = [np.diff(l) for l in lam]

        # 初始化：各单元 MLE
        mus = []
        s2s = []
        for dl, dxx in zip(dlam, dx):
            ok = dl > 1e-12
            if np.sum(ok) < 2:
                continue
            m = float(np.sum(dxx[ok]) / np.sum(dl[ok]))
            s2 = float(np.mean((dxx[ok] - m * dl[ok]) ** 2 / dl[ok]))
            mus.append(m)
            s2s.append(s2)
        if len(mus) < 2:
            raise ValueError("有效单元数不足，无法估计随机效应")
        # 初始化：μ0 用池化 MLE（Σ S_j / Σ Λ_j），逐单元 MLE 的噪声极大（方差 ≈ σ²/Λ），
        # 若用它初始化会导致 EM 停在错误的固定点（详见 docs/01 算法设计 §3.2）。
        s_tot = float(sum(float(np.sum(dxx[dl > 1e-12])) for dl, dxx in zip(dlam, dx)))
        l_tot = float(sum(float(np.sum(dl[dl > 1e-12])) for dl, dxx in zip(dlam, dx)))
        mu0 = s_tot / max(l_tot, 1e-12)
        sigma_mu = float(max(np.std(mus, ddof=1), abs(mu0) * 0.05, 1e-8))
        sigma = float(max(math.sqrt(np.mean(s2s)), 1e-8))

        active = [(dl, dxx) for dl, dxx in zip(dlam, dx) if np.sum(dl > 1e-12) >= 2]
        n_units = len(active)
        for _ in range(max_iter):
            # ---------------- E 步：后验 μ_j | 数据 ----------------
            e_mu, e_var = [], []
            for dl, dxx in active:
                ok = dl > 1e-12
                dl, dxx = dl[ok], dxx[ok]
                L = float(np.sum(dl))          # Λ(t_n) - Λ(t_0)
                S = float(np.sum(dxx))         # x_n - x_0
                prec = 1.0 / sigma_mu ** 2 + L / sigma ** 2
                V = 1.0 / prec
                m = V * (mu0 / sigma_mu ** 2 + S / sigma ** 2)
                e_mu.append(m)
                e_var.append(V)
            # ---------------- M 步：超参数 ----------------
            mu0_new = float(np.mean(e_mu))
            var_mu_new = max(float(np.mean([m * m + v for m, v in zip(e_mu, e_var)])) - mu0_new ** 2, 1e-12)
            # E[(Δx - μ_j ΔΛ)²/ΔΛ] = σ² + V_j·ΔΛ
            # => num = Σ(dx - m·dΛ)²/dΛ 的期望为 n·σ² + Σ_j V_j·Λ_j，故需扣除认知不确定性贡献
            num, corr, den = 0.0, 0.0, 0.0
            for (dl, dxx), m, V in zip(active, e_mu, e_var):
                ok = dl > 1e-12
                dl, dxx = dl[ok], dxx[ok]
                num += float(np.sum((dxx - m * dl) ** 2 / dl))
                corr += V * float(np.sum(dl))
                den += dl.size
            sigma_new = math.sqrt(max((num - corr) / max(den, 1e-9), 1e-12))
            converged = (abs(mu0_new - mu0) < tol and abs(sigma_new - sigma) < tol
                         and abs(math.sqrt(var_mu_new) - sigma_mu) < tol)
            mu0, sigma_mu, sigma = mu0_new, math.sqrt(var_mu_new), sigma_new
            if converged:
                break
        return cls(mu0=mu0, sigma_mu=sigma_mu, sigma=sigma, beta=beta_hat,
                   tscale=tscale, n_units=n_units)

    # -- 在线更新 ---------------------------------------------------------
    def posterior_mu(self, t_now: float, x_now: float, x_start: float = 0.0,
                     t_start: float = 0.0) -> Tuple[float, float]:
        """贝叶斯后验 μ 的均值与方差.

        似然的信息量为有效观测时长 ``Λ(t_now) - Λ(t_start)``，
        后验方差 ``V = 1/(1/σ_μ² + ΔΛ/σ²)``。
        """
        lam = float(lambda_of_t(t_now, self.beta, self.tscale) - lambda_of_t(t_start, self.beta, self.tscale))
        lam = max(lam, 0.0)
        prec = 1.0 / max(self.sigma_mu ** 2, 1e-12) + lam / max(self.sigma ** 2, 1e-12)
        var = 1.0 / prec
        s = float(x_now - x_start)
        mean = var * (self.mu0 / max(self.sigma_mu ** 2, 1e-12) + s / max(self.sigma ** 2, 1e-12))
        return mean, var

    def rul_distribution(self, t_now: float, x_now: float, threshold: float,
                         conf: float = 0.90, n_samples: int = 4000,
                         seed: Optional[int] = 0) -> Dict[str, object]:
        """RUL 分布：对后验 μ 做蒙特卡洛积分，并**显式抽样未来扩散过程**.

        两层不确定性都进入分布：① 认知不确定性（σ_μ，后验 μ 抽样）；② 偶然不确定性
        （σ，条件于 μ 的逆高斯首达时间抽样）。两者同时计入才能得到正确的区间宽度。
        

        实现细节（重要）：后验 μ 采样采用**截断正态的逆分布函数采样**（约束 μ>0，
        物理上设备必须退化），而不是简单裁剪上下端，避免破坏上尾：

            a = (0 - m)/s,  u ~ U(Phi(a), 1),  mu = m + s*Phi^{-1}(u)

        由于 ``RUL = d/μ`` 对 μ 是凸的单调变换，μ 在 0 附近的后验概率会放大 RUL 的
        右尾（当 σ_μ 相对 μ0 较大、单机数据不足以辨识漂移时尤其明显）。此时
        **均值是不稳健的统计量**（重尾），应优先使用中位数与分位数，本方法同时返回两者。
        """
        d = float(threshold - x_now)
        if d <= 0:
            return {"mean": 0.0, "lower": 0.0, "upper": 0.0, "percentiles": {}, "params": {}}
        m_post, v_post = self.posterior_mu(t_now, x_now)
        s_post = math.sqrt(max(v_post, 1e-18))
        rng = np.random.default_rng(seed)
        n = int(n_samples)
        # 截断正态 (0, inf) 的逆分布函数采样
        a = (0.0 - m_post) / s_post if s_post > 0 else -np.inf
        fa = float(norm_cdf(a))
        fa = min(max(fa, 0.0), 1.0 - 1e-12)
        u = fa + (1.0 - fa) * rng.random(n)
        mus = m_post + s_post * norm_ppf(u)
        mus = np.clip(mus, 1e-12, None)
        lam_now = float(lambda_of_t(t_now, self.beta, self.tscale))
        # 条件于漂移 μ，首达时间服从逆高斯 IG(mean=d/μ, shape=(d/σ)²)：
        # 这里**抽样**未来 Wiener 扩散导致的首达时间，而不是用确定性的 d/μ。
        # （Shape=d²/σ² 由 IG 的均值/方差关系 Var=dσ²/μ³ 推出。）
        means = np.clip(d / mus, 1e-12, None)
        shape = float((d / max(float(self.sigma), 1e-12)) ** 2)
        try:
            deltas = rng.wald(means, shape)
        except (ValueError, TypeError):
            deltas = np.asarray([rng.wald(float(m), shape) for m in means], dtype=float)
        deltas = np.where(np.isfinite(deltas), deltas, means)
        deltas = np.clip(deltas, 1e-12, None)
        t_fail = t_of_lambda(lam_now + deltas, self.beta, self.tscale)
        ruls = np.clip(t_fail - t_now, 0.0, None)
        lo_p, hi_p = (1 - conf) / 2, 1 - (1 - conf) / 2
        pct = {f"p{int(p * 100):02d}": float(np.percentile(ruls, p * 100))
               for p in (0.05, 0.10, 0.25, 0.50, 0.75, 0.90, 0.95)}
        return {
            "mean": float(np.mean(ruls)),
            "std": float(np.std(ruls)),
            "median": float(np.median(ruls)),
            "lower": float(np.percentile(ruls, lo_p * 100)),
            "upper": float(np.percentile(ruls, hi_p * 100)),
            "percentiles": pct,
            "confidence": conf,
            "posterior_mu": m_post,
            "posterior_mu_std": s_post,
            "params": {"mu0": self.mu0, "sigmaMu": self.sigma_mu, "sigma": self.sigma,
                       "beta": self.beta, "tscale": self.tscale,
                       "muPosterior": m_post, "threshold": threshold,
                        "futureDiffusionSampled": True},
        }

    def params(self) -> Dict[str, float]:
        return {"mu0": self.mu0, "sigmaMu": self.sigma_mu, "sigma": self.sigma,
                "beta": self.beta, "tscale": self.tscale, "nUnits": self.n_units}

    def to_dict(self) -> dict:
        return asdict(self)
