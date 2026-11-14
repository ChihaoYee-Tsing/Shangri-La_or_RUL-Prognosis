"""健康指数构建的严格验证：组合赋权 / AHP / 熵权 / 马氏距离 / PCA / 模糊综合评判 / 低频五维评估.

覆盖论文性质与已修复缺陷
------------------------
* Saaty (1980) AHP：互反判断矩阵的主特征向量为权重，CR=CI/RI<0.10 才算通过一致性检验；
  完全一致矩阵的 CR 必须为 0。
* Shannon (1948) 熵权法：信息熵越小（分布越集中）差异系数越大、权重越高；
  **常量指标不含任何区分信息，熵权必须为 0**
  —— 这是真实修复过的缺陷：min-max 归一化后常量列概率 p=0 → 熵 e=0 → 差异系数 d=1
  → 常量指标反而拿到最大权重（实测曾出现两个常量维度各得 0.318 权重）。
* 韩新明 (2024) 组合赋权：w = α·w_AHP + (1-α)·w_熵，小样本 α 向 AHP 倾斜，且有权重下限。
* Mahalanobis (1936) / Liu et al. (IEEE TASE 2013)：马氏距离型复合健康指数。
* Zadeh (1965) 模糊集：梯形隶属度与 B = W ∘ R 综合评判。

运行::

    cd phm-system/algo && python -m unittest discover -s tests -t . -v
"""
from __future__ import annotations

import math
import unittest

import numpy as np

from phm.config import DIM_NAMES, HEALTH_LEVEL_THRESHOLDS
from phm.health_index import (DIM_ORDER, LEVEL_CENTERS, LEVEL_SETS, DeviceEventData,
                              LowFreqHealthEvaluator, adaptive_alpha, ahp_weights,
                              build_degradation_series, combined_weights, entropy_weight,
                              fuse_with_reliability, fuzzy_evaluate, mahalanobis_health,
                              pca_health, quantile_thresholds, trapezoid_membership)
from phm.simulate import lab_lowfreq


class TestEntropyWeight(unittest.TestCase):
    """熵权法：JSON/矩阵输入的客观定权（Shannon 1948）."""

    def test_constant_column_gets_zero_weight(self):
        """回归测试：常量列曾被错误赋予**最大**权重（熵权法经典病态）."""
        X = [[1.0, 5.0, 0.0],
             [2.0, 5.0, 10.0],
             [3.0, 5.0, 20.0],
             [4.0, 5.0, 30.0]]
        r = entropy_weight(X)
        w = r["weights"]
        self.assertAlmostEqual(w[1], 0.0, places=12, msg="常量列（第 2 列）的熵权必须为 0")
        self.assertTrue(r["degenerate"][1], "常量列必须被标记为 degenerate")
        self.assertAlmostEqual(r["diversity"][1], 0.0, places=12)
        self.assertFalse(r["degenerate"][0])
        self.assertFalse(r["degenerate"][2])
        # 三列权重之和为 1，且非常量列分走全部权重
        self.assertAlmostEqual(sum(w), 1.0, places=12)
        self.assertAlmostEqual(w[0] + w[2], 1.0, places=12)
        # 退化说明必须出现在 note 中（便于接口层如实告知前端）
        self.assertTrue(r["note"])

    def test_concentrated_column_outweighs_uniform_column(self):
        """差异明显（取值高度集中 → 熵小 → 差异系数大）的列权重更大."""
        concentrated = [0.0, 0.0, 0.0, 0.0, 0.0, 10.0]
        dispersed = [0.0, 1.0, 2.0, 3.0, 4.0, 10.0]
        r = entropy_weight(list(zip(concentrated, dispersed)))
        w = r["weights"]
        self.assertGreater(w[0], w[1], "取值集中的列信息熵更小，熵权应更大")
        self.assertLess(r["entropy"][0], r["entropy"][1])
        self.assertGreater(r["diversity"][0], r["diversity"][1])
        self.assertAlmostEqual(sum(w), 1.0, places=12)

    def test_single_sample_degrades_to_equal_weights(self):
        r = entropy_weight([[1.0, 2.0, 3.0]])
        self.assertEqual(r["weights"], [1.0 / 3.0] * 3, "n=1 时熵无定义，必须退化为等权")
        self.assertEqual(r["entropy"], [1.0, 1.0, 1.0])

    def test_weights_are_non_negative_and_normalised(self):
        rng = np.random.default_rng(2024)
        r = entropy_weight(rng.uniform(0, 100, (25, 5)))
        w = np.asarray(r["weights"])
        self.assertTrue(np.all(w >= 0.0))
        self.assertAlmostEqual(float(w.sum()), 1.0, places=12)


