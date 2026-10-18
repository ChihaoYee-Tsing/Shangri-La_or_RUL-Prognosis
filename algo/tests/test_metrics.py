"""RUL 预测与退化特征评价指标的严格验证.

覆盖论文性质
------------
* Saxena et al. (PHM Society 2009 / IJPHM 2010)：NASA PHM08 **非对称**评分函数
  —— 滞后预测（高估 RUL，"该修没修"）的惩罚必须严格大于超前预测；α-λ 精度；PICP/MPIW。
* Coble & Hines (IJPHM 2011)：单调性 Mon / 趋势性 Tre / 鲁棒性 Rob 三准则。
* Javed et al. (IEEE TIM 2015)：综合准则 crit = w1·Mon + w2·Tre + w3·Rob。

运行::

    cd phm-system/algo && python -m unittest discover -s tests -t . -v
"""
from __future__ import annotations

import math
import unittest

import numpy as np

from phm.metrics import (alpha_lambda_accuracy, evaluate_health_index, evaluate_rul,
                         feature_criterion, mae, monotonicity, mpiw, mse, nasa_score, picp,
                         rmse, robustness, trendability)


class TestBasicErrorMetrics(unittest.TestCase):
    """小样本手算核对 MSE/MAE/RMSE（残差 = [0, 0, -1]）."""

    Y_TRUE = [1.0, 2.0, 3.0]
    Y_PRED = [1.0, 2.0, 4.0]

    def test_mse_mae_rmse_hand_computed(self):
        self.assertAlmostEqual(mse(self.Y_TRUE, self.Y_PRED), 1.0 / 3.0, places=12)
        self.assertAlmostEqual(mae(self.Y_TRUE, self.Y_PRED), 1.0 / 3.0, places=12)
        self.assertAlmostEqual(rmse(self.Y_TRUE, self.Y_PRED), math.sqrt(1.0 / 3.0), places=12)

    def test_perfect_prediction_is_zero(self):
        for f in (mse, mae, rmse):
            self.assertAlmostEqual(f(self.Y_TRUE, self.Y_TRUE), 0.0, places=12)
        self.assertAlmostEqual(nasa_score(self.Y_TRUE, self.Y_TRUE), 0.0, places=12)

    def test_rmse_sensitive_to_single_outlier(self):
        # 单个大偏差必须被平方放大：残差 [0,0,3] → MSE=3, RMSE=sqrt(3)
        self.assertAlmostEqual(mse([1, 1, 1], [1, 1, 4]), 3.0, places=12)
        self.assertAlmostEqual(rmse([1, 1, 1], [1, 1, 4]), math.sqrt(3.0), places=12)


class TestNasaScore(unittest.TestCase):
    """NASA PHM08 评分函数的**非对称性**与小样本手算核对.

    ``d = ŷ - y``；``d >= 0``（高估 RUL，滞后预测）走陡峭分支 ``exp(d/10)-1``，
    ``d < 0``（低估 RUL，超前预测）走平缓分支 ``exp(-d/13)-1``。工程语义：
    宁可早修，不能晚修。
    """

    def test_hand_computed_both_branches(self):
        # 高估 10：d=+10 → exp(10/10)-1 = e-1
        self.assertAlmostEqual(nasa_score([10.0], [20.0]), math.exp(1.0) - 1.0, places=12)
        # 低估 10：d=-10 → exp(+10/13)-1（注意符号：-d/13 = +10/13）
        self.assertAlmostEqual(nasa_score([20.0], [10.0]), math.exp(10.0 / 13.0) - 1.0, places=12)

    def test_overestimation_penalised_more_than_underestimation(self):
        over = nasa_score([100.0], [110.0])      # d = +10
        under = nasa_score([100.0], [90.0])      # d = -10
        self.assertGreater(over, under, "PHM08 评分必须对高估 RUL（滞后预测）惩罚更重")
        self.assertAlmostEqual(over, math.exp(1.0) - 1.0, places=12)
        self.assertAlmostEqual(under, math.exp(10.0 / 13.0) - 1.0, places=12)
        # 定量核对两分支的差距（e-1 ≈ 1.7183 vs e^{10/13}-1 ≈ 1.1581）
        self.assertGreater(over / under, 1.4)

    def test_additive_over_samples(self):
        # 评分函数是可加的：两样本的罚分等于各自罚分之和
        self.assertAlmostEqual(nasa_score([10.0, 20.0], [20.0, 10.0]),
                               nasa_score([10.0], [20.0]) + nasa_score([20.0], [10.0]), places=12)


class TestIntervalMetrics(unittest.TestCase):
    """PICP / MPIW / α-λ 精度（Saxena et al. 2010 的区间预测评价）."""

    def test_picp_full_and_zero_coverage(self):
        y = [1.0, 2.0, 3.0]
        self.assertEqual(picp(y, [0.0, 0.0, 0.0], [5.0, 5.0, 5.0]), 1.0)
        self.assertEqual(picp(y, [10.0, 10.0, 10.0], [20.0, 20.0, 20.0]), 0.0)
        # 边界闭区间：真值恰在端点也算覆盖
        self.assertEqual(picp([1.0], [1.0], [1.0]), 1.0)

    def test_picp_partial_coverage_and_mpiw(self):
        y = [1.0, 2.0, 3.0, 4.0]
        lo = [0.0, 0.0, 0.0, 0.0]
        hi = [2.5, 2.5, 2.5, 2.5]      # 仅覆盖 y=1,2 → PICP = 2/4
        self.assertAlmostEqual(picp(y, lo, hi), 0.5, places=12)
        self.assertAlmostEqual(mpiw(lo, hi), 2.5, places=12)

    def test_alpha_lambda_boundary_is_inclusive(self):
        # α=0.10 → 允许区间 [(1-α)y, (1+α)y] = [90, 110]（闭区间）
        self.assertEqual(alpha_lambda_accuracy([100.0], [110.0], 0.10), 1.0, "上边界应判命中")
        self.assertEqual(alpha_lambda_accuracy([100.0], [90.0], 0.10), 1.0, "下边界应判命中")
        self.assertEqual(alpha_lambda_accuracy([100.0], [110.0001], 0.10), 0.0, "越界应判未命中")
        self.assertEqual(alpha_lambda_accuracy([100.0, 100.0], [105.0, 130.0], 0.10), 0.5)

    def test_alpha_lambda_stricter_with_smaller_alpha(self):
        pred, true = [106.0], [100.0]
        self.assertEqual(alpha_lambda_accuracy(true, pred, 0.10), 1.0)
        self.assertEqual(alpha_lambda_accuracy(true, pred, 0.05), 0.0)


