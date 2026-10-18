"""可靠性统计的严格验证：威布尔 MLE（含右删失）、MTBF/MTTR/可用度、NHPP 幂律、Laplace 趋势.

覆盖论文性质与已修复缺陷
------------------------
* Weibull (1951)：两参数威布尔分布的形状参数 β 决定浴盆曲线阶段（β<1 早期失效、
  β≈1 随机失效、β>1 耗损期），MTBF = η·Γ(1+1/β)。
* Nelson (1982)：右删失数据的 MLE —— **未故障设备必须作为删失样本计入**，
  否则 MTBF 被严重低估（这是本系统"按型号聚合 + 计入删失"的技术依据）。
* 张刘洋等 (中国医学装备 2024)：NHPP 幂律 m>1 表示故障强度递增（劣化）。
* Bose & Comer / Ascher & Feingold：Laplace 趋势检验的符号语义。

运行::

    cd phm-system/algo && python -m unittest discover -s tests -t . -v
"""
from __future__ import annotations

import math
import unittest

import numpy as np

from phm.reliability import (availability, b_life, bathtub_stage,
                             conditional_median_residual_life, laplace_trend_test, mtbf, mttr,
                             nhpp_power_law, reliability_report, weibull_cdf, weibull_fit,
                             weibull_hf, weibull_pdf, weibull_sf)


def _weibull_sample(beta: float, eta: float, n: int, seed: int) -> np.ndarray:
    """逆变换抽样 t = η·(-ln(1-u))^{1/β}（u~U(0,1)）."""
    rng = np.random.default_rng(seed)
    u = rng.random(n)
    return eta * (-np.log(1.0 - u)) ** (1.0 / beta)


