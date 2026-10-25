# -*- coding: utf-8 -*-
"""R-02：多 seed 聚合与配对 bootstrap 的单元测试（测试目录放仓库内，避免沙箱临时目录权限问题）."""
import json
import shutil
import unittest
from pathlib import Path

import numpy as np

from phm.significance import aggregate_runs, mean_std, paired_bootstrap

TEST_DIR = Path(__file__).resolve().parent.parent / "artifacts" / "_unittest_significance"


def _run(pred_a, pred_b, truth, seed=0):
    truth = np.asarray(truth, dtype=float)
    return {"seed": seed, "yTrue": truth.tolist(), "yTrueRaw": truth.tolist(),
            "metrics": {"a": {"rmse": 0.0}, "b": {"rmse": 0.0}},
            "predictions": {"a": np.asarray(pred_a, dtype=float).tolist(),
                            "b": np.asarray(pred_b, dtype=float).tolist()}}


class TestMeanStd(unittest.TestCase):

    def test_basic(self):
        s = mean_std([1.0, 2.0, 3.0])
        self.assertAlmostEqual(s["mean"], 2.0)
        self.assertAlmostEqual(s["std"], 1.0)
        self.assertEqual(s["n"], 3)

    def test_ignores_none_and_nan(self):
        s = mean_std([1.0, None, float("nan"), 3.0])
        self.assertEqual(s["n"], 2)


class TestPairedBootstrap(unittest.TestCase):

    def test_identical_models_ci_contains_zero(self):
        truth = np.arange(20, dtype=float)
        runs = [_run(truth, truth, truth, seed=i) for i in range(5)]
        out = paired_bootstrap(runs, "a", "b", n_boot=500, seed=0)
        self.assertFalse(out["rmseSignificant"])
        self.assertLessEqual(out["ci95Rmse"][0], 0.0)
        self.assertGreaterEqual(out["ci95Rmse"][1], 0.0)

    def test_clearly_better_model_is_significant(self):
        truth = np.arange(20, dtype=float)
        runs = [_run(truth, truth + 10.0, truth, seed=i) for i in range(5)]
        out = paired_bootstrap(runs, "a", "b", n_boot=500, seed=0)
        self.assertTrue(out["rmseSignificant"])
        self.assertLess(out["deltaRmse"], 0.0)
        self.assertLess(out["ci95Rmse"][1], 0.0)


class TestAggregateRuns(unittest.TestCase):

    def test_aggregate_from_metrics_json(self):
        if TEST_DIR.exists():
            shutil.rmtree(TEST_DIR, ignore_errors=True)
        TEST_DIR.mkdir(parents=True)
        try:
            dirs = []
            for seed in range(5):
                d = TEST_DIR / f"seed-{seed}"
                d.mkdir()
                payload = {
                    "seed": seed, "yTrue": list(range(10)), "yTrueRaw": list(range(10)),
                    "metrics": {
                        "mean": {"rmse": 5.0 + seed * 0.1, "mae": 4.0},
                        "wiener": {"rmse": 3.0 + seed * 0.1, "mae": 2.0},
                    },
                    "predictions": {"mean": [0] * 10, "wiener": [0] * 10},
                }
                (d / "metrics.json").write_text(json.dumps(payload), encoding="utf-8")
                dirs.append(d)
            agg = aggregate_runs(dirs, n_boot=300, seed=0)
            self.assertEqual(agg["nSeeds"], 5)
            self.assertIn("wiener", agg["metrics"])
            self.assertTrue(any(c["model"] == "wiener" for c in agg["comparisons"]))
            self.assertAlmostEqual(agg["metrics"]["wiener"]["rmse"]["mean"], 3.2, places=2)
        finally:
            shutil.rmtree(TEST_DIR, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()
