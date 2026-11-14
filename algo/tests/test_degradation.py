"""退化阶段判定 / 参数库 单元测试（FPT、1D K-means、稳健偏离度、参数库自检）。"""
from __future__ import annotations

import math
import unittest

import numpy as np

from phm import degradation as D
from phm import paramspec as P


class TestDetectFpt(unittest.TestCase):
    def test_连续触发确认_fpt(self):
        hi = np.concatenate([np.full(10, 0.05), np.full(20, 0.2)])
        res = D.detect_fpt(hi, alarm_threshold=0.1, consecutive=5)
        self.assertTrue(res["confirmed"])
        # 连续越界段的起点
        self.assertEqual(res["fptStep"], 10)
        self.assertEqual(res["fptIndex"], 10)

    def test_index_offset(self):
        hi = np.concatenate([np.full(10, 0.05), np.full(10, 0.2)])
        res = D.detect_fpt(hi, 0.1, consecutive=3, index_offset=100)
        self.assertEqual(res["fptIndex"], 110)

    def test_单点尖峰不算退化(self):
        hi = np.zeros(50)
        hi[20] = 0.9                      # 一个尖峰
        res = D.detect_fpt(hi, 0.1, consecutive=5)
        self.assertFalse(res["confirmed"])
        self.assertIsNone(res["fptIndex"])
        self.assertEqual(res["nTriggered"], 1)

    def test_连续点数不足不算(self):
        hi = np.zeros(50)
        hi[20:22] = 0.9                   # 只有 2 个点
        res = D.detect_fpt(hi, 0.1, consecutive=5)
        self.assertFalse(res["confirmed"])

    def test_从未越界(self):
        res = D.detect_fpt(np.zeros(30), 0.5)
        self.assertFalse(res["confirmed"])
        self.assertIn("无任何点越界", res["reason"])

    def test_阈值非法抛错(self):
        for bad in (0.0, -1.0, float("nan")):
            with self.assertRaises(ValueError):
                D.detect_fpt(np.zeros(10), bad)

    def test_连续点数非法抛错(self):
        with self.assertRaises(ValueError):
            D.detect_fpt(np.zeros(10), 0.5, consecutive=0)

    def test_空序列与含nan抛错(self):
        with self.assertRaises(ValueError):
            D.detect_fpt([], 0.1)
        with self.assertRaises(ValueError):
            D.detect_fpt([0.0, float("nan")], 0.1)


class TestKmeans1d(unittest.TestCase):
    def test_三簇良好分离(self):
        x = np.concatenate([np.full(20, 0.1), np.full(20, 0.5), np.full(20, 0.9)])
        res = D.kmeans_1d(x, k=3, seed=0)
        labels = np.asarray(res["labels"])
        self.assertEqual(res["nStages"], 3)
        # 编号按中心升序：1=最健康
        self.assertEqual(labels[0], 1)
        self.assertEqual(labels[-1], 3)
        self.assertEqual(len(res["boundaries"]), 2)
        self.assertEqual(res["boundaries"], [20, 40])

    def test_确定性(self):
        rng = np.random.default_rng(7)
        x = np.sort(rng.normal(0.5, 0.2, 200))
        a = D.kmeans_1d(x, k=3, seed=3)
        b = D.kmeans_1d(x, k=3, seed=3)
        self.assertEqual(list(a["labels"]), list(b["labels"]))
        self.assertEqual(a["centers"], b["centers"])

    def test_常量序列退化为单阶段(self):
        res = D.kmeans_1d(np.full(30, 0.42), k=3)
        self.assertEqual(res["nStages"], 1)
        self.assertEqual(res["boundaries"], [])
        self.assertTrue(all(v == 1 for v in res["labels"]))

    def test_k大于不同取值数时自动收敛(self):
        x = np.array([0.0, 1.0] * 10)
        res = D.kmeans_1d(x, k=5)
        self.assertEqual(res["nStages"], 2)

    def test_k无效抛错(self):
        with self.assertRaises(ValueError):
            D.kmeans_1d([1.0, 2.0], k=0)

    def test_阶段命名与当前阶段(self):
        x = np.concatenate([np.full(20, 0.1), np.full(20, 0.5), np.full(20, 0.9)])
        res = D.segment_stages(x, n_stages=3)
        self.assertEqual(res["stageNames"], ["健康", "轻度退化", "中度退化"])
        self.assertEqual(res["currentStage"], 3)
        self.assertEqual(res["currentStageName"], "中度退化")