class TestWeibullFit(unittest.TestCase):
    """威布尔 MLE 参数恢复与右删失效果."""

    BETA, ETA, N, SEED = 2.0, 500.0, 2000, 42

    def test_parameter_recovery(self):
        t = _weibull_sample(self.BETA, self.ETA, self.N, self.SEED)
        fit = weibull_fit(t)
        self.assertLess(abs(fit.beta - self.BETA) / self.BETA, 0.05,
                        f"β 恢复相对误差 >5%：{fit.beta}")
        self.assertLess(abs(fit.eta - self.ETA) / self.ETA, 0.05,
                        f"η 恢复相对误差 >5%：{fit.eta}")
        self.assertEqual(fit.n_failures, self.N)
        self.assertEqual(fit.n_censored, 0)

    def test_mtbf_matches_gamma_closed_form(self):
        """MTBF = η·Γ(1+1/β)；β=2 时 Γ(1.5) = √π/2."""
        t = _weibull_sample(self.BETA, self.ETA, self.N, self.SEED)
        fit = weibull_fit(t)
        theory = self.ETA * math.gamma(1.0 + 1.0 / self.BETA)
        self.assertAlmostEqual(theory, self.ETA * math.gamma(1.5), places=9)
        self.assertLess(abs(fit.mtbf - theory) / theory, 0.05, f"MTBF {fit.mtbf} vs 理论 {theory}")

    def test_b10_and_b50_match_closed_form(self):
        t = _weibull_sample(self.BETA, self.ETA, self.N, self.SEED)
        fit = weibull_fit(t)
        self.assertAlmostEqual(fit.b10, self.ETA * (-math.log(0.9)) ** 0.5, delta=self.ETA * 0.02)
        self.assertAlmostEqual(fit.b50, self.ETA * (math.log(2.0)) ** 0.5, delta=self.ETA * 0.03)
        self.assertLess(fit.b10, fit.b50)

    def test_right_censoring_raises_mtbf(self):
        """**关键工程性质**：同一批失效时间下，把未故障设备作为右删失计入后，
        估计的 MTBF 必须更大 —— 否则 MTBF 被系统性低估（Nelson 1982）。"""
        beta_t, eta_t = 2.0, 500.0
        full = _weibull_sample(beta_t, eta_t, 400, 5)
        t_end = 600.0
        failures = np.asarray([t for t in full if t <= t_end])
        censored = np.asarray([t_end] * int(np.sum(full > t_end)))
        self.assertGreaterEqual(failures.size, 2)
        self.assertGreaterEqual(censored.size, 10)

        naive = weibull_fit(failures)                       # 丢弃未故障设备（错误做法）
        correct = weibull_fit(failures, censored)           # 计入右删失（正确做法）
        self.assertEqual(correct.n_censored, int(censored.size))
        self.assertGreater(correct.mtbf, naive.mtbf,
                           f"计入右删失后 MTBF 必须增大：{correct.mtbf:.1f} vs {naive.mtbf:.1f}")
        # 定量：真实 MTBF=443.1，朴素估计严重低估，计入删失后误差 <10%
        theory = eta_t * math.gamma(1.5)
        self.assertLess(abs(naive.mtbf - theory) / theory, 0.30)
        self.assertLess(abs(correct.mtbf - theory) / theory, 0.10,
                        f"含右删失的 MTBF {correct.mtbf:.1f} 应接近理论值 {theory:.1f}")

    def test_numpy_array_censored_input_is_accepted(self):
        """回归测试：``suspended`` 曾用 ``(suspended or [])`` 处理，
        传入 ``np.ndarray`` 时触发 "truth value of an array ... is ambiguous" 而崩溃。"""
        t = _weibull_sample(2.0, 500.0, 100, 7)
        cens = np.full(20, 800.0)          # ndarray，不能报错
        fit = weibull_fit(t, cens)
        self.assertEqual(fit.n_censored, 20)
        self.assertTrue(math.isfinite(fit.mtbf))
        # 三种容器（list / tuple / ndarray）结果必须完全一致
        base = weibull_fit(t, list(cens))
        self.assertAlmostEqual(fit.eta, base.eta, places=9)
        self.assertAlmostEqual(weibull_fit(t, tuple(cens)).eta, base.eta, places=9)

    def test_fewer_than_two_failures_raises(self):
        with self.assertRaises(ValueError):
            weibull_fit([100.0])
        with self.assertRaises(ValueError):
            weibull_fit([])

    def test_ks_statistic_and_stage_fields(self):
        t = _weibull_sample(self.BETA, self.ETA, self.N, self.SEED)
        fit = weibull_fit(t)
        self.assertGreaterEqual(fit.ks_stat, 0.0)
        self.assertLess(fit.ks_stat, 0.10, "真实威布尔样本的 KS 统计量应很小")
        self.assertGreater(fit.ks_critical, 0.0)
        self.assertEqual(fit.stage, "WEAR_OUT_EARLY")
        self.assertIn("耗损", fit.stage_note)
        # 字段完整性（用子集断言，避免与后续新增诊断字段冲突）
        self.assertTrue({"beta", "eta", "n_failures", "n_censored", "loglik", "mtbf",
                         "b10", "b50", "ks_stat", "ks_critical", "stage",
                         "stage_note"}.issubset(set(fit.to_dict().keys())))


class TestWeibullDistributionFunctions(unittest.TestCase):
    """威布尔 CDF/SF/HF/PDF 的自洽性（β=1 退化为指数分布）."""

    def test_cdf_plus_sf_is_one(self):
        t = np.linspace(0.0, 2000.0, 50)
        np.testing.assert_allclose(weibull_cdf(t, 2.0, 500.0) + weibull_sf(t, 2.0, 500.0),
                                   1.0, rtol=1e-12)

    def test_exponential_special_case(self):
        # β=1 → R(t)=exp(-t/η)，h(t)=1/η 恒定
        t = np.array([0.0, 100.0, 500.0])
        np.testing.assert_allclose(weibull_sf(t, 1.0, 500.0), np.exp(-t / 500.0), rtol=1e-12)
        np.testing.assert_allclose(weibull_hf(t, 1.0, 500.0), np.full(3, 1.0 / 500.0), rtol=1e-12)

    def test_hazard_monotone_direction_follows_beta(self):
        t = np.linspace(1.0, 2000.0, 100)
        self.assertTrue(np.all(np.diff(weibull_hf(t, 2.0, 500.0)) > 0), "β>1 失效率递增")
        self.assertTrue(np.all(np.diff(weibull_hf(t, 0.5, 500.0)) < 0), "β<1 失效率递减")

    def test_pdf_integrates_to_one(self):
        t = np.linspace(1e-6, 4000.0, 200000)
        self.assertAlmostEqual(float(np.trapezoid(weibull_pdf(t, 2.0, 500.0), t)), 1.0, places=4)


