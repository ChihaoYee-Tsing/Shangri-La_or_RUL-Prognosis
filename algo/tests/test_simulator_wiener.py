# -*- coding: utf-8 -*-
"""R-04 回归测试：仿真器必须是"增量 Wiener 结构"，而不是排序后的确定性曲线."""
import unittest

import numpy as np

from phm.simulate import SENSORS, cmapss_like


def _increments(ds):
    return np.vstack([np.diff(X[:, 3:], axis=0) for _u, _T, X in ds.train_units])


class TestSimulatorIsWienerLike(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.ds = cmapss_like(n_train=20, n_test=3, seed=0)

    def test_sensitive_channel_directions(self):
        ok = 0
        for i, (_n, _u, _b, delta, _s, info) in enumerate(SENSORS):
            if not info or abs(delta) < 1e-12:
                continue
            good = sum(
                1 for _uid, _T, X in self.ds.train_units
                if np.sign(X[-1, 3 + i] - X[0, 3 + i]) == np.sign(delta))
            if good / len(self.ds.train_units) >= 0.9:
                ok += 1
        self.assertEqual(ok, 15, "15 个敏感通道的趋势方向必须与传感器表一致")

    def test_increment_pc1_below_30_percent(self):
        D = _increments(self.ds)
        D = (D - D.mean(0)) / np.maximum(D.std(0, ddof=1), 1e-12)
        _U, S, _Vt = np.linalg.svd(D, full_matrices=False)
        pc1 = float((S[0] ** 2) / np.sum(S ** 2))
        self.assertLess(pc1, 0.30, f"增量 PC1={pc1:.3f}，说明传感器仍被单一因子主导")

    def test_smoothed_increment_lag1_is_near_zero(self):
        vals = []
        for _uid, _T, X in self.ds.train_units:
            ch = X[:, 3 + 1]                       # T24
            sm = np.convolve(ch, np.ones(10) / 10, mode="valid")
            inc = np.diff(sm)
            if inc.size > 3:
                vals.append(float(np.corrcoef(inc[:-1], inc[1:])[0, 1]))
        self.assertLess(abs(float(np.mean(vals))), 0.20,
                        "平滑后增量的 lag-1 自相关应接近 0（真 Wiener 增量独立）")

    def test_not_sorted_deterministic_curve(self):
        # 旧实现 np.sort 后噪声被抹掉：相邻差分的符号几乎全为正；真 Wiener 有局部回落
        downs = []
        for _uid, _T, X in self.ds.train_units:
            inc = np.diff(X[:, 3 + 1])
            downs.append(float(np.mean(inc < 0)))
        self.assertGreater(max(downs), 0.05,
                           "所有单元都单调上升说明又回到排序/确定性曲线")


if __name__ == "__main__":
    unittest.main()