class TestAhpWeights(unittest.TestCase):
    """AHP 幂法 + 一致性比率（Saaty 1980）."""

    def test_consistent_all_ones_matrix(self):
        r = ahp_weights(np.ones((3, 3)))
        np.testing.assert_allclose(r["weights"], [1.0 / 3.0] * 3, rtol=1e-9)
        self.assertAlmostEqual(r["CR"], 0.0, places=12)
        self.assertAlmostEqual(r["CI"], 0.0, places=12)
        self.assertTrue(r["consistent"])

    def test_consistent_pairwise_matrix(self):
        r = ahp_weights([[1.0, 3.0], [1.0 / 3.0, 1.0]])
        np.testing.assert_allclose(r["weights"], [0.75, 0.25], rtol=1e-9)
        self.assertAlmostEqual(r["lambda_max"], 2.0, places=9)
        self.assertAlmostEqual(r["CR"], 0.0, places=12)
        self.assertTrue(r["consistent"])

    def test_known_3x3_recovers_priority_vector(self):
        """由优先向量 w=[0.5,0.3,0.2] 生成完全一致矩阵 a_ij=w_i/w_j，幂法必须精确还原."""
        w = [0.5, 0.3, 0.2]
        A = [[1.0, w[0] / w[1], w[0] / w[2]],
             [w[1] / w[0], 1.0, w[1] / w[2]],
             [w[2] / w[0], w[2] / w[1], 1.0]]
        r = ahp_weights(A)
        for got, want in zip(r["weights"], w):
            self.assertLess(abs(got - want) / want, 0.01, f"AHP 权重 {got} 与手算 {want} 相对误差 >1%")
        self.assertAlmostEqual(r["lambda_max"], 3.0, places=9, msg="完全一致矩阵 λmax=n")
        self.assertAlmostEqual(r["CR"], 0.0, places=12)

    def test_highly_inconsistent_matrix_rejected(self):
        """循环互反矩阵 [[1,9,1/9],[1/9,1,9],[9,1/9,1]] 的 CR 必然远超 0.10."""
        A = [[1.0, 9.0, 1.0 / 9.0],
             [1.0 / 9.0, 1.0, 9.0],
             [9.0, 1.0 / 9.0, 1.0]]
        r = ahp_weights(A)
        self.assertGreater(r["CR"], 0.10, f"高度不一致矩阵应被否决，实测 CR={r['CR']}")
        self.assertFalse(r["consistent"])
        self.assertGreater(r["lambda_max"], 3.0)
        self.assertAlmostEqual(sum(r["weights"]), 1.0, places=9)

    def test_non_square_matrix_raises(self):
        with self.assertRaises(ValueError):
            ahp_weights([[1.0, 2.0, 3.0], [1.0, 2.0, 3.0]])


