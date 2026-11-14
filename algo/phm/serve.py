"""算法推理 HTTP 服务（仅依赖 Python 标准库 + numpy）.

启动::

    cd algo
    python -m phm.serve --port 9100          # 默认 127.0.0.1:9100

算法接口接受 Yudao 或企业调用方提供的数据。看板由 dashboard/ 提供，
浏览器通过 Yudao 管理接口查询企业业务数据。
"""
from __future__ import annotations

import argparse
import json
import math
import mimetypes
import threading
import time
import traceback
import uuid
import os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import numpy as np

from phm import __version__, config as C
from phm import degradation as degradation
from phm.config import DIM_NAMES, hi_to_level
from phm.health_index import (DIM_ORDER, DeviceEventData, LowFreqHealthEvaluator, ahp_weights,
                              fuzzy_evaluate, mahalanobis_health,
                              quantile_thresholds)
from phm.metrics import monotonicity, robustness, trendability
from phm.reliability import reliability_report

DASHBOARD_DIR = C.DASHBOARD_DIR
TRAIN_TASKS: Dict[str, dict] = {}

# ---- 服务安全/资源边界（2026-10 评审 #2；均可用环境变量覆盖）----
MAX_BODY_BYTES = int(os.environ.get("PHM_MAX_BODY_BYTES", str(2 * 1024 * 1024)))
MAX_TRAIN_CONCURRENCY = int(os.environ.get("PHM_MAX_TRAIN_CONCURRENCY", "2"))
TRAIN_TASKS_MAX = int(os.environ.get("PHM_TRAIN_TASKS_MAX", "50"))
TRAIN_TASKS_TTL = int(os.environ.get("PHM_TRAIN_TASKS_TTL", "3600"))
API_TOKEN = os.environ.get("PHM_API_TOKEN", "").strip()
ALLOWED_ORIGINS = [o.strip() for o in os.environ.get("PHM_CORS_ORIGINS", "").split(",") if o.strip()]
POST_ONLY_PATHS = {"/api/v1/health-index/calculate", "/api/v1/rul/predict",
                   "/api/v1/reliability/weibull", "/api/v1/model/train", "/api/v1/health/deviations"}
GET_ONLY_PATHS = {"/api/v1/health", "/api/v1/model/list", "/api/v1/model/train-status"}

# ---- 双线 RUL（2026-10 改造）：Python 侧只做监督学习，HI/HS 由 Java 提供 ----
#: 随包发布的监督模型目录（权重进版本库，保证"换台机器也能加载"）
PACKAGED_MODEL_DIR = C.ALGO_DIR / "models" / "supervised_hi"


def _resolve_supervised_dir() -> Path:
    """监督模型目录：环境变量 > 新训练的 artifacts > 随包发布的权重.

    优先级说明：现场重训后应使用新权重（artifacts/supervised/latest），
    但新机器/CI 上没有 artifacts 时必须能回退到随包权重，而不是直接 503。
    """
    env = os.environ.get("PHM_SUPERVISED_DIR")
    if env:
        return Path(env)
    latest = C.ARTIFACT_DIR / "supervised" / "latest"
    if (latest / "model.json").exists():
        return latest
    return PACKAGED_MODEL_DIR


SUPERVISED_DIR = _resolve_supervised_dir()
#: 是否仍允许"只给 series、Python 自算 HI 尺度"的旧协议（默认关闭）
#: 关闭的原因：HI 标准化与 HS 划分必须由 Java 权威计算，避免两侧口径漂移。
ALLOW_LEGACY_SERIES = os.environ.get("PHM_ALLOW_LEGACY_SERIES", "0").strip() == "1"
#: 不参与鉴权的路径（健康探针）
PUBLIC_PATHS = {"/api/v1/health"}
_SUPERVISED_CACHE: Dict[str, Any] = {}


def _supervised_model():
    """惰性加载监督学习模型（进程内缓存；模型文件更新后需重启或显式重载）."""
    if "model" not in _SUPERVISED_CACHE:
        from phm.supervised import SupervisedRulModel
        _SUPERVISED_CACHE["model"] = SupervisedRulModel.load(SUPERVISED_DIR)
    return _SUPERVISED_CACHE["model"]


class _HttpError(Exception):
    """带 HTTP 状态码的显式错误（用于 400/401/405/413/429 等契约状态）."""

    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status = status


def _windowed(dev: DeviceEventData, days: int, end_date: Optional[str] = None) -> DeviceEventData:
    """保留 ``(end_date - days, end_date]`` 区间内的记录（用于健康趋势的时间窗回溯）.

    注意两处容易出错的细节：
    1. ``accumulated_hours`` 必须是**窗口末端时刻**的累计运行小时，而不是当前总小时数，
       否则各窗口的"寿命消耗率"完全相同，趋势会失真；
    2. 窗口必须有**各自不同的结束日期**，否则趋势图横轴全是同一天（本项目初版即如此）。
    """
    if not dev.run_logs:
        return dev
    dates = sorted(str(r["run_date"])[:10] for r in dev.run_logs)
    if not dates:
        return dev
    import datetime as _dt
    end = end_date or dates[-1]
    end_d = _dt.date.fromisoformat(str(end)[:10])
    lo_d = end_d - _dt.timedelta(days=max(1, int(days)))   # 日历天窗口，而不是"记录条数窗口"
    keep_logs = [r for r in dev.run_logs
                 if lo_d < _dt.date.fromisoformat(str(r["run_date"])[:10]) <= end_d]
    hours_after = float(sum(float(r.get("run_hours") or 0.0) for r in dev.run_logs
                            if str(r["run_date"])[:10] > end))
    return DeviceEventData(
        device_id=dev.device_id, device_code=dev.device_code, device_name=dev.device_name,
        device_model=dev.device_model, dept_name=dev.dept_name,
        lifecycle_stage_name=dev.lifecycle_stage_name, category=dev.category,
        importance_level=dev.importance_level, design_life_hours=dev.design_life_hours,
        accumulated_hours=max(0.0, dev.accumulated_hours - hours_after),
        run_logs=keep_logs,
        maintenances=[m for m in dev.maintenances
                      if m.get("start_time") and lo_d < _dt.date.fromisoformat(str(m["start_time"])[:10]) <= end_d],
        faults=[f for f in dev.faults
                if f.get("occur_time") and lo_d < _dt.date.fromisoformat(str(f["occur_time"])[:10]) <= end_d],
        perf_series=dev.perf_series,
    )