class TestLifeQuantiles(unittest.TestCase):
    """B 寿命与条件中位剩余寿命的解析核对."""

    def test_b_life_exponential_case(self):
        """β=1（指数分布）时 B10 = η·(-ln 0.9) = 0.10536·η."""
        self.assertAlmostEqual(b_life(0.10, 1.0, 500.0), 500.0 * 0.10536051565782628, places=6)
        self.assertAlmostEqual(b_life(0.50, 1.0, 500.0), 500.0 * math.log(2.0), places=6)
        self.assertAlmostEqual(b_life(0.10, 1.0, 500.0), 500.0 * (-math.log(1.0 - 0.10)), places=9)

    def test_b_life_matches_inverse_cdf(self):
        for beta in (0.7, 1.0, 1.8, 3.0):
            for p in (0.05, 0.10, 0.50):
                b = b_life(p, beta, 500.0)
                self.assertAlmostEqual(float(weibull_cdf(b, beta, 500.0)), p, places=9)

    def test_b_life_invalid_probability_raises(self):
        for p in (0.0, 1.0, -0.5, 1.5):
            with self.assertRaises(ValueError):
                b_life(p, 2.0, 500.0)

    def test_conditional_median_residual_life_at_zero(self):
        """t=0 时 Δ = η·(ln 2)^{1/β} - 0."""
        for beta, eta in ((2.0, 500.0), (1.0, 300.0), (0.8, 1000.0)):
            expect = eta * (math.log(2.0)) ** (1.0 / beta)
            got = conditional_median_residual_life(beta, eta, 0.0)
            self.assertAlmostEqual(got, expect, delta=1e-6,
                                   msg=f"β={beta},η={eta}: {got} vs {expect}")

    def test_exponential_memoryless(self):
        """β=1 时指数分布无记忆性：任意时刻的条件中位剩余寿命恒为 η·ln2."""
        expect = 500.0 * math.log(2.0)
        for t_now in (0.0, 1.0, 100.0, 500.0, 2000.0):
            self.assertAlmostEqual(conditional_median_residual_life(1.0, 500.0, t_now),
                                   expect, delta=1e-6)

    def test_closed_form_general_case(self):
        beta, eta, t_now = 2.5, 800.0, 400.0
        expect = eta * ((t_now / eta) ** beta + math.log(2.0)) ** (1.0 / beta) - t_now
        self.assertAlmostEqual(conditional_median_residual_life(beta, eta, t_now), expect, places=9)
        # 耗损型（β>1）剩余寿命必须随已服役时间单调下降
        vals = [conditional_median_residual_life(beta, eta, t) for t in (0.0, 200.0, 400.0, 600.0)]
        self.assertEqual(vals, sorted(vals, reverse=True), "β>1 时条件中位剩余寿命应递减")


class TestBathtubStage(unittest.TestCase):
    """浴盆曲线阶段判定（工程判据）."""

    def test_stage_by_beta(self):
        self.assertEqual(bathtub_stage(0.5)[0], "EARLY_FAILURE")
        self.assertEqual(bathtub_stage(1.0)[0], "RANDOM_FAILURE")
        self.assertEqual(bathtub_stage(2.0)[0], "WEAR_OUT_EARLY")
        self.assertEqual(bathtub_stage(3.0)[0], "WEAR_OUT_STRONG")

    def test_wear_out_note_mentions_wear(self):
        self.assertIn("耗损", bathtub_stage(2.0)[1])
        self.assertIn("耗损", bathtub_stage(3.0)[1])

    def test_early_failure_note_explains_no_wear_out(self):
        note = bathtub_stage(0.5)[1]
        self.assertIn("早期失效", note)
        self.assertIn("不具备耗损性退化特征", note)

    def test_boundary_betas(self):
        self.assertEqual(bathtub_stage(0.949)[0], "EARLY_FAILURE")
        self.assertEqual(bathtub_stage(1.049)[0], "RANDOM_FAILURE")
        self.assertEqual(bathtub_stage(1.051)[0], "WEAR_OUT_EARLY")
        self.assertEqual(bathtub_stage(2.001)[0], "WEAR_OUT_STRONG")


