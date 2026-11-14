# -*- coding: utf-8 -*-
"""R-05：真实故障间隔构造 + β 撞界禁止 B10 建议."""
import unittest

import numpy as np

from phm.health_index import DeviceEventData
from phm.reliability import reliability_report
from phm.serve import _device_intervals


def _dev(faults, logs):
    return DeviceEventData(device_id=1, device_code="T", device_name="T", device_model="T",
                           dept_name="D", lifecycle_stage_name="使用", category="C",
                           importance_level=3, design_life_hours=10000.0,
                           accumulated_hours=float(sum(r["run_hours"] for r in logs)),
                           run_logs=logs, maintenances=[], faults=faults, perf_series=None)


class TestRealIntervals(unittest.TestCase):

    def test_intervals_use_fault_timestamps(self):
        logs = [{"run_date": f"2026-01-{d:02d}", "run_hours": 10.0} for d in (1, 2, 3, 4, 5)]
        faults = [{"occur_time": "2026-01-02", "downtime_hours": 1.0},
                  {"occur_time": "2026-01-05", "downtime_hours": 2.0}]
        d = _dev(faults, logs)
        ints, cens = _device_intervals(d)
        # 故障发生在第 2、5 天 → 累计 20h、50h → 间隔 20h、30h；观测截止 50h → 无删失
        self.assertEqual(ints, [20.0, 30.0])
        self.assertEqual(cens, [])

    def test_no_fault_is_right_censored(self):
        logs = [{"run_date": "2026-01-01", "run_hours": 5.0},
                {"run_date": "2026-01-02", "run_hours": 7.0}]
        ints, cens = _device_intervals(_dev([], logs))
        self.assertEqual(ints, [])
        self.assertEqual(cens, [12.0])

    def test_identical_intervals_do_not_claim_significance(self):
        # 间隔完全相同 → β 应撞界，且不得给出 B10/更换建议
        rep = reliability_report([100.0, 100.0, 100.0, 100.0], censored=[])
        w = rep["weibull"]
        self.assertTrue(w["beta_at_bound"])
        self.assertFalse(rep["predictable"])
        self.assertIn("不给出 B10", rep["conclusion"])


if __name__ == "__main__":
    unittest.main()