def _device_intervals(dev: DeviceEventData) -> Tuple[List[float], List[float]]:
    """从运行日志 + 故障时间戳构造**真实**故障间隔与右删失样本（单位：累计运行小时）.

    评审 R-05：旧实现用 ``[run_hours / n_f] * n_f`` 复制平均间隔，所有间隔完全相同，
    必然导致威布尔 β 撞搜索边界。这里改为按 ``run_date`` 累积运行小时，把每次故障
    映射到当时的累计小时，再取相邻故障差。
    """
    logs = sorted([r for r in dev.run_logs
                   if r.get("run_date") and r.get("run_hours") is not None],
                  key=lambda r: str(r["run_date"]))
    if not logs:
        return [], []
    hours = np.asarray([max(float(r.get("run_hours") or 0.0), 0.0) for r in logs], dtype=float)
    cum = np.cumsum(hours)
    dates = [str(r["run_date"])[:10] for r in logs]
    total = float(cum[-1])

    def cum_at(date_str: str) -> float:
        d = str(date_str)[:10]
        idx = int(np.searchsorted(np.asarray(dates), d, side="right")) - 1
        return float(cum[idx]) if idx >= 0 else 0.0

    fault_hours = sorted(cum_at(f.get("occur_time") or "") for f in dev.faults)
    intervals: List[float] = []
    prev = 0.0
    for h in fault_hours:
        if h > prev:
            intervals.append(h - prev)
            prev = h
    censored = [max(total - prev, 0.0)] if total > prev else []
    return intervals, censored