class TestParameterDeviations(unittest.TestCase):
    def test_已知z值(self):
        # 基线 10 行：均值 0、标准差 1（构造性），第 11 行为 +5σ
        base = np.zeros((10, 1)) + np.array([-1, 1] * 5)[:, None] * 1.0
        x = np.vstack([base, [[5.0]]])
        res = D.parameter_deviations(x, baseline_rows=10, codes=["a"], robust=False)
        self.assertAlmostEqual(res["currentZ"][0], 5.0, places=6)

    def test_常量参数显式置零(self):
        # 回归：常量列若直接除标准差会得到 inf/nan（熵权法同源坑）
        x = np.column_stack([np.full(20, 3.0), np.linspace(0, 1, 20)])
        res = D.parameter_deviations(x, baseline_rows=5, codes=["const", "var"])
        self.assertIn(0, res["degenerate"])
        self.assertTrue(all(v == 0.0 for v in [row[0] for row in res["z"]]))
        self.assertTrue(all(math.isfinite(v) for row in res["z"] for v in row))

    def test_稳健统计抗基线尖峰(self):
        rng = np.random.default_rng(0)
        base = rng.normal(0.0, 1.0, size=(50, 1))
        base[10, 0] = 50.0                       # 基线期一个离谱尖峰
        x = np.vstack([base, [[3.0]]])
        robust = D.parameter_deviations(x, 50, codes=["a"], robust=True)
        plain = D.parameter_deviations(x, 50, codes=["a"], robust=False)
        # 稳健版的 scale 不应被尖峰放大，因此当前偏离度明显更大
        self.assertLess(robust["scale"][0], plain["scale"][0])
        self.assertGreater(robust["currentZ"][0], plain["currentZ"][0])

    def test_topOffenders按绝对值排序(self):
        x = np.column_stack([np.linspace(0, 0.01, 30), np.linspace(0, 1.0, 30)])
        res = D.parameter_deviations(x, baseline_rows=20, codes=["small", "big"])
        self.assertEqual(res["topOffenders"][0]["code"], "big")
        self.assertEqual(len(res["topOffenders"]), 2)

    def test_参数校验(self):
        with self.assertRaises(ValueError):
            D.parameter_deviations([[1.0, 2.0]], baseline_rows=1)      # 只有 1 行
        with self.assertRaises(ValueError):
            D.parameter_deviations([[1.0]], baseline_rows=0)
        with self.assertRaises(ValueError):
            D.parameter_deviations(np.zeros((5, 2)), baseline_rows=3, codes=["a"])

    def test_top_offenders合并元信息(self):
        x = np.column_stack([np.linspace(0, 1, 30)])
        dev = D.parameter_deviations(x, 20, codes=["uv_intensity_mw"])
        merged = D.top_offenders(dev, [{"code": "uv_intensity_mw", "name": "UV 光强",
                                        "unit": "mW/cm²", "degrades": True}], top_k=1)
        self.assertEqual(merged[0]["name"], "UV 光强")
        self.assertEqual(merged[0]["unit"], "mW/cm²")


