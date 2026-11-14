# -*- coding: utf-8 -*-
"""第二轮评审（2026-10）回归测试：窗口/缺失语义/性能方向/平滑保留尖峰/服务参数."""
import unittest

import numpy as np

from phm import config as C
from phm.health_index import (DeviceEventData, LowFreqHealthEvaluator,
                              build_degradation_series)


def _dev(**kw):
    base = dict(device_id=1, device_code="T1", device_name="测试设备", device_model="T",
                dept_name="D", lifecycle_stage_name="使用", category="测试",
                importance_level=3, design_life_hours=10000.0, accumulated_hours=0.0,
                run_logs=[], maintenances=[], faults=[], perf_series=None)
    base.update(kw)
    return DeviceEventData(**base)


def _rule(**kw):
    return C.HealthRule(rule_code="t", rule_name="t", **kw)


def _logs(days):
    return [{"run_date": d, "run_hours": 8.0, "start_count": 1} for d in days]


class TestMissingDataSemantics(unittest.TestCase):

    def test_missing_maintenance_is_unknown_not_zero(self):
        ev = LowFreqHealthEvaluator(_rule())
        d = _dev(run_logs=_logs(["2026-01-01", "2026-01-02"]))
        self.assertIsNone(ev._score_maint(d), "没有维保记录应视为未知，而不是 0 分")

    def test_no_fault_but_no_event_data_is_unknown(self):
        ev = LowFreqHealthEvaluator(_rule())
        d = _dev(run_logs=_logs(["2026-01-01", "2026-01-02"]))
        self.assertIsNone(ev._score_fault(d), "既无故障也无维保/维修记录时不能断定'没故障'")

    def test_no_fault_with_event_records_scores_high(self):
        ev = LowFreqHealthEvaluator(_rule())
        d = _dev(run_logs=_logs(["2026-01-01", "2026-01-02"]),
                 maintenances=[{"maint_type": "INSPECT", "plan_flag": 1,
                                "start_time": "2026-01-02"}])
        score = ev._score_fault(d)
        self.assertIsNotNone(score)
        self.assertGreater(float(score), 90.0)

    def test_data_quality_reports_insufficient_dimensions(self):
        ev = LowFreqHealthEvaluator(_rule())
        q = ev.data_quality(_dev(run_logs=_logs(["2026-01-01"])))
        self.assertEqual(q["dimensionStatus"]["maint"], "insufficient")
        self.assertEqual(q["dimensionStatus"]["run"], "computed")
        self.assertEqual(q["records"]["maintenances"], 0)


class TestPerfDirection(unittest.TestCase):

    def test_perf_declining_series_is_penalized(self):
        ev = LowFreqHealthEvaluator(_rule())
        d = _dev(perf_series=(list(range(5)), [100.0, 90.0, 80.0, 70.0, 60.0]))
        score = float(ev._score_perf(d))
        self.assertLess(score, 60.0, f"性能从 100 降到 60 应显著扣分，实际 {score}")

    def test_perf_increasing_worse_mode(self):
        ev = LowFreqHealthEvaluator(_rule(perf_direction="increasing_worse"))
        t = list(range(5))
        down = float(ev._score_perf(_dev(perf_series=(t, [100.0, 90.0, 80.0, 70.0, 60.0]))))
        up = float(ev._score_perf(_dev(perf_series=(t, [60.0, 70.0, 80.0, 90.0, 100.0]))))
        self.assertGreaterEqual(down, 95.0, "increasing_worse 模式下下降是改善，不应扣分")
        self.assertLess(up, 60.0, "increasing_worse 模式下上升应扣分")


class TestDegradationSmoothing(unittest.TestCase):

    def test_keeps_fault_spike_above_threshold(self):
        days = [f"2026-01-{d:02d}" for d in range(1, 21)]
        d = _dev(run_logs=_logs(days), design_life_hours=10000.0,
                 faults=[{"occur_time": "2026-01-10", "fault_level": 4, "downtime_hours": 5.0}])
        _t, x = build_degradation_series(d, window=14)
        self.assertGreaterEqual(float(np.max(x)), 1.0,
                                "一次四级故障应使退化量达到/超过阈值，不能被平滑吞掉")


class TestWindowSemantics(unittest.TestCase):

    def test_windowed_filters_maintenances_and_faults(self):
        from phm.serve import _windowed
        days = ["2026-01-01", "2026-01-02", "2026-01-03", "2026-03-01", "2026-03-02"]
        d = _dev(run_logs=_logs(days), accumulated_hours=40.0,
                 maintenances=[{"maint_type": "MAINTAIN", "plan_flag": 1,
                                "start_time": "2026-01-02"},
                               {"maint_type": "MAINTAIN", "plan_flag": 1,
                                "start_time": "2026-03-01"}],
                 faults=[{"occur_time": "2026-01-02", "fault_level": 2},
                         {"occur_time": "2026-03-02", "fault_level": 4}])
        w = _windowed(d, 5, end_date="2026-03-02")
        self.assertEqual({str(m["start_time"]) for m in w.maintenances}, {"2026-03-01"})
        self.assertEqual({str(f["occur_time"]) for f in w.faults}, {"2026-03-02"})

    def test_windowed_uses_calendar_days(self):
        from phm.serve import _windowed
        days = ["2026-01-01", "2026-01-02", "2026-01-03", "2026-03-01", "2026-03-02"]
        d = _dev(run_logs=_logs(days), accumulated_hours=40.0)
        w = _windowed(d, 5, end_date="2026-01-03")
        kept = {str(r["run_date"]) for r in w.run_logs}
        self.assertEqual(kept, {"2026-01-01", "2026-01-02", "2026-01-03"},
                         f"以 01-03 为末端的 5 天窗口应保留前三日，实际 {kept}")
        self.assertAlmostEqual(float(w.accumulated_hours), 24.0, places=6,
                               msg="累计小时数应回退到窗口末端")


