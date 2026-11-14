# -*- coding: utf-8 -*-
"""鲁棒单轨迹 RUL 回归测试（对应 repro 的锯齿/平直/长寿命场景）."""
import math
import unittest

import numpy as np

from phm.robust_rul import robust_rul
from phm.serve import predict_rul_from_payload


class TestRobustRul(unittest.TestCase):

    def test_noisy_sawtooth_positive_trend_not_zero(self):
        t = np.arange(5.0, 100.0, 5.0)
        x = 40.0 * t / 174.0 + 9.0 * np.sin(2 * math.pi * t / 9.0)
        out = robust_rul(t, x, threshold=40.0)
        self.assertGreater(out["params"]["mu"], 0.0)
        self.assertGreater(out["rulMedian"], 0.0)
        self.assertLess(out["rulMedian"], 5000.0)
        self.assertEqual(out["degradationModel"], "WIENER_ROBUST")

    def test_flat_series_caps_not_zero(self):
        t = np.arange(30.0)
        x = 5.0 + np.where(np.arange(30) % 2 == 0, 0.2, -0.2)
        out = robust_rul(t, x, threshold=40.0)
        self.assertLessEqual(out["params"]["mu"], 0.0)
        self.assertEqual(out["rulMedian"], 365.0)
        self.assertEqual(out["rulLower"], 0.0)
        self.assertGreater(out["rulUpper"], 0.0)

    def test_long_life_nonlinear_positive(self):
        t = np.arange(50.0, 901.0, 50.0)
        x = 40.0 * (t / 1000.0) ** 1.35 + 1.0 * np.sin(t / 30.0)
        out = robust_rul(t, x, threshold=40.0)
        self.assertGreater(out["rulMedian"], 0.0)
        self.assertLess(out["rulMedian"], 5000.0)

    def test_serve_absolute_threshold_uses_robust(self):
        import phm.serve as serve_mod
        serve_mod.ALLOW_LEGACY_SERIES = True
        t = list(np.arange(0.0, 120.0, 5.0))
        # HI 从 95 降到约 60，absolute 模式；早期有抖动
        hi = [95.0 - 0.30 * v + 2.0 * math.sin(v / 9.0) for v in t]
        out = predict_rul_from_payload({
            "series": {"t": t, "x": hi, "unit": "DAY"},
            "threshold": 60.0, "thresholdMode": "absolute",
            "degradationModel": "WIENER_NONLINEAR", "confidence": 0.9,
        })
        self.assertEqual(out["degradationModel"], "WIENER_ROBUST")
        self.assertGreater(out["rulMedian"], 0.0)
        self.assertTrue(out.get("inferenceReady"))


if __name__ == "__main__":
    unittest.main()
