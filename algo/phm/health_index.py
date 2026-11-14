"""健康指数(Health Index, HI)构建：组合赋权 + 模糊综合评判 + 多指标降维.

设计前提（重要）
----------------
实验室设备的现实数据是**低频/事件型**的（运行时长、启停次数、温湿度、维保、故障记录），
因此本模块提供**指标驱动**主线：把可获得的低频指标归入 5 个维度并给出 0~100 的健康指数；
高频振动数据具备时，可用 :mod:`phm.features` 提取退化特征并走 PCA/马氏距离融合。

五个评分维度（默认 AHP 权重，与 Java 侧 `HealthIndexServiceImpl` 一致）
------------------------------------------------------------------------
========  ============  ==========================================
维度      默认权重      数据来源与含义
========  ============  ==========================================
run       0.2727        运行状态：寿命消耗率、启停强度、负载
maint     0.2727        维保依从：计划完成率、超期天数
fault     0.2727        故障历史：加权故障频次、MTBF、停机时长
env       0.0909        环境工况：温湿度越限比例与幅度
perf      0.0909        性能趋势：主监测量的单调性/趋势性/鲁棒性
========  ============  ==========================================

理论依据
--------
[1] Saaty T L. The Analytic Hierarchy Process. McGraw-Hill, 1980.
    —— AHP 判断矩阵、特征向量权重、一致性比率 CR=CI/RI<0.10。
[2] Shannon C E. A mathematical theory of communication. Bell System Technical Journal,
    1948, 27(3): 379-423.     —— 信息熵；熵权法客观定权的基础。
[3] 韩新明. 基于组合赋权法的采煤机健康状态评估模型构建设计研究. 山东煤炭科技,
    2024(7): 89-92,119.  DOI: 10.3969/j.issn.1005-2801.2024.07.017
    —— 灰色关联筛指标 → AHP+熵权组合赋权 → 灰色聚类/模糊分级；实测组合赋权准确率 85%，
    高于单用 AHP 或单用熵权。本工程直接采纳"组合赋权优于单一赋权"的结论与流程。
[4] Zadeh L A. Fuzzy sets. Information and Control, 1965, 8(3): 338-353.
    —— 模糊集合与隶属度；模糊综合评价 B = W ∘ R。
[5] Mahalanobis P C. On the generalised distance in statistics. Proceedings of the National
    Institute of Sciences of India, 1936, 2(1): 49-55.   —— 马氏距离。
[6] Liu K, Gebraeel N Z, Shi J. A data-level fusion model for developing composite health
    indices for degradation modeling and prognostic analysis. IEEE Transactions on
    Automation Science and Engineering, 2013, 10(3): 652-664.
    DOI: 10.1109/TASE.2013.2250282     —— 复合健康指数（数据级融合）。
[7] 刘凡鸣, 徐素青, 陈武. 基于数据加密的实验设备周期管理平台. 实验科学与技术, 2024.
    DOI: 10.12179/1672-4550.20240419    —— 实验室设备维保/故障字段设计参考。

工程注意（来自 research/notes-C 的实测经验）
--------------------------------------------
1. 小样本（几十台设备）下熵权法不稳定，**α 应向 AHP 倾斜（0.6~0.7）**；
2. 必须设置**权重下限 w_j ≥ 0.03**，否则某指标在所有设备上无波动 → 熵权为 0 →
   该指标彻底失效（哪怕它在物理上很关键）；
3. 分级阈值**没有对应国标**，本系统默认阈值为工程自定，并支持按设备自身历史
   健康指数的分位数（P10/P25/P50/P75）动态标定，见 :func:`quantile_thresholds`。
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Dict, Iterable, List, Optional, Sequence, Tuple

import numpy as np

from phm.config import (DEFAULT_DIM_WEIGHTS, DEGRADING_MONOTONICITY, DIM_NAMES,
                        ENV_HUMIDITY_RANGE, ENV_TEMP_RANGE, FAULT_LEVEL_WEIGHTS,
                        FAILURE_THRESHOLD_HI, MTBF_BASELINE_HOURS, MAINT_BASE_PERIOD_DAYS,
                        HealthRule, hi_to_level)
from phm.metrics import monotonicity, robustness, trendability

__all__ = [
    "entropy_weight", "ahp_weights", "combined_weights", "adaptive_alpha",
    "mahalanobis_health", "pca_health", "trapezoid_membership", "fuzzy_evaluate",
    "LEVEL_SETS", "LowFreqHealthEvaluator", "quantile_thresholds",
    "fuse_with_reliability", "build_degradation_series",
]

#: RI 随机一致性指标（Saaty，n=1..10）
RI_TABLE = {1: 0.0, 2: 0.0, 3: 0.58, 4: 0.90, 5: 1.12, 6: 1.24,
            7: 1.32, 8: 1.41, 9: 1.45, 10: 1.49}

#: 维度顺序（固定，保证与 Java 侧、数据库 JSON 一致）
DIM_ORDER = ["run", "maint", "fault", "env", "perf"]

#: 默认 AHP 判断矩阵（完全一致矩阵，CR=0）：前三者等权、各为后两者 3 倍
DEFAULT_AHP_MATRIX = [
    [1.0, 1.0, 1.0, 3.0, 3.0],
    [1.0, 1.0, 1.0, 3.0, 3.0],
    [1.0, 1.0, 1.0, 3.0, 3.0],
    [1 / 3, 1 / 3, 1 / 3, 1.0, 1.0],
    [1 / 3, 1 / 3, 1 / 3, 1.0, 1.0],
]


# ---------------------------------------------------------------------------
# 熵权法
# ---------------------------------------------------------------------------
def entropy_weight(X: Sequence[Sequence[float]], eps: float = 1e-12) -> Dict[str, object]:
    """熵权法客观赋权[2].

    ``X`` 形状 ``(n_samples, n_indicators)``（**样本=设备/时刻，指标=维度得分**），
    要求已同向化（本系统中 5 个维度都是"越大越健康"，故均为效益型）。

    步骤::

        p_ij = x_ij / sum_i x_ij                      （列归一化为概率分布）
        e_j  = -k * sum_i p_ij * ln p_ij,  k = 1/ln n  （信息熵）
        d_j  = 1 - e_j                                 （差异系数/信息效用值）
        w_j  = d_j / sum_j d_j                         （熵权）

    ``n < 2`` 时熵无定义，退化为等权。返回 ``{"weights": [...], "entropy": [...], "diversity": [...]}``。
    """
    X = np.asarray(X, dtype=float)
    if X.ndim == 1:
        X = X.reshape(1, -1)
    n, m = X.shape
    if n < 2:
        return {"weights": [1.0 / m] * m, "entropy": [1.0] * m, "diversity": [0.0] * m,
                "note": "样本数<2，熵权无定义，退化为等权"}
    Xp = X - X.min(axis=0, keepdims=True)
    rng = Xp.max(axis=0, keepdims=True)
    # 关键修正：**常量指标**（所有样本取值相同，range≈0）不含任何区分信息，
    # 其差异系数必须置 0。否则 min-max 归一化后该列全为 0，概率 p=0 → 熵 e=0 →
    # 差异系数 d=1 → 反而获得最大权重（熵权法的经典病态，本项目实测出现过
    # 两个常量维度各拿到 0.318 权重的情况）。
    degenerate = (rng <= eps).ravel()
    Xn = np.divide(Xp, rng, out=np.zeros_like(Xp), where=rng > eps)
    col_sum = Xn.sum(axis=0, keepdims=True)
    P = np.divide(Xn, col_sum, out=np.zeros_like(Xn), where=col_sum > eps)
    k = 1.0 / math.log(n)
    with np.errstate(divide="ignore", invalid="ignore"):
        plnp = np.where(P > eps, P * np.log(np.clip(P, eps, None)), 0.0)
    e = np.clip(-k * plnp.sum(axis=0), 0.0, 1.0)
    d = 1.0 - e
    d[degenerate] = 0.0
    s = float(d.sum())
    w = d / s if s > eps else np.full(m, 1.0 / m)
    return {"weights": [float(v) for v in w], "entropy": [float(v) for v in e],
            "diversity": [float(v) for v in d],
            "degenerate": [bool(v) for v in degenerate],
            "note": "常量指标的差异系数已置 0（不参与客观赋权）" if degenerate.any() else ""}


# ---------------------------------------------------------------------------
# AHP
# ---------------------------------------------------------------------------
def ahp_weights(A: Sequence[Sequence[float]], max_iter: int = 500, tol: float = 1e-10
                ) -> Dict[str, object]:
    """层次分析法权重（幂法求主特征向量）+ 一致性检验[1].

    :math:`A w = \\lambda_{max} w`；幂法迭代 :math:`v_{k+1}=A v_k/\\|A v_k\\|`。
    一致性指标 :math:`CI=(\\lambda_{max}-n)/(n-1)`，一致性比率 :math:`CR=CI/RI`，
    ``CR<0.10`` 认为判断矩阵可接受。
    """
    A = np.asarray(A, dtype=float)
    n = A.shape[0]
    if A.shape[0] != A.shape[1]:
        raise ValueError("AHP 判断矩阵必须为方阵")
    v = np.full(n, 1.0 / n)
    lam = 0.0
    for _ in range(max_iter):
        w = A @ v
        nrm = float(np.sum(w))
        if nrm <= 0:
            raise ValueError("AHP 判断矩阵非正定")
        w = w / nrm
        lam_new = float(np.sum(A @ w))          # 由 Rayleigh 商估计 λmax
        if np.max(np.abs(w - v)) < tol:
            v, lam = w, lam_new
            break
        v, lam = w, lam_new
    CI = (lam - n) / (n - 1) if n > 1 else 0.0
    RI = RI_TABLE.get(n, 1.49)
    CR = CI / RI if RI > 0 else 0.0
    return {"weights": [float(x) for x in v], "lambda_max": lam, "CI": float(CI),
            "RI": float(RI), "CR": float(CR), "consistent": bool(CR < 0.10)}


def adaptive_alpha(n_samples: int, cr: float = 0.0, base: float = 0.5,
                   small_sample_threshold: int = 30) -> float:
    """组合赋权的 AHP 权重占比 α 自适应调整.

    * 小样本（n < 30）时熵权不稳，α 上调到 0.65（notes-C 的实测建议）；
    * 判断矩阵一致性越差（CR 越大），越少相信 AHP，α 下调：下调量与 CR 成正比，
      ``CR>=0.2`` 后饱和于 **0.10**（即 α 最低降到 0.55 / 0.40）；若要把 CR=0.2 的
      下调量改成 0.20，应把下面表达式的系数 0.5 改为 1.0；
    * 结果截断在 [0.2, 0.8]，避免完全偏向某一侧。
    """
    alpha = 0.65 if n_samples < small_sample_threshold else base
    if cr > 0:
        alpha -= 0.5 * min(cr, 0.2) / 0.2 * 0.2     # 下调量 = 0.5*cr，CR>=0.2 后饱和于 0.10
    return float(min(max(alpha, 0.2), 0.8))


def combined_weights(w_ahp: Sequence[float], w_entropy: Sequence[float], alpha: float = 0.5,
                     floor: float = 0.03) -> List[float]:
    """AHP 与熵权的线性组合赋权 + 权重下限保护[3].

    :math:`w_j = \\alpha w_j^{AHP} + (1-\\alpha) w_j^{entropy}`，
    随后把低于 ``floor`` 的权重抬升到 ``floor``，并**投影到带下界的概率单纯形**
    :math:`\\{w:\\sum_j w_j=1,\\; w_j\\ge floor\\}` 上（防止某维度被"归零"）。

    投影用一维二分求 :math:`\\lambda\\ge 0` 使 :math:`\\sum_j\\max(floor, w_j-\\lambda)=1`。
    （直接"抬升→归一化"不能满足 :math:`w_j\\ge floor`：抬升后权重和 >1，再除以该和
    会把刚抬起的权重重新压到 floor 以下 —— 例如 [0.96,0.02,0.02] 会被压成
    0.0294 < 0.03，下限保护名存实亡。）
    """
    a = np.asarray(w_ahp, dtype=float)
    e = np.asarray(w_entropy, dtype=float)
    if a.size != e.size:
        raise ValueError("两组权重长度必须一致")
    w = alpha * a + (1.0 - alpha) * e
    m = w.size
    s0 = float(w.sum())
    if s0 > 0:
        w = w / s0
    else:
        return [1.0 / m] * m
    floor = float(max(floor, 0.0))
    if floor * m >= 1.0:
        # 下界之和已超过 1，可行域为空 → 退化为等权（此时等权即唯一可行解）
        return [1.0 / m] * m
    if floor > 0.0:
        lo, hi = 0.0, max(float(w.max()) - floor, 0.0)
        for _ in range(200):
            mid = 0.5 * (lo + hi)
            if float(np.maximum(w - mid, floor).sum()) > 1.0:
                lo = mid
            else:
                hi = mid
        w = np.maximum(w - 0.5 * (lo + hi), floor)
    w = np.clip(w, floor, None)
    s = float(w.sum())
    return [float(x) for x in (w / s if s > 0 else np.full(m, 1.0 / m))]


# ---------------------------------------------------------------------------
# 多指标融合：马氏距离 / PCA
# ---------------------------------------------------------------------------
def _chi2_quantile_95(p: int) -> float:
    """χ²(p) 的 95% 分位数（Wilson-Hilferty 近似，误差 <1%）.

    :math:`\\chi^2_{0.95}(p)\\approx p\\left(1-\\frac{2}{9p}+z\\sqrt{\\frac{2}{9p}}\\right)^3`,
    :math:`z=\\Phi^{-1}(0.95)=1.645`。
    """
    z = 1.6448536269514722
    return float(p * (1.0 - 2.0 / (9.0 * p) + z * math.sqrt(2.0 / (9.0 * p))) ** 3)


def mahalanobis_health(X: Sequence[Sequence[float]], ref: Optional[Sequence[Sequence[float]]] = None,
                       shrinkage: float = 1e-6) -> Dict[str, object]:
    """马氏距离型健康指数[5][6].

    :math:`D^2(x)=(x-\\mu)^T\\Sigma^{-1}(x-\\mu)`；
    健康指数 :math:`HI=100\\exp\\left(-\\frac{D^2}{2\\chi^2_{0.95}(p)}\\right)`，
    即离"健康基线"越远（D² 越大）健康度越低，D² 达到 95% 分位时衰减到约 60.7 分（≈失效阈值）。

    ``Σ`` 用样本协方差 + ``shrinkage·I`` 收缩（特征数接近或超过样本数时防止奇异，
    notes-A 明确指出马氏距离在共线/小样本下 Σ⁻¹ 不稳定）。
    """
    X = np.asarray(X, dtype=float)
    if X.ndim == 1:
        X = X.reshape(1, -1)
    R = np.asarray(ref, dtype=float) if ref is not None else X
    if R.ndim == 1:
        R = R.reshape(1, -1)
    mu = R.mean(axis=0)
    if R.shape[0] > 1:
        S = np.cov(R, rowvar=False)
    else:
        S = np.eye(R.shape[1])
    S = np.atleast_2d(S)
    S = S + shrinkage * np.trace(S) / max(S.shape[0], 1) * np.eye(S.shape[0])
    try:
        Sinv = np.linalg.inv(S)
    except np.linalg.LinAlgError:
        Sinv = np.linalg.pinv(S)
    d = X - mu
    d2 = np.einsum("ij,jk,ik->i", d, Sinv, d)
    d2 = np.clip(d2, 0.0, None)
    p = X.shape[1]
    chi2 = _chi2_quantile_95(p)
    hi = 100.0 * np.exp(-d2 / (2.0 * chi2))
    return {"hi": [float(v) for v in hi], "d2": [float(v) for v in d2],
            "chi2_95": chi2, "mean": [float(v) for v in mu]}


def pca_health(X: Sequence[Sequence[float]], var_ratio: float = 0.95) -> Dict[str, object]:
    """PCA 主成分融合健康指数[6].

    标准化后做 SVD，取累计方差贡献 ≥ ``var_ratio`` 的主成分，
    用主成分空间的加权距离构造与马氏距离同形的健康指数（同一映射函数，
    便于与 :func:`mahalanobis_health` 对比）。
    """
    X = np.asarray(X, dtype=float)
    if X.ndim == 1:
        X = X.reshape(1, -1)
    mu = X.mean(axis=0)
    sd = X.std(axis=0, ddof=1) if X.shape[0] > 1 else np.ones(X.shape[1])
    sd = np.where(sd > 1e-12, sd, 1.0)
    Z = (X - mu) / sd
    U, S, Vt = np.linalg.svd(Z, full_matrices=False)
    var = (S ** 2) / max(Z.shape[0] - 1, 1)
    ratio = var / max(var.sum(), 1e-12)
    cum = np.cumsum(ratio)
    k = int(np.searchsorted(cum, var_ratio) + 1)
    k = max(1, min(k, Vt.shape[0]))
    scores = Z @ Vt[:k].T
    d2 = np.sum((scores / np.where(S[:k] / math.sqrt(max(Z.shape[0] - 1, 1)) > 1e-12,
                                   S[:k] / math.sqrt(max(Z.shape[0] - 1, 1)), 1.0)) ** 2, axis=1)
    hi = 100.0 * np.exp(-d2 / (2.0 * _chi2_quantile_95(k)))
    return {"hi": [float(v) for v in hi], "n_components": k,
            "explained_ratio": [float(v) for v in ratio[:k]],
            "loadings": [[float(v) for v in row] for row in Vt[:k]]}


# ---------------------------------------------------------------------------
# 模糊综合评判
# ---------------------------------------------------------------------------
#: 5 个健康等级的梯形隶属度参数 (a, b, c, d)：x<=a 或 x>=d 时隶属度 0
LEVEL_SETS: Dict[int, Tuple[float, float, float, float]] = {
    1: (85.0, 92.0, 100.0, 100.0),   # 优
    2: (70.0, 78.0, 85.0, 92.0),     # 良
    3: (55.0, 63.0, 70.0, 78.0),     # 中
    4: (35.0, 45.0, 55.0, 63.0),     # 差
    5: (0.0, 0.0, 35.0, 45.0),       # 故障
}
#: 各等级代表分值（用于加权平均清晰化）
LEVEL_CENTERS = {1: 95.0, 2: 81.5, 3: 66.5, 4: 50.0, 5: 20.0}
LEVEL_NAMES = {1: "优", 2: "良", 3: "中", 4: "差", 5: "故障"}


def trapezoid_membership(x: float, params: Tuple[float, float, float, float]) -> float:
    """梯形隶属度函数 μ(x)（Zadeh 模糊集[4]）.

    ::

               0,                x <= a
        (x-a)/(b-a),          a < x < b
        mu =   1,                 b <= x <= c
        (d-x)/(d-c),          c < x < d
               0,                x >= d
    """
    a, b, c, d = params
    if x <= a or x >= d:
        return 0.0
    if x < b:
        return (x - a) / (b - a) if b > a else 1.0
    if x <= c:
        return 1.0
    return (d - x) / (d - c) if d > c else 1.0


def fuzzy_evaluate(scores: Sequence[float], weights: Sequence[float],
                   level_sets: Optional[Dict[int, Tuple[float, float, float, float]]] = None
                   ) -> Dict[str, object]:
    """模糊综合评判 B = W ∘ R（取 M(·,+) 算子）[3][4].

    1. 由各维度得分与隶属度函数构造评价矩阵 ``R = [r_il]``（第 i 个维度对第 l 个等级的隶属度）；
    2. 加权合成 :math:`B_l=\\sum_i w_i r_{il}`；
    3. 定级：**同时**给出最大隶属度法定级与加权平均法清晰化分值
       （notes-C 指出加权平均法比最大隶属度法稳健，故以加权平均分为准）。

    返回 ``{"membership": {...}, "level_max": int, "level_weighted": int, "crisp_score": float}``。
    """
    sets = level_sets or LEVEL_SETS
    s = np.asarray(scores, dtype=float)
    w = np.asarray(weights, dtype=float)
    w = w / w.sum() if w.sum() > 0 else np.full(w.size, 1.0 / w.size)
    levels = sorted(sets.keys())
    R = np.zeros((s.size, len(levels)))
    # R-06：梯形隶属度在 x<=a 或 x>=d 时为 0，导致 x=100（满分）所有等级隶属度全 0。
    # 端点必须归入端点等级：x >= 最高等级的 c → 优；x <= 最低等级的 b → 故障。
    top_level = max(levels, key=lambda lv: LEVEL_CENTERS[lv])      # 等级 key 升序不代表优劣
    bottom_level = min(levels, key=lambda lv: LEVEL_CENTERS[lv])
    top_idx = levels.index(top_level)
    bottom_idx = levels.index(bottom_level)
    top_c = float(sets[top_level][2])
    bottom_b = float(sets[bottom_level][1])
    for j, val in enumerate(s):
        for l_i, l in enumerate(levels):
            R[j, l_i] = trapezoid_membership(float(val), sets[l])
        if float(val) >= top_c:
            R[j, top_idx] = 1.0
        if float(val) <= bottom_b:
            R[j, bottom_idx] = 1.0
    B = w @ R
    total = float(B.sum())
    Bn = B / total if total > 1e-12 else np.full(len(levels), 1.0 / len(levels))
    level_max = int(levels[int(np.argmax(Bn))])
    crisp = float(sum(Bn[i] * LEVEL_CENTERS[levels[i]] for i in range(len(levels))))
    level_weighted = min(levels, key=lambda l: abs(LEVEL_CENTERS[l] - crisp))
    return {
        "membership": {LEVEL_NAMES[levels[i]]: float(Bn[i]) for i in range(len(levels))},
        "level_max": level_max, "level_max_name": LEVEL_NAMES[level_max],
        "level_weighted": level_weighted, "level_weighted_name": LEVEL_NAMES[level_weighted],
        "crisp_score": crisp,
        "normalized": bool(abs(total - 1.0) > 1e-6),
    }


# ---------------------------------------------------------------------------
# 低频设备五维评分
# ---------------------------------------------------------------------------
@dataclass
class DeviceEventData:
    """单台设备的低频事件数据（与数据库表一一对应）."""
    device_id: int
    device_code: str = ""
    device_name: str = ""
    device_model: str = ""
    dept_name: str = ""
    lifecycle_stage_name: str = "使用"
    category: str = ""
    importance_level: int = 3
    design_life_hours: float = 0.0
    accumulated_hours: float = 0.0
    run_logs: List[dict] = field(default_factory=list)       # phm_run_log
    maintenances: List[dict] = field(default_factory=list)   # phm_maintenance_record
    faults: List[dict] = field(default_factory=list)         # phm_fault_record
    perf_series: Optional[Tuple[Sequence[float], Sequence[float]]] = None  # (t, metric)


class LowFreqHealthEvaluator:
    """低频/事件型数据的五维健康度评估器（技术路线"分支 B"）.

    用法::

        ev = LowFreqHealthEvaluator(rule)          # rule 见 phm.config.HealthRule
        scores = [ev.dimension_scores(d) for d in devices]        # 先算各设备维度分
        ev.calibrate(scores)                       # 用样本矩阵算熵权 + 组合赋权
        result = ev.evaluate(devices[0])           # 得到最终健康指数
    """

    def __init__(self, rule: Optional[HealthRule] = None,
                 ahp_matrix: Optional[Sequence[Sequence[float]]] = None,
                 alpha: Optional[float] = None, weight_floor: float = 0.03):
        self.rule = rule or HealthRule()
        self.ahp = ahp_weights(ahp_matrix or self.rule.ahp_matrix or DEFAULT_AHP_MATRIX)
        self.alpha = alpha
        self.weight_floor = weight_floor
        self.weights: Optional[List[float]] = None
        self.entropy_detail: Optional[dict] = None

    # ---------------- 各维度得分 ----------------
    def dimension_scores(self, d: DeviceEventData) -> Dict[str, Optional[float]]:
        """返回 5 个维度的得分（0~100）；数据不足以评估的维度返回 ``None``（后续重新归一化权重）."""
        out: Dict[str, Optional[float]] = {}
        out["run"] = self._score_run(d)
        out["maint"] = self._score_maint(d)
        out["fault"] = self._score_fault(d)
        out["env"] = self._score_env(d)
        out["perf"] = self._score_perf(d)
        return out

    # -- run：寿命消耗率 + 启停强度 + 负载 ---------------------------------
    def _score_run(self, d: DeviceEventData) -> Optional[float]:
        if not d.design_life_hours or d.design_life_hours <= 0:
            return None
        R = min(d.accumulated_hours / d.design_life_hours, 1.5)
        base = 100.0 * (1.0 - R)
        if d.run_logs:
            starts = np.asarray([float(r.get("start_count", 0) or 0) for r in d.run_logs])
            loads = np.asarray([float(r.get("load_ratio") or 0.0) for r in d.run_logs])
            start_intensity = float(np.mean(starts)) if starts.size else 0.0
            # 启停强度惩罚：日均启停 >2 次开始扣分，>6 次扣满 20 分
            pen_start = 20.0 * min(1.0, max(0.0, (start_intensity - 2.0) / 4.0))
            mean_load = float(np.mean(loads)) if loads.size else 0.0
            # 重载惩罚：平均负载 >0.8 开始扣分，扣满 10 分
            pen_load = 10.0 * min(1.0, max(0.0, (mean_load - 0.8) / 0.2))
        else:
            pen_start = pen_load = 0.0
        return float(np.clip(base - pen_start - pen_load, 0.0, 100.0))

    # -- maint：维保依从性 ------------------------------------------------
    def _score_maint(self, d: DeviceEventData) -> Optional[float]:
        """维保依从性。

        ⚠️ 缺失语义（2026-10 评审 #4）：**没有维保记录 ≠ 维保不合规**。
        ``d.maintenances`` 为空时返回 ``None``（该维度不参与加权，权重重新归一化），
        并在 ``data_quality()`` 中标记 ``maintRecords=0/insufficient``；
        只有"存在维保记录但不合规"才扣分。
        """
        if not d.maintenances:
            return None
        plan_period = self._maint_period_days(d)
        window_days = float(self.rule.window_days)
        planned = max(1.0, window_days / plan_period)
        recs = [m for m in d.maintenances if str(m.get("maint_type", "")).upper()
                in ("MAINTAIN", "INSPECT", "CALIBRATE", "保养", "点检", "校准")]
        actual = float(len(recs))
        compliance = min(1.0, actual / planned)
        # 超期惩罚：最后一次保养距今天数 / 计划周期
        pen_overdue = 0.0
        if recs:
            dates = sorted([str(m.get("start_time", "")) for m in recs])
            last = dates[-1][:10]
            if d.run_logs:
                today = max(str(r.get("run_date", ""))[:10] for r in d.run_logs)
                try:
                    import datetime as _dt
                    gap = (_dt.date.fromisoformat(today) - _dt.date.fromisoformat(last)).days
                    pen_overdue = 20.0 * min(1.0, max(0.0, gap / plan_period - 1.0))
                except Exception:
                    pen_overdue = 0.0
        else:
            pen_overdue = 20.0
        # 计划内维保比例
        plan_ratio = (sum(1 for m in recs if int(m.get("plan_flag", 0) or 0) == 1) / actual) if actual else 0.0
        score = 100.0 * compliance - pen_overdue - 10.0 * (1.0 - plan_ratio)
        return float(np.clip(score, 0.0, 100.0))

    def _maint_period_days(self, d: DeviceEventData) -> float:
        """维保周期：重要度越高周期越短（重要度 5 → 30 天，1 → 180 天）."""
        imp = int(d.importance_level or 3)
        return float(MAINT_BASE_PERIOD_DAYS * (5 - imp + 1) / 5.0 if imp <= 5 else MAINT_BASE_PERIOD_DAYS)

    # -- fault：加权故障频次 + MTBF + 停机 --------------------------------
    def _score_fault(self, d: DeviceEventData) -> Optional[float]:
        """故障历史评分。

        ⚠️ 缺失语义（2026-10 评审 #4）：无故障记录可能是"真的没故障"，也可能是"故障数据没采集"。
        若设备**既无故障记录也无任何维保/维修记录**，无法区分两者 → 返回 ``None``（未知、不参与加权）；
        有事件类记录（维保/维修）而无故障 → 视为"确实未发生故障"。
        """
        if not d.faults:
            event_records = [m for m in d.maintenances if str(m.get("maint_type", "")).upper()
                             in ("REPAIR", "MAINTAIN", "INSPECT", "CALIBRATE", "更换", "维修")]
            if not event_records:
                return None
        if not d.faults and not d.run_logs:
            return None
        weighted = 0.0
        downtime = 0.0
        for f in d.faults:
            lvl = int(f.get("fault_level", 2) or 2)
            weighted += FAULT_LEVEL_WEIGHTS.get(lvl, 1.0)
            downtime += float(f.get("downtime_hours") or 0.0)
        # 指数衰减项：加权故障次数越多得分越低（k=0.35 → 1 次一般故障约 -29 分）
        decay = 100.0 * math.exp(-0.35 * weighted)
        # MTBF 项
        run_hours = float(sum(float(r.get("run_hours") or 0.0) for r in d.run_logs))
        window_days = max(1.0, float(self.rule.window_days))
        if d.faults:
            mtbf_h = run_hours / max(len(d.faults), 1)
        else:
            # 无故障：用累计运行小时作为删失下限（右删失）
            mtbf_h = max(run_hours, MTBF_BASELINE_HOURS)
        mtbf_score = 100.0 * min(1.0, mtbf_h / MTBF_BASELINE_HOURS)
        # 停机惩罚：停机占比超过 1% 开始扣分（最多 10 分）
        down_ratio = downtime / max(window_days * 24.0, 1.0)
        pen_down = 10.0 * min(1.0, max(0.0, down_ratio / 0.02))
        score = 0.6 * decay + 0.4 * mtbf_score - pen_down
        return float(np.clip(score, 0.0, 100.0))

    # -- env：温湿度越限 ---------------------------------------------------
    def _score_env(self, d: DeviceEventData) -> Optional[float]:
        if not d.run_logs:
            return None
        temps = np.asarray([float(r["env_temp"]) for r in d.run_logs if r.get("env_temp") is not None])
        hums = np.asarray([float(r["env_humidity"]) for r in d.run_logs if r.get("env_humidity") is not None])
        if temps.size == 0 and hums.size == 0:
            return None
        out_count = 0
        total = 0
        if temps.size:
            out_count += int(np.sum((temps < ENV_TEMP_RANGE[0]) | (temps > ENV_TEMP_RANGE[1])))
            total += temps.size
        if hums.size:
            out_count += int(np.sum((hums < ENV_HUMIDITY_RANGE[0]) | (hums > ENV_HUMIDITY_RANGE[1])))
            total += hums.size
        ratio = out_count / max(total, 1)
        # 越限比例惩罚（60 分封顶）+ 极端温度幅度惩罚
        pen = 60.0 * min(1.0, ratio / 0.2)
        if temps.size:
            excess = max(0.0, float(np.max(temps)) - ENV_TEMP_RANGE[1])
            pen += 20.0 * min(1.0, excess / 10.0)
        return float(np.clip(100.0 - pen, 0.0, 100.0))

    # -- perf：性能趋势 ----------------------------------------------------
    def _score_perf(self, d: DeviceEventData) -> Optional[float]:
        if not d.perf_series:
            return None
        t, x = d.perf_series
        t = np.asarray(t, dtype=float)
        x = np.asarray(x, dtype=float)
        if x.size < 5:
            return None
        mon = monotonicity(x)
        tre = trendability(t, x)
        rob = robustness(t, x)
        # 归一化退化增量：相对首值的变化比例
        delta = float(x[-1] - x[0]) / (abs(float(x[0])) + 1e-9)
        direction = str(getattr(self.rule, "perf_direction", "deviation")).lower()
        if direction == "increasing_worse":
            degrade_raw = max(0.0, delta)          # 越大越差
        elif direction == "decreasing_worse":
            degrade_raw = max(0.0, -delta)         # 越小越差（效率/压力/精度类）
        else:
            degrade_raw = abs(delta)               # 默认：两个方向的显著偏离都视为退化信号
        degrade = min(1.0, degrade_raw / 0.5)      # 变化 50% 视为完全退化
        # 强单调退化趋势额外加权（单调性/趋势性此前计算了却未参与评分）
        trend_boost = 0.15 * max(0.0, float(mon)) if degrade > 0 else 0.0
        score = 100.0 * (1.0 - 0.7 * min(1.0, degrade + trend_boost)) - 15.0 * (1.0 - rob)
        return float(np.clip(score, 0.0, 100.0))

    def data_quality(self, d: DeviceEventData) -> dict:
        """数据质量与维度可用性（与分数分离输出，避免"缺数据"被当作"确定状态"）.

        ``dimension_status`` 取值：``computed``（有数据参与评分）/ ``insufficient``（数据缺失，已排除）。
        """
        dims = {
            "run": len(d.run_logs) > 0,
            "maint": len(d.maintenances) > 0,
            "fault": bool(d.faults) or any(
                str(m.get("maint_type", "")).upper() in ("REPAIR", "MAINTAIN", "INSPECT", "CALIBRATE",
                                                        "更换", "维修")
                for m in d.maintenances),
            "env": any(r.get("env_temp") is not None or r.get("env_humidity") is not None
                       for r in d.run_logs),
            "perf": bool(d.perf_series and len(d.perf_series[1]) >= 5),
        }
        return {
            "records": {"runLogs": len(d.run_logs), "maintenances": len(d.maintenances),
                        "faults": len(d.faults)},
            "dimensionStatus": {k: ("computed" if v else "insufficient") for k, v in dims.items()},
            "missingReason": {k: ("no data" if not v else None) for k, v in dims.items()},
            "windowDays": int(self.rule.window_days),
        }

    # ---------------- 权重标定 ----------------
    def calibrate(self, score_matrix: Sequence[Dict[str, Optional[float]]]) -> Dict[str, object]:
        """用**多台设备**的维度得分矩阵标定组合权重（AHP + 熵权 + 下限保护）.

        缺失维度在熵权计算时用该列均值填补（并在最终评分时对缺失维度做权重重归一化）。
        """
        rows = []
        for r in score_matrix:
            rows.append([float(r.get(k) if r.get(k) is not None else np.nan) for k in DIM_ORDER])
        X = np.asarray(rows, dtype=float)
        if X.size == 0:
            X = np.full((1, len(DIM_ORDER)), 50.0)
        # 逐列求有效均值（避免某维度在所有设备上都缺失时出现 nanmean 的空切片告警）
        col_mean = np.asarray([
            float(np.mean(col[~np.isnan(col)])) if np.any(~np.isnan(col)) else 50.0
            for col in X.T
        ], dtype=float)
        inds = np.where(~np.isfinite(X))
        X[inds] = np.take(col_mean, inds[1])
        ent = entropy_weight(X)
        w_ahp = self.ahp["weights"]
        alpha = self.alpha if self.alpha is not None else adaptive_alpha(X.shape[0], float(self.ahp["CR"]))
        w = combined_weights(w_ahp, ent["weights"], alpha=alpha, floor=self.weight_floor)
        self.weights = w
        self.entropy_detail = {"entropy": ent, "alpha": alpha, "ahp": self.ahp}
        return {"weights": dict(zip(DIM_ORDER, w)), "alpha": alpha,
                "ahp_weights": dict(zip(DIM_ORDER, w_ahp)),
                "entropy_weights": dict(zip(DIM_ORDER, ent["weights"])),
                "CR": self.ahp["CR"], "consistent": self.ahp["consistent"],
                "n_samples": int(X.shape[0])}

    # ---------------- 最终评分 ----------------
    def evaluate(self, d: DeviceEventData, scores: Optional[Dict[str, Optional[float]]] = None,
                 thresholds: Optional[List[tuple]] = None) -> Dict[str, object]:
        """单台设备最终健康指数.

        缺失维度（``None``）不参与加权，权重在可用维度上重新归一化，
        并在结果里如实标注 ``missingDims``（避免"没数据却给高分"的误导）。
        """
        scores = scores or self.dimension_scores(d)
        w_dict = dict(zip(DIM_ORDER, self.weights)) if self.weights else dict(DEFAULT_DIM_WEIGHTS)
        avail = {k: v for k, v in scores.items() if v is not None}
        if not avail:
            raise ValueError("无任何可用维度数据，无法评分")
        wsum = sum(w_dict.get(k, 0.0) for k in avail)
        if wsum <= 0:
            wsum = float(len(avail))
            w_used = {k: 1.0 / len(avail) for k in avail}
        else:
            w_used = {k: w_dict.get(k, 0.0) / wsum for k in avail}
        hi = float(sum(w_used[k] * float(avail[k]) for k in avail))
        level, level_name = hi_to_level(hi, thresholds or self.rule.level_thresholds)

        # 退化阶段：HI 低于阈值 → CRITICAL；HI 偏低或性能趋势显著单调 → DEGRADING；否则 NORMAL
        perf = scores.get("perf")
        mon = None
        if d.perf_series:
            mon = monotonicity(np.asarray(d.perf_series[1], dtype=float))
        if hi < self.rule.rul_threshold:
            stage = "CRITICAL"
        elif hi < 75.0 or (mon is not None and mon >= DEGRADING_MONOTONICITY) or (
                perf is not None and perf < 70.0):
            stage = "DEGRADING"
        else:
            stage = "NORMAL"

        sub_scores = []
        for k in DIM_ORDER:
            v = scores.get(k)
            sub_scores.append({
                "key": k, "name": DIM_NAMES[k],
                "score": None if v is None else round(float(v), 2),
                "weight": round(float(w_used.get(k, 0.0)), 4),
                "detail": self._detail(k, d, v),
            })
        # 主要扣分项：加权扣分 = w * (100 - score)
        factors = []
        for k in avail:
            deduction = w_used[k] * (100.0 - float(avail[k]))
            if deduction <= 0.5:
                continue
            factors.append({"name": DIM_NAMES[k], "key": k,
                            "contribution": -round(deduction, 2),
                            "suggestion": self._suggestion(k, d, float(avail[k]))})
        factors.sort(key=lambda f: f["contribution"])

        # 模糊综合评判（用于等级复核与置信度）
        fuzzy = fuzzy_evaluate([float(avail[k]) for k in DIM_ORDER if k in avail],
                               [w_used[k] for k in DIM_ORDER if k in avail])
        return {
            "deviceInfo": {
                "deviceId": d.device_id, "deviceName": d.device_name, "deviceCode": d.device_code,
                "deviceModel": d.device_model, "deptName": d.dept_name,
                "lifecycleStageName": d.lifecycle_stage_name, "category": d.category,
            },
            "hiScore": round(hi, 2),
            "healthLevel": level, "healthLevelName": level_name,
            "degradationStage": stage,
            "method": self.rule.method,
            "modelVersion": "hi-combined-v1",
            "subScores": sub_scores,
            "topFactors": factors[:3],
            "missingDims": [k for k in DIM_ORDER if scores.get(k) is None],
            "monotonicity": None if mon is None else round(float(mon), 4),
            "trendability": None if not d.perf_series else round(
                float(trendability(d.perf_series[0], d.perf_series[1])), 4),
            "robustness": None if not d.perf_series else round(
                float(robustness(d.perf_series[0], d.perf_series[1])), 4),
            "fuzzy": fuzzy,
            "thresholdSource": "系统默认工程阈值（非国标；可按历史分位数标定，见 quantile_thresholds）",
        }

    @staticmethod
    def _detail(k: str, d: DeviceEventData, v: Optional[float]) -> str:
        if v is None:
            return "缺少该类数据，未参与评分"
        if k == "run":
            return (f"累计运行 {d.accumulated_hours:.0f}h / 设计 {d.design_life_hours:.0f}h"
                    f"（消耗率 {100 * d.accumulated_hours / max(d.design_life_hours, 1):.1f}%）")
        if k == "maint":
            return f"窗口内维保记录 {len(d.maintenances)} 条"
        if k == "fault":
            run_hours = sum(float(r.get("run_hours") or 0.0) for r in d.run_logs)
            mtbf = run_hours / max(len(d.faults), 1) if d.faults else run_hours
            return f"窗口内故障 {len(d.faults)} 次，MTBF≈{mtbf:.0f}h，停机 {sum(float(f.get('downtime_hours') or 0) for f in d.faults):.1f}h"
        if k == "env":
            return f"温湿度越限统计（正常区间 {ENV_TEMP_RANGE[0]:.0f}-{ENV_TEMP_RANGE[1]:.0f}℃ / {ENV_HUMIDITY_RANGE[0]:.0f}-{ENV_HUMIDITY_RANGE[1]:.0f}%RH）"
        if k == "perf":
            return "主监测指标退化趋势（单调性/趋势性/鲁棒性）"
        return ""

    @staticmethod
    def _suggestion(k: str, d: DeviceEventData, score: float) -> str:
        if k == "run":
            return "接近设计寿命，建议评估剩余寿命并纳入年度更换计划" if score < 60 else "关注累计运行与启停强度，保持现有使用强度"
        if k == "maint":
            return "存在维保超期或计划完成率不足，建议缩短点检周期并回补计划维保"
        if k == "fault":
            return "故障频次偏高，建议开展故障模式(FMEA)分析并针对高发故障模式制定专项措施"
        if k == "env":
            return "环境温湿度越限，建议加装环境调节或转移设备安装位置"
        if k == "perf":
            return "性能指标呈退化趋势，建议提高监测频次并安排趋势复核"
        return ""


def quantile_thresholds(hi_history: Sequence[float]) -> List[tuple]:
    """按设备自身历史健康指数的分位数标定等级阈值（有统计依据，优于引用不存在的标准）.

    映射：P75 以上为「优」、P50~P75「良」、P25~P50「中」、P10~P25「差」、P10 以下「故障」。
    返回格式与 :data:`phm.config.HEALTH_LEVEL_THRESHOLDS` 兼容。
    """
    h = np.asarray([x for x in hi_history if x is not None], dtype=float)
    if h.size < 20:
        raise ValueError("历史健康指数样本不足（<20），建议使用默认工程阈值")
    p10, p25, p50, p75 = (float(np.percentile(h, q)) for q in (10, 25, 50, 75))
    return [(p75, 1, "优"), (p50, 2, "良"), (p25, 3, "中"), (p10, 4, "差"), (0.0, 5, "故障")]


def fuse_with_reliability(hi_indicator: float, weibull_fit: Optional[dict] = None,
                          availability_value: Optional[float] = None,
                          t_now: Optional[float] = None, gamma: float = 0.7) -> Dict[str, object]:
    """指标驱动健康度与可靠性统计的融合（技术路线融合公式）.

    :math:`H_{final} = \\gamma H_{indicator} + (1-\\gamma) H_{reliability}`，
    其中

        H_reliability = 100 * R(t_now) = 100 * exp(-(t_now/η)^β)     （有威布尔参数时）
        H_reliability = 100 * A_i = 100 * MTBF/(MTBF+MTTR)            （仅有 MTBF/MTTR 时）

    ``γ=0.7`` 偏重指标驱动（notes-C 建议），因为指标数据维度更丰富；
    当可靠性数据缺失时 ``H_reliability`` 取 ``H_indicator``，融合结果不变。
    """
    h_rel = float(hi_indicator)
    basis = "无可靠性数据，未融合"
    if weibull_fit and t_now is not None:
        beta, eta = float(weibull_fit["beta"]), float(weibull_fit["eta"])
        h_rel = 100.0 * math.exp(-((max(t_now, 0.0) / eta) ** beta))
        basis = f"H_rel = 100·R(t) = 100·exp(-(t/η)^β)，t={t_now:.1f}, β={beta:.3f}, η={eta:.1f}"
    elif availability_value is not None:
        h_rel = 100.0 * float(availability_value)
        basis = "H_rel = 100·A_i（固有可用度）"
    fused = gamma * float(hi_indicator) + (1.0 - gamma) * h_rel
    return {"hiIndicator": round(float(hi_indicator), 2), "hiReliability": round(h_rel, 2),
            "hiFused": round(fused, 2), "gamma": gamma, "basis": basis}


def _causal_ma(x: np.ndarray, window: int) -> np.ndarray:
    """因果滑动平均：``y[i]`` 只使用 ``x[0..i]``（在线可用，且不改变因果结构）."""
    w = max(int(window), 1)
    if w <= 1 or x.size <= 1:
        return np.asarray(x, dtype=float).copy()
    c = np.cumsum(np.concatenate([[0.0], np.asarray(x, dtype=float)]))
    out = np.empty(x.size, dtype=float)
    for i in range(x.size):
        lo = max(0, i - w + 1)
        out[i] = (c[i + 1] - c[lo]) / float(i + 1 - lo)
    return out


def build_degradation_series(device: DeviceEventData, window: int = 14) -> Tuple[np.ndarray, np.ndarray]:
    """由低频运行/故障记录构造**单调退化序列**，作为 RUL 模型的输入.

    退化量定义（**D=0 全新，D=1 表示设计寿命耗尽**）::

        D(t) = (累计运行小时 / 设计寿命)                          # 寿命消耗（主导项，量纲明确）
             + 0.25 * (累积加权故障损伤 - 保养回退量)              # 故障与维保的等效损伤

    这样定义的关键好处：**首达阈值 w=1.0 有明确物理含义**——
    即"设计寿命被耗尽（或被故障损伤提前耗尽）"，因此 RUL 天然被限制在剩余设计寿命附近，
    不会出现"剩余寿命 33 年 > 设计寿命 10 年"这种自相矛盾的结果。
    （本工程初版曾用 ``0.6*寿命消耗 + 0.4*故障损伤``，导致失效阈值 1.0 无物理语义、
    RUL 被高估到 12000 天，此处系数即针对该缺陷修正。）

    故障损伤按等级加权并**累积保持**（损伤不可逆），保养按重要度回退一部分；
    最后做 ``window`` 日滑动平均降噪，并取累积最大值保证单调不减。
    返回 ``(t_days, D)``，可直接送入 :class:`phm.models.wiener.RandomEffectsWiener` 或粒子滤波。
    """
    if not device.run_logs:
        raise ValueError("缺少运行记录，无法构造退化序列")
    import datetime as _dt

    logs = sorted(device.run_logs, key=lambda r: str(r.get("run_date", "")))
    t0 = _dt.date.fromisoformat(str(logs[0]["run_date"])[:10])
    design = float(device.design_life_hours or 0.0) or max(
        sum(float(r.get("run_hours") or 0.0) for r in logs), 1.0)
    faults_by_date: Dict[str, float] = {}
    for f in device.faults:
        d = str(f.get("occur_time", ""))[:10]
        faults_by_date[d] = faults_by_date.get(d, 0.0) + FAULT_LEVEL_WEIGHTS.get(
            int(f.get("fault_level", 2) or 2), 1.0)
    maint_by_date: Dict[str, float] = {}
    for m in device.maintenances:
        d = str(m.get("start_time", ""))[:10]
        maint_by_date[d] = maint_by_date.get(d, 0.0) + 1.0

    cum_h = 0.0
    damage = 0.0
    ts, xs = [], []
    for r in logs:
        day = str(r.get("run_date", ""))[:10]
        cum_h += float(r.get("run_hours") or 0.0)
        damage += faults_by_date.get(day, 0.0)
        damage = max(0.0, damage - 0.25 * maint_by_date.get(day, 0.0))
        life_ratio = cum_h / design
        d_val = life_ratio + 0.25 * damage
        ts.append((_dt.date.fromisoformat(day) - t0).days)
        xs.append(d_val)
    t = np.asarray(ts, dtype=float)
    x = np.asarray(xs, dtype=float)
    # 降噪必须是**因果**的（只用过去），并且不能压低故障尖峰：
    # 旧实现用居中卷积 + 边界补零，会把一次严重故障的尖峰削平，导致阈值永远不触发。
    # 现在：因果滑动平均 → 与原始序列取逐点最大（保留尖峰）→ 累积最大（单调不减）。
    if x.size >= window and window > 1:
        x = _causal_ma(x, window)
    x = np.maximum.accumulate(np.maximum(x, np.asarray(xs, dtype=float)))
    return t, x
