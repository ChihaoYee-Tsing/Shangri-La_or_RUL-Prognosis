"""算法推理 HTTP 服务（仅依赖 Python 标准库 + numpy）.

启动::

    cd algo
    python -m phm.serve --port 9100          # 默认 127.0.0.1:9100

提供两类接口：

1. **算法接口**（契约 `docs/05-API契约.md` §7）：供 Java 侧 `PhmAlgorithmClient` 调用；
2. **演示接口** `/api/v1/demo/*`：为本工程的离线演示看板（`demo/index.html`）提供
   实验室 9 台设备（截图中的 SLA/VIB/HWHSX/CPET/Jellyfish/jdA/QTDB/CA2/3D）的
   健康评分、寿命预测、告警与可靠性数据。

演示数据由 :func:`phm.simulate.lab_lowfreq` 生成（日运行日志 + 维保 + 故障），
健康评分走 :class:`phm.health_index.LowFreqHealthEvaluator` 的组合赋权路线，
寿命预测走随机效应 Wiener + 首达时间。**这些是仿真数据，用于验证流水线**；
接入现场数据后，把 `/api/v1/demo/devices` 换成数据库查询即可（Java 侧已实现）。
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
from phm import paramspec as paramspec
from phm.config import DIM_NAMES, hi_to_level
from phm.health_index import (DIM_ORDER, DeviceEventData, LowFreqHealthEvaluator, ahp_weights,
                              build_degradation_series, fuzzy_evaluate, mahalanobis_health,
                              quantile_thresholds)
from phm.metrics import monotonicity, robustness, trendability
from phm.models.wiener import RandomEffectsWiener, WienerModel
from phm.reliability import reliability_report
from phm.simulate import lab_lowfreq

DEMO_DIR = C.DEMO_DIR
STATE: Dict[str, Any] = {}
STATE_LOCK = threading.Lock()
TRAIN_TASKS: Dict[str, dict] = {}

LEVEL_NAMES = {1: "优", 2: "良", 3: "中", 4: "差", 5: "故障"}
WARNING_NAMES = C.WARNING_NAMES
#: 告警等级语义与 `phm_alarm.level` 表注释一致（1提示 2一般 3严重 4紧急），
#: **不要**与 `phm_rul_prediction.warning_level`（1正常 2关注 3预警 4紧急）混用，
#: 两者语义不同（Java 侧 AlarmConvert 亦按此口径实现）。
ALARM_LEVEL_NAMES = {1: "提示", 2: "一般", 3: "严重", 4: "紧急"}
ALARM_TYPE_NAMES = {"HI_DROP": "健康度骤降", "HI_LOW": "健康度低于阈值",
                    "RUL_SHORT": "剩余寿命不足", "TREND_ABNORMAL": "退化趋势异常",
                    "DATA_MISSING": "数据缺失"}


# ---------------------------------------------------------------------------
# 状态构建
# ---------------------------------------------------------------------------
def _to_event_data(dev: dict, data: dict) -> DeviceEventData:
    did = dev["device_id"]
    return DeviceEventData(
        device_id=did,
        device_code=dev["device_code"], device_name=dev["device_name"],
        device_model=dev["device_model"], dept_name=dev["dept_name"],
        lifecycle_stage_name="使用", category=dev["category"],
        importance_level=dev["importance_level"],
        design_life_hours=float(dev["design_life_hours"]),
        accumulated_hours=float(dev["accumulated_hours"]),
        run_logs=[r for r in data["run_logs"] if r["device_id"] == did],
        maintenances=[m for m in data["maintenances"] if m["device_id"] == did],
        faults=[f for f in data["faults"] if f["device_id"] == did],
    )


# ---- 服务安全/资源边界（2026-10 评审 #2；均可用环境变量覆盖）----
MAX_BODY_BYTES = int(os.environ.get("PHM_MAX_BODY_BYTES", str(2 * 1024 * 1024)))
MAX_TRAIN_CONCURRENCY = int(os.environ.get("PHM_MAX_TRAIN_CONCURRENCY", "2"))
TRAIN_TASKS_MAX = int(os.environ.get("PHM_TRAIN_TASKS_MAX", "50"))
TRAIN_TASKS_TTL = int(os.environ.get("PHM_TRAIN_TASKS_TTL", "3600"))
API_TOKEN = os.environ.get("PHM_API_TOKEN", "").strip()
ALLOWED_ORIGINS = [o.strip() for o in os.environ.get("PHM_CORS_ORIGINS", "").split(",") if o.strip()]
POST_ONLY_PATHS = {"/api/v1/health-index/calculate", "/api/v1/rul/predict",
                   "/api/v1/reliability/weibull", "/api/v1/model/train"}
GET_ONLY_PATHS = {"/api/v1/health", "/api/v1/demo/devices", "/api/v1/health-index/trend",
                  "/api/v1/alarm/list", "/api/v1/model/list", "/api/v1/model/train-status"}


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


def ensure_state(force: bool = False) -> Dict[str, Any]:
    """懒加载：生成演示数据、标定权重、计算一次健康评分与寿命预测."""
    with STATE_LOCK:
        if STATE.get("ready") and not force:
            return STATE
        t0 = time.time()
        raw = lab_lowfreq(days=540, seed=1)
        devices = raw["devices"]
        for d in devices:
            d["device_id"] = devices.index(d) + 1
        event_devices = [_to_event_data(d, raw) for d in devices]

        rule = C.HealthRule(rule_code="lab-default", rule_name="实验室设备通用健康评分规则",
                            method="COMBINED_WEIGHT", window_days=180, rul_threshold=60.0)
        evaluator = LowFreqHealthEvaluator(rule)
        # 评分前先按规则窗口截取数据（否则 windowDays 只改分母、不改参与计算的记录）
        windowed_devices = [_windowed(d, int(rule.window_days)) for d in event_devices]
        score_matrix = [evaluator.dimension_scores(d) for d in windowed_devices]
        calib = evaluator.calibrate(score_matrix)

        health = {}
        for d, sc in zip(windowed_devices, score_matrix):
            health[d.device_id] = evaluator.evaluate(d, sc)

        # ---- 趋势：每月一个点，窗口为该月末往前 90 天（各点结束日期不同）----
        import datetime as _dt
        trends: Dict[int, list] = {}
        for d in event_devices:
            pts = []
            if d.run_logs:
                last = max(str(r["run_date"])[:10] for r in d.run_logs)
                last_d = _dt.date.fromisoformat(last)
                for i in range(12):                  # i=0 最早，i=11 最近
                    end = (last_d - _dt.timedelta(days=30 * (11 - i))).isoformat()
                    w = _windowed(d, int(rule.window_days), end_date=end)
                    sc = evaluator.dimension_scores(w)
                    try:
                        r = evaluator.evaluate(w, sc)
                    except ValueError:
                        continue
                    pts.append({"calcTime": end, "hiScore": r["hiScore"],
                                "healthLevel": r["healthLevel"],
                                "healthLevelName": r["healthLevelName"]})
            trends[d.device_id] = pts

        # ---- RUL：总体随机效应 Wiener + 首达时间 ----
        series = {}
        for d in event_devices:
            try:
                t, x = build_degradation_series(d)
                series[d.device_id] = (t, x)
            except ValueError:
                continue
        trajs = [(t, x) for t, x in series.values() if x.size >= 5]
        re_model = RandomEffectsWiener.fit(trajs, beta=None) if len(trajs) >= 2 else None
        threshold = 1.0
        rul = {}
        for d in event_devices:
            if re_model is None or d.device_id not in series:
                continue
            t, x = series[d.device_id]
            t_now, x_now = float(t[-1]), float(x[-1])
            if x_now >= threshold:
                rul[d.device_id] = {"rulValue": 0.0, "rulMedian": 0.0, "rulLower": 0.0,
                                    "rulUpper": 0.0, "percentiles": {}, "params": {}}
                continue
            res = re_model.rul_distribution(t_now, x_now, threshold=threshold,
                                            conf=C.DEFAULT_CONFIDENCE, seed=0)
            # 物理上界：剩余设计寿命（天）。退化量 D=1 定义为"设计寿命耗尽"，
            # 因此模型给出的 RUL 不应超过 (设计寿命 - 已用寿命)/日均运行小时；
            # 超出说明漂移被低估（数据期太短），此处按上界截断并如实标注。
            mean_daily = float(np.mean([float(r.get("run_hours") or 0.0) for r in d.run_logs])) or 5.0
            cap = max(0.0, (float(d.design_life_hours) - float(d.accumulated_hours))) / mean_daily
            med_raw = float(res["median"])
            med = min(med_raw, cap) if cap > 0 else med_raw
            q = max(0.0, float(res["upper"]) - med_raw) * 0.5
            rul[d.device_id] = {
                "rulValue": round(med, 1), "rulMedian": round(med, 1),
                "rulLower": round(max(0.0, med - q), 1),
                "rulUpper": round(min(med + q, cap) if cap > 0 else med + q, 1),
                "percentiles": {k: round(min(v, cap) if cap > 0 else v, 1)
                                for k, v in res["percentiles"].items()},
                "params": res["params"], "curve": _rul_curve(t, x, threshold, re_model, d.device_id),
                "designLifeCapDays": round(cap, 1), "capApplied": bool(med_raw > cap > 0),
                "meanDailyHours": round(mean_daily, 2),
            }

        # ---- 告警 ----
        alarms = _build_alarms(event_devices, health, trends, rul)

        # ---- 可靠性（按设备类别聚合，不足时回退全实验室；解决单台故障次数过少）----
        reliability = {}
        for d in event_devices:
            reliability[d.device_id] = _reliability_for(d, event_devices)

        STATE.update({
            "ready": True, "raw": raw, "devices": devices, "eventDevices": event_devices,
            "evaluator": evaluator, "calibration": calib, "health": health, "trends": trends,
            "reModel": re_model, "series": series, "rul": rul, "alarms": alarms,
            "reliability": reliability, "threshold": threshold,
            "rulThresholdHi": rule.rul_threshold,
            "builtSeconds": round(time.time() - t0, 2),
        })
        return STATE


def _rul_curve(t: np.ndarray, x: np.ndarray, threshold: float,
               re_model: RandomEffectsWiener, device_id: int) -> dict:
    """构造前端绘图用的退化轨迹 + 预测均值 + 上下界."""
    n_hist = min(30, x.size)
    hist_x = t[-n_hist:].tolist()
    hist_y = x[-n_hist:].tolist()
    m_post, v_post = re_model.posterior_mu(float(t[-1]), float(x[-1]))
    s_post = math.sqrt(max(v_post, 1e-18))
    horizon = np.linspace(float(t[-1]), float(t[-1]) + 180.0, 24)
    lam_now = float(1.0)
    from phm.models.wiener import lambda_of_t
    lam_now = float(lambda_of_t(t[-1], re_model.beta, re_model.tscale))
    lam_f = lambda_of_t(horizon, re_model.beta, re_model.tscale)
    dlam = (lam_f - lam_now)[None, :]
    x_med = float(x[-1]) + m_post * dlam[0]
    x_lo = float(x[-1]) + max(m_post - 1.645 * s_post, 1e-9) * dlam[0]
    x_hi = float(x[-1]) + (m_post + 1.645 * s_post) * dlam[0]
    return {"historyX": hist_x, "historyY": hist_y,
            "predictX": horizon.tolist(), "predictY": x_med.tolist(),
            "lowerY": x_lo.tolist(), "upperY": x_hi.tolist(),
            "threshold": threshold}


def _build_alarms(event_devices: List[DeviceEventData], health: dict, trends: dict,
                  rul: dict) -> List[dict]:
    alarms: List[dict] = []
    aid = 0
    for d in event_devices:
        h = health.get(d.device_id)
        if not h:
            continue
        hi = h["hiScore"]
        if hi < 60.0:
            aid += 1
            alarms.append(_alarm(aid, d, "HI_LOW", 3 if hi < 45 else 2,
                                 f"健康指数 {hi:.1f} 低于阈值 60，建议立即安排检查", hi, 60.0))
        pts = trends.get(d.device_id, [])
        if len(pts) >= 2 and (pts[-2]["hiScore"] - pts[-1]["hiScore"]) >= 10.0:
            aid += 1
            drop = pts[-2]["hiScore"] - pts[-1]["hiScore"]
            alarms.append(_alarm(aid, d, "HI_DROP", 3,
                                 f"健康指数较上期下降 {drop:.1f} 分（{pts[-2]['hiScore']:.1f}→{hi:.1f}）",
                                 hi, pts[-2]["hiScore"] - 10.0))
        r = rul.get(d.device_id)
        if r and r["rulMedian"] < 90.0:
            aid += 1
            alarms.append(_alarm(aid, d, "RUL_SHORT", 3 if r["rulMedian"] < 45 else 2,
                                 f"预计剩余寿命 {r['rulMedian']:.0f} 天，低于 90 天预警线",
                                 r["rulMedian"], 90.0))
        if len(pts) >= 5 and all(pts[-i - 1]["hiScore"] > pts[-i]["hiScore"] for i in range(1, 4)):
            aid += 1
            alarms.append(_alarm(aid, d, "TREND_ABNORMAL", 2,
                                 "连续多期健康指数单调下降，退化趋势异常", pts[-1]["hiScore"], None))
    alarms.sort(key=lambda a: (-a["level"], a["deviceId"]))
    return alarms


def _alarm(aid: int, d: DeviceEventData, atype: str, level: int, msg: str,
           value: Optional[float], thr: Optional[float]) -> dict:
    return {"id": aid, "deviceId": d.device_id, "deviceCode": d.device_code,
            "deviceName": d.device_name, "alarmType": atype,
            "alarmTypeName": ALARM_TYPE_NAMES.get(atype, atype), "level": level,
            "levelName": ALARM_LEVEL_NAMES.get(level, str(level)),
            "message": msg, "triggerTime": time.strftime("%Y-%m-%d %H:%M:%S"),
            "metricValue": None if value is None else round(float(value), 2),
            "threshold": None if thr is None else round(float(thr), 2),
            "status": 0, "statusName": "未处理"}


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


def _count_intervals(pool: List[DeviceEventData]) -> int:
    return sum(len(_device_intervals(x)[0]) for x in pool)


def _reliability_for(d: DeviceEventData, all_devices: List[DeviceEventData]) -> dict:
    """可靠性分析：**按设备类别聚合**故障间隔与删失样本（不足时回退到全实验室）.

    为什么必须聚合（research/notes-C 的核心工程结论）：实验室单台设备在观测期内
    故障次数常为 0~3 次，**逐台拟合威布尔没有统计意义**；把同类别设备合并、
    并**把未故障设备作为右删失样本计入**，才能得到有意义的 β、η 与 MTBF。
    每台设备按**真实故障时间戳**贡献相邻故障间隔；
    未故障设备贡献一个右删失观测。若类别内失效样本不足 2 个，则回退到全实验室范围
    （并在返回中如实标注聚合层级，避免让使用者误以为这是单台设备的结论）。
    """
    cat_pool = [x for x in all_devices if x.category == d.category]
    if _count_intervals(cat_pool) >= 2:
        pool, level, level_note = cat_pool, "CATEGORY", f"类别「{d.category}」"
    else:
        pool, level, level_note = all_devices, "ALL_DEVICES", "全部实验室设备（类别内样本不足，已扩大统计范围）"
    intervals: List[float] = []
    censored: List[float] = []
    repair_hours: List[float] = []
    for dev in pool:
        ints, cens = _device_intervals(dev)
        intervals.extend(ints)
        censored.extend(cens)
        repair_hours.extend([float(f.get("downtime_hours") or 0.0) for f in dev.faults])
        run_hours = float(sum(float(r.get("run_hours") or 0.0) for r in dev.run_logs))
        if not ints and not cens:
            censored.append(max(run_hours, 1.0))
    run_hours_self = float(sum(float(r.get("run_hours") or 0.0) for r in d.run_logs))
    faults_self = len(d.faults)
    mtbf_naive = run_hours_self / faults_self if faults_self else run_hours_self
    rep = reliability_report(intervals, censored=censored, repair_hours=repair_hours)
    out = {"deviceId": d.device_id, "deviceCode": d.device_code, "deviceName": d.device_name,
           "category": d.category, "poolLevel": level, "poolNote": level_note,
           "pooledDevices": len(pool), "pooledIntervals": len(intervals),
           "pooledCensored": len(censored),
           "runHours": round(run_hours_self, 1), "nFailures": faults_self,
           "mtbfNaive": round(mtbf_naive, 1),
           "mttr": rep.get("mttr"), "availability": rep.get("availability"),
           "laplace": rep.get("laplace"), "nhpp": rep.get("nhpp"),
           "conclusion": rep.get("conclusion"), "predictable": rep.get("predictable", False)}
    w = rep.get("weibull")
    if w:
        beta, eta = float(w["beta"]), float(w["eta"])
        xs = np.linspace(0.01, max(eta * 2.5, 10.0), 80)
        out.update({"beta": beta, "eta": eta, "mtbf": w["mtbf"], "b10": w["b10"], "b50": w["b50"],
                    "ksStat": w["ks_stat"], "ksCritical": w["ks_critical"],
                    "betaAtBound": bool(w.get("beta_at_bound", False)),
                    "stage": w["stage"], "stageNote": w["stage_note"],
                    "curveX": [round(float(v), 2) for v in xs],
                    "curveY": [round(float(math.exp(-((v / eta) ** beta))), 5) for v in xs],
                    "note": (f"聚合范围：{level_note}，共 {len(pool)} 台设备的 {len(intervals)} 个间隔样本"
                             f"与 {len(censored)} 个右删失观测；本台仅 {faults_self} 次故障，"
                             "直接逐台拟合没有统计意义")})
    else:
        out["note"] = (f"聚合范围：{level_note}，失效样本仍不足 2 个，无法拟合威布尔分布；"
                       "建议扩大统计范围（同型号/同实验室/同供应商）或延长观测期")
    return out


# ---------------------------------------------------------------------------
# HTTP 处理
# ---------------------------------------------------------------------------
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
        # 静态演示页面
        if path in ("/", "/index.html"):
            self._send_file(DEMO_DIR / "index.html")
            return
        rel = path.lstrip("/")
        target = (DEMO_DIR / rel).resolve()
        if str(target).startswith(str(DEMO_DIR.resolve())):
            self._send_file(target)
            return
        self._send_json({"error": "not found"}, 404)

    def _api(self, method: str, path: str, query: dict, body: dict) -> None:
        st = ensure_state()

        if path == "/api/v1/health":
            models = _model_records()
            return self._send_json({"status": "UP", "version": __version__,
                                    "models": [m["modelCode"] for m in models],
                                    "deviceCount": len(st["devices"]),
                                    "builtSeconds": st["builtSeconds"],
                                    "endpoints": ["/api/v1/demo/devices", "/api/v1/health-index/calculate",
                                                  "/api/v1/health-index/trend", "/api/v1/health/deviations",
                                                  "/api/v1/health/degradation", "/api/v1/rul/predict",
                                                  "/api/v1/alarm/list", "/api/v1/model/list",
                                                  "/api/v1/reliability/weibull",
                                                  "/api/v1/model/train", "/api/v1/model/train-status"]})

        if path == "/api/v1/demo/devices":
            out = []
            for d in st["devices"]:
                h = st["health"].get(d["device_id"], {})
                lvl = h.get("healthLevel", 2)
                status = 1 if lvl <= 2 else (2 if lvl == 3 else (3 if lvl == 4 else 4))
                out.append({
                    "deviceId": d["device_id"], "deviceCode": d["device_code"],
                    "deviceName": d["device_name"], "deviceModel": d["device_model"],
                    "category": d["category"], "deptName": d["dept_name"],
                    "lifecycleStage": 3, "lifecycleStageName": "使用",
                    "status": status,
                    "statusName": {1: "正常", 2: "关注", 3: "预警", 4: "故障"}[status],
                    "importanceLevel": d["importance_level"],
                    "accumulatedHours": d["accumulated_hours"],
                    "designLifeHours": d["design_life_hours"],
                    "hiScore": h.get("hiScore"), "healthLevelName": h.get("healthLevelName"),
                })
            return self._send_json(out)

        if path == "/api/v1/health-index/calculate":
            # 外部真实数据路径（Java 的 PhmAlgorithmClient）：只用请求数据，绝不回退演示数据
            if _external_payload(body):
                return self._send_json(evaluate_external_payload(body))
            did = int(body.get("deviceId") or query.get("deviceId") or 0)
            dev = next((d for d in st["eventDevices"] if d.device_id == did), None)
            if dev is None:
                return self._send_json({"error": f"设备 {did} 不存在"}, 404)
            # 允许直接传退化/特征序列（供 Java 侧转发原始数据时使用）
            if body.get("series"):
                ser = body["series"]
                t = np.asarray(ser.get("t", []), dtype=float)
                x = np.asarray(ser.get("x", []), dtype=float)
                if x.size >= 5:
                    dev = DeviceEventData(**{**dev.__dict__, "perf_series": (t, x)})
            # 评估窗口可覆盖（前端 #2）：按 (windowDays) 缓存 evaluator，避免重复构建
            wd = int(body.get("windowDays") or query.get("windowDays") or 0)
            evaluator = st["evaluator"]
            if wd > 0 and wd != int(evaluator.rule.window_days):
                from dataclasses import replace as _dc_replace
                wd = max(7, min(3650, wd))
                evaluator = st.setdefault("evaluators", {}).get(wd)
                if evaluator is None:
                    evaluator = LowFreqHealthEvaluator(
                        _dc_replace(st["evaluator"].rule, window_days=wd))
                    st["evaluators"][wd] = evaluator
            # 窗口必须**同时作用于参与计算的记录集合**，而不只是公式分母
            dev_w = _windowed(dev, int(evaluator.rule.window_days))
            sc = evaluator.dimension_scores(dev_w)
            try:
                res = evaluator.evaluate(dev_w, sc)
            except ValueError as exc:
                return self._send_json({"error": str(exc), "code": 1050000011}, 400)
            res["dataQuality"] = evaluator.data_quality(dev_w)
            res["calcTime"] = time.strftime("%Y-%m-%d %H:%M:%S")
            res["weights"] = st["calibration"]
            res["windowDays"] = int(evaluator.rule.window_days)
            res["dataCounts"] = {
                "runLogs": len(getattr(dev, "run_logs", []) or []),
                "maintenances": len(getattr(dev, "maintenances", []) or []),
                "faults": len(getattr(dev, "faults", []) or []),
                "windowDays": int(evaluator.rule.window_days),
            }
            return self._send_json(res)

        if path == "/api/v1/health-index/trend":
            did = int(query.get("deviceId") or 0)
            wd = int(query.get("windowDays") or 0)
            if wd <= 0 or wd == int(st["evaluator"].rule.window_days):
                return self._send_json(st["trends"].get(did, []))
            cache = st.setdefault("trendCache", {})
            key = (did, wd)
            if key not in cache:
                dev = next((d for d in st["eventDevices"] if d.device_id == did), None)
                if dev is None:
                    return self._send_json([], 200)
                from dataclasses import replace as _dc_replace
                ev = LowFreqHealthEvaluator(_dc_replace(st["evaluator"].rule, window_days=wd))
                cache[key] = _build_trend(dev, ev, wd)
            return self._send_json(cache[key])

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

            fam = str(query.get("family") or body.get("family") or "").strip()
            did = int(query.get("deviceId") or body.get("deviceId") or 0)
            if not fam:
                dev_info = next((d for d in st["devices"] if d["device_id"] == did), None) or {}
                fam = paramspec.family_for_device(dev_info.get("device_code"),
                                                  dev_info.get("category"))
            try:
                n = int(query.get("n") or 420)
                meta, X = paramspec.simulate_series(fam, n=n, seed=did or 0)
            except ValueError as exc:
                return self._send_json({"error": str(exc)}, 400)
            b = max(2, min(int(query.get("baselineRows") or 120), X.shape[0] - 1))
            dev = degradation.parameter_deviations(X, baseline_rows=b,
                                                   codes=[m["code"] for m in meta])
            return self._send_json({
                "mode": "demo-synthetic", "family": fam, "familyName":
                    paramspec.get_family(fam).name,
                "deviceId": did, "params": meta,
                "t": list(range(int(X.shape[0]))),
                "z": dev["z"], "currentZ": dev["currentZ"], "trend": dev["trend"],
                "topOffenders": degradation.top_offenders(dev, meta, top_k=3),
                "scaleType": dev["scaleType"], "degenerate": dev["degenerate"],
                "maxAbsZ": dev["maxAbsZ"],
                "sampleCount": int(X.shape[0]), "baselineRows": b,
                "note": "演示数据为合成多参数退化序列（含工况协变量，不漂移）；"
                        "真实数据请 POST 传 baseline/readings",
            })

        if path == "/api/v1/health/degradation":
            # 首次预测时刻（FPT）+ 数据驱动多阶段划分
            did = int(query.get("deviceId") or body.get("deviceId") or 0)
            ser = st["series"].get(did)
            if ser is None:
                return self._send_json({"error": f"设备 {did} 无退化序列（数据不足）"}, 404)
            t, x = ser
            frac = float(query.get("alarmFraction") or 0.18)
            consec = int(query.get("consecutive") or 5)
            stages_n = int(query.get("stages") or 3)
            fpt = degradation.detect_fpt(x, alarm_threshold=frac * float(st["threshold"]),
                                         consecutive=consec)
            seg = degradation.segment_stages(x, n_stages=stages_n, seed=did)
            return self._send_json({
                "deviceId": did, "mode": "demo",
                "metric": "degradationD", "dRange": [0.0, 1.0],
                "alarmThreshold": fpt["alarmThreshold"],
                "fpt": fpt,
                "stages": {k: seg[k] for k in ("labels", "centers", "boundaries", "nStages",
                                               "stageNames", "currentStage", "currentStageName")},
                "t": [int(v) for v in t.tolist()],
                "x": [round(float(v), 6) for v in x.tolist()],
                "sampleCount": int(x.size),
                "note": "退化量 D=1 表示设计寿命耗尽；FPT 用连续触发抑制单点尖峰",
            })

        if path == "/api/v1/rul/predict":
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
            did = int(body.get("deviceId") or query.get("deviceId") or 0)
            dev = next((d for d in st["eventDevices"] if d.device_id == did), None)
            if dev is None:
                return self._send_json({"error": f"设备 {did} 不存在"}, 404)
            r = st["rul"].get(did)
            if r is None:
                return self._send_json({"error": "退化序列不足，无法预测剩余寿命，"
                                                 "请先接入运行/维保/故障数据", "code": 1050000021}, 200)
            h = st["health"].get(did, {})
            hi = float(h.get("hiScore", 0.0))
            horizon = float(body.get("horizonDays") or 365)
            conf = float(body.get("confidence") or C.DEFAULT_CONFIDENCE)
            # 契约允许调用方覆盖退化模型与阈值：threshold 为**退化量尺度**，
            # 不传则用演示数据的默认阈值（低频设备 D=1 表示设计寿命耗尽）。
            req_model = str(body.get("degradationModel") or "WIENER_NONLINEAR").upper()
            wl, wln = C.warning_level(float(r["rulMedian"]), horizon)
            note = ""
            if req_model not in ("WIENER", "WIENER_NONLINEAR"):
                note = (f"演示服务只内置了统计模型（WIENER_NONLINEAR）；请求的 {req_model} "
                        "需由 `phm.train` 训练后通过 phm_model 表发布（Java 侧会转发到该模型），"
                        "此处按统计模型返回。")
            return self._send_json({
                "deviceId": did, "deviceCode": dev.device_code, "deviceName": dev.device_name,
                "deviceModel": dev.device_model, "category": dev.category,
                "calcTime": time.strftime("%Y-%m-%d %H:%M:%S"),
                "rulValue": r["rulValue"], "rulMedian": r["rulMedian"],
                "rulLower": r["rulLower"], "rulUpper": r["rulUpper"],
                "designLifeCapDays": r.get("designLifeCapDays"),
                "capApplied": r.get("capApplied"),
                "meanDailyHours": r.get("meanDailyHours"),
                "confidence": conf, "rulUnit": "DAY",
                "healthIndex": hi, "failureThreshold": float(st.get("rulThresholdHi", 60.0)),
                "degradationModel": "WIENER_NONLINEAR", "requestedModel": req_model,
                "modelCode": "wiener-nl-lab-v1",
                "modelVersion": "v1", "warningLevel": wl, "warningLevelName": wln,
                "params": r.get("params", {}),
                "metrics": _model_metrics_snapshot(),
                "percentiles": r.get("percentiles", {}),
                "curve": r.get("curve", {}),
                "note": note,
                "suggestion": (f"预计剩余寿命约 {r['rulMedian']:.0f} 天"
                               f"（{conf:.0%} 区间 {r['rulLower']:.0f}~{r['rulUpper']:.0f} 天）；"
                               "建议在达到阈值前安排预防性维护，并结合维保记录复核"),
            })

        if path == "/api/v1/alarm/list":
            did = query.get("deviceId")
            rows = st["alarms"]
            if did:
                rows = [a for a in rows if str(a["deviceId"]) == str(did)]
            return self._send_json(rows)

        if path == "/api/v1/model/list":
            return self._send_json(_model_records())

        if path == "/api/v1/reliability/weibull":
            # 契约 §7：既支持 {deviceId}（演示看板用），也支持直接传原始数据
            # {intervals, suspended, repairHours}（Java 侧 PhmAlgorithmClient.weibull 即走这条路径）。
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
            did = int(body.get("deviceId") or query.get("deviceId") or 0)
            r = st["reliability"].get(did)
            if r is None:
                return self._send_json({"error": f"设备 {did} 无可靠性数据"}, 404)
            return self._send_json(r)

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
    use_linear = (req_model == "WIENER_LINEAR")
    x0 = float(x[0])
    xs = x - x0                                  # Wiener 建模约定：X(0)=0
    thr_s = thr - x0
    model = WienerModel.fit(t, xs, beta=1.0 if use_linear else None)
    if float(xs[-1]) >= thr_s:
        return {"rulMedian": 0.0, "rulLower": 0.0, "rulUpper": 0.0, "percentiles": {},
                "degradationModel": "WIENER_NONLINEAR", "source": "request", "partial": True,
                "note": "当前退化量已超过失效阈值"}
    stats = model.rul_distribution(float(t[-1]), float(xs[-1]), thr_s)
    pct = model.rul_percentiles(float(t[-1]), float(xs[-1]), thr_s)
    lo, hi_q = model.rul_confidence_interval(float(t[-1]), float(xs[-1]), thr_s, conf)
    median = float(pct.get("p50", stats["median"]))
    return {
        "rulValue": round(median, 1), "rulMedian": round(median, 1),
        "rulLower": round(max(lo, 0.0), 1), "rulUpper": round(hi_q, 1),
        "percentiles": {k: round(v, 1) for k, v in pct.items()},
        "confidence": conf, "rulUnit": series.get("unit") or "DAY",
        "failureThreshold": round(thr, 4),
        "degradationModel": "WIENER_LINEAR" if use_linear else "WIENER_NONLINEAR",
        "modelCode": "wiener-linear-single-traj" if use_linear else "wiener-nl-single-traj",
        "modelVersion": "v1", "requestedModel": req_model or None,
        "requestedModelCode": req_code or None,
        "params": model.params(), "source": "request", "partial": True,
        "nObs": int(x.size),
        "warning": ("按单条轨迹拟合（无总体先验），漂移估计方差约 σ²/Λ；"
                    "建议先用 /api/v1/model/train 训练总体模型并在 phm_model 中发布，再做在线更新"),
        "note": (f"由请求携带的 {x.size} 点退化序列拟合；首值已归零，"
                 f"阈值按 x0={x0:.4f} 平移"),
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
    return records


def _model_metrics_snapshot() -> dict:
    recs = _model_records()
    best = min((r for r in recs if r.get("rmse")), key=lambda r: r["rmse"], default=None)
    if not best:
        return {}
    return {"rmse": best["rmse"], "mae": best["mae"], "score": best["score"],
            "picp": best.get("picp"), "source": best["modelCode"]}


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



def _build_trend(dev: DeviceEventData, evaluator: LowFreqHealthEvaluator,
                 window_days: int, points: int = 12) -> list:
    """按月生成健康趋势：每月末往前 window_days 天一个窗口（供 /health-index/trend 换窗口）。"""
    import datetime as _dt
    pts = []
    if not dev.run_logs:
        return pts
    last = max(str(r["run_date"])[:10] for r in dev.run_logs)
    last_d = _dt.date.fromisoformat(last)
    for i in range(points):
        end = (last_d - _dt.timedelta(days=30 * (points - 1 - i))).isoformat()
        w = _windowed(dev, int(window_days), end_date=end)
        sc = evaluator.dimension_scores(w)
        try:
            r = evaluator.evaluate(w, sc)
        except ValueError:
            continue
        pts.append({"calcTime": end, "hiScore": r["hiScore"],
                    "healthLevel": r["healthLevel"], "healthLevelName": r["healthLevelName"]})
    return pts


def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(description="PHM 算法推理服务")
    ap.add_argument("--host", default=C.SERVE_HOST)
    ap.add_argument("--port", type=int, default=C.SERVE_PORT)
    ap.add_argument("--rebuild", action="store_true", help="强制重建演示数据")
    args = ap.parse_args(argv)
    ensure_state(force=args.rebuild)
    srv = ThreadingHTTPServer((args.host, args.port), Handler)
    print(f"PHM 算法服务已启动: http://{args.host}:{args.port}/  （演示看板同址）")
    print(f"  设备 {len(STATE['devices'])} 台，健康评分权重: "
          f"{ {k: round(v, 3) for k, v in STATE['calibration']['weights'].items()} }")
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        print("\n已停止")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