class TestCombinedWeights(unittest.TestCase):
    """组合赋权 + 权重下限保护（韩新明 2024）."""

    def test_normal_case_sums_to_one(self):
        w = combined_weights([0.4, 0.3, 0.3], [0.2, 0.3, 0.5], alpha=0.5)
        np.testing.assert_allclose(w, [0.3, 0.3, 0.4], atol=1e-12)
        self.assertAlmostEqual(sum(w), 1.0, places=12)

    def test_alpha_zero_and_one_are_pure_strategies(self):
        np.testing.assert_allclose(combined_weights([0.4, 0.3, 0.3], [0.2, 0.3, 0.5], alpha=0.0),
                                   [0.2, 0.3, 0.5], atol=1e-12)
        np.testing.assert_allclose(combined_weights([0.4, 0.3, 0.3], [0.2, 0.3, 0.5], alpha=1.0),
                                   [0.4, 0.3, 0.3], atol=1e-12)

    def test_floor_protection_survives_renormalisation(self):
        """回归测试：小权重被抬到 floor 后若直接重新归一化，会被重新压到 floor 以下
        （[0.96,0.02,0.02] → 旧实现返回 0.0294 < 0.03，权重下限保护名存实亡）."""
        w = combined_weights([0.96, 0.02, 0.02], [0.96, 0.02, 0.02], alpha=0.5, floor=0.03)
        self.assertAlmostEqual(sum(w), 1.0, places=12, msg="权重和必须为 1")
        for v in w:
            self.assertGreaterEqual(v, 0.03 - 1e-12, f"权重 {v} 低于下限 0.03，下限保护失效")
        self.assertAlmostEqual(w[0], 0.94, places=9)

    def test_floor_protection_on_default_dimension_layout(self):
        """5 维默认布局 + 两个维度熵权为 0（常量指标）：仍须满足 w_j ≥ floor."""
        w_ahp = [3.0 / 11.0] * 3 + [1.0 / 11.0] * 2
        w_ent = [0.4, 0.3, 0.3, 0.0, 0.0]
        w = combined_weights(w_ahp, w_ent, alpha=0.65, floor=0.03)
        self.assertAlmostEqual(sum(w), 1.0, places=12)
        for v in w:
            self.assertGreaterEqual(v, 0.03 - 1e-12)

    def test_length_mismatch_raises(self):
        with self.assertRaises(ValueError):
            combined_weights([0.5, 0.5], [0.3, 0.3, 0.4])


class TestAdaptiveAlpha(unittest.TestCase):
    """小样本时 α 向 AHP 倾斜，一致性变差时下调 AHP 占比."""

    def test_small_sample_favours_ahp(self):
        self.assertGreaterEqual(adaptive_alpha(9), 0.6, "n=9 属小样本，α 必须 ≥0.6")
        self.assertAlmostEqual(adaptive_alpha(9), 0.65, places=12)

    def test_large_sample_uses_base(self):
        self.assertAlmostEqual(adaptive_alpha(500), 0.5, places=12)

    def test_larger_cr_reduces_alpha(self):
        prev = adaptive_alpha(9, cr=0.0)
        for cr in (0.02, 0.05, 0.10, 0.20):
            cur = adaptive_alpha(9, cr=cr)
            self.assertLess(cur, prev, f"CR={cr} 时应下调 α")
            prev = cur

    def test_alpha_always_within_bounds(self):
        for n in (1, 9, 29, 30, 1000):
            for cr in (0.0, 0.001, 0.1, 0.5, 5.0):
                a = adaptive_alpha(n, cr=cr)
                self.assertGreaterEqual(a, 0.2)
                self.assertLessEqual(a, 0.8)