class Handler(BaseHTTPRequestHandler):
    server_version = f"phm-algo/{__version__}"
    protocol_version = "HTTP/1.1"

    # ---- 基础工具 ----
    def _send_json(self, obj: Any, status: int = 200) -> None:
        body = json.dumps(obj, ensure_ascii=False, default=_json_default).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self._send_cors_headers()
        self.end_headers()
        self.wfile.write(body)

    def _send_cors_headers(self) -> None:
        """默认不开放跨源；仅当 PHM_CORS_ORIGINS 配置了白名单且请求 Origin 命中时才回显."""
        origin = self.headers.get("Origin") if self.headers else None
        if origin and origin in ALLOWED_ORIGINS:
            self.send_header("Access-Control-Allow-Origin", origin)
            self.send_header("Vary", "Origin")
            self.send_header("Access-Control-Allow-Headers", "Content-Type,Authorization")
            self.send_header("Access-Control-Allow-Methods", "GET,POST,OPTIONS")

    def _authorized(self) -> bool:
        if not API_TOKEN:
            return True
        auth = (self.headers.get("Authorization") or "") if self.headers else ""
        return auth == ("Bearer " + API_TOKEN)

    def _send_file(self, path: Path) -> None:
        if not path.exists() or not path.is_file():
            self._send_json({"error": "not found", "path": str(path)}, 404)
            return
        data = path.read_bytes()
        ctype = mimetypes.guess_type(str(path))[0] or "application/octet-stream"
        if path.suffix == ".js":
            ctype = "application/javascript"
        self.send_response(200)
        self.send_header("Content-Type", f"{ctype}; charset=utf-8" if ctype.startswith("text") or
                         ctype in ("application/javascript", "application/json") else ctype)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def _read_body(self) -> dict:
        n = int(self.headers.get("Content-Length") or 0)
        if n < 0:
            raise _HttpError(400, "非法的 Content-Length")
        if n == 0:
            return {}
        if n > MAX_BODY_BYTES:
            raise _HttpError(413, f"请求体过大（{n} > {MAX_BODY_BYTES} 字节）")
        raw = self.rfile.read(n)
        try:
            return json.loads(raw.decode("utf-8"))
        except Exception:
            return {}

    def log_message(self, fmt, *args):   # noqa: A003
        print(f"[{time.strftime('%H:%M:%S')}] {self.address_string()} {fmt % args}")

    # ---- 路由 ----
    def do_OPTIONS(self):   # noqa: N802
        origin = self.headers.get("Origin") if self.headers else None
        if not origin or origin not in ALLOWED_ORIGINS:
            return self._send_json({"error": "CORS 未开放（未配置 PHM_CORS_ORIGINS 白名单）"}, 403)
        self._send_json({"ok": True})

    def do_GET(self):       # noqa: N802
        self._dispatch("GET")

    def _dispatch(self, method: str) -> None:
        try:
            self._route(method)
        except _HttpError as exc:
            self._send_json({"error": str(exc)}, exc.status)
        except (ValueError, KeyError, TypeError) as exc:
            self._send_json({"error": f"请求参数错误：{exc}"}, 400)
        except Exception as exc:                      # noqa: BLE001
            traceback.print_exc()
            self._send_json({"error": str(exc)}, 500)

    def do_POST(self):      # noqa: N802
        self._dispatch("POST")

    def _route(self, method: str) -> None:
        from urllib.parse import parse_qs, urlparse
        parsed = urlparse(self.path)
        path = parsed.path
        query = {k: v[0] for k, v in parse_qs(parsed.query).items()}
        body = self._read_body() if method == "POST" else {}

        # 方法与副作用边界：训练/计算接口不允许用 GET 触发
        if method == "GET" and path in POST_ONLY_PATHS:
            return self._send_json({"error": f"{path} 只允许 POST"}, 405)
        if method == "POST" and path in GET_ONLY_PATHS:
            return self._send_json({"error": f"{path} 只允许 GET"}, 405)

        if path.startswith("/api/v1/"):
            return self._api(method, path, query, body)
        # 只发布看板的静态入口和资源。
        if method == "GET":
            if path in ("/", "/index.html"):
                return self._send_file(DASHBOARD_DIR / "index.html")
            if path in ("/app.js", "/enterprise.js", "/style.css"):
                return self._send_file(DASHBOARD_DIR / path[1:])
        self._send_json({"error": "not found"}, 404)

    def _api(self, method: str, path: str, query: dict, body: dict) -> None:
        # 鉴权（评审 R-22）：除健康探针外，所有 /api/v1/* 统一校验 Bearer。
        # 一旦配置 token，训练/计算/查询接口全部受保护，不再是"只护训练接口"。
        if path not in PUBLIC_PATHS and not self._authorized():
            return self._send_json({"error": "unauthorized", "code": 401}, 401)
        if path == "/api/v1/health":
            models = _model_records()
            return self._send_json({"status": "UP", "version": __version__,
                                    "models": [m["modelCode"] for m in models],
                                    "endpoints": sorted(POST_ONLY_PATHS | GET_ONLY_PATHS)})

        if path == "/api/v1/health-index/calculate":
            if _external_payload(body):
                return self._send_json(evaluate_external_payload(body))
            return self._send_json({"error": "请求需提供健康评估数据，单独的设备 ID 不足以计算"}, 400)

        if path == "/api/v1/health/deviations":
            # 参数级标准化偏离度（热图数据）——回答"到底是什么参数在恶化"。
            # 外部数据模式：请求自带 baseline/readings，绝不回退演示数据。
            base_raw = _parse_json_field(body.get("baseline"))
            cur_raw = _parse_json_field(body.get("readings"))
            if base_raw and cur_raw:
                try:
                    base = np.asarray(base_raw, dtype=float)
                    cur = np.asarray(cur_raw, dtype=float)
                    if base.ndim != 2 or cur.ndim != 2 or base.shape[1] != cur.shape[1]:
                        return self._send_json(
                            {"error": "baseline/readings 必须是列数一致的二维数组"}, 400)
                    X = np.vstack([base, cur])
                    codes_raw = _parse_json_field(body.get("codes")) or []
                    codes = [(c.get("code") if isinstance(c, dict) else str(c)) for c in codes_raw]
                    codes += [f"p{i}" for i in range(len(codes), X.shape[1])]
                    dev = degradation.parameter_deviations(
                        X, baseline_rows=base.shape[0], codes=codes[:X.shape[1]],
                        robust=bool(body.get("robust", True)))
                    return self._send_json({
                        **dev, "mode": "external", "sampleCount": int(X.shape[0]),
                        "baselineRows": int(base.shape[0]),
                    })
                except (ValueError, TypeError) as exc:
                    return self._send_json({"error": f"参数级偏离度计算失败: {exc}"}, 400)

            return self._send_json({"error": "请求需提供 baseline 和 readings"}, 400)

        if path == "/api/v1/rul/predict":
            # ---- 双线 RUL 的 Python 线（2026-10 改造）----
            # 优先走"Java 提供 HI/HS → Python 监督学习预测"；HI 由 Java 权威计算，
            # 本侧不再自行计算健康指数/健康阶段。
            hi_series = _parse_json_field(body.get("hiSeries"))
            if isinstance(hi_series, dict) and (hi_series.get("hi") or hi_series.get("x")):
                horizon = float(body.get("horizonDays") or 365)
                try:
                    res = predict_rul_from_hi(body)
                except FileNotFoundError as exc:
                    # 模型未训练：明确 503，不静默回退到统计模型（统计模型归 Java）
                    return self._send_json({"error": str(exc), "code": 1050000031,
                                            "hint": "先运行 python -m phm.train --mode supervised"},
                                           503)
                except ValueError as exc:
                    return self._send_json({"error": str(exc), "code": 1050000021}, 200)
                wl, wln = C.warning_level(float(res["rulValue"]), horizon)
                res.update({"warningLevel": wl, "warningLevelName": wln,
                            "deviceId": body.get("deviceId"), "horizonDays": horizon})
                return self._send_json(res)
            # 外部真实数据路径：请求自带退化序列时，按请求数据做单轨迹拟合（带诚实告警）
            if isinstance(_parse_json_field(body.get("series")), dict):
                try:
                    # 外部调用**必须显式给 threshold**：不能用演示数据的默认阈值兜底，
                    # 否则会把语义完全不同尺度的阈值静默套到调用方的序列上。
                    res = predict_rul_from_payload(body, default_threshold=None)
                except ValueError as exc:
                    return self._send_json({"error": str(exc), "code": 1050000021}, 200)
                horizon = float(body.get("horizonDays") or 365)
                wl, wln = C.warning_level(float(res["rulMedian"]), horizon)
                res.update({"warningLevel": wl, "warningLevelName": wln,
                            "deviceId": body.get("deviceId"), "horizonDays": horizon})
                return self._send_json(res)
            return self._send_json({"error": "请求需提供 hiSeries", "code": 1050000021}, 400)

        if path == "/api/v1/model/list":
            return self._send_json(_model_records())

        if path == "/api/v1/reliability/weibull":
            # Java 侧 PhmAlgorithmClient 传入 intervals、suspended 与 repairHours。
            intervals = body.get("intervals")
            suspended = body.get("suspended")
            if intervals or suspended:
                try:
                    rep = reliability_report([float(x) for x in (intervals or [])],
                                             censored=[float(x) for x in (suspended or [])],
                                             repair_hours=[float(x)
                                                           for x in (body.get("repairHours") or [])])
                except ValueError as exc:
                    return self._send_json({"error": str(exc), "code": 1050000011}, 200)
                return self._send_json(_flatten_reliability(
                    rep, {"source": "request", "poolLevel": "CUSTOM",
                          "pooledIntervals": len(intervals or []),
                          "pooledCensored": len(suspended or [])}))
            return self._send_json({"error": "请求需提供故障或删失间隔"}, 400)

        if path == "/api/v1/model/train":
            if not self._authorized():
                return self._send_json({"error": "unauthorized"}, 401)
            _prune_train_tasks()
            active = sum(1 for task in TRAIN_TASKS.values() if task.get("status") in (1, 2))
            if active >= MAX_TRAIN_CONCURRENCY:
                return self._send_json({"error": "训练任务并发已达上限，请稍后重试",
                                        "active": active, "limit": MAX_TRAIN_CONCURRENCY}, 429)
            try:
                n_train = int(body.get("nTrain", body.get("n_train", 60)) or 60)
                epochs = int(body.get("epochs", 30) or 30)
            except (TypeError, ValueError):
                return self._send_json({"error": "nTrain/epochs 必须为整数"}, 400)
            if n_train < 8:
                return self._send_json({"error": "nTrain 必须 >= 8（过小会让训练退化/挂起）"}, 400)
            if not (1 <= epochs <= 2000):
                return self._send_json({"error": "epochs 超出范围 [1, 2000]"}, 400)
            dataset = str(body.get("dataset") or "synthetic")
            if dataset == "cmapss" and not (body.get("dataDir") or body.get("data_dir")):
                return self._send_json({"error": "dataset=cmapss 时必须提供 dataDir"}, 400)
            task_id = uuid.uuid4().hex[:12]
            TRAIN_TASKS[task_id] = {"taskId": task_id, "status": 1, "progress": 0,
                                    "metrics": {}, "log": "任务已创建\n", "startTime": time.time()}
            threading.Thread(target=_safe_train_task, args=(task_id, body), daemon=True).start()
            return self._send_json({"taskId": task_id})

        if path == "/api/v1/model/train-status":
            tid = query.get("taskId") or body.get("taskId")
            t = TRAIN_TASKS.get(tid or "")
            if t is None:
                return self._send_json({"error": "任务不存在"}, 404)
            return self._send_json(t)

        self._send_json({"error": f"未知接口 {path}"}, 404)


