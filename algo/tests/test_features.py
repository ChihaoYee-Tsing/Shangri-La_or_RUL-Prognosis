"""退化特征提取与筛选的严格验证（时域/频域/滑窗/筛选准则）.

覆盖论文性质
------------
* Randall & Antoni (MSSP 2011)：时域统计量（RMS/峭度/峰值因子/裕度因子）的工程含义；
  RMS 是能量型退化指示量，峭度对冲击敏感，正态信号峭度≈3。
* Coble & Hines (PHM 2009 / IJPHM 2011)：单调性 / 趋势性 / 鲁棒性三准则。
* Javed et al. (IEEE TIM 2015)：crit = w1·Mon + w2·Tre + w3·Rob 的特征筛选。

运行::

    cd phm-system/algo && python -m unittest discover -s tests -t . -v
"""
from __future__ import annotations

import math
import unittest

import numpy as np

from phm.features import (FEATURE_NAMES, extract_feature_table, freq_domain_features,
                          screen_features, sliding_windows, time_domain_features)


class TestTimeDomainFeatures(unittest.TestCase):
    """时域统计量的手算核对 + 零方差安全性与有限性（Randall & Antoni 2011）."""

    def test_hand_computed_square_wave_like(self):
        # x = [0, 1, 0, -1]：mean=0, rms=sqrt(0.5), peak=1, p2p=2
        f = time_domain_features([0.0, 1.0, 0.0, -1.0])
        self.assertAlmostEqual(f["mean"], 0.0, places=12)
        self.assertAlmostEqual(f["rms"], math.sqrt(0.5), places=12)
        self.assertAlmostEqual(f["peak"], 1.0, places=12)
        self.assertAlmostEqual(f["p2p"], 2.0, places=12)
        # 样本标准差 ddof=1：sqrt(2/3)
        self.assertAlmostEqual(f["std"], math.sqrt(2.0 / 3.0), places=12)
        # 对称分布 → 偏度 0；kurt = mean(x^4)/std^4 = 0.5 / (2/3)^2 = 1.125
        self.assertAlmostEqual(f["skewness"], 0.0, places=12)
        self.assertAlmostEqual(f["kurtosis"], 0.5 / (2.0 / 3.0) ** 2, places=12)
        # 峰值因子 = peak/rms = sqrt(2)；波形因子 = rms/mean|x| = sqrt(0.5)/0.5
        self.assertAlmostEqual(f["crest"], 1.0 / math.sqrt(0.5), places=12)
        self.assertAlmostEqual(f["shape"], math.sqrt(0.5) / 0.5, places=12)
        self.assertAlmostEqual(f["impulse"], 1.0 / 0.5, places=12)
        self.assertAlmostEqual(f["energy"], 2.0, places=12)

    def test_rms_matches_definition_on_sine(self):
        # RMS(sin) 在整周期上 = 1/sqrt(2)
        x = np.sin(2 * np.pi * np.arange(1000) / 1000.0)
        self.assertAlmostEqual(time_domain_features(x)["rms"], 1.0 / math.sqrt(2.0), places=6)
        # 标准正态噪声的峭度 ≈ 3（Randall & Antoni 给出的正常轴承基准）
        rng = np.random.default_rng(2024)
        kurt = time_domain_features(rng.standard_normal(200000))["kurtosis"]
        self.assertAlmostEqual(kurt, 3.0, delta=0.05)

    def test_constant_signal_is_safe_and_finite(self):
        """零方差/常数输入不得产生 NaN/Inf（曾有除零风险）."""
        f = time_domain_features([5.0, 5.0, 5.0, 5.0])
        for k, v in f.items():
            self.assertTrue(math.isfinite(v), f"常数信号特征 {k} 非有限: {v}")
        self.assertAlmostEqual(f["mean"], 5.0, places=12)
        self.assertAlmostEqual(f["rms"], 5.0, places=12)
        self.assertAlmostEqual(f["std"], 0.0, places=12)
        self.assertAlmostEqual(f["p2p"], 0.0, places=12)
        self.assertAlmostEqual(f["energy"], 100.0, places=12)
        self.assertAlmostEqual(f["crest"], 1.0, places=12)

    def test_all_features_finite_for_various_inputs(self):
        """覆盖多种病态输入：全零、单点、含零均值、直流+冲击."""
        cases = [
            [0.0, 0.0, 0.0, 0.0],
            [3.0],
            [-2.0, -2.0, -2.0],
            [0.0, 0.0, 0.0, 100.0],          # 冲击
            np.zeros(0),                     # 空输入
            [1e-15, 2e-15, 3e-15],           # 极小量级
            [1e12, -1e12, 1e12],
        ]
        for x in cases:
            f = time_domain_features(x)
            self.assertEqual(set(f.keys()), set(FEATURE_NAMES), "特征键集合必须固定")
            for k, v in f.items():
                self.assertTrue(math.isfinite(v), f"输入 {x} 的特征 {k} 非有限: {v}")

    def test_empty_input_returns_all_zeros(self):
        f = time_domain_features([])
        self.assertEqual(set(f.keys()), set(FEATURE_NAMES))
        self.assertTrue(all(v == 0.0 for v in f.values()))