class TestMahalanobisHealth(unittest.TestCase):
    """马氏距离型健康指数（Mahalanobis 1936 / Liu et al. 2013）."""

    @classmethod
    def setUpClass(cls):
        rng = np.random.default_rng(0)
        cls.baseline = rng.normal(0.0, 1.0, (50, 3))
        mu = cls.baseline.mean(axis=0)
        sd = cls.baseline.std(axis=0)
        cls.outlier = (mu + 5.0 * sd).reshape(1, 3)
        cls.X = np.vstack([cls.baseline, cls.outlier])

    def test_outlier_scores_significantly_lower(self):
        res = mahalanobis_health(self.X, ref=self.baseline)
        hi = np.asarray(res["hi"])
        self.assertEqual(hi.size, self.X.shape[0])
        self.assertLess(hi[-1], hi[:-1].min(), "偏离健康基线的样本 HI 必须更低")
        self.assertLess(hi[-1], 0.5 * hi[:-1].min(), "差距必须显著（而非勉强更低）")
        # D² 与 HI 反向：D² 越大 HI 越低
        d2 = np.asarray(res["d2"])
        self.assertGreater(d2[-1], d2[:-1].max())
        self.assertAlmostEqual(res["chi2_95"],
                               float(3 * (1 - 2.0 / 27 + 1.6448536269514722 * math.sqrt(2.0 / 27)) ** 3),
                               places=9)

    def test_hi_within_zero_to_hundred(self):
        res = mahalanobis_health(self.X, ref=self.baseline)
        hi = np.asarray(res["hi"])
        self.assertTrue(np.all(hi > 0.0), "HI 必须严格大于 0（指数映射不会取到 0）")
        self.assertTrue(np.all(hi <= 100.0), "HI 上界为 100")
        self.assertEqual(len(res["mean"]), 3)

    def test_collinear_features_do_not_raise(self):
        """高度共线（复制列）→ Σ 奇异，收缩估计必须兜住（notes-A 指出的小样本病态）."""
        rng = np.random.default_rng(3)
        a = rng.normal(0.0, 1.0, 40)
        b = rng.normal(0.0, 1.0, 40)
        X = np.column_stack([a, a, b, b + 1e-12])
        res = mahalanobis_health(X)      # 不应抛 LinAlgError
        hi = np.asarray(res["hi"])
        self.assertTrue(np.all(np.isfinite(hi)))
        self.assertTrue(np.all(hi > 0.0) and np.all(hi <= 100.0))

    def test_baseline_mean_maps_near_hundred(self):
        # 基线样本（D² 约为特征数 p）应落在健康区
        res = mahalanobis_health(self.baseline, ref=self.baseline)
        self.assertGreater(float(np.mean(res["hi"])), 50.0)


class TestPcaHealth(unittest.TestCase):
    """PCA 主成分融合健康指数：主成分数 ≥1，离基线越远 HI 越低."""

    def test_components_and_distance_ordering(self):
        rng = np.random.default_rng(7)
        healthy = rng.normal(0.0, 0.05, (60, 3))
        mags = np.arange(1.0, 6.0)                       # 逐步远离健康基线
        deviate = np.array([[m, 0.8 * m, 0.6 * m] for m in mags])
        res = pca_health(np.vstack([healthy, deviate]))
        hi = np.asarray(res["hi"])
        self.assertGreaterEqual(res["n_components"], 1)
        self.assertLessEqual(res["n_components"], 3)
        self.assertEqual(len(res["explained_ratio"]), res["n_components"])
        self.assertEqual(len(res["loadings"]), res["n_components"])
        # 退化样本内部的 HI 必须随偏离距离严格递减
        tail = hi[-mags.size:]
        self.assertTrue(np.all(np.diff(tail) < 0.0), f"离基线越远 HI 越低，实测 {tail}")
        # 健康簇的 HI 明显高于最远样本
        self.assertGreater(float(np.mean(hi[:60])), float(tail[-1]) * 10.0)

    def test_single_sample_and_duplicate_columns_are_safe(self):
        X = np.array([[1.0, 1.0, 2.0], [2.0, 2.0, 3.0], [3.0, 3.0, 4.0]])
        res = pca_health(X)
        self.assertGreaterEqual(res["n_components"], 1)
        self.assertTrue(np.all(np.isfinite(res["hi"])))


