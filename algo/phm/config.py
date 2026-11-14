"""全局配置与默认参数.

所有阈值默认值同时写入数据库表 ``phm_rule``（见 yudao/sql/phm_schema.sql），
这里只是算法服务的兜底默认值，两者必须保持一致。
"""
from __future__ import annotations

import os
from dataclasses import dataclass, field, asdict
from pathlib import Path
from typing import Dict, List

# ---------------------------------------------------------------------------
# 路径
# ---------------------------------------------------------------------------
PKG_DIR = Path(__file__).resolve().parent
ALGO_DIR = PKG_DIR.parent                       # .../algo
ARTIFACT_DIR = ALGO_DIR / "artifacts"
DATASET_DIR = ALGO_DIR / "datasets"
DASHBOARD_DIR = ALGO_DIR.parent / "dashboard"
for _d in (ARTIFACT_DIR, DATASET_DIR):
    _d.mkdir(parents=True, exist_ok=True)

# ---------------------------------------------------------------------------
# 健康评分
# ---------------------------------------------------------------------------
#: 健康等级阈值：hiScore >= v 即进入该等级。等级编码 1优 2良 3中 4差 5故障
HEALTH_LEVEL_THRESHOLDS: List[tuple] = [
    (90.0, 1, "优"),
    (75.0, 2, "良"),
    (60.0, 3, "中"),
    (40.0, 4, "差"),
    (0.0, 5, "故障"),
]

#: 五个评分维度的默认权重（AHP 主观权重初值，最终由组合赋权修正）
DEFAULT_DIM_WEIGHTS: Dict[str, float] = {
    "run": 0.30,    # 运行状态（寿命消耗、启停强度、负载）
    "maint": 0.25,  # 维保依从性
    "fault": 0.25,  # 故障历史（频次、MTBF、停机）
    "env": 0.10,    # 环境工况（温湿度越限）
    "perf": 0.10,   # 性能退化趋势
}

DIM_NAMES: Dict[str, str] = {
    "run": "运行状态",
    "maint": "维保依从",
    "fault": "故障历史",
    "env": "环境工况",
    "perf": "性能趋势",
}

#: 组合赋权中 AHP 权重占比（α），组合公式 w = α·w_ahp + (1-α)·w_entropy
COMBINED_ALPHA: float = 0.5

#: 失效阈值（HI 低于该值视为功能失效，用于首达时间 FHT）
FAILURE_THRESHOLD_HI: float = 60.0

#: 环境正常区间（实验室通用），见 docs/01 算法设计
ENV_TEMP_RANGE = (18.0, 28.0)      # ℃
ENV_HUMIDITY_RANGE = (30.0, 70.0)  # %RH

#: 故障等级权重（fault_level → 等效故障次数权重）
FAULT_LEVEL_WEIGHTS = {1: 0.5, 2: 1.0, 3: 2.0, 4: 4.0}

#: MTBF 基准（小时）：低于该值开始扣分
MTBF_BASELINE_HOURS = 2000.0

#: 维保周期基准（天）：按重要度缩放，重要度 5 → 30 天，重要度 1 → 180 天
MAINT_BASE_PERIOD_DAYS = 180.0

#: 退化阶段判定
DEGRADING_MONOTONICITY = 0.30      # 单调性超过该值认为处于退化阶段

# ---------------------------------------------------------------------------
# RUL
# ---------------------------------------------------------------------------
#: C-MAPSS 惯例：RUL 目标值上限（分段线性 RUL，见 Heimes 2008）
RUL_CLIP = 125.0

#: RUL 预警阈值：rulValue < ratio * horizonDays 触发对应等级
WARNING_RATIOS = [(0.25, 4, "紧急"), (0.50, 3, "预警"), (1.00, 2, "关注")]
WARNING_NAMES = {1: "正常", 2: "关注", 3: "预警", 4: "紧急"}

#: 默认置信水平
DEFAULT_CONFIDENCE = 0.90

#: 粒子滤波默认粒子数
PF_PARTICLES = 500

# ---------------------------------------------------------------------------
# 算法服务
# ---------------------------------------------------------------------------
SERVE_HOST = os.environ.get("PHM_HOST", "127.0.0.1")
SERVE_PORT = int(os.environ.get("PHM_PORT", "9100"))


@dataclass
class HealthRule:
    """健康评分规则（与表 phm_rule 一一对应）."""

    rule_code: str = "default"
    rule_name: str = "通用健康评分规则"
    category: str | None = None
    method: str = "COMBINED_WEIGHT"
    dim_weights: Dict[str, float] = field(default_factory=lambda: dict(DEFAULT_DIM_WEIGHTS))
    ahp_matrix: List[List[float]] | None = None
    window_days: int = 180
    rul_threshold: float = FAILURE_THRESHOLD_HI
    #: 性能序列的退化方向：deviation=双向偏离即退化（默认，避免"下降不扣分"）
    #: increasing_worse=越大越差；decreasing_worse=越小越差
    perf_direction: str = "deviation"
    level_thresholds: List[tuple] = field(default_factory=lambda: list(HEALTH_LEVEL_THRESHOLDS))

    def to_dict(self) -> dict:
        d = asdict(self)
        d["level_thresholds"] = [list(x) for x in self.level_thresholds]
        return d


def hi_to_level(hi: float, thresholds: List[tuple] | None = None) -> tuple:
    """健康指数 → (等级编码, 等级名称)."""
    for low, level, name in (thresholds or HEALTH_LEVEL_THRESHOLDS):
        if hi >= low:
            return level, name
    return 5, "故障"


def warning_level(rul: float, horizon: float) -> tuple:
    """剩余寿命 → (预警等级, 名称)."""
    for threshold, level in ((30.0, 4), (90.0, 3), (180.0, 2)):
        if rul < threshold:
            return level, WARNING_NAMES[level]
    return 1, WARNING_NAMES[1]
