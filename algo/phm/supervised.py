# -*- coding: utf-8 -*-
"""监督学习 RUL 预测（**HI 与 HS 一律由 Java 侧计算**，本模块只消费，不重算）.

设计边界（与 ``docs/21-双线RUL架构.md`` 一致）
------------------------------------------------
1. **HI 标准化与 HS 划分的权威实现是 Java**（``HealthIndexServiceImpl`` +
   ``HealthLevelEnum``）。Python 侧只接收 ``(t, hi, hs)`` 三元组，**不得**自行
   计算健康指数或健康阶段，避免两侧口径漂移。
2. **Python 侧不再用统计退化模型做 RUL**。统计模型（线性/非线性 Wiener、粒子
   滤波、相似度、Weibull）保留在 Java 侧；Python 侧改为**监督学习**：
   从 HI 轨迹抽取特征 → 回归剩余寿命。两条线由 Java 融合输出。
3. 模型权重与预处理统计量必须落盘（``model.npz`` + ``meta.json``），服务端
   只做加载与推理，不在线训练——这是上一轮"最优点模型无法上线"的整改。
4. 训练数据可以来自两条路径：
   - ``synthetic``：按首达时间语义生成 HI 轨迹（随机效应 Wiener 的 HI 投影），
     用于流水线自检与离线预训练；
   - ``csv``：外部导出的真实 HI 轨迹（``device_id,t,hi[,hs]``），有真实数据时优先。

特征定义（``FEATURE_NAMES``）在训练与推理两侧共用同一个函数，不做任何"训练时
一套、推理时另一套"的处理。
"""
from __future__ import annotations

import json
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

import numpy as np

from phm import config as C
from phm.metrics import rmse as _rmse
from phm.metrics import mae as _mae

__all__ = [
    "FEATURE_VERSION", "FEATURE_NAMES",
    "build_features", "simulate_hi_units", "rows_from_units",
    "RidgeRUL", "MlpRUL", "SupervisedRulModel",
    "train_supervised", "DEFAULT_MODEL_DIR",
]

#: 特征口径版本：改动特征顺序或含义时必须递增，并在 meta.json 里落盘，
#: 服务端加载时会校验，防止"用旧特征训练的权重喂新特征"。
FEATURE_VERSION = "hi-sup-v1"

DEFAULT_MODEL_DIR = C.ARTIFACT_DIR / "supervised" / "latest"

#: 每个特征的名字与含义（顺序即向量顺序，禁止随意调整）
FEATURE_NAMES: Tuple[str, ...] = (
    "hi_last",            # 最新 HI（0-100）
    "hi_first",           # 首点 HI
    "hi_min",             # 观测期最低 HI
    "hi_mean",            # 均值
    "hi_std",             # 标准差
    "hi_range",           # 极差
    "hi_norm_last",       # (hi_last - 阈值) / (100 - 阈值)，到失效的归一化距离
    "slope_all",          # 全程线性斜率（HI/天，通常为负）
    "slope_recent",       # 近期 1/3 斜率
    "slope_early",        # 早期 1/3 斜率
    "curvature",          # slope_recent - slope_early（<0 表示加速退化）
    "resid_std",          # 线性拟合残差标准差（抖动）
    "monotonicity",       # 非增步占比
    "trendability",       # |corr(t, hi)|
    "log_days",           # log1p(观测天数)
    "hs_last",            # 最新健康阶段（1..5，Java 提供）
    "hs_delta",           # 阶段变化（首末差）
    "frac_below_90",      # HI < 90 的观测占比
    "frac_below_80",
    "frac_below_70",
    "est_days_to_thr",    # (hi_last - 阈值) / |slope_recent|，粗估到阈天数
    "last_drop",          # 最近 5 点下降量
    "dim_run",
    "dim_maint",
    "dim_fault",
    "dim_env",
    "dim_perf",
)

#: 维分缺失时的填充值（用训练集均值回填；推理侧同样回填，保持一致性）
_DIM_KEYS = ("run", "maint", "fault", "env", "perf")
_DIM_FILL = 60.0

#: 最少观测点数：少于此值特征不可靠，直接拒绝而不是给一个编出来的数
MIN_OBS = 8