class TestTrapezoidMembership(unittest.TestCase):
    """梯形隶属度函数（Zadeh 1965）."""

    PARAMS = (70.0, 78.0, 85.0, 92.0)

    def test_plateau_is_one(self):
        for x in (78.0, 80.0, 85.0):
            self.assertEqual(trapezoid_membership(x, self.PARAMS), 1.0)

    def test_outside_support_is_zero(self):
        for x in (-1e9, 0.0, 69.999, 70.0, 92.0, 92.001, 1e9):
            self.assertEqual(trapezoid_membership(x, self.PARAMS), 0.0)

    def test_linear_ramps_match_formula(self):
        self.assertAlmostEqual(trapezoid_membership(74.0, self.PARAMS), 0.5, places=12)
        self.assertAlmostEqual(trapezoid_membership(88.5, self.PARAMS), 0.5, places=12)

    def test_continuity_at_support_boundaries(self):
        eps = 1e-9
        for edge in (70.0, 92.0):
            left = trapezoid_membership(edge - eps, self.PARAMS)
            right = trapezoid_membership(edge + eps, self.PARAMS)
            self.assertAlmostEqual(left, right, places=8, msg=f"x={edge} 处左右极限应相等")
            self.assertAlmostEqual(left, 0.0, places=6)

    def test_all_level_sets_cover_full_range(self):
        # 0~100 上任意点至少在某个等级上有隶属度（除了 ≤0 以及 ≥100 的端点）
        for x in np.linspace(0.1, 99.9, 200):
            total = sum(trapezoid_membership(float(x), p) for p in LEVEL_SETS.values())
            self.assertGreater(total, 0.0, f"x={x} 不属于任何健康等级，隶属度覆盖有缺口")


class TestFuzzyEvaluate(unittest.TestCase):
    """模糊综合评判 B = W ∘ R（韩新明 2024 / Zadeh 1965）."""

    def test_membership_normalised(self):
        for score in (10.0, 30.0, 55.0, 77.0, 95.0):
            res = fuzzy_evaluate([score] * 5, [0.2] * 5)
            self.assertAlmostEqual(sum(res["membership"].values()), 1.0, places=9)
            self.assertEqual(len(res["membership"]), 5)

    def test_crisp_score_between_level_centres(self):
        lo, hi = min(LEVEL_CENTERS.values()), max(LEVEL_CENTERS.values())
        for score in np.linspace(0.0, 100.0, 41):
            res = fuzzy_evaluate([float(score)] * 5, [0.2] * 5)
            self.assertGreaterEqual(res["crisp_score"], lo - 1e-9)
            self.assertLessEqual(res["crisp_score"], hi + 1e-9)
            self.assertIn(res["level_max"], LEVEL_SETS)
            self.assertIn(res["level_weighted"], LEVEL_SETS)

    def test_crisp_score_monotone_in_scores(self):
        scores = [30.0, 40.0, 50.0, 60.0, 70.0, 80.0, 90.0]
        crisps = [fuzzy_evaluate([s] * 5, [0.2] * 5)["crisp_score"] for s in scores]
        self.assertEqual(crisps, sorted(crisps), f"清晰化分值应随输入得分单调，实测 {crisps}")
        self.assertEqual(crisps[0], 20.0, "全维度 30 分应判定为「故障」等级中心")
        self.assertAlmostEqual(crisps[-1], 95.0 * (90 - 85) / 7 + 81.5 * (92 - 90) / 7, places=9)

    def test_extreme_scores_map_to_extreme_levels(self):
        self.assertEqual(fuzzy_evaluate([100.0] * 5, [0.2] * 5)["level_max_name"], "优")
        self.assertEqual(fuzzy_evaluate([10.0] * 5, [0.2] * 5)["level_max_name"], "故障")

    def test_weights_are_normalised_internally(self):
        a = fuzzy_evaluate([60.0, 80.0], [1.0, 1.0])
        b = fuzzy_evaluate([60.0, 80.0], [0.5, 0.5])
        self.assertAlmostEqual(a["crisp_score"], b["crisp_score"], places=9,
                               msg="权重是否归一不应影响结果")