class TestMtbfMttrAvailability(unittest.TestCase):
    """MTBF / MTTR / 固有可用度手算核对."""

    def test_mtbf_hand_computed(self):
        self.assertAlmostEqual(mtbf([100.0, 200.0, 300.0]), 200.0, places=12)
        self.assertAlmostEqual(mtbf([50.0, 50.0]), 50.0, places=12)

    def test_mtbf_ignores_non_positive_and_empty(self):
        self.assertAlmostEqual(mtbf([0.0, -10.0, 100.0, 300.0]), 200.0, places=12)
        self.assertEqual(mtbf([]), float("inf"))

    def test_mttr_hand_computed(self):
        self.assertAlmostEqual(mttr([2.0, 4.0]), 3.0, places=12)
        self.assertEqual(mttr([]), 0.0)
        self.assertEqual(mttr([0.0, -1.0]), 0.0)

    def test_availability_hand_computed(self):
        self.assertAlmostEqual(availability(200.0, 3.0), 200.0 / 203.0, places=12)
        self.assertAlmostEqual(availability(990.0, 10.0), 0.99, places=12)

    def test_availability_one_when_mttr_zero(self):
        self.assertEqual(availability(1234.0, 0.0), 1.0)

    def test_availability_nan_for_degenerate_input(self):
        self.assertTrue(math.isnan(availability(0.0, 0.0)))
        self.assertTrue(math.isnan(availability(float("inf"), 1.0)))


class TestNhppPowerLaw(unittest.TestCase):
    """NHPP 幂律：m>1 故障强度递增（劣化），m≈1 随机失效（张刘洋等 2024）."""

    def test_increasing_intensity_gives_m_greater_than_one(self):
        # 30 个故障点密集排在观测后期 → 强度递增
        times = list(np.concatenate([np.linspace(1.0, 100.0, 5), np.linspace(800.0, 1000.0, 25)]))
        res = nhpp_power_law(times, 1000.0)
        self.assertGreater(res["m"], 1.2, f"后期密集故障应得 m>1，实测 m={res['m']}")
        self.assertIn("递增", res["verdict"])
        self.assertIn("劣化", res["verdict"])
        self.assertGreater(res["theta"], 0.0)

    def test_uniform_intensity_gives_m_near_one(self):
        times = list(np.linspace(0.0, 1000.0, 201)[1:])       # 均匀分布（n=200）
        res = nhpp_power_law(times, 1000.0)
        self.assertLess(abs(res["m"] - 1.0), 0.06, f"均匀分布应得 m≈1，实测 m={res['m']}")
        self.assertIn("恒定", res["verdict"])

    def test_decreasing_intensity_gives_m_less_than_one(self):
        times = [float(i ** 3) for i in range(1, 11)]          # 间隔递增 → 强度递减
        res = nhpp_power_law(times, 1000.0)
        self.assertLess(res["m"], 0.95)
        self.assertIn("递减", res["verdict"])

    def test_insufficient_samples(self):
        res = nhpp_power_law([100.0], 1000.0)
        self.assertTrue(math.isnan(res["m"]))
        self.assertEqual(res["verdict"], "样本不足")

    def test_least_squares_cross_check_is_positive(self):
        times = list(np.linspace(10.0, 1000.0, 40))
        res = nhpp_power_law(times, 1000.0)
        self.assertGreater(res["m_least_squares"], 0.0)
        self.assertIn("m>1", res["trend_m_interp"])


