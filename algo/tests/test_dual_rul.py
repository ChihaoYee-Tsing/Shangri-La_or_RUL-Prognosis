# -*- coding: utf-8 -*-
"""双线 RUL 架构测试：Python 线（监督学习）+ HTTP 层（鉴权 / 契约）.

覆盖上一轮评审指出的两个空白：
1. **HTTP 层 0 测试**——这里真的起 ThreadingHTTPServer，用 urllib 发请求，
   验证鉴权覆盖面、hiSeries 契约、model/list 可见性；
2. **"Python 自算 HI"**——验证只给 series 的旧协议默认被拒绝，
   HI/HS 必须由 Java 提供。

测试目录统一落在 ``algo/artifacts/_unittest_*``（已被 .gitignore 与打包脚本排除），
不用系统临时目录：本机沙箱对 temp 删除会报 PermissionError，而且"测试写源码树"
正是评审批评过的非 hermetic 问题。
"""
from __future__ import annotations

import json
import shutil
import threading
import unittest
import urllib.error
import urllib.request
import uuid
from http.server import ThreadingHTTPServer
from pathlib import Path

import numpy as np

from phm import config as C
from phm import serve
from phm import supervised as S


def _workdir(tag: str) -> Path:
    d = C.ARTIFACT_DIR / f"_unittest_dual_{tag}_{uuid.uuid4().hex[:8]}"
    d.mkdir(parents=True, exist_ok=True)
    return d