class TestLowFreqHealthEvaluator(unittest.TestCase):
    """低频五维健康度评估（真实 lab 结构数据，见 phm.simulate.lab_lowfreq）."""

    @classmethod
    def setUpClass(cls):
        cls.lab = lab_lowfreq(days=200, seed=3)
        cls.evaluator = LowFreqHealthEvaluator()
        cls.devices = [cls._build(i) for i in range(len(cls.lab["devices"]))]
        cls.score_matrix = [cls.evaluator.dimension_scores(d) for d in cls.devices]
        cls.calib = cls.evaluator.calibrate(cls.score_matrix)

    # ---------------- 工具 ----------------
    @classmethod
    def _build(cls, idx: int, faults=None, perf=None) -> DeviceEventData:
        dd = cls.lab["devices"][idx]
        did = idx + 1
        logs = [r for r in cls.lab["run_logs"] if r["device_id"] == did]
        maint = [m for m in cls.lab["maintenances"] if m["device_id"] == did]
        flt = ([f for f in cls.lab["faults"] if f["device_id"] == did]
               if faults is None else faults)
        return DeviceEventData(
            device_id=did, device_code=dd["device_code"], device_name=dd["device_name"],
            device_model=dd["device_model"], dept_name=dd["dept_name"], category=dd["category"],
            importance_level=int(dd["importance_level"]),
            design_life_hours=float(dd["design_life_hours"]),
            accumulated_hours=float(dd["accumulated_hours"]),
            run_logs=logs, maintenances=maint, faults=flt, perf_series=perf)

    # ---------------- 维度得分 ----------------
    def test_every_device_has_five_dimensions(self):
        for d, s in zip(self.devices, self.score_matrix):
            self.assertEqual(set(s.keys()), set(DIM_ORDER), "维度键集合必须固定为 5 个")
            for k, v in s.items():
                if v is None:
                    continue
                self.assertTrue(math.isfinite(v), f"{d.device_code} 的 {k} 维度非有限: {v}")
                self.assertGreaterEqual(v, 0.0)
                self.assertLessEqual(v, 100.0)

    def test_perf_dimension_computed_when_series_provided(self):
        t = np.arange(30.0)
        d = self._build(0, perf=(t, 10.0 + 0.4 * t + 0.05 * np.sin(t)))
        s = self.evaluator.dimension_scores(d)
        self.assertIsNotNone(s["perf"], "提供 perf_series 后性能维度必须可计算")
        self.assertGreater(s["perf"], 0.0)
        self.assertLessEqual(s["perf"], 100.0)

    def test_more_faults_lower_fault_score(self):
        """A 故障 0 次、B 故障 5 次（其余完全相同）→ A 的 fault 维度得分必须更高."""
        faults_b = [{"fault_level": 2, "downtime_hours": 6.0,
                     "occur_time": f"2026-09-{i + 1:02d} 10:00:00"} for i in range(5)]
        a = self._build(0, faults=[])
        b = self._build(0, faults=faults_b)
        sa = self.evaluator.dimension_scores(a)
        sb = self.evaluator.dimension_scores(b)
        self.assertGreater(sa["fault"], sb["fault"],
                           f"零故障设备故障维度得分({sa['fault']}) 必须高于 5 次故障设备({sb['fault']})")
        self.assertEqual(sa["fault"], 100.0, "无故障且运行小时充足时故障维度应为满分")

    # ---------------- 最终评分 ----------------
    def test_evaluate_result_shape(self):
        res = self.evaluator.evaluate(self.devices[0])
        self.assertGreaterEqual(res["hiScore"], 0.0)
        self.assertLessEqual(res["hiScore"], 100.0)
        self.assertIn(res["healthLevel"], (1, 2, 3, 4, 5))
        self.assertIn(res["degradationStage"], ("NORMAL", "DEGRADING", "CRITICAL"))
        self.assertLessEqual(len(res["topFactors"]), 3, "topFactors 最多 3 条")
        for f in res["topFactors"]:
            self.assertLess(f["contribution"], 0.0, "扣分项贡献必须为负")
        # missingDims 必须与 subScores 中 score is None 的维度完全一致
        missing_from_sub = [s["key"] for s in res["subScores"] if s["score"] is None]
        self.assertEqual(res["missingDims"], missing_from_sub)
        self.assertEqual(len(res["subScores"]), len(DIM_ORDER))
        # 可用维度的权重和为 1（缺失维度已被重归一化剔除）
        wsum = sum(s["weight"] for s in res["subScores"] if s["score"] is not None)
        self.assertAlmostEqual(wsum, 1.0, places=3)
        # 名称与配置一致，便于前端直接展示
        for s in res["subScores"]:
            self.assertEqual(s["name"], DIM_NAMES[s["key"]])

    def test_evaluate_without_any_data_raises(self):
        empty = DeviceEventData(device_id=999)
        with self.assertRaises(ValueError):
            self.evaluator.evaluate(empty)

    def test_calibrate_weights_sum_to_one(self):
        w = self.calib["weights"]
        self.assertEqual(set(w.keys()), set(DIM_ORDER))
        self.assertAlmostEqual(sum(w.values()), 1.0, places=9, msg="组合权重之和必须为 1")
        for k, v in w.items():
            self.assertGreaterEqual(v, self.evaluator.weight_floor - 1e-12, f"{k} 权重低于下限")
        self.assertIn("alpha", self.calib)
        self.assertAlmostEqual(self.calib["n_samples"], float(len(self.devices)), places=9)
        self.assertGreaterEqual(self.calib["alpha"], 0.2)
        self.assertLessEqual(self.calib["alpha"], 0.8)

    def test_calibrate_is_robust_to_all_missing_dimension(self):
        """某一维度在所有设备上均缺失（全 NaN 列）时不得崩溃，且权重仍合法."""
        ev = LowFreqHealthEvaluator()
        rows = [dict(s) for s in self.score_matrix]
        for r in rows:
            r["perf"] = None
        out = ev.calibrate(rows)
        self.assertAlmostEqual(sum(out["weights"].values()), 1.0, places=9)
        for v in out["weights"].values():
            self.assertGreaterEqual(v, ev.weight_floor - 1e-12)

    def test_level_threshold_consistent_with_config(self):
        res = self.evaluator.evaluate(self.devices[0])
        expect = next(name for low, _lvl, name in HEALTH_LEVEL_THRESHOLDS if res["hiScore"] >= low)
        self.assertEqual(res["healthLevelName"], expect)