def _prune_train_tasks() -> None:
    """清理过期/超量的训练任务记录，避免全局 TRAIN_TASKS 无限增长."""
    now = time.time()
    # 卡死任务（status 1/2 超过 TTL）也要清理，否则并发配额会被永久占满
    stuck = [tid for tid, task in TRAIN_TASKS.items()
             if task.get("status") in (1, 2) and now - float(task.get("startTime") or now) > TRAIN_TASKS_TTL]
    for tid in stuck:
        TRAIN_TASKS[tid].update(status=4, progress=100, endTime=now,
                                error="训练超时（TTL），已自动取消")
    expired = [tid for tid, task in TRAIN_TASKS.items()
               if task.get("status") in (3, 4) and now - float(task.get("startTime") or now) > TRAIN_TASKS_TTL]
    for tid in expired:
        TRAIN_TASKS.pop(tid, None)
    if len(TRAIN_TASKS) > TRAIN_TASKS_MAX:
        finished = sorted((tid for tid, task in TRAIN_TASKS.items() if task.get("status") in (3, 4)),
                          key=lambda tid: TRAIN_TASKS[tid].get("startTime") or 0)
        for tid in finished[:len(TRAIN_TASKS) - TRAIN_TASKS_MAX]:
            TRAIN_TASKS.pop(tid, None)


def _train_extra_args(body: dict) -> list:
    """把 dataDir / subset 等必要参数透传给训练 CLI（此前被丢弃，导致只能跑合成数据）."""
    extra = []
    data_dir = body.get("dataDir") or body.get("data_dir")
    if data_dir:
        extra += ["--data-dir", str(data_dir)]
    subset = body.get("subset")
    if subset:
        extra += ["--subset", str(subset)]
    return extra


def _json_default(o):
    if isinstance(o, (np.integer,)):
        return int(o)
    if isinstance(o, (np.floating,)):
        return float(o)
    if isinstance(o, np.ndarray):
        return o.tolist()
    if isinstance(o, float) and (math.isnan(o) or math.isinf(o)):
        return None
    return str(o)


def _flatten_reliability(rep: dict, meta: Optional[dict] = None) -> dict:
    """把 :func:`phm.reliability.reliability_report` 的嵌套结果摊平为契约字段.

    该形状与 :func:`_reliability_for` 的设备路径**完全一致**，
    这样 Java 侧 `PhmAlgorithmClient.weibull(AlgoWeibullReqDTO)` 直接传
    ``{intervals, suspended}`` 时也能拿到同样的 ``beta/eta/mtbf/b10/curveX/curveY``。
    """
    out: dict = dict(meta or {})
    out.update({"mttr": rep.get("mttr"), "availability": rep.get("availability"),
                "laplace": rep.get("laplace"), "nhpp": rep.get("nhpp"),
                "conclusion": rep.get("conclusion"),
                "predictable": rep.get("predictable", False),
                "nFailures": rep.get("nFailures"), "nCensored": rep.get("nCensored")})
    w = rep.get("weibull")
    if w:
        beta, eta = float(w["beta"]), float(w["eta"])
        xs = np.linspace(0.01, max(eta * 2.5, 10.0), 80)
        out.update({"beta": beta, "eta": eta, "mtbf": w["mtbf"], "b10": w["b10"], "b50": w["b50"],
                    "ksStat": w["ks_stat"], "ksCritical": w["ks_critical"],
                    "betaAtBound": bool(w.get("beta_at_bound", False)),
                    "stage": w["stage"], "stageNote": w["stage_note"],
                    "curveX": [round(float(v), 2) for v in xs],
                    "curveY": [round(float(math.exp(-((v / eta) ** beta))), 5) for v in xs]})
    return out


def _parse_json_field(v: Any) -> Any:
    """请求里的 JSON 字段既可能是对象，也可能是字符串（Java 侧按 VARCHAR 存 JSON）。"""
    if isinstance(v, str):
        s = v.strip()
        if s.startswith("{") or s.startswith("["):
            try:
                return json.loads(s)
            except Exception:                          # noqa: BLE001
                return None
    return v


def _external_payload(body: dict) -> bool:
    """判断请求是否携带**外部真实数据**（而非仅 deviceId 的演示/内部调用）.

    只要带了 dimScores / features / series / rule / deviceCode 之一，就认为调用方
    （Java 的 `PhmAlgorithmClient`）自己已经算好了维度分或提供了原始序列，
    此时**绝不允许**回退到演示设备数据——否则会把仿真分数覆盖到真实设备上
    （本项目交叉审查中发现的集成缺陷，已按"只用请求数据 + 显式 partial"修正）。
    """
    return any(body.get(k) is not None for k in ("dimScores", "features", "series", "rule", "deviceCode"))