class TestServiceHardening(unittest.TestCase):

    def test_train_extra_args_forwards_data_dir_and_subset(self):
        from phm.serve import _train_extra_args
        args = _train_extra_args({"dataDir": "datasets/CMAPSS", "subset": "FD002"})
        self.assertEqual(args, ["--data-dir", "datasets/CMAPSS", "--subset", "FD002"])

    def test_train_task_prune_keeps_dict_bounded(self):
        from phm.serve import TRAIN_TASKS, _prune_train_tasks
        TRAIN_TASKS.clear()
        for i in range(60):
            TRAIN_TASKS[f"t{i}"] = {"taskId": f"t{i}", "status": 3, "startTime": 0}
        _prune_train_tasks()
        self.assertLessEqual(len(TRAIN_TASKS), 50)
        TRAIN_TASKS.clear()

    def test_post_only_paths_contain_side_effect_endpoints(self):
        from phm.serve import GET_ONLY_PATHS, POST_ONLY_PATHS
        self.assertIn("/api/v1/model/train", POST_ONLY_PATHS)
        self.assertIn("/api/v1/health-index/calculate", POST_ONLY_PATHS)
        self.assertIn("/api/v1/model/train-status", GET_ONLY_PATHS)


if __name__ == "__main__":
    unittest.main()


class TestFuzzyEndpoints(unittest.TestCase):

    def test_full_score_maps_to_top_level(self):
        from phm.health_index import fuzzy_evaluate
        out = fuzzy_evaluate([100.0] * 5, [0.2] * 5)
        self.assertEqual(out["level_max_name"], "优")
        self.assertGreaterEqual(out["crisp_score"], 90.0)
        self.assertEqual(out["membership"]["优"], 1.0)

    def test_zero_score_maps_to_bottom_level(self):
        from phm.health_index import fuzzy_evaluate
        out = fuzzy_evaluate([0.0] * 5, [0.2] * 5)
        self.assertEqual(out["level_max_name"], "故障")
        self.assertEqual(out["membership"]["故障"], 1.0)


class TestRawEvaluation(unittest.TestCase):

    def test_score_reports_unclipped_truth(self):
        from phm.train import _score
        r = {"pred": np.array([50.0, 60.0])}
        out = _score("m", r, np.array([50.0, 60.0]), np.array([80.0, 60.0]))
        self.assertAlmostEqual(out["rmse"], 0.0)
        self.assertGreater(out["rmse_raw"], 0.0)
        self.assertIn("score_raw", out)
        self.assertIn("bias_raw", out)


class TestSafeTrainTask(unittest.TestCase):

    def test_exception_marks_task_failed(self):
        from unittest import mock
        from phm import serve
        serve.TRAIN_TASKS.clear()
        serve.TRAIN_TASKS["t1"] = {"taskId": "t1", "status": 1, "progress": 0,
                                   "log": "", "startTime": 0.0}
        with mock.patch.object(serve, "_run_train_task", side_effect=RuntimeError("boom")):
            serve._safe_train_task("t1", {})
        self.assertEqual(serve.TRAIN_TASKS["t1"]["status"], 4)
        self.assertIn("boom", serve.TRAIN_TASKS["t1"]["error"])
        serve.TRAIN_TASKS.clear()


class TestExternalHealthPayload(unittest.TestCase):

    def test_dim_scores_used_instead_of_series_single_dim(self):
        from phm.serve import evaluate_external_payload
        body = {"deviceId": 1,
                "dimScores": {"run": 88, "maint": 79, "fault": 95, "env": 90, "perf": 80},
                "rule": {"weights": {"run": 0.3, "maint": 0.2, "fault": 0.2, "env": 0.1, "perf": 0.2}}}
        out = evaluate_external_payload(body)
        self.assertFalse(out["partial"])
        expect = 0.3 * 88 + 0.2 * 79 + 0.2 * 95 + 0.1 * 90 + 0.2 * 80
        self.assertAlmostEqual(out["hiScore"], round(expect, 2), places=1)

    def test_series_only_is_partial_and_marked(self):
        from phm.serve import evaluate_external_payload
        body = {"deviceId": 1, "series": {"t": list(range(10)),
                                          "x": [100, 98, 97, 95, 94, 92, 91, 89, 88, 86]}}
        out = evaluate_external_payload(body)
        self.assertTrue(out["partial"])
        self.assertEqual(len(out["missingDims"]), 4)
        self.assertIn("perf", [s["key"] for s in out["subScores"] if s["score"] is not None])

    def test_flat_run_score_keys_are_accepted(self):
        from phm.serve import evaluate_external_payload
        body = {"deviceId": 1, "features": {"runScore": 88, "maintScore": 79}}
        out = evaluate_external_payload(body)
        got = {s["key"]: s["score"] for s in out["subScores"] if s["score"] is not None}
        self.assertEqual(got.get("run"), 88.0)
        self.assertEqual(got.get("maint"), 79.0)