class TestQuantileThresholds(unittest.TestCase):
    """分位数动态标定等级阈值（无国标可依时的统计替代方案）."""

    def test_below_twenty_samples_raises(self):
        with self.assertRaises(ValueError):
            quantile_thresholds(list(np.linspace(0, 100, 19)))

    def test_twenty_samples_returns_five_decreasing_levels(self):
        h = list(np.linspace(0.0, 100.0, 100))
        th = quantile_thresholds(h)
        self.assertEqual(len(th), 5)
        values = [x[0] for x in th]
        levels = [x[1] for x in th]
        self.assertEqual(levels, [1, 2, 3, 4, 5])
        self.assertEqual(values, sorted(values, reverse=True), "阈值必须递减")
        self.assertEqual(values[-1], 0.0, "最低档必须兜底为 0")
        p10, p25, p50, p75 = (float(np.percentile(h, q)) for q in (10, 25, 50, 75))
        np.testing.assert_allclose(values, [p75, p50, p25, p10, 0.0], rtol=1e-12)

    def test_none_values_are_filtered(self):
        h = [None] * 5 + list(np.linspace(0.0, 100.0, 25))
        th = quantile_thresholds(h)
        self.assertEqual(len(th), 5)


class TestFuseWithReliability(unittest.TestCase):
    """指标驱动健康度与可靠性统计的融合."""

    def test_without_reliability_data_result_unchanged(self):
        res = fuse_with_reliability(82.5)
        self.assertEqual(res["hiFused"], res["hiIndicator"])
        self.assertEqual(res["hiReliability"], 82.5)
        self.assertIn("无可靠性数据", res["basis"])

    def test_weibull_based_reliability_health(self):
        # β=2, η=100, t=100 → R(t)=exp(-1) → H_rel = 36.7879
        res = fuse_with_reliability(80.0, weibull_fit={"beta": 2.0, "eta": 100.0}, t_now=100.0)
        self.assertAlmostEqual(res["hiReliability"], 100.0 * math.exp(-1.0), delta=0.1)
        self.assertAlmostEqual(res["hiReliability"], 36.79, delta=0.1)
        expect = 0.7 * 80.0 + 0.3 * 100.0 * math.exp(-1.0)
        self.assertAlmostEqual(res["hiFused"], round(expect, 2), places=6)

    def test_availability_based_reliability_health(self):
        res = fuse_with_reliability(50.0, availability_value=0.9)
        self.assertAlmostEqual(res["hiReliability"], 90.0, places=9)
        self.assertAlmostEqual(res["hiFused"], 0.7 * 50.0 + 0.3 * 90.0, places=6)

    def test_weibull_branch_takes_priority_over_availability(self):
        res = fuse_with_reliability(80.0, weibull_fit={"beta": 1.0, "eta": 100.0},
                                    availability_value=0.5, t_now=100.0)
        self.assertAlmostEqual(res["hiReliability"], 100.0 * math.exp(-1.0), delta=0.1)

    def test_gamma_is_configurable(self):
        res = fuse_with_reliability(80.0, weibull_fit={"beta": 2.0, "eta": 100.0}, t_now=100.0,
                                    gamma=1.0)
        self.assertAlmostEqual(res["hiFused"], 80.0, places=6)