def build_rule_from_payload(snapshot: Optional[dict]) -> C.HealthRule:
    """由请求中的规则快照构造 :class:`phm.config.HealthRule`（字段缺失则用默认值）."""
    snap = snapshot if isinstance(snapshot, dict) else {}
    rule = C.HealthRule(
        rule_code=str(snap.get("ruleCode") or "request"),
        rule_name="请求携带的评分规则",
        method=str(snap.get("method") or "COMBINED_WEIGHT"),
        window_days=int(snap.get("windowDays") or 180),
        rul_threshold=float(snap.get("rulThreshold") or C.FAILURE_THRESHOLD_HI),
    )
    dw = _parse_json_field(snap.get("dimWeights"))
    if isinstance(dw, dict) and dw:
        merged = dict(C.DEFAULT_DIM_WEIGHTS)
        merged.update({k: float(v) for k, v in dw.items() if v is not None})
        rule.dim_weights = merged
    lt = _parse_json_field(snap.get("levelThresholds"))
    if isinstance(lt, dict) and lt:
        # {"1":[90,100],"2":[75,90],...} → [(90,1,"优"),(75,2,"良"),...]
        names = {1: "优", 2: "良", 3: "中", 4: "差", 5: "故障"}
        rows = []
        for k, v in lt.items():
            lvl = int(k)
            low = float(v[0]) if isinstance(v, (list, tuple)) and v else float(v)
            rows.append((low, lvl, names.get(lvl, str(lvl))))
        rows.sort(key=lambda r: -r[0])
        if rows:
            rule.level_thresholds = rows
    am = _parse_json_field(snap.get("ahpMatrix"))
    if isinstance(am, list) and am and isinstance(am[0], list):
        rule.ahp_matrix = am
    return rule


def evaluate_external_payload(body: dict) -> dict:
    """用**请求自带的数据**评估健康指数（纯函数，可单测；不读取任何演示状态）.

    入参优先级（多来源时后者不覆盖前者）：

    1. ``dimScores``：``{"run":88,"maint":79,...}`` —— 最直接，Java 侧若已算出维度分应传这个；
    2. ``features.dimScores`` / ``features.subScores``（``[{key,score}]``）—— 兼容
       ``AlgoHealthIndexReqDTO.features`` 直接塞入维度分；
    3. ``series``：``{t,x}`` → 仅能合法计算 ``perf`` 维度（单调性/趋势性/鲁棒性 + 退化幅度）。

    **权重**：优先用 ``rule.weights``（Java 已标定的权重快照），其次 ``rule.ahpMatrix`` 的 AHP 权重，
    否则用默认 AHP 权重；**不启用熵权**——熵权需要多台设备的样本矩阵，
    单台设备上计算熵权在数学上没有意义（这是与内部批量评估路径的关键区别）。

    返回体带 ``partial`` / ``missingDims`` / ``note``：调用方（Java 的 ``mergeAlgoResult``）
    只覆盖非空字段，因此未计算的维度不会污染调用方自己的结果。
    """
    body = body or {}
    snap = _parse_json_field(body.get("rule"))
    rule = build_rule_from_payload(snap if isinstance(snap, dict) else None)

    dim_scores: Dict[str, float] = {}
    ds = _parse_json_field(body.get("dimScores"))
    if isinstance(ds, dict):
        dim_scores.update({k: float(v) for k, v in ds.items()
                           if k in DIM_ORDER and v is not None})
    feats = _parse_json_field(body.get("features"))
    if isinstance(feats, dict):
        fd = _parse_json_field(feats.get("dimScores"))
        if isinstance(fd, dict):
            dim_scores.update({k: float(v) for k, v in fd.items()
                               if k in DIM_ORDER and v is not None})
        subs = feats.get("subScores")
        if isinstance(subs, list):
            for it in subs:
                if isinstance(it, dict) and it.get("key") in DIM_ORDER and it.get("score") is not None:
                    dim_scores.setdefault(str(it["key"]), float(it["score"]))
        # 兼容 Java 旧快照的扁平键：runScore/maintScore/faultScore/envScore/perfScore（R-28）
        for k in DIM_ORDER:
            v = feats.get(k + "Score")
            if v is not None and k not in dim_scores:
                try:
                    dim_scores[k] = float(v)
                except (TypeError, ValueError):
                    pass

    # ---- series → perf 维度（唯一能从原始序列合法推出的维度） ----
    series = _parse_json_field(body.get("series"))
    mon = tre = rob = None
    if isinstance(series, dict) and series.get("x"):
        x = np.asarray(series["x"], dtype=float)
        t = np.asarray(series.get("t") or range(x.size), dtype=float)
        if x.size >= 5 and t.size == x.size:
            evaluator = LowFreqHealthEvaluator(rule)
            dummy = DeviceEventData(device_id=int(body.get("deviceId") or 0), perf_series=(t, x))
            perf = evaluator._score_perf(dummy)          # noqa: SLF001（同模块内复用同一公式）
            if perf is not None:
                mon = float(monotonicity(x))
                tre = float(trendability(t, x))
                rob = float(robustness(t, x))
                if "perf" not in dim_scores:
                    dim_scores["perf"] = float(perf)

    missing = [k for k in DIM_ORDER if k not in dim_scores]
    if not dim_scores:
        return {"error": "请求未携带可用于评分的维度数据（dimScores / features.subScores / series 至少给一项）",
                "code": 1050000011, "partial": True, "missingDims": list(DIM_ORDER),
                "note": "算法服务拒绝在无数据时给出分数（不会用演示数据兜底）"}

    # ---- 权重：请求快照 > rule.dimWeights > AHP 判断矩阵 > 默认 AHP 权重 ----
    weights = None
    weight_src = "默认 AHP 权重"
    ws = _parse_json_field((snap or {}).get("weights")) if isinstance(snap, dict) else None
    if isinstance(ws, dict) and ws:
        weights = {k: float(v) for k, v in ws.items() if k in DIM_ORDER and v is not None}
        weight_src = "请求 rule.weights（Java 侧已标定）"
    if not weights and isinstance(snap, dict) and isinstance(
            _parse_json_field(snap.get("dimWeights")), dict):
        dw = _parse_json_field(snap.get("dimWeights"))
        weights = {k: float(v) for k, v in dw.items() if k in DIM_ORDER and v is not None}
        weight_src = "请求 rule.dimWeights"
    if not weights:
        if rule.ahp_matrix:
            aw = ahp_weights(rule.ahp_matrix)
            weights = dict(zip(DIM_ORDER, aw["weights"]))
            weight_src = f"AHP 判断矩阵（CR={aw['CR']:.4g}）"
        else:
            weights = dict(rule.dim_weights)
    wsum = sum(weights.get(k, 0.0) for k in dim_scores)
    if wsum <= 0:
        weights = {k: 1.0 / len(dim_scores) for k in dim_scores}
        wsum = 1.0
    w_used = {k: weights.get(k, 0.0) / wsum for k in dim_scores}
    hi = float(sum(w_used[k] * dim_scores[k] for k in dim_scores))
    level, level_name = hi_to_level(hi, rule.level_thresholds)
    if hi < rule.rul_threshold:
        stage = "CRITICAL"
    elif hi < 75.0 or (mon is not None and mon >= C.DEGRADING_MONOTONICITY):
        stage = "DEGRADING"
    else:
        stage = "NORMAL"

    sub_scores = [{"key": k, "name": DIM_NAMES[k],
                   "score": round(float(dim_scores.get(k)), 2) if k in dim_scores else None,
                   "weight": round(float(w_used.get(k, 0.0)), 4),
                   "detail": ("由请求携带" if k in dim_scores else "请求未提供该维度数据，未参与评分")}
                  for k in DIM_ORDER]
    factors = sorted(({"name": DIM_NAMES[k], "key": k,
                       "contribution": -round(w_used[k] * (100.0 - dim_scores[k]), 2),
                       "suggestion": LowFreqHealthEvaluator._suggestion(k, None, dim_scores[k])}  # noqa: SLF001
                      for k in dim_scores if w_used[k] * (100.0 - dim_scores[k]) > 0.5),
                     key=lambda f: f["contribution"])
    fuzzy = fuzzy_evaluate([dim_scores[k] for k in DIM_ORDER if k in dim_scores],
                           [w_used[k] for k in DIM_ORDER if k in dim_scores])
    return {
        "deviceInfo": {"deviceId": body.get("deviceId"), "deviceCode": body.get("deviceCode"),
                       "deviceName": body.get("deviceName"), "deviceModel": body.get("deviceModel"),
                       "deptName": body.get("deptName"),
                       "lifecycleStageName": body.get("lifecycleStageName"),
                       "category": body.get("category")},
        "hiScore": round(hi, 2), "healthLevel": level, "healthLevelName": level_name,
        "degradationStage": stage, "method": body.get("method") or rule.method,
        "modelVersion": "hi-combined-v1", "calcTime": time.strftime("%Y-%m-%d %H:%M:%S"),
        "subScores": sub_scores, "topFactors": factors[:3], "missingDims": missing,
        "monotonicity": None if mon is None else round(mon, 4),
        "trendability": None if tre is None else round(tre, 4),
        "robustness": None if rob is None else round(rob, 4),
        "fuzzy": fuzzy, "weights": {k: round(v, 4) for k, v in w_used.items()},
        "partial": bool(missing), "source": "request",
        "note": ("按请求携带数据计算；缺失维度=" + (",".join(missing) if missing else "无") +
                 "，权重来自" + weight_src +
                 "；单台设备不启用熵权（熵权需要多设备样本矩阵）"),
    }