class TestLaplaceTrendTest(unittest.TestCase):
    """Laplace 趋势检验：U 的符号必须与 trend 文案语义一致.

    标准语义（Ascher & Feingold 1984；与同模块 nhpp_power_law 必须自洽）：
    故障点**偏向观测后期** ⇒ 失效率递增（劣化）⇒ U > 0；
    故障点**偏向观测前期**（间隔递增，可靠性增长）⇒ U < 0。
    """

    def test_insufficient_samples(self):
        for n in (0, 1, 2):
            res = laplace_trend_test(list(np.arange(1.0, n + 1)), 100.0)
            self.assertEqual(res["U"], 0.0)
            self.assertEqual(res["trend"], "样本不足")
            self.assertEqual(res["n"], float(n))

    def test_increasing_gaps_means_improving_reliability(self):
        # 故障间隔递增（i^3）→ 故障集中在前期 → 可靠性改善 → U<0 且文案不得说"变短"
        times = [float(i ** 3) for i in range(1, 11)]
        res = laplace_trend_test(times, 1000.0)
        self.assertLess(res["U"], -1.96, "间隔递增应给出显著负 U")
        self.assertIn("变长", res["trend"], f"间隔递增的文案必须为「间隔变长」，实测 {res['trend']}")
        self.assertIn("改善", res["trend"])
        # 与 NHPP 幂律结论自洽：同一序列 m<1（可靠性增长）
        self.assertLess(nhpp_power_law(times, 1000.0)["m"], 1.0)

    def test_late_clustered_failures_means_degradation(self):
        times = list(np.concatenate([np.linspace(1.0, 100.0, 5), np.linspace(800.0, 1000.0, 25)]))
        res = laplace_trend_test(times, 1000.0)
        self.assertGreater(res["U"], 1.96, "后期密集故障应给出显著正 U")
        self.assertIn("变短", res["trend"], f"后期密集的文案必须为「间隔变短」，实测 {res['trend']}")
        self.assertIn("退化", res["trend"])
        self.assertGreater(nhpp_power_law(times, 1000.0)["m"], 1.0)

    def test_uniform_failures_have_no_trend(self):
        times = list(np.linspace(0.0, 1000.0, 101)[1:])
        res = laplace_trend_test(times, 1000.0)
        self.assertLess(abs(res["U"]), 1.96)
        self.assertEqual(res["trend"], "无显著趋势")

    def test_t_end_shorter_than_last_failure_is_clamped(self):
        # 内部取 T = max(t_end, t[-1])：t_end=100 应被夹到 t[-1]=300
        times = [100.0, 200.0, 300.0]
        self.assertAlmostEqual(laplace_trend_test(times, 100.0)["U"],
                               laplace_trend_test(times, 300.0)["U"], places=12)
        self.assertNotAlmostEqual(laplace_trend_test(times, 100.0)["U"],
                                  laplace_trend_test(times, 1000.0)["U"], places=6)


class TestReliabilityReport(unittest.TestCase):
    """可靠性综合报告的结论正确性与降级行为."""

    def test_insufficient_failures_reports_not_predictable(self):
        rep = reliability_report([500.0])
        self.assertFalse(rep["predictable"])
        self.assertIn("样本不足", rep["conclusion"])
        self.assertEqual(rep["nFailures"], 1)
        self.assertNotIn("weibull", rep)

    def test_empty_input_is_safe(self):
        rep = reliability_report([])
        self.assertFalse(rep["predictable"])
        self.assertIsNone(rep["mtbfNaive"])
        self.assertIn("样本不足", rep["conclusion"])

    def test_wear_out_data_is_predictable(self):
        t = _weibull_sample(2.0, 500.0, 300, 11)
        rep = reliability_report(list(t), t_end=float(max(t)))
        self.assertTrue(rep["predictable"], f"β={rep['weibull']['beta']:.3f} 应判为可预测")
        self.assertGreater(rep["weibull"]["beta"], 1.05)
        self.assertIn("B10", rep["conclusion"])
        self.assertGreater(rep["conditionalMedianResidualLife"], 0.0)
        self.assertIn("laplace", rep)
        self.assertIn("nhpp", rep)
        self.assertIsNotNone(rep["mtbfNaive"])

    def test_early_failure_data_is_not_predictable(self):
        t = _weibull_sample(0.6, 500.0, 300, 12)
        rep = reliability_report(list(t), t_end=float(max(t)))
        self.assertFalse(rep["predictable"], "β<1（早期失效）不应外推寿命")
        self.assertIn("不建议", rep["conclusion"])

    def test_availability_reported_when_mttr_given(self):
        rep = reliability_report([100.0, 200.0, 300.0], repair_hours=[2.0, 4.0])
        self.assertAlmostEqual(rep["mtbfNaive"], 200.0, places=9)
        self.assertAlmostEqual(rep["mttr"], 3.0, places=9)
        self.assertAlmostEqual(rep["availability"], 200.0 / 203.0, places=9)

    def test_numpy_censored_input_is_accepted(self):
        """回归测试：``censored``/``repair_hours`` 曾对 ndarray 触发真值歧义异常."""
        t = _weibull_sample(2.0, 500.0, 100, 13)
        rep = reliability_report(t, censored=np.full(30, 900.0), repair_hours=np.array([3.0, 5.0]))
        self.assertEqual(rep["nCensored"], 30)
        self.assertTrue(rep["predictable"])
        self.assertAlmostEqual(rep["mttr"], 4.0, places=9)


if __name__ == "__main__":
    unittest.main(verbosity=2)