class TestBuildDegradationSeries(unittest.TestCase):
    """由低频运行/故障记录构造单调退化序列（RUL 模型输入）."""

    @classmethod
    def setUpClass(cls):
        cls.lab = lab_lowfreq(days=200, seed=3)

    def _device(self, idx: int) -> DeviceEventData:
        dd = self.lab["devices"][idx]
        did = idx + 1
        return DeviceEventData(
            device_id=did, device_code=dd["device_code"], device_name=dd["device_name"],
            category=dd["category"], importance_level=int(dd["importance_level"]),
            design_life_hours=float(dd["design_life_hours"]),
            accumulated_hours=float(dd["accumulated_hours"]),
            run_logs=[r for r in self.lab["run_logs"] if r["device_id"] == did],
            maintenances=[m for m in self.lab["maintenances"] if m["device_id"] == did],
            faults=[f for f in self.lab["faults"] if f["device_id"] == did])

    def test_monotone_non_decreasing_and_aligned(self):
        for idx in range(len(self.lab["devices"])):
            d = self._device(idx)
            t, x = build_degradation_series(d)
            self.assertEqual(x.size, len(d.run_logs),
                             f"{d.device_code}: 退化序列长度必须等于运行记录天数")
            self.assertEqual(t.size, len(d.run_logs))
            self.assertFalse(np.any(np.isnan(t)) or np.any(np.isnan(x)), "不得出现 NaN")
            self.assertTrue(np.all(np.isfinite(x)))
            self.assertTrue(np.all(np.diff(x) >= -1e-12), "损伤不可逆，退化量必须单调不减")
            self.assertTrue(np.all(np.diff(t) >= 0.0), "时间轴必须非降")
            self.assertTrue(np.all(x >= 0.0))

    def test_faults_add_irreversible_damage(self):
        """同一设备叠加故障记录后，退化序列终值必须不降低."""
        d0 = self._device(0)
        extra = [{"fault_level": 3, "occur_time": str(r["run_date"]) + " 10:00:00",
                  "downtime_hours": 8.0} for r in d0.run_logs[-3:]]
        d1 = self._device(0)
        d1.faults = list(d0.faults) + extra
        _t0, x0 = build_degradation_series(d0)
        _t1, x1 = build_degradation_series(d1)
        self.assertGreaterEqual(x1[-1], x0[-1])
        self.assertTrue(np.all(np.array(x1) >= np.array(x0) - 1e-12))

    def test_missing_run_logs_raises(self):
        with self.assertRaises(ValueError):
            build_degradation_series(DeviceEventData(device_id=1))


if __name__ == "__main__":
    unittest.main(verbosity=2)