def predict_rul_from_hi(body: dict) -> dict:
    """Python 线：用 **Java 计算的 HI/HS** 做监督学习 RUL 预测（纯函数）.

    入参（Java ``PhmAlgorithmClient.predictRul`` 实际发送的形状）::

        {"deviceId": 1,
         "hiSeries": {"t": [...], "hi": [...], "hs": [...], "unit": "DAY"},
         "thresholdHi": 60.0,
         "dimScores": {"run": 88, "maint": 79, "fault": 92, "env": 95, "perf": 70},
         "confidence": 0.9, "horizonDays": 365}

    约定
    ----
    - ``hi`` 为 0-100 的标准化健康指数，``hs`` 为 1-5 健康阶段，**均由 Java 计算**；
      本函数只校验、不重算（``hs`` 缺失时按与 Java 相同的阈值规则派生，并在响应里
      标注 ``hsSource=DERIVED`` 供审计）。
    - 不提供 ``hiSeries`` 的旧协议（仅 ``series`` + 退化量阈值）默认被拒绝，
      见 :data:`ALLOW_LEGACY_SERIES`——避免两侧 HI 口径漂移。
    - 模型未训练时抛 :class:`FileNotFoundError`，由路由层转成 503，绝不静默回退到
      统计模型（统计模型是 Java 那条线，不在本侧）。

    返回体与 ``AlgoRulRespDTO`` 对齐，并额外带 ``hiSource``/``hsSource``。
    """
    ser = _parse_json_field(body.get("hiSeries")) or {}
    if str(ser.get("unit") or "DAY").upper() != "DAY":
        raise ValueError("当前监督模型仅支持DAY，其他单位需显式转换并按对应尺度重训")
    hi = ser.get("hi") if ser.get("hi") is not None else ser.get("x")
    if hi is None:
        raise ValueError("hiSeries.hi 缺失：HI 必须由 Java 计算后传入")
    t = ser.get("t") or list(range(len(hi)))
    hs = ser.get("hs")
    dim_scores = _parse_json_field(body.get("dimScores"))
    if not isinstance(dim_scores, dict):
        feats = _parse_json_field(body.get("features"))
        if isinstance(feats, dict):
            dim_scores = _parse_json_field(feats.get("dimScores")) or feats.get("subScores")
    thr = float(body.get("thresholdHi") or C.FAILURE_THRESHOLD_HI)
    conf = float(body.get("confidence") or C.DEFAULT_CONFIDENCE)
    model = _supervised_model()
    if abs(float(model.threshold_hi) - thr) > 1e-6:
        raise ValueError(
            f"thresholdHi({thr}) 与监督模型训练阈值({model.threshold_hi}) 不一致："
            f"HI 阈值属于 Java 侧口径，改阈值后需重训 Python 模型")
    out = model.predict(t, hi, hs, dim_scores if isinstance(dim_scores, dict) else None, conf)
    hi_arr = np.asarray(hi, dtype=float).ravel()
    rul = float(out["rulValue"])
    horizon = float(body.get("horizonDays") or 365)
    out.update({
        "rulMedian": rul,
        "rulUnit": "DAY",
        "healthIndex": round(float(hi_arr[np.isfinite(hi_arr)][-1]), 2),
        "failureThreshold": thr,
        "degradationModel": "SUPERVISED",
        "confidence": conf,
        "source": "JAVA_HI",
        "hiSource": out["features"].get("hiSource"),
        "hsSource": out["features"].get("hsSource"),
        "suggestion": (("已触及/临近健康阈值 %.0f，建议立即安排检修" % thr) if rul < 1.0
                       else ("预计 %.0f 天后触及健康指数阈值 %.0f，建议在此之前安排检修/更换"
                             % (rul, thr)) if rul < horizon
                       else "剩余寿命充足，按常规周期巡检"),
    })
    return out