# ---------------------------------------------------------------------------
# 特征
# ---------------------------------------------------------------------------
def _as_series(t: Sequence[float], hi: Sequence[float],
               hs: Optional[Sequence[float]] = None) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
    """规范化输入：转 float、去非有限、按 t 排序、同刻去重."""
    t = np.asarray(t, dtype=float).ravel()
    hi = np.asarray(hi, dtype=float).ravel()
    if t.size != hi.size:
        raise ValueError(f"t 与 hi 长度不一致（{t.size} vs {hi.size}）")
    ok = np.isfinite(t) & np.isfinite(hi)
    t, hi = t[ok], hi[ok]
    if t.size == 0:
        raise ValueError("HI 序列为空")
    order = np.argsort(t, kind="stable")
    t, hi = t[order], hi[order]
    _, idx = np.unique(t, return_index=True)
    t, hi = t[idx], hi[idx]
    if hs is None:
        hs = np.array([C.hi_to_level(float(v))[0] for v in hi], dtype=float)
    else:
        hs = np.asarray(hs, dtype=float).ravel()[ok][order][idx]
    return t, hi, hs


def _slope(t: np.ndarray, y: np.ndarray) -> float:
    if t.size < 2:
        return 0.0
    t0 = t - t.mean()
    den = float(np.sum(t0 * t0))
    return 0.0 if den <= 0 else float(np.sum(t0 * (y - y.mean())) / den)