def _hi_frame(n: int = 60, start: float = 95.0, end: float = 62.0) -> dict:
    return {"t": list(range(n)),
            "hi": list(np.linspace(start, end, n)),
            "hs": [1] * (n // 3) + [2] * (n // 3) + [3] * (n - 2 * (n // 3))}


class TestSupervisedModel(unittest.TestCase):
    """特征与模型的最小契约."""

    def test_feature_vector_shape_and_order(self):
        f = _hi_frame()
        feats, meta = S.build_features(f["t"], f["hi"], f["hs"])
        self.assertEqual(feats.shape, (len(S.FEATURE_NAMES),))
        self.assertEqual(meta["featureVersion"], S.FEATURE_VERSION)
        self.assertEqual(meta["hiSource"], "JAVA")

    def test_hs_source_is_reported(self):
        f = _hi_frame()
        _, meta = S.build_features(f["t"], f["hi"], f["hs"])
        self.assertEqual(meta["hsSource"], "JAVA")
        _, meta2 = S.build_features(f["t"], f["hi"], None)
        self.assertEqual(meta2["hsSource"], "DERIVED")

    def test_too_short_series_is_rejected(self):
        with self.assertRaises(ValueError):
            S.build_features(list(range(5)), list(np.linspace(95, 62, 5)))

    def test_train_and_load_roundtrip(self):
        units = S.simulate_hi_units(n_units=24, seed=3)
        tmp = _workdir("roundtrip")
        try:
            meta = S.train_supervised(units=units, seed=3, out_dir=tmp, publish=False)
            self.assertTrue((tmp / "model.json").exists())
            self.assertTrue((tmp / "meta.json").exists())
            model = S.SupervisedRulModel.load(tmp)
            f = units[0]
            cut = max(12, len(f["t"]) // 2)
            out = model.predict(f["t"][:cut], f["hi"][:cut], f["hs"][:cut])
            self.assertGreaterEqual(out["rulValue"], 0.0)
            self.assertLessEqual(out["rulLower"], out["rulValue"] + 1e-9)
            self.assertGreaterEqual(out["rulUpper"], out["rulValue"] - 1e-9)
            self.assertIn(meta["selected"], ("ridge", "mlp"))
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_prediction_decreases_as_hi_falls(self):
        units = S.simulate_hi_units(n_units=24, seed=4)
        tmp = _workdir("monotone")
        try:
            S.train_supervised(units=units, seed=4, out_dir=tmp, publish=False)
            model = S.SupervisedRulModel.load(tmp)
            t = list(range(60))
            r_high = model.predict(t, list(np.linspace(100, 80, 60)), [1] * 60)["rulValue"]
            r_low = model.predict(t, list(np.linspace(100, 64, 60)),
                                  [1] * 30 + [3] * 30)["rulValue"]
            self.assertGreater(r_high, r_low, "HI 更低时应给出更短的剩余寿命")
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_missing_model_raises_filenotfound(self):
        with self.assertRaises(FileNotFoundError):
            S.SupervisedRulModel.load(C.ARTIFACT_DIR / "_unittest_dual_does_not_exist")


class _HttpCase(unittest.TestCase):
    """起一个真实的 HTTP 服务（随机端口），测传输层行为."""

    @classmethod
    def setUpClass(cls):
        cls._tmp = _workdir("http")
        units = S.simulate_hi_units(n_units=20, seed=11)
        S.train_supervised(units=units, seed=11, out_dir=cls._tmp / "sup", publish=False)
        cls._old_dir = serve.SUPERVISED_DIR
        serve.SUPERVISED_DIR = cls._tmp / "sup"
        serve._SUPERVISED_CACHE.clear()
        cls._old_token = serve.API_TOKEN
        serve.API_TOKEN = ""
        # 其他测试模块（test_serve_payload）会打开旧协议兼容开关；这里显式关闭，
        # 保证"双线模式默认拒绝 series"这条断言不受模块导入顺序影响。
        cls._old_legacy = serve.ALLOW_LEGACY_SERIES
        serve.ALLOW_LEGACY_SERIES = False
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), serve.Handler)
        cls.base = f"http://127.0.0.1:{cls.server.server_address[1]}"
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        serve.SUPERVISED_DIR = cls._old_dir
        serve.API_TOKEN = cls._old_token
        serve.ALLOW_LEGACY_SERIES = cls._old_legacy
        serve._SUPERVISED_CACHE.clear()
        shutil.rmtree(cls._tmp, ignore_errors=True)

    def _post(self, path: str, payload: dict, token: str | None = None):
        req = urllib.request.Request(
            self.base + path, data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"}, method="POST")
        if token:
            req.add_header("Authorization", "Bearer " + token)
        try:
            with urllib.request.urlopen(req, timeout=20) as r:
                return r.status, json.loads(r.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            return exc.code, json.loads(exc.read().decode("utf-8"))

    def _get(self, path: str, token: str | None = None):
        req = urllib.request.Request(self.base + path, method="GET")
        if token:
            req.add_header("Authorization", "Bearer " + token)
        try:
            with urllib.request.urlopen(req, timeout=20) as r:
                return r.status, json.loads(r.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            return exc.code, json.loads(exc.read().decode("utf-8"))

class TestDualContract(_HttpCase):
    """Python 线契约（默认形态：未配置 token）."""

    def test_removed_demo_routes(self):
        for path in ("/api/v1/demo/devices", "/api/v1/demo/scenario", "/validation.html"):
            with self.subTest(path=path):
                status, _ = self._get(path)
                self.assertEqual(status, 404)

    def test_id_only_requests_have_no_generated_data(self):
        for path in ("/api/v1/health-index/calculate", "/api/v1/rul/predict",
                     "/api/v1/reliability/weibull", "/api/v1/health/deviations"):
            with self.subTest(path=path):
                status, body = self._post(path, {"deviceId": 1})
                self.assertEqual(status, 400)
                self.assertIn("error", body)

    def test_rul_uses_java_hi_series(self):
        st, body = self._post("/api/v1/rul/predict",
                              {"deviceId": 1, "hiSeries": _hi_frame(),
                               "thresholdHi": 60.0, "confidence": 0.9})
        self.assertEqual(st, 200)
        self.assertAlmostEqual(body["rulValue"], body["rulMedian"], places=6)
        self.assertIn("hi-sup", body["modelCode"])
        self.assertEqual(body["hiSource"], "JAVA")
        self.assertEqual(body["hsSource"], "JAVA")
        self.assertIn("warningLevel", body)

    def test_threshold_mismatch_is_rejected(self):
        st, body = self._post("/api/v1/rul/predict",
                              {"deviceId": 1, "hiSeries": _hi_frame(),
                               "thresholdHi": 55.0})
        self.assertEqual(st, 200)
        self.assertIn("error", body)
        self.assertIn("thresholdHi", body["error"])

    def test_legacy_series_is_rejected_by_default(self):
        st, body = self._post("/api/v1/rul/predict",
                              {"deviceId": 1, "series": {"t": [0, 1, 2], "x": [0.1, 0.2, 0.3]},
                               "threshold": 1.0})
        self.assertEqual(st, 200)
        self.assertIn("error", body)
        self.assertIn("hiSeries", body["error"])

    def test_model_list_exposes_supervised_model(self):
        st, body = self._get("/api/v1/model/list")
        self.assertEqual(st, 200)
        records = body if isinstance(body, list) else (body.get("records") or [])
        codes = [str(r.get("modelCode", "")) for r in records if isinstance(r, dict)]
        self.assertTrue(any("hi-sup" in c for c in codes), codes)


class TestAuthCoverage(_HttpCase):
    """鉴权覆盖面：配置 token 后除健康探针外全部 401（评审 R-22）."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        serve.API_TOKEN = "unit-test-token"

    @classmethod
    def tearDownClass(cls):
        serve.API_TOKEN = ""
        super().tearDownClass()

    def test_health_probe_is_public(self):
        st, _ = self._get("/api/v1/health")
        self.assertEqual(st, 200)

    def test_rul_requires_token(self):
        st, body = self._post("/api/v1/rul/predict",
                              {"deviceId": 1, "hiSeries": _hi_frame()})
        self.assertEqual(st, 401)
        self.assertEqual(body.get("code"), 401)

    def test_rul_with_token_ok(self):
        st, body = self._post("/api/v1/rul/predict",
                              {"deviceId": 1, "hiSeries": _hi_frame()},
                              token="unit-test-token")
        self.assertEqual(st, 200)
        self.assertIn("rulValue", body)

    def test_train_requires_token(self):
        st, _ = self._post("/api/v1/model/train", {"nTrain": 60})
        self.assertEqual(st, 401)

    def test_list_requires_token(self):
        st, _ = self._get("/api/v1/model/list")
        self.assertEqual(st, 401)


if __name__ == "__main__":
    unittest.main()

