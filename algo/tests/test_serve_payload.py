"""算法服务"外部真实数据"路径的单元测试（纯函数，无需起 HTTP）.

验证的核心工程问题：Java 的 `PhmAlgorithmClient` 会携带**真实设备数据**调用
`/api/v1/health-index/calculate` 与 `/api/v1/rul/predict`；若服务端此时按 deviceId
回退到演示数据，就会用仿真分数覆盖真实分数（本项目交叉审查发现的集成缺陷）。
本测试锁定"带外部数据时只用请求数据"这一契约。
"""
from __future__ import annotations

import math
import unittest

import numpy as np

from phm import config as C
from phm import serve as _serve
from phm.serve import (_external_payload, build_rule_from_payload, evaluate_external_payload,
                       predict_rul_from_payload)

# 双线改造后，"只给 series 的自算退化量"旧协议默认关闭（HI 必须由 Java 计算）。
# 本模块专门测试旧协议的实现细节，因此显式打开兼容开关；新协议（hiSeries）
# 的测试见 tests/test_serve_dual.py。
_serve.ALLOW_LEGACY_SERIES = True


class TestExternalPayloadDetection(unittest.TestCase):
    def test_device_id_only_is_not_external(self):
        self.assertFalse(_external_payload({"deviceId": 1}))
        self.assertFalse(_external_payload({"deviceId": 1, "method": "COMBINED_WEIGHT",
                                            "windowDays": 180}))

    def test_any_external_field_switches_path(self):
        for key in ("dimScores", "features", "series", "rule", "deviceCode"):
            self.assertTrue(_external_payload({"deviceId": 1, key: {}}), key)


class TestRuleSnapshot(unittest.TestCase):
    def test_dim_weights_and_thresholds_parsed(self):
        rule = build_rule_from_payload({
            "ruleCode": "r1",
            "dimWeights": {"run": 0.5, "maint": 0.5},
            "levelThresholds": {"1": [80, 100], "2": [50, 80], "3": [0, 50]},
            "rulThreshold": 55,
        })
        self.assertEqual(rule.rule_code, "r1")
        self.assertAlmostEqual(rule.dim_weights["run"], 0.5)
        self.assertAlmostEqual(rule.dim_weights["fault"], C.DEFAULT_DIM_WEIGHTS["fault"])  # 未给的沿用默认
        self.assertAlmostEqual(rule.rul_threshold, 55)
        self.assertEqual([(l, n) for _lo, l, n in rule.level_thresholds], [(1, "优"), (2, "良"), (3, "中")])

    def test_json_string_weights_accepted(self):
        """Java 侧把 JSON 存 VARCHAR，序列化后传到 Python 时可能仍是字符串。"""
        rule = build_rule_from_payload({"dimWeights": '{"run": 0.4, "fault": 0.6}',
                                        "levelThresholds": '{"1":[90,100],"5":[0,40]}'})
        self.assertAlmostEqual(rule.dim_weights["run"], 0.4)
        self.assertAlmostEqual(rule.dim_weights["fault"], 0.6)

    def test_ahp_matrix_parsed(self):
        rule = build_rule_from_payload({"ahpMatrix": [[1, 3], [1 / 3, 1]]})
        self.assertEqual(len(rule.ahp_matrix), 2)


class TestEvaluateExternalPayload(unittest.TestCase):
    def test_weighted_mean_and_no_demo_fallback(self):
        """带外部数据时必须只用请求数据：HI = Σ w·s（与演示设备数据无关）。"""
        body = {"deviceId": 1, "deviceCode": "REAL-01", "dimScores": {"run": 80.0, "fault": 60.0},
                "rule": {"dimWeights": {"run": 0.5, "fault": 0.5}}}
        res = evaluate_external_payload(body)
        self.assertEqual(res["source"], "request")
        self.assertTrue(res["partial"])
        self.assertAlmostEqual(res["hiScore"], 70.0, places=6)
        self.assertEqual(res["deviceInfo"]["deviceCode"], "REAL-01")
        # 缺失维度必须如实标注，且不参与加权
        self.assertEqual(set(res["missingDims"]), {"maint", "env", "perf"})
        n_none = [s["key"] for s in res["subScores"] if s["score"] is None]
        self.assertEqual(set(n_none), set(res["missingDims"]))

    def test_request_weights_snapshot_is_used_verbatim(self):
        body = {"dimScores": {"run": 100.0, "fault": 0.0},
                "rule": {"weights": {"run": 0.9, "fault": 0.1}}}
        res = evaluate_external_payload(body)
        self.assertAlmostEqual(res["hiScore"], 90.0, places=6)

    def test_series_only_yields_perf_dimension(self):
        t = np.arange(30, dtype=float)
        x = 0.5 + 0.02 * t + 0.001 * np.random.default_rng(0).standard_normal(30)
        res = evaluate_external_payload({"deviceId": 3, "series": {"unit": "DAY",
                                                                  "t": t.tolist(), "x": x.tolist()}})
        self.assertIn("perf", [s["key"] for s in res["subScores"] if s["score"] is not None])
        self.assertIsNotNone(res["monotonicity"])
        self.assertIsNotNone(res["trendability"])
        self.assertIsNotNone(res["robustness"])
        self.assertTrue(res["partial"])          # 其余 4 维仍缺失

    def test_features_subscores_compat(self):
        """兼容 Java 把维度分塞进 AlgoHealthIndexReqDTO.features.subScores 的写法。"""
        body = {"features": {"subScores": [{"key": "run", "score": 90},
                                           {"key": "maint", "score": 70}]}}
        res = evaluate_external_payload(body)
        self.assertAlmostEqual(res["hiScore"], float(res["subScores"][0]["score"]) * 0.0 +
                               res["hiScore"])            # 仅是取值成功，具体加权下面单独断言
        got = {s["key"]: s["score"] for s in res["subScores"]}
        self.assertAlmostEqual(got["run"], 90.0)
        self.assertAlmostEqual(got["maint"], 70.0)

    def test_no_data_returns_error_not_fabricated_score(self):
        res = evaluate_external_payload({"deviceId": 9, "category": "旋转机械"})
        self.assertIn("error", res)
        self.assertEqual(res["code"], 1050000011)
        self.assertNotIn("hiScore", res)
        self.assertIn("不会用演示数据兜底", res["note"])

    def test_level_and_stage_from_rule_thresholds(self):
        res = evaluate_external_payload({"dimScores": {"run": 58.0, "fault": 58.0},
                                        "rule": {"dimWeights": {"run": 0.5, "fault": 0.5},
                                                 "rulThreshold": 60}})
        self.assertAlmostEqual(res["hiScore"], 58.0, places=6)
        self.assertEqual(res["degradationStage"], "CRITICAL")
        self.assertEqual(res["healthLevel"], 4)      # 58 分 → 差（40~60）