def build_features(t: Sequence[float], hi: Sequence[float],
                   hs: Optional[Sequence[float]] = None,
                   dim_scores: Optional[Dict[str, float]] = None,
                   threshold_hi: float = C.FAILURE_THRESHOLD_HI,
                   ) -> Tuple[np.ndarray, Dict[str, object]]:
    """由 Java 提供的 HI/HS 序列构造监督学习特征.

    :param t: 观测时刻（天），与 ``hi`` 等长
    :param hi: 标准化后的健康指数（0-100，**由 Java 计算**）
    :param hs: 健康阶段（1..5，**由 Java 划分**）；缺省时按 ``config.hi_to_level``
               派生，但会在返回的 meta 里标注 ``hsSource=DERIVED``
    :param dim_scores: Java 侧五维分快照（缺失维度回填训练均值）
    :param threshold_hi: 失效阈值（HI 尺度，默认 60）
    :return: ``(features, meta)``；``meta`` 记录观测数与数据来源，便于审计
    """
    hs_source = "JAVA" if hs is not None else "DERIVED"
    t, hi, hs = _as_series(t, hi, hs)
    if t.size < MIN_OBS:
        raise ValueError(f"HI 序列观测点不足（{t.size} < {MIN_OBS}），无法构造监督学习特征")

    span = float(t[-1] - t[0])
    span = span if span > 0 else float(max(t.size - 1, 1))
    slope_all = _slope(t, hi)
    n3 = max(2, t.size // 3)
    slope_early = _slope(t[:n3], hi[:n3])
    slope_recent = _slope(t[-n3:], hi[-n3:])
    fitted = hi[0] + slope_all * (t - t[0])
    resid = hi - fitted
    d = np.diff(hi)
    monot = float(np.mean(d <= 1e-9)) if d.size else 0.0
    if t.size >= 3 and np.std(t) > 0 and np.std(hi) > 0:
        tr = abs(float(np.corrcoef(t, hi)[0, 1]))
    else:
        tr = 0.0
    thr_gap = float(hi[-1] - threshold_hi)
    denom = abs(slope_recent) if abs(slope_recent) > 1e-9 else 1e-9
    est_days = float(np.clip(thr_gap / denom, 0.0, 3650.0))
    hi_norm = float(np.clip(thr_gap / max(100.0 - threshold_hi, 1e-9), -1.0, 1.0))
    last_drop = float(hi[-1] - hi[max(0, t.size - 5)])
    dims = dim_scores or {}
    dim_vals = [float(dims.get(k, _DIM_FILL)) if dims.get(k) is not None else _DIM_FILL
                for k in _DIM_KEYS]

    feats = np.array([
        hi[-1], hi[0], float(hi.min()), float(hi.mean()), float(hi.std()),
        float(hi.max() - hi.min()), hi_norm,
        slope_all, slope_recent, slope_early, slope_recent - slope_early,
        float(resid.std()), monot, tr, float(np.log1p(span)),
        float(hs[-1]), float(hs[-1] - hs[0]),
        float(np.mean(hi < 90.0)), float(np.mean(hi < 80.0)), float(np.mean(hi < 70.0)),
        est_days, last_drop,
        *dim_vals,
    ], dtype=float)
    meta = {
        "nObs": int(t.size), "spanDays": round(span, 3),
        "hsSource": hs_source, "thresholdHi": float(threshold_hi),
        "hiSource": "JAVA", "featureVersion": FEATURE_VERSION,
        "dimFilled": [k for k in _DIM_KEYS if (dim_scores or {}).get(k) is None],
    }
    return feats, meta


# ---------------------------------------------------------------------------
# 训练数据：首达时间语义下的 HI 轨迹
# ---------------------------------------------------------------------------
def simulate_hi_units(n_units: int = 80, seed: int = 0, threshold_hi: float = C.FAILURE_THRESHOLD_HI,
                      hi_clip: float = 0.0) -> List[dict]:
    """生成"HI 轨迹 + 失效时刻"单元，供监督学习训练.

    生成机制（与 Java 统计模型的假设保持一致，便于两线可比）
    ---------------------------------------------------------
    隐退化量 ``X(t) = μ·τ(t) + σ·W(τ(t))``，``τ(t) = t^β``（β>1 为加速退化）；
    ``HI(t) = 100 - X(t)``，当 ``X >= 100 - threshold_hi`` 时视为失效。
    每台单元的 ``μ, σ, β`` 独立随机，因此首达时间天然服从逆高斯型分布——
    这正是 Java 侧统计模型假设的机制，监督模型学的是同一信号空间里的映射。

    :param n_units: 单元数
    :param seed: 随机种子（同 seed 必须可复现）
    :param threshold_hi: 失效阈值（HI 尺度）
    :param hi_clip: 若 >0，把 HI 截断到 ``[0, hi_clip]``（模拟量程上限，默认不截断）
    :return: ``[{"device": id, "t": [...], "hi": [...], "hs": [...], "life": float}, ...]``
    """
    rng = np.random.default_rng(seed)
    limit = 100.0 - float(threshold_hi)
    units: List[dict] = []
    for uid in range(1, n_units + 1):
        # 先抽"标称寿命"，再反解漂移量：否则 β<1 与极小 μ 的组合会生成上万天的
        # 轨迹，标签分布被拉爆（实测曾把测试 RMSE 推到 600+ 天）。
        life_target = float(rng.uniform(40.0, 900.0))
        beta = float(rng.uniform(0.7, 2.0))
        mu = limit / (life_target ** beta) * float(rng.uniform(0.85, 1.15))
        # 噪声覆盖"近乎平滑"到"明显抖动"：现场既有稳定性能曲线，也有噪声大的设备，
        # 训练集必须同时包含两者，否则模型对平滑序列会外推出荒谬的 RUL。
        sigma = float(rng.choice([0.0, 0.01, 0.02, 0.05])) * (0.5 + float(rng.uniform(0, 1)))
        dt = float(rng.choice([1.0, 2.0, 3.0, 7.0]))        # 采样间隔（天）
        max_steps = int(min(4000, max(64, 1.6 * life_target / dt)))
        t: List[float] = []
        hi: List[float] = []
        x = 0.0
        now = 0.0
        crossed = False
        for _ in range(max_steps):
            t.append(now)
            val = x if hi_clip <= 0 else min(x, hi_clip)
            hi.append(100.0 - val)
            if x >= limit:
                crossed = True
                break
            tau0, tau1 = now ** beta, (now + dt) ** beta
            dtau = max(tau1 - tau0, 1e-9)
            x += mu * dtau + sigma * np.sqrt(dtau) * rng.standard_normal()
            x = max(x, 0.0)                                  # 退化量不回退（物理约束）
            now += dt
        if not crossed or len(t) < MIN_OBS + 2:
            continue
        life = float(now)
        hs = [C.hi_to_level(float(v))[0] for v in hi]
        units.append({"device": uid, "t": t, "hi": hi, "hs": hs, "life": life})
    return units


def load_hi_csv(path: Path) -> List[dict]:
    """读取外部 HI 轨迹 CSV（``device_id,t,hi[,hs]``），返回与 :func:`simulate_hi_units` 同构的单元.

    - 每台设备必须是 **run-to-failure** 轨迹（末点视为失效时刻），否则标签不可用；
    - ``hs`` 列可缺省（缺省时按 ``config.hi_to_level`` 派生）；
    - 表头缺失时按固定列序解析：``device_id,t,hi[,hs]``。
    """
    import csv

    path = Path(path)
    if not path.exists():
        raise FileNotFoundError(f"HI CSV 不存在：{path}")
    groups: Dict[str, dict] = {}
    with path.open("r", encoding="utf-8-sig", newline="") as fh:
        reader = csv.reader(fh)
        rows = [r for r in reader if r and any(x.strip() for x in r)]
    if not rows:
        raise ValueError(f"HI CSV 为空：{path}")
    head = [c.strip().lower() for c in rows[0]]
    has_header = any(c in ("device_id", "device", "deviceid") for c in head)
    body = rows[1:] if has_header else rows
    idx = {"device": 0, "t": 1, "hi": 2, "hs": 3}
    if has_header:
        def _find(*names):
            for n in names:
                if n in head:
                    return head.index(n)
            return None
        idx = {"device": _find("device_id", "device", "deviceid"),
               "t": _find("t", "day", "days", "time"),
               "hi": _find("hi", "hi_score", "health_index"),
               "hs": _find("hs", "health_level", "stage")}
        if idx["device"] is None or idx["t"] is None or idx["hi"] is None:
            raise ValueError("HI CSV 表头必须包含 device_id/t/hi（可选 hs）")
    for r in body:
        try:
            dev = str(r[idx["device"]])
            t = float(r[idx["t"]])
            hi = float(r[idx["hi"]])
        except (IndexError, ValueError):
            continue
        g = groups.setdefault(dev, {"t": [], "hi": [], "hs": []})
        g["t"].append(t)
        g["hi"].append(hi)
        g["hs"].append(float(r[idx["hs"]]) if idx.get("hs") is not None
                       and idx["hs"] < len(r) and r[idx["hs"]].strip() else None)
    units: List[dict] = []
    for k, (dev, g) in enumerate(sorted(groups.items()), start=1):
        t = np.asarray(g["t"], dtype=float)
        hi = np.asarray(g["hi"], dtype=float)
        if t.size < MIN_OBS:
            continue
        order = np.argsort(t)
        t, hi = t[order], hi[order]
        hs_raw = g["hs"]
        if all(v is None for v in hs_raw):
            hs = [C.hi_to_level(float(v))[0] for v in hi]
        else:
            hs = [float(v) if v is not None else C.hi_to_level(float(h))[0]
                  for v, h in zip(hs_raw, hi)]
        units.append({"device": k, "t": t.tolist(), "hi": hi.tolist(),
                      "hs": hs, "life": float(t[-1])})
    if len(units) < 12:
        raise ValueError(f"HI CSV 中可用 run-to-failure 单元过少（{len(units)} < 12）")
    return units


def rows_from_units(units: Sequence[dict], threshold_hi: float = C.FAILURE_THRESHOLD_HI,
                    cut_fracs: Sequence[float] = (0.30, 0.40, 0.50, 0.60, 0.70, 0.80, 0.90, 0.95),
                    ) -> Tuple[np.ndarray, np.ndarray, np.ndarray, List[dict]]:
    """把单元轨迹切成"某时刻的观测 → 该时刻剩余寿命"样本.

    :return: ``(X, y, groups, metas)``；``groups`` 为设备号，用于按设备划分
             训练/验证/测试，防止同一台设备的相邻观测同时出现在训练和测试里。
    """
    X: List[np.ndarray] = []
    y: List[float] = []
    groups: List[int] = []
    metas: List[dict] = []
    for unit in units:
        t = np.asarray(unit["t"], dtype=float)
        hi = np.asarray(unit["hi"], dtype=float)
        hs = np.asarray(unit["hs"], dtype=float)
        life = float(unit["life"])
        if t.size < MIN_OBS:
            continue
        for frac in cut_fracs:
            idx = int(np.searchsorted(t, frac * t[-1]))
            idx = int(np.clip(idx, MIN_OBS - 1, t.size - 1))
            feats, meta = build_features(t[:idx + 1], hi[:idx + 1], hs[:idx + 1],
                                         None, threshold_hi)
            X.append(feats)
            y.append(max(0.0, life - float(t[idx])))
            groups.append(int(unit["device"]))
            metas.append(meta)
    if not X:
        raise ValueError("训练样本为空：检查输入轨迹长度与切分比例")
    return np.vstack(X), np.asarray(y, dtype=float), np.asarray(groups, dtype=int), metas


# ---------------------------------------------------------------------------
# 模型：岭回归（线性）与浅层 MLP（非线性），都是监督学习
# ---------------------------------------------------------------------------
class _Scaler:
    """训练集均值/标准差标准化（推理侧复用同一组统计量）."""

    def __init__(self, mean: Optional[np.ndarray] = None, std: Optional[np.ndarray] = None):
        self.mean = mean
        self.std = std

    def fit(self, x: np.ndarray) -> "_Scaler":
        self.mean = x.mean(axis=0)
        std = x.std(axis=0)
        self.std = np.where(std < 1e-9, 1.0, std)
        return self

    def transform(self, x: np.ndarray) -> np.ndarray:
        return (x - self.mean) / self.std

    def to_dict(self) -> dict:
        return {"mean": self.mean.tolist(), "std": self.std.tolist()}

    @classmethod
    def from_dict(cls, d: dict) -> "_Scaler":
        return cls(np.asarray(d["mean"], dtype=float), np.asarray(d["std"], dtype=float))


@dataclass
class RidgeRUL:
    """岭回归（闭式解）。作为监督学习的线性基线，避免"只有黑盒"的不可解释性."""

    alpha: float = 1.0
    name: str = "ridge"
    scaler: _Scaler = field(default_factory=_Scaler)
    w: Optional[np.ndarray] = None
    b: float = 0.0

    def fit(self, x: np.ndarray, y: np.ndarray) -> "RidgeRUL":
        x = np.asarray(x, dtype=float)
        y = np.asarray(y, dtype=float).ravel()
        self.scaler.fit(x)
        z = self.scaler.transform(x)
        z1 = np.hstack([z, np.ones((z.shape[0], 1))])
        reg = float(self.alpha) * np.eye(z1.shape[1])
        reg[-1, -1] = 0.0                      # 不惩罚截距
        coef = np.linalg.solve(z1.T @ z1 + reg, z1.T @ y)
        self.w, self.b = coef[:-1], float(coef[-1])
        return self

    def predict(self, x: np.ndarray) -> np.ndarray:
        if self.w is None:
            raise RuntimeError("RidgeRUL 未训练")
        z = self.scaler.transform(np.asarray(x, dtype=float))
        return z @ self.w + self.b

    def to_dict(self) -> dict:
        return {"kind": "ridge", "alpha": self.alpha, "scaler": self.scaler.to_dict(),
                "w": self.w.tolist(), "b": self.b}

    @classmethod
    def from_dict(cls, d: dict) -> "RidgeRUL":
        m = cls(alpha=float(d["alpha"]), scaler=_Scaler.from_dict(d["scaler"]))
        m.w = np.asarray(d["w"], dtype=float)
        m.b = float(d["b"])
        return m


@dataclass
class MlpRUL:
    """浅层 MLP（1 隐层，tanh，Adam，全局范数梯度裁剪）——非线性监督模型."""

    hidden: int = 32
    epochs: int = 120
    batch_size: int = 64
    lr: float = 3e-3
    clip_value: float = 5.0
    seed: int = 0
    name: str = "mlp"
    scaler: _Scaler = field(default_factory=_Scaler)
    W1: Optional[np.ndarray] = None
    b1: Optional[np.ndarray] = None
    W2: Optional[np.ndarray] = None
    b2: Optional[np.ndarray] = None
    y_mean: float = 0.0
    y_std: float = 1.0
    y_min: float = 0.0
    y_max: float = 1.0

    def _init(self, d_in: int, rng: np.random.Generator) -> None:
        a1 = float(np.sqrt(6.0 / (d_in + self.hidden)))
        a2 = float(np.sqrt(6.0 / (self.hidden + 1)))
        self.W1 = rng.uniform(-a1, a1, size=(d_in, self.hidden))
        self.b1 = np.zeros(self.hidden)
        self.W2 = rng.uniform(-a2, a2, size=(self.hidden, 1))
        self.b2 = np.zeros(1)

    def _forward(self, z: np.ndarray) -> Tuple[np.ndarray, np.ndarray]:
        h = np.tanh(z @ self.W1 + self.b1)
        out = h @ self.W2 + self.b2
        return h, out

    def fit(self, x: np.ndarray, y: np.ndarray) -> "MlpRUL":
        x = np.asarray(x, dtype=float)
        y = np.asarray(y, dtype=float).ravel()
        self.scaler.fit(x)
        z = self.scaler.transform(x)
        self.y_mean, self.y_std = float(y.mean()), float(y.std() or 1.0)
        self.y_min, self.y_max = float(y.min()), float(y.max())
        yz = ((y - self.y_mean) / self.y_std).reshape(-1, 1)
        rng = np.random.default_rng(self.seed)
        self._init(z.shape[1], rng)
        params = [self.W1, self.b1, self.W2, self.b2]
        from phm.models.nn_numpy import Adam
        opt = Adam(lr=self.lr, clip_value=self.clip_value)
        n = z.shape[0]
        for _ep in range(int(self.epochs)):
            idx = rng.permutation(n)
            for s in range(0, n, self.batch_size):
                bidx = idx[s:s + self.batch_size]
                zb, yb = z[bidx], yz[bidx]
                h, out = self._forward(zb)
                dout = 2.0 * (out - yb) / max(len(bidx), 1)          # MSE 梯度
                gW2 = h.T @ dout
                gb2 = dout.sum(axis=0)
                dh = (dout @ self.W2.T) * (1.0 - h * h)               # tanh'
                gW1 = zb.T @ dh
                gb1 = dh.sum(axis=0)
                opt.step(params, [gW1, gb1, gW2, gb2])
        return self

    def predict(self, x: np.ndarray) -> np.ndarray:
        if self.W1 is None:
            raise RuntimeError("MlpRUL 未训练")
        z = self.scaler.transform(np.asarray(x, dtype=float))
        _, out = self._forward(z)
        return out.ravel() * self.y_std + self.y_mean

    def to_dict(self) -> dict:
        return {"kind": "mlp", "hidden": self.hidden, "epochs": self.epochs,
                "scaler": self.scaler.to_dict(), "W1": self.W1.tolist(),
                "b1": self.b1.tolist(), "W2": self.W2.tolist(), "b2": self.b2.tolist(),
                "y_mean": self.y_mean, "y_std": self.y_std,
                "y_min": self.y_min, "y_max": self.y_max}

    @classmethod
    def from_dict(cls, d: dict) -> "MlpRUL":
        m = cls(hidden=int(d["hidden"]), epochs=int(d.get("epochs", 120)),
                scaler=_Scaler.from_dict(d["scaler"]))
        m.W1 = np.asarray(d["W1"], dtype=float)
        m.b1 = np.asarray(d["b1"], dtype=float)
        m.W2 = np.asarray(d["W2"], dtype=float)
        m.b2 = np.asarray(d["b2"], dtype=float)
        m.y_mean, m.y_std = float(d["y_mean"]), float(d["y_std"])
        m.y_min, m.y_max = float(d.get("y_min", 0.0)), float(d.get("y_max", 1.0))
        return m


# ---------------------------------------------------------------------------
# 训练入口与持久化
# ---------------------------------------------------------------------------
def train_supervised(units: Optional[Sequence[dict]] = None, seed: int = 0,
                     out_dir: Optional[Path] = None, n_units: int = 80,
                     threshold_hi: float = C.FAILURE_THRESHOLD_HI,
                     model_kind: str = "auto", publish: bool = True) -> dict:
    """训练监督学习 RUL 模型并落盘.

    :param units: 已生成的单元轨迹；``None`` 时用 :func:`simulate_hi_units` 生成
    :param out_dir: 输出目录（默认 ``artifacts/supervised/<时间戳>``）
    :param model_kind: ``auto``（按验证集选优）/ ``ridge`` / ``mlp``
    :param publish: 是否同步到 ``artifacts/supervised/latest``（服务端加载目录）。
                    单测/试跑必须传 ``False``，否则会把临时模型覆盖成线上模型。
    :return: 指标与元信息字典（同时写入 ``meta.json``）
    """
    if units is None:
        units = simulate_hi_units(n_units=n_units, seed=seed, threshold_hi=threshold_hi)
    units = list(units)
    if len(units) < 12:
        raise ValueError(f"单元数过少（{len(units)}），至少 12 台才能切分训练/验证/测试")

    rng = np.random.default_rng(seed + 7)
    order = rng.permutation(len(units))
    n = len(units)
    n_fit = max(6, int(round(n * 0.6)))
    n_val = max(3, int(round(n * 0.2)))
    fit_units = [units[i] for i in order[:n_fit]]
    val_units = [units[i] for i in order[n_fit:n_fit + n_val]]
    test_units = [units[i] for i in order[n_fit + n_val:]]
    if not test_units:
        test_units = val_units

    Xf, yf, _, _ = rows_from_units(fit_units, threshold_hi)
    Xv, yv, _, _ = rows_from_units(val_units, threshold_hi)
    Xt, yt, _, _ = rows_from_units(test_units, threshold_hi)

    candidates: Dict[str, object] = {}
    candidates["ridge"] = RidgeRUL(alpha=10.0).fit(Xf, yf)
    mlp = MlpRUL(hidden=32, epochs=120, seed=seed).fit(Xf, yf)
    candidates["mlp"] = mlp

    def _score(m) -> Dict[str, float]:
        pv = np.clip(m.predict(Xv), 0.0, 3650.0)
        pt = np.clip(m.predict(Xt), 0.0, 3650.0)
        return {"valRmse": float(_rmse(yv, pv)),
                "valMae": float(_mae(yv, pv)),
                "testRmse": float(_rmse(yt, pt)),
                "testMae": float(_mae(yt, pt))}

    scores = {k: _score(v) for k, v in candidates.items()}
    if model_kind == "auto":
        best = min(scores, key=lambda k: scores[k]["valRmse"])
    else:
        best = model_kind
        if best not in candidates:
            raise ValueError(f"未知 model_kind={model_kind}")
    model = candidates[best]

    # ---- 区间：校准集（验证集）上的残差分位数（split conformal 的简化版）----
    pv = np.clip(model.predict(Xv), 0.0, 3650.0)
    resid = yv - pv
    q05 = float(np.quantile(resid, 0.05, method="higher"))
    q50 = float(np.quantile(resid, 0.50, method="higher"))
    q95 = float(np.quantile(resid, 0.95, method="higher"))
    pt = np.clip(model.predict(Xt), 0.0, 3650.0)
    lo = np.clip(pt + q05, 0.0, 3650.0)
    hi = np.clip(pt + q95, 0.0, 3650.0)
    picp = float(np.mean((yt >= lo) & (yt <= hi))) if len(yt) else float("nan")

    out_dir = Path(out_dir) if out_dir else (C.ARTIFACT_DIR / "supervised" /
                                             time.strftime("%Y%m%d-%H%M%S"))
    out_dir.mkdir(parents=True, exist_ok=True)
    meta = {
        "modelName": f"hi-sup-{best}-v1",
        "kind": best,
        "featureVersion": FEATURE_VERSION,
        "featureNames": list(FEATURE_NAMES),
        "thresholdHi": float(threshold_hi),
        "trainedAt": time.strftime("%Y-%m-%d %H:%M:%S"),
        "seed": int(seed),
        "source": "synthetic-hi-first-passage",
        "units": {"fit": len(fit_units), "val": len(val_units), "test": len(test_units)},
        "rows": {"fit": int(Xf.shape[0]), "val": int(Xv.shape[0]), "test": int(Xt.shape[0])},
        "metrics": {k: {kk: round(float(vv), 4) for kk, vv in v.items()} for k, v in scores.items()},
        "selected": best,
        "intervalResidualConvention": "truth-minus-prediction",
        "interval": {"q05": round(q05, 4), "q50": round(q50, 4), "q95": round(q95, 4),
                     "covered": round(picp, 4)},
        "target": "days_to_hi_below_threshold",
        "note": ("监督学习：HI/HS 由 Java 提供；训练标签为首达阈值剩余天数。"
                 "合成轨迹来自随机效应 Wiener 的 HI 投影，真实数据请用 --hi-csv 重训。"),
    }
    (out_dir / "model.json").write_text(json.dumps(model.to_dict(), ensure_ascii=False),
                                        encoding="utf-8")
    (out_dir / "meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2),
                                       encoding="utf-8")
    # 同步一份到 latest，便于服务端直接加载（**仅生产训练**；单测必须 publish=False）
    if publish:
        latest = C.ARTIFACT_DIR / "supervised" / "latest"
        latest.mkdir(parents=True, exist_ok=True)
        (latest / "model.json").write_text((out_dir / "model.json").read_text(encoding="utf-8"),
                                           encoding="utf-8")
        (latest / "meta.json").write_text((out_dir / "meta.json").read_text(encoding="utf-8"),
                                          encoding="utf-8")
    meta["outDir"] = str(out_dir)
    return meta


class SupervisedRulModel:
    """服务端用的监督学习推理器：加载权重 + 特征 + 残差分位数."""

    def __init__(self, model, meta: dict):
        self.model = model
        self.meta = meta
        self.feature_version = meta.get("featureVersion")
        self.threshold_hi = float(meta.get("thresholdHi", C.FAILURE_THRESHOLD_HI))
        iv = meta.get("interval", {})
        self.q05 = float(iv.get("q05", -30.0))
        self.q50 = float(iv.get("q50", 0.0))
        self.q95 = float(iv.get("q95", 30.0))
        if meta.get("intervalResidualConvention") != "truth-minus-prediction":
            # Backward-compatible correction for previously packaged signed residuals.
            self.q05, self.q95 = -self.q95, -self.q05


    @classmethod
    def load(cls, model_dir: Optional[Path] = None) -> "SupervisedRulModel":
        model_dir = Path(model_dir) if model_dir else DEFAULT_MODEL_DIR
        mp = model_dir / "model.json"
        meta_p = model_dir / "meta.json"
        if not mp.exists() or not meta_p.exists():
            raise FileNotFoundError(
                f"未找到监督学习模型：{model_dir}（请先运行 "
                f"`python -m phm.train --mode supervised`）")
        meta = json.loads(meta_p.read_text(encoding="utf-8"))
        if meta.get("featureVersion") != FEATURE_VERSION:
            raise ValueError(
                f"模型特征版本({meta.get('featureVersion')})与当前代码({FEATURE_VERSION})不一致，"
                f"请重新训练")
        d = json.loads(mp.read_text(encoding="utf-8"))
        model = RidgeRUL.from_dict(d) if d.get("kind") == "ridge" else MlpRUL.from_dict(d)
        return cls(model, meta)

    def predict(self, t: Sequence[float], hi: Sequence[float],
                hs: Optional[Sequence[float]] = None,
                dim_scores: Optional[Dict[str, float]] = None,
                confidence: float = C.DEFAULT_CONFIDENCE) -> dict:
        feats, fmeta = build_features(t, hi, hs, dim_scores, self.threshold_hi)
        raw = float(self.model.predict(feats.reshape(1, -1))[0])
        # 产物仅保存5%/95%经验残差，不能用正态缩放冒充其他置信水平。
        if not np.isfinite(confidence) or abs(float(confidence) - 0.9) > 1e-8:
            raise ValueError("当前监督产物仅保存90%经验残差区间；其他水平需要独立校准产物")
        z = {0.8: 1.2816, 0.9: 1.6449, 0.95: 1.9600}.get(round(float(confidence), 2), 1.6449)
        base_z = 1.6449
        lo_q = float(self.q05) * (z / base_z)
        hi_q = float(self.q95) * (z / base_z)
        rul = float(np.clip(raw, 0.0, 3650.0))
        lower = float(np.clip(raw + lo_q, 0.0, 3650.0))
        upper = float(np.clip(raw + hi_q, 0.0, 3650.0))
        if upper < lower:
            lower, upper = upper, lower
        return {
            "rulValue": round(rul, 3),
            "rulLower": round(lower, 3),
            "rulUpper": round(upper, 3),
            "percentiles": {"p05": round(lower, 2), "p50": round(rul, 2),
                            "p95": round(upper, 2)},
            "modelCode": self.meta.get("modelName", "hi-sup-v1"),
            "modelVersion": str(self.meta.get("trainedAt", "")),
            "metrics": {k: self.meta.get("metrics", {}).get(self.meta.get("selected"), {})
                        .get(k) for k in ("testRmse", "testMae")},
            "features": fmeta,
            "params": {"featureVersion": FEATURE_VERSION,
                       "kind": self.meta.get("kind"),
                       "thresholdHi": self.threshold_hi,
                       "rawPredicted": round(raw, 3),
                       "intervalCalibrated": False,
                       "intervalScope": "empirical-validation-residual; coverage not guaranteed",
                       "interval": {"q05": round(lo_q, 3), "q95": round(hi_q, 3)}},
            "note": ("监督学习 RUL（Python 线）：输入为 Java 计算的 HI/HS，"
                     "非本侧自算；与 Java 统计模型结果由 Java 侧融合。"),
        }