def predict_rul_from_payload(body: dict, default_threshold: Optional[float] = None) -> dict:
    """用**请求携带的退化序列**做 RUL 预测（纯函数；不读取演示状态）.

    与演示路径的区别（重要且必须诚实告知调用方）：外部请求只有**一条**轨迹，
    因此这里用 :class:`phm.models.wiener.WienerModel` 做单轨迹极大似然。
    而本项目在 `docs/01` §3.1 已证明：单轨迹的漂移估计方差约为 ``σ²/Λ``，
    漂移信噪比不足时结果不可靠。所以返回体里带 ``warning``，明确要求调用方
    要么提供总体先验（训练并发布模型），要么接受较宽的区间。

    ``threshold`` 必须显式给出，且与 ``series.x`` **同尺度**（首个观测会被归零处理）。
    """
    body = body or {}
    if isinstance(_parse_json_field(body.get("hiSeries")), dict):
        return predict_rul_from_hi(body)
    if not ALLOW_LEGACY_SERIES:
        raise ValueError(
            "双线模式已启用：HI 标准化与 HS 划分由 Java 计算，请传 hiSeries={t,hi,hs}；"
            "本接口不再接受仅 series 的旧协议（如需兼容临时设 PHM_ALLOW_LEGACY_SERIES=1）")
    series = _parse_json_field(body.get("series"))
    if not isinstance(series, dict) or not series.get("x"):
        raise ValueError("缺少 series（退化序列）")
    x = np.asarray(series["x"], dtype=float)
    if x.size < 10:
        raise ValueError("退化序列长度不足（<10），无法估计退化速率与 RUL 分布")
    t = np.asarray(series.get("t") or range(x.size), dtype=float)
    if t.size != x.size:
        t = np.arange(x.size, dtype=float)
    thr = body.get("threshold", default_threshold)
    if thr is None:
        raise ValueError("缺少 threshold：外部调用必须显式给出与 series.x 同尺度的失效阈值")
    thr = float(thr)
    conf = float(body.get("confidence") or C.DEFAULT_CONFIDENCE)
    # ---- 模型分派（诚实性修复）----
    # 请求哪个模型就必须执行哪个模型；不支持的模型直接拒绝，绝不静默换成 Wiener。
    req_model = str(body.get("degradationModel") or "").strip().upper()
    req_code = str(body.get("modelCode") or "").strip()
    _wiener_aliases = {"", "WIENER", "WIENER_NONLINEAR", "WIENER-NL", "WIENER_LINEAR"}
    if req_model and req_model not in _wiener_aliases:
        raise ValueError(
            f"不支持的 degradationModel={req_model}：外部序列接口当前只实现单轨迹 Wiener"
            f"（WIENER / WIENER_NONLINEAR / WIENER_LINEAR）。CNN/LSTM 等模型缺少可加载的"
            f"训练权重与服务端推理闭环，本接口拒绝静默回退；请改用演示路径，或先发布带权重的模型。")
    if req_code and not req_code.lower().startswith("wiener"):
        raise ValueError(
            f"modelCode={req_code} 与当前可执行的 Wiener 单轨迹实现不匹配；已拒绝请求（不做静默替换）。")
    threshold_mode = str(body.get("thresholdMode") or "delta").strip().lower()
    if threshold_mode not in ("delta", "absolute"):
        raise ValueError("thresholdMode 只支持 delta / absolute")
    if threshold_mode == "absolute":
        raw0 = float(x[0])
        if float(x[-1]) <= raw0:
            x = raw0 - x
            thr = raw0 - thr
        else:
            x = x - raw0
            thr = thr - raw0
    use_linear = (req_model == "WIENER_LINEAR")
    x0 = float(x[0])
    xs = x - x0                                  # Wiener 建模约定：X(0)=0
    thr_s = thr - x0
    # P0 修复：旧实现用 MLE，锯齿噪声下 μ≤0 会把所有分位置 0；
    # 这里改用鲁棒估计：MLE 有效则优先，失效用中值平滑/Theil–Sen，
    # μ≤0 时返回封顶 RUL + 宽区间，绝不把"没估出正漂移"当成"已失效"。
    from phm.robust_rul import robust_rul
    rr = robust_rul(t, xs, thr_s, confidence=conf, allow_nonlinear=not use_linear)
    return {
        "rulValue": rr["rulMedian"], "rulMedian": rr["rulMedian"],
        "rulLower": rr["rulLower"], "rulUpper": rr["rulUpper"],
        "percentiles": {"p05": rr["rulLower"], "p25": rr["rulLower"],
                        "p50": rr["rulMedian"], "p75": rr["rulUpper"], "p95": rr["rulUpper"]},
        "confidence": conf, "rulUnit": series.get("unit") or "DAY",
        "failureThreshold": round(thr, 4),
        "degradationModel": "WIENER_ROBUST",
        "modelCode": "wiener-robust-v1", "modelVersion": "v2",
        "requestedModel": req_model or None, "requestedModelCode": req_code or None,
        "params": {**rr.get("params", {}), "x0": round(x0, 6)},
        "source": "request", "partial": False, "inferenceReady": True,
        "thresholdMode": threshold_mode, "nObs": int(x.size),
        "warning": ("按单条轨迹拟合（无总体先验），漂移估计方差约 σ²/Λ；"
                    + str(rr.get("warning") or "")),
        "note": (f"鲁棒单轨迹估计（{x.size} 点）：MLE 有效则保留，失效时中值平滑 + "
                 f"稳健斜率 + 趋势值；首值归零，阈值按 x0={x0:.4f} 平移。"),
    }


