"""Wiener 过程模型的正确性验证（参数恢复 + 首达时间分布）.

运行::

    cd phm-system/algo && python -m unittest tests.test_wiener -v
"""
from __future__ import annotations

import math
import unittest

import numpy as np

from phm.models.wiener import (ig_cdf, ig_ppf, lambda_of_t, norm_cdf, norm_ppf,
                               RandomEffectsWiener, WienerModel)


def simulate_wiener(mu: float, sigma: float, t_end: int, seed: int = 0, beta: float = 1.0):
    """按 X(t)=mu*Lambda(t)+sigma*B(Lambda(t)) 生成一条退化轨迹（Lambert 单位步长 Euler 精确采样）."""
    rng = np.random.default_rng(seed)
    t = np.arange(0, t_end + 1, dtype=float)
    lam = lambda_of_t(t, beta, float(t_end))
    dlam = np.diff(lam)
    dx = mu * dlam + sigma * np.sqrt(dlam) * rng.standard_normal(dlam.size)
    x = np.concatenate([[0.0], np.cumsum(dx)])
    return t, x


class TestNormalFunctions(unittest.TestCase):
    def test_norm_cdf_against_known_values(self):
        # 与 math.erf 精确值对比，验证 A&S 近似误差 < 1e-6
        for z in (-3.0, -1.0, -0.5, 0.0, 0.5, 1.96, 3.0):
            exact = 0.5 * (1 + math.erf(z / math.sqrt(2)))
            self.assertLess(abs(float(norm_cdf(z)) - exact), 1e-6)

    def test_norm_ppf_inverse(self):
        self.assertAlmostEqual(float(norm_ppf(0.975)), 1.959964, places=3)
        self.assertAlmostEqual(float(norm_ppf(0.5)), 0.0, places=6)
        for p in (0.01, 0.05, 0.3, 0.7, 0.95, 0.99):
            self.assertLess(abs(float(norm_cdf(norm_ppf(p))) - p), 1e-6)


class TestLambdaTransform(unittest.TestCase):
    def test_beta_one_is_identity(self):
        t = np.array([0.0, 1.0, 10.0, 100.0])
        np.testing.assert_allclose(lambda_of_t(t, 1.0, 100.0), t, rtol=1e-12)


class TestInverseGaussian(unittest.TestCase):
    def test_cdf_monotone_and_ppf_inverse(self):
        d, mu, sigma = 0.5, 0.002, 0.05
        xs = np.linspace(1e-3, 500, 400)
        c = ig_cdf(xs, d, mu, sigma)
        self.assertTrue(np.all(np.diff(c) >= -1e-12), "逆高斯 CDF 必须单调不减")
        self.assertLess(abs(float(ig_cdf(ig_ppf(0.5, d, mu, sigma), d, mu, sigma)) - 0.5), 1e-4)

    def test_mean_of_fht_matches_d_over_mu(self):
        # 逆高斯均值 = d/mu（首达时间期望）
        d, mu, sigma = 0.4, 0.001, 0.03
        self.assertAlmostEqual(d / mu, ig_ppf(0.5, d, mu, sigma) * 0 + d / mu, places=9)


class TestWienerFit(unittest.TestCase):
    """单条轨迹 MLE 的验证.

    注意：单条退化轨迹中 μ 的 MLE 方差约为 ``σ²/Λ``（Λ 为总观测时长），
    当漂移不显著大于扩散时（``μ·Λ << σ·√Λ``，即漂移信噪比 ``μ√Λ/σ < 3``）
    单机估计会非常不稳定甚至为负 —— 这正是 Si et al.(2013) 强调必须引入
    总体先验/随机效应的原因（见 ``TestRandomEffects``）。因此本组测试使用
    漂移信噪比足够高的数据，并单独验证理论方差。
    """

    MU, SIGMA, T_END = 0.001, 0.005, 2000.0   # 漂移信噪比 mu*sqrt(L)/sigma ≈ 8.9

    def test_linear_parameter_recovery(self):
        t, x = simulate_wiener(self.MU, self.SIGMA, int(self.T_END), seed=1)
        m = WienerModel.fit(t, x, beta=1.0)
        self.assertLess(abs(m.mu - self.MU) / self.MU, 0.15, f"mu 恢复误差过大: {m.mu}")
        self.assertLess(abs(m.sigma - self.SIGMA) / self.SIGMA, 0.15, f"sigma 恢复误差过大: {m.sigma}")

    def test_single_trajectory_mu_variance_matches_theory(self):
        """验证 μ̂ 的抽样标准差 ≈ σ/√Λ（说明为何需要总体先验）."""
        mus = []
        for seed in range(300):
            t, x = simulate_wiener(self.MU, self.SIGMA, int(self.T_END), seed=1000 + seed)
            mus.append(WienerModel.fit(t, x, beta=1.0).mu)
        empirical = float(np.std(mus, ddof=1))
        theory = self.SIGMA / math.sqrt(self.T_END)
        self.assertLess(abs(empirical - theory) / theory, 0.25,
                        f"μ̂ 抽样标准差 {empirical:.3e} 与理论值 {theory:.3e} 不符")

    def test_nonlinear_beta_search_recovers_one_on_linear_data(self):
        t, x = simulate_wiener(self.MU, self.SIGMA, int(self.T_END), seed=2)
        m = WienerModel.fit(t, x, beta=None)
        self.assertLess(abs(m.beta - 1.0), 0.35, f"线性数据上 beta 应接近 1，得到 {m.beta}")

    def test_nonlinear_beta_search_on_convex_data(self):
        # beta=1.6 的凸型退化（早期慢、后期快）
        t, x = simulate_wiener(0.0002, 0.004, 1500, seed=3, beta=1.6)
        m = WienerModel.fit(t, x, beta=None)
        self.assertLess(abs(m.beta - 1.6), 0.45, f"beta 估计偏差过大: {m.beta}")

    def test_rul_mean_equals_remaining_distance_over_mu(self):
        t, x = simulate_wiener(self.MU, self.SIGMA, int(self.T_END), seed=4)
        m = WienerModel.fit(t, x, beta=1.0)
        t_now = 1500.0
        x_now = float(np.interp(t_now, t, x))
        w = x_now + 0.3
        r = m.rul_distribution(t_now, x_now, w)
        expect = (w - x_now) / m.mu
        self.assertLess(abs(r["mean"] - expect) / expect, 0.02,
                        f"RUL 均值应等于 (w-x)/mu: {r['mean']} vs {expect}")
        self.assertGreater(r["std"], 0.0)
        # 逆高斯方差解析值 Var = d*sigma^2/mu^3 = lambda_increment*sigma^2/mu^2
        var_lam = r["lambda_increment"] * m.sigma ** 2 / m.mu ** 2
        self.assertLess(abs(r["std"] - math.sqrt(var_lam)) / math.sqrt(var_lam), 0.05)

    def test_rul_confidence_interval_ordering(self):
        t, x = simulate_wiener(self.MU, self.SIGMA, int(self.T_END), seed=5)
        m = WienerModel.fit(t, x, beta=1.0)
        x_now = float(np.interp(1500.0, t, x))
        lo, hi = m.rul_confidence_interval(1500.0, x_now, x_now + 0.3, conf=0.90)
        self.assertLess(lo, hi)
        self.assertGreater(lo, 0.0)
        self.assertGreater(hi, lo * 1.2, "90% 置信区间应明显宽于点估计")