class TestFreqDomainFeatures(unittest.TestCase):
    """频域特征：主频定位精度与谱熵对"有序/无序"的敏感性."""

    FS = 1000.0
    N = 2000

    def test_dominant_frequency_of_pure_sine(self):
        for f0 in (25.0, 50.0, 100.0):
            t = np.arange(self.N) / self.FS
            sig = np.sin(2 * np.pi * f0 * t)
            d = freq_domain_features(sig, fs=self.FS)["dominant_freq"]
            self.assertLess(abs(d - f0) / f0, 0.05, f"主频 {d} 与真值 {f0} 相对误差 >5%")

    def test_spectral_centroid_of_pure_sine_equals_f0(self):
        t = np.arange(self.N) / self.FS
        sig = np.sin(2 * np.pi * 50.0 * t)
        self.assertAlmostEqual(freq_domain_features(sig, fs=self.FS)["spectral_centroid"], 50.0, delta=1.0)

    def test_white_noise_entropy_far_exceeds_pure_sine(self):
        t = np.arange(self.N) / self.FS
        sine = np.sin(2 * np.pi * 50.0 * t)
        rng = np.random.default_rng(7)
        noise = rng.standard_normal(self.N)
        e_sine = freq_domain_features(sine, fs=self.FS)["spectral_entropy"]
        e_noise = freq_domain_features(noise, fs=self.FS)["spectral_entropy"]
        self.assertLess(e_sine, 1e-6, "整周期纯正弦只有一根谱线，谱熵应为 0")
        self.assertGreater(e_noise, 3.0, "白噪声谱熵应显著大于 0")
        self.assertGreater(e_noise, e_sine + 3.0)

    def test_band_energy_ratios_sum_to_one(self):
        rng = np.random.default_rng(11)
        d = freq_domain_features(rng.standard_normal(self.N), fs=self.FS)
        self.assertAlmostEqual(d["band_low"] + d["band_mid"] + d["band_high"], 1.0, places=6)

    def test_short_input_is_safe(self):
        d = freq_domain_features([1.0, -1.0], fs=self.FS)
        for k, v in d.items():
            self.assertTrue(math.isfinite(v), f"{k} 非有限")


class TestSlidingWindows(unittest.TestCase):
    """滑窗切分：窗口数 = floor((n-window)/step)+1，且首元素对齐."""

    def test_window_count_and_first_elements(self):
        n, window, step = 100, 20, 7
        x = np.arange(n, dtype=float)
        wins, starts = sliding_windows(x, window, step)
        expect_n = (n - window) // step + 1
        self.assertEqual(wins.shape, (expect_n, window))
        self.assertEqual(starts.size, expect_n)
        np.testing.assert_array_equal(starts, np.arange(0, n - window + 1, step))
        for i, s in enumerate(starts):
            self.assertEqual(wins[i][0], float(s), "每个窗口首元素应等于该窗起点样本值")
            np.testing.assert_array_equal(wins[i], x[s:s + window])

    def test_step_one_and_exact_division(self):
        wins, starts = sliding_windows(np.arange(10.0), 5, 1)
        self.assertEqual(wins.shape, (6, 5))
        np.testing.assert_array_equal(starts, np.arange(6))
        wins2, starts2 = sliding_windows(np.arange(10.0), 5, 5)
        self.assertEqual(wins2.shape, (2, 5))
        np.testing.assert_array_equal(starts2, [0, 5])

    def test_short_signal_returns_empty(self):
        wins, starts = sliding_windows(np.arange(3.0), 10, 2)
        self.assertEqual(wins.shape[0], 0)
        self.assertEqual(starts.size, 0)