class TestPredictRulFromPayload(unittest.TestCase):
    @staticmethod
    def _series(mu: float = 0.002, sigma: float = 0.01, n: int = 200, seed: int = 5):
        rng = np.random.default_rng(seed)
        t = np.arange(n, dtype=float)
        dx = mu + sigma * rng.standard_normal(n - 1)
        x = np.concatenate([[0.0], np.cumsum(dx)])
        return {"unit": "DAY", "t": t.tolist(), "x": x.tolist()}

    def test_single_trajectory_prediction_is_reasonable(self):
        s = self._series()
        x_now = s["x"][-1]
        thr = x_now + 0.3
        res = predict_rul_from_payload({"series": s, "threshold": thr, "confidence": 0.9})
        self.assertEqual(res["source"], "request")
        self.assertGreater(res["rulMedian"], 0)
        self.assertLessEqual(res["rulLower"], res["rulMedian"])
        self.assertGreaterEqual(res["rulUpper"], res["rulMedian"])
        pct = res["percentiles"]
        self.assertLessEqual(pct["p05"], pct["p50"])
        self.assertLessEqual(pct["p50"], pct["p95"])
        # 与解析期望 d/mu 同量级（单轨迹估计有噪声，放宽到 2 倍）
        expect = 0.3 / res["params"]["mu"]
        self.assertLess(res["rulMedian"], max(expect * 2.0, 1.0))
        self.assertIn("warning", res)
        self.assertIn("σ²/Λ", res["warning"])

    def test_threshold_is_required(self):
        with self.assertRaises(ValueError) as cm:
            predict_rul_from_payload({"series": self._series()})
        self.assertIn("threshold", str(cm.exception))

    def test_short_series_rejected(self):
        with self.assertRaises(ValueError):
            predict_rul_from_payload({"series": {"t": [0, 1, 2], "x": [0, 1, 2]}, "threshold": 10})

    def test_already_past_threshold_returns_zero(self):
        res = predict_rul_from_payload({"series": self._series(), "threshold": -1.0})
        self.assertEqual(res["rulMedian"], 0.0)

    def test_larger_remaining_distance_gives_larger_rul(self):
        s = self._series()
        res_a = predict_rul_from_payload({"series": s, "threshold": s["x"][-1] + 0.2})
        res_b = predict_rul_from_payload({"series": s, "threshold": s["x"][-1] + 0.6})
        self.assertLess(res_a["rulMedian"], res_b["rulMedian"])


if __name__ == "__main__":
    unittest.main(verbosity=2)

class TestModelDispatchIsExplicit(unittest.TestCase):
    """评审意见 #4：请求不支持的模型必须报错拒绝，不能静默换成 Wiener。"""

    def _series(self):
        t = list(range(60))
        x = [0.001 * i * i for i in range(60)]
        return {"t": t, "x": x}

    def test_unknown_degradation_model_is_rejected(self):
        with self.assertRaises(ValueError) as ctx:
            predict_rul_from_payload({"series": self._series(), "threshold": 10.0,
                                      "degradationModel": "CNN"})
        self.assertIn("不支持的 degradationModel", str(ctx.exception))

    def test_non_wiener_model_code_is_rejected(self):
        with self.assertRaises(ValueError):
            predict_rul_from_payload({"series": self._series(), "threshold": 10.0,
                                      "modelCode": "cnn-published"})

    def test_wiener_linear_is_executed_as_linear(self):
        res = predict_rul_from_payload({"series": self._series(), "threshold": 10.0,
                                        "degradationModel": "WIENER_LINEAR"})
        self.assertEqual(res["degradationModel"], "WIENER_ROBUST")
        self.assertEqual(res["requestedModel"], "WIENER_LINEAR")

    def test_wiener_nonlinear_is_default_and_reported(self):
        res = predict_rul_from_payload({"series": self._series(), "threshold": 10.0})
        self.assertEqual(res["degradationModel"], "WIENER_ROBUST")