def _model_records() -> List[dict]:
    """扫描 artifacts/ 下已完成的训练结果，形成模型清单（供前端展示真实指标）."""
    records = []
    seen = set()
    for mp in sorted(C.ARTIFACT_DIR.glob("*/metrics.json")):
        try:
            data = json.loads(mp.read_text(encoding="utf-8"))
        except Exception:
            continue
        for name, m in (data.get("metrics") or {}).items():
            key = (name, data.get("dataset"))
            if key in seen:
                continue
            seen.add(key)
            run_dir = mp.parent
            weight_files = sorted(
                [q.name for q in run_dir.rglob("*")
                 if q.suffix.lower() in (".npz", ".pt", ".pth", ".joblib", ".pkl")]
            ) if run_dir.exists() else []
            _published = len(weight_files) > 0
            records.append({
                "modelCode": f"{name}-{data.get('dataset')}-v1",
                "modelName": {"mean": "均值基线（朴素）", "wiener": "随机效应 Wiener + 首达时间",
                              "wiener+conformal": "Wiener + 共形校准区间",
                              "pf": "粒子滤波 (SIR)", "similarity": "相似度匹配 (DTW/欧氏)",
                              "cnn": "1D-CNN (Li 2018 风格)", "lstm": "LSTM",
                              "cnn_lstm": "CNN-LSTM 混合"}.get(name, name),
                "algorithmType": name.upper().replace("+", "_"),
                "deviceCategory": "涡扇发动机" if data.get("dataset") == "cmapss" else "仿真基准",
                "datasetCode": data.get("subset") or data.get("dataset", "").upper(),
                "version": "v1",
                "status": 4 if _published else 3,
                "statusName": ("已发布（含可加载权重）" if _published
                               else "指标已验证 · 未发布权重（仅成绩单，不可在线推理）"),
                "weightFiles": weight_files,
                "inferenceReady": _published,
                "rmse": m.get("rmse"), "mae": m.get("mae"), "score": m.get("score"),
                "picp": m.get("picp"), "mpiw": m.get("mpiw"),
                "runId": data.get("runId"),
                "nTrain": data.get("nTrain"), "nTest": data.get("nTest"),
                "clip": data.get("clip"),
                "timestamp": data.get("timestamp"),
            })
    # ---- 双线 RUL 的 Python 监督学习模型（权重已落盘 → 可在线推理）----
    meta_p = SUPERVISED_DIR / "meta.json"
    model_p = SUPERVISED_DIR / "model.json"
    if meta_p.exists() and model_p.exists():
        try:
            sm = json.loads(meta_p.read_text(encoding="utf-8"))
            sel = sm.get("selected")
            scores = (sm.get("metrics") or {}).get(sel, {})
            records.append({
                "modelCode": sm.get("modelName", "hi-sup-v1"),
                "modelName": f"监督学习 HI→RUL（{sel}）",
                "algorithmType": "SUPERVISED_" + str(sel).upper(),
                "deviceCategory": "低频设备（HI 序列）",
                "datasetCode": "HI-FRAME",
                "version": sm.get("featureVersion", "v1"),
                "status": 4,
                "statusName": "已发布（含可加载权重）",
                "weightFiles": ["model.json", "meta.json"],
                "inferenceReady": True,
                "rmse": scores.get("testRmse"), "mae": scores.get("testMae"),
                "score": None, "picp": (sm.get("interval") or {}).get("covered"),
                "mpiw": None,
                "runId": SUPERVISED_DIR.name,
                "nTrain": (sm.get("units") or {}).get("fit"),
                "nTest": (sm.get("units") or {}).get("test"),
                "clip": None,
                "timestamp": sm.get("trainedAt"),
            })
        except Exception:                             # noqa: BLE001
            pass
    return records


def _safe_train_task(task_id: str, body: dict) -> None:
    """训练线程兜底：任何异常/BaseException 都必须把任务状态落为失败，不能永久停在 1/2."""
    try:
        _run_train_task(task_id, body)
    except BaseException as exc:                      # noqa: BLE001 - 线程顶层必须兜底
        task = TRAIN_TASKS.get(task_id)
        if task is not None:
            task.update(status=4, progress=100, endTime=time.time(),
                        error=f"{type(exc).__name__}: {exc}",
                        log=str(task.get("log", "")) + f"\n[FATAL] {type(exc).__name__}: {exc}\n")
        traceback.print_exc()


def _run_train_task(task_id: str, body: dict) -> None:
    """在线训练任务：直接调用 phm.train.main（不启子进程，规避沙箱管道限制）."""
    task = TRAIN_TASKS[task_id]
    task.update(status=2, progress=5, log=task["log"] + "开始训练...\n")
    args = ["--dataset", body.get("dataset", "synthetic"),
            "--n-train", str(body.get("nTrain", 60)),
            "--n-test", str(body.get("nTest", 40)),
            "--model", body.get("model", "wiener,pf"),
            "--epochs", str(body.get("epochs", 10)),
            "--out", f"artifacts/task-{task_id}"]
    if body.get("model", "").find("cnn") >= 0 or body.get("model", "").find("lstm") >= 0:
        args += ["--window", str(body.get("window", 30))]
    try:
        import io
        import contextlib
        from phm import train as train_mod
        task.update(progress=20, log=task["log"] + f"参数: {' '.join(args)}\n")
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            code = train_mod.main(args)
        task.update(status=3 if code == 0 else 4, progress=100,
                    log=task["log"] + buf.getvalue())
        mp = C.ARTIFACT_DIR / f"task-{task_id}" / "metrics.json"
        if mp.exists():
            data = json.loads(mp.read_text(encoding="utf-8"))
            best = min((m for m in data["metrics"].values() if m.get("rmse")),
                       key=lambda m: m["rmse"], default={})
            task["metrics"] = {k: best.get(k) for k in ("rmse", "mae", "score", "picp", "mpiw")}
            task["runId"] = data.get("runId")
    except Exception as exc:                          # noqa: BLE001
        task.update(status=4, progress=100,
                    log=task["log"] + f"训练失败: {exc}\n{traceback.format_exc()}")



def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(description="PHM 算法推理服务")
    ap.add_argument("--host", default=C.SERVE_HOST)
    ap.add_argument("--port", type=int, default=C.SERVE_PORT)
    args = ap.parse_args(argv)
    srv = ThreadingHTTPServer((args.host, args.port), Handler)
    print(f"PHM 算法服务与企业看板: http://{args.host}:{args.port}/")
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        print("\n已停止")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