class TestExtractFeatureTable(unittest.TestCase):
    """滑窗特征表：时间轴与特征序列等长、键集合稳定."""

    def test_lengths_and_key_stability(self):
        x = np.sin(np.linspace(0, 20 * np.pi, 500))
        centers, feats = extract_feature_table(x, fs=100.0, window=64, step=16)
        expect_n = (500 - 64) // 16 + 1
        self.assertEqual(centers.size, expect_n)
        self.assertEqual(len(set(feats.keys())), len(feats), "特征名不应重复")
        for k, v in feats.items():
            self.assertEqual(v.size, centers.size, f"特征 {k} 长度与时间轴不一致")
        # 特征键集合 = 时域 12 个 + 频域 7 个，与窗口参数无关（跨调用稳定）
        centers2, feats2 = extract_feature_table(x, fs=100.0, window=32, step=32)
        self.assertEqual(set(feats.keys()), set(feats2.keys()))
        for k in FEATURE_NAMES:
            self.assertIn(k, feats)
        self.assertTrue(all(np.all(np.isfinite(v)) for v in feats.values()), "特征表不得含 NaN/Inf")

    def test_centers_are_window_midpoints(self):
        x = np.arange(200, dtype=float)
        centers, _ = extract_feature_table(x, window=20, step=20)
        np.testing.assert_allclose(centers, np.arange(0, 181, 20) + 10.0)


class TestScreenFeatures(unittest.TestCase):
    """特征筛选：完美单调退化 ≫ 强噪声，且常量通道被 cv 下限剔除."""

    def _make(self):
        t = np.arange(0, 100, dtype=float)
        mono = 1.0 + t / 100.0                                   # ① 完美单调退化
        const = np.full(t.size, 5.0)                             # ② 与时间无关的常数
        rng = np.random.default_rng(3)
        noisy = 1.0 + t / 100.0 + 2.0 * rng.standard_normal(t.size)   # ③ 强噪声
        return t, {"mono": mono, "const": const, "noisy": noisy}

    def test_ranking_and_constant_removed(self):
        t, feats = self._make()
        rows = screen_features(t, feats)
        names = [r["name"] for r in rows]
        self.assertNotIn("const", names, "变异系数≈0 的常量通道必须被剔除")
        self.assertEqual(names[0], "mono", "完美单调通道应排第一")
        by_name = {r["name"]: r for r in rows}
        self.assertGreater(by_name["mono"]["criterion"], by_name["noisy"]["criterion"] + 0.4,
                           "① 的综合准则必须远大于 ③")
        self.assertGreater(by_name["mono"]["monotonicity"], 0.99)
        self.assertLess(by_name["noisy"]["monotonicity"], 0.2)
        self.assertGreater(by_name["mono"]["robustness"], by_name["noisy"]["robustness"])

    def test_sorted_descending_and_top_k(self):
        t, feats = self._make()
        rows = screen_features(t, feats)
        crits = [r["criterion"] for r in rows]
        self.assertEqual(crits, sorted(crits, reverse=True), "必须按 criterion 降序")
        self.assertEqual(len(screen_features(t, feats, top_k=1)), 1)
        self.assertEqual(screen_features(t, feats, top_k=1)[0]["name"], "mono")

    def test_length_mismatch_and_short_series_skipped(self):
        t = np.arange(50, dtype=float)
        feats = {"ok": 1.0 + t / 50.0, "wrong_len": np.arange(10.0), "too_short": np.arange(2.0)}
        rows = screen_features(t, feats)
        names = [r["name"] for r in rows]
        self.assertEqual(names, ["ok"], "长度不匹配或过短的序列必须跳过")


if __name__ == "__main__":
    unittest.main(verbosity=2)