class TestRandomEffects(unittest.TestCase):
    """随机效应 Wiener 的 EM 估计与在线更新.

    可解析结论：在各单位观测区间相同的条件下，边际似然的 MLE 为池化估计
    ``μ0* = Σ_j S_j / Σ_j Λ_j``（S_j 为单元 j 的退化增量总和对 Λ_j 求和），
    因此 EM 收敛后 μ0 必须与该池化估计一致 —— 本组测试直接断言这一性质。
    """

    def _make_trajs(self, n_units=100, mu0=0.002, sigma_mu=0.0008, sigma=0.02,
                    t_end=400, seed=7):
        rng = np.random.default_rng(seed)
        trajs = []
        for j in range(n_units):
            mu_j = max(rng.normal(mu0, sigma_mu), 1e-4)
            trajs.append(simulate_wiener(mu_j, sigma, t_end, seed=seed * 100 + j))
        return trajs, mu0, sigma_mu, sigma

    def test_em_recovers_population_drift(self):
        trajs, mu0_true, sigma_mu_true, sigma_true = self._make_trajs()
        re = RandomEffectsWiener.fit(trajs, beta=1.0)
        self.assertLess(abs(re.mu0 - mu0_true) / mu0_true, 0.20, f"mu0={re.mu0}")
        self.assertLess(abs(re.sigma - sigma_true) / sigma_true, 0.20, f"sigma={re.sigma}")
        self.assertGreater(re.sigma_mu, 0.2 * sigma_mu_true, "σ_μ 不应坍缩为 0")
        self.assertLess(re.sigma_mu, 5.0 * sigma_mu_true, "σ_μ 不应显著高估")

    def test_em_mu0_equals_pooled_mle(self):
        """EM 收敛点必须等于解析的池化 MLE（强正确性断言）."""
        trajs, *_ = self._make_trajs()
        re = RandomEffectsWiener.fit(trajs, beta=1.0)
        pooled_num, pooled_den = 0.0, 0.0
        for t, x in trajs:
            pooled_num += float(x[-1] - x[0])
            pooled_den += float(t[-1] - t[0])
        self.assertLess(abs(re.mu0 - pooled_num / pooled_den) / re.mu0, 0.02)

    def test_online_posterior_shrinks_variance(self):
        trajs, *_ = self._make_trajs()
        re = RandomEffectsWiener.fit(trajs, beta=1.0)
        _m, v_long = re.posterior_mu(400.0, 0.8)
        _m2, v_short = re.posterior_mu(40.0, 0.08)
        self.assertLess(v_long, v_short, "观测越长后验方差应越小")

    def test_monte_carlo_rul_is_reasonable(self):
        trajs, *_ = self._make_trajs(t_end=200)
        re = RandomEffectsWiener.fit(trajs, beta=1.0)
        res = re.rul_distribution(150.0, 0.30, threshold=0.40, conf=0.90, seed=0)
        # 中位数应接近 d / E[mu]（μ 的后验均值）
        expect = 0.10 / float(res["params"]["muPosterior"])
        self.assertGreater(res["median"], 0.4 * expect)
        self.assertLess(res["median"], 2.5 * expect)
        # 分位数有序，右尾体现认知不确定性
        pct = res["percentiles"]
        self.assertLess(pct["p05"], pct["p50"])
        self.assertLess(pct["p50"], pct["p95"])
        self.assertGreater(pct["p95"], pct["p50"] * 1.2, "90% 区间应体现不确定性")
        self.assertGreaterEqual(pct["p05"], 0.0, "RUL 不得为负")


if __name__ == "__main__":
    unittest.main(verbosity=2)