class TestParamCatalog(unittest.TestCase):
    def test_参数库自检通过(self):
        problems = P.check_catalog()
        self.assertEqual(problems, [], f"参数库存在问题: {problems}")

    def test_设备族齐备且最小集非空(self):
        fams = P.families()
        for code in ("sla_printer", "force_bench", "exoskeleton", "fdm_printer", "shaker", "cnc", "generic"):
            self.assertIn(code, fams)
            self.assertTrue(P.minimal_set(code), f"{code} 最小可行集为空")
        # 有过程量的设备必须有退化参数；通用低频设备走事件驱动主线，不要求
        for code in ("sla_printer", "force_bench", "exoskeleton", "fdm_printer", "shaker", "cnc"):
            self.assertTrue(P.degrading_params(code), f"{code} 无退化参数")
        self.assertTrue(fams["generic"].event_driven)
        self.assertFalse(P.degrading_params("generic"))

    def test_工况参数不作为退化指标(self):
        for code, fam in P.families().items():
            for p in fam.params:
                if p.category == "A":
                    self.assertFalse(p.degrades, f"{code}/{p.code}: 工况参数不应参与退化判定")

    def test_不可采集参数不进测点(self):
        rows = P.to_sensor_rows(device_id=1, family="sla_printer")
        keys = {r["metric_key"] for r in rows}
        self.assertNotIn("print_success_rate", keys)      # 人工统计指标
        self.assertIn("uv_intensity_mw", keys)

    def test_测点行字段对齐schema(self):
        rows = P.to_sensor_rows(device_id=7, family="force_bench")
        self.assertTrue(rows)
        for r in rows:
            self.assertLessEqual(len(r["sensor_code"]), 64)
            self.assertIn(r["sensor_type"], P.SENSOR_TYPES)
            self.assertTrue(r["metric_key"])
            self.assertEqual(r["device_id"], 7)
            self.assertIsNone(r["normal_range"], "合成基线不能用作现场正常范围")

    def test_测点编码唯一(self):
        for fam in P.families():
            rows = P.to_sensor_rows(1, fam)
            codes = [r["sensor_code"] for r in rows]
            self.assertEqual(len(codes), len(set(codes)), f"{fam}: 测点编码重复")

    def test_最小集模式只返回最小集(self):
        full = P.to_sensor_rows(1, "exoskeleton", include_extended=True)
        mini = P.to_sensor_rows(1, "exoskeleton", include_extended=False)
        self.assertLess(len(mini), len(full))
        self.assertTrue(len(mini) >= 3)

    def test_合成序列形状与确定性(self):
        meta, X = P.simulate_series("sla_printer", n=200, seed=1, baseline_n=60)
        self.assertEqual(X.shape, (200, len(meta)))
        meta2, X2 = P.simulate_series("sla_printer", n=200, seed=1, baseline_n=60)
        np.testing.assert_allclose(X, X2)
        self.assertTrue(np.all(np.isfinite(X)))

    def test_退化参数在末段确实漂移而协变量不漂移(self):
        meta, X = P.simulate_series("sla_printer", n=200, seed=2, baseline_n=60)
        codes = [m["code"] for m in meta]
        degrades = [m["degrades"] for m in meta]
        base = X[:60]
        end = X[-20:]
        for j, code in enumerate(codes):
            shift = abs(end[:, j].mean() - base[:, j].mean()) / (base[:, j].std() + 1e-9)
            if degrades[j]:
                self.assertGreater(shift, 1.0, f"{code} 应明显漂移")
            else:
                self.assertLess(shift, 1.0, f"{code} 是协变量，不应漂移")

    def test_合成参数非法(self):
        with self.assertRaises(ValueError):
            P.simulate_series("sla_printer", n=5)
        with self.assertRaises(ValueError):
            P.simulate_series("sla_printer", n=100, baseline_n=100)
        with self.assertRaises(ValueError):
            P.get_family("no_such_family")

    def test_端到端_偏离度能定位到真实退化参数(self):
        """把 simulate_series → parameter_deviations 串起来，验证热图能指出正确参数。"""
        meta, X = P.simulate_series("exoskeleton", n=240, seed=5, baseline_n=80)
        dev = D.parameter_deviations(X, baseline_rows=80, codes=[m["code"] for m in meta])
        top = dev["topOffenders"][0]["code"]
        deg_codes = {m["code"] for m in meta if m["degrades"]}
        self.assertIn(top, deg_codes, f"排名第一的 {top} 不是退化参数")

    def test_合成偏离度量级合理(self):
        """回归：合成退化信号不应给出 z≈29 这种不真实数值（幅度按 12σ 截断）。"""
        for fam in ("sla_printer", "force_bench", "exoskeleton", "fdm_printer", "shaker", "cnc"):
            meta, X = P.simulate_series(fam, n=300, seed=3, baseline_n=100)
            dev = D.parameter_deviations(X, baseline_rows=100, codes=[m["code"] for m in meta])
            self.assertLessEqual(dev["maxAbsZ"], 21.0, f"{fam}: maxAbsZ={dev['maxAbsZ']} 过大")


if __name__ == "__main__":
    unittest.main()