class TestMonotonicityTrendabilityRobustness(unittest.TestCase):
    """Coble & Hines (2011) 三准则的解析性质."""

    def test_monotonicity_strictly_increasing_is_one(self):
        self.assertEqual(monotonicity([1.0, 2.0, 3.0, 4.0, 5.0]), 1.0)
        self.assertEqual(monotonicity([5.0, 4.0, 3.0, 2.0, 1.0]), 1.0, "严格递减同样是完全单调")

    def test_monotonicity_alternating_is_zero(self):
        self.assertLess(monotonicity([1.0, 2.0, 1.0, 2.0, 1.0]), 0.05)
        self.assertEqual(monotonicity([1.0, 2.0]), 1.0)
        self.assertEqual(monotonicity([1.0]), 0.0, "单点无增量，按 0 处理")

    def test_trendability_perfect_linear_is_one(self):
        t = np.arange(1.0, 51.0)
        self.assertAlmostEqual(trendability(t, 2.0 + 0.1 * t), 1.0, places=12)
        self.assertAlmostEqual(trendability(t, 2.0 - 0.1 * t), 1.0, places=12, msg="取绝对值")
        self.assertEqual(trendability(t, np.full(50, 3.0)), 0.0, "常数序列无趋势")

    def test_robustness_clean_linear_equals_one_and_beats_noisy(self):
        t = np.arange(1.0, 51.0)
        clean = 2.0 + 0.1 * t
        rng = np.random.default_rng(20240514)
        noisy = clean + 1.0 * rng.standard_normal(t.size)
        r_clean = robustness(t, clean)
        r_noisy = robustness(t, noisy)
        self.assertAlmostEqual(r_clean, 1.0, places=9, msg="无噪声线性趋势的线性拟合残差为 0")
        self.assertAlmostEqual(r_noisy, 1.0, delta=0.3, msg="含噪序列鲁棒性应明显低于 1")
        self.assertGreater(r_clean, r_noisy, "鲁棒性必须随噪声增大而下降")
        # 鲁棒性定义域 (0,1]
        self.assertGreater(r_noisy, 0.0)

    def test_feature_criterion_weighting(self):
        t = np.arange(1.0, 51.0)
        c = feature_criterion(t, 2.0 + 0.1 * t)
        for key in ("monotonicity", "trendability", "robustness", "criterion"):
            self.assertIn(key, c)
        for key in ("monotonicity", "trendability", "robustness"):
            self.assertAlmostEqual(c[key], 1.0, places=9)
        # crit = 0.5*1 + 0.3*1 + 0.2*1 = 1.0
        self.assertAlmostEqual(c["criterion"], 1.0, places=9)


class TestEvaluateRul(unittest.TestCase):
    """统一评价字典的字段完整性（论文表格直接引用）."""

    def test_point_only_fields(self):
        out = evaluate_rul([1.0, 2.0, 3.0], [1.0, 2.0, 4.0])
        for key in ("rmse", "mae", "score", "alpha_lambda@0.1", "n", "bias"):
            self.assertIn(key, out)
        self.assertNotIn("picp", out, "未给区间时不应输出区间指标")
        self.assertEqual(out["n"], 3)
        self.assertAlmostEqual(out["bias"], 1.0 / 3.0, places=12)

    def test_interval_fields_present_when_intervals_given(self):
        out = evaluate_rul([1.0, 2.0, 3.0], [1.0, 2.0, 4.0],
                           lower=[0.0, 1.0, 2.0], upper=[2.0, 3.0, 4.0])
        self.assertIn("picp", out)
        self.assertIn("mpiw", out)
        self.assertEqual(out["picp"], 1.0)
        self.assertAlmostEqual(out["mpiw"], 2.0, places=12)
        self.assertAlmostEqual(out["rmse"], math.sqrt(1.0 / 3.0), places=12)

    def test_custom_alpha_key(self):
        out = evaluate_rul([1.0], [1.0], alpha=0.05)
        self.assertIn("alpha_lambda@0.05", out)

    def test_evaluate_health_index_correlation(self):
        hi_true = [100.0, 80.0, 60.0, 40.0, 20.0]
        hi_pred = [98.0, 82.0, 59.0, 41.0, 22.0]
        out = evaluate_health_index(hi_pred, hi_true)
        self.assertLess(out["rmse"], 3.0)
        self.assertLess(out["mae"], 3.0)
        # 预测与真值同向且差距很小：皮尔逊相关接近 1（实测 0.99889）
        self.assertGreater(out["pearson_r"], 0.99)


if __name__ == "__main__":
    unittest.main(verbosity=2)
