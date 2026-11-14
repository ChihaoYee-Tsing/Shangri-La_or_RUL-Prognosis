"""可靠性统计：威布尔分布（含右删失）、MTBF/MTTR/可用度、NHPP 幂律趋势检验.

为什么这是本系统的主力模型
--------------------------
实验室设备绝大多数**没有高频监测数据**，能拿到的是「运行时长、启停次数、维保记录、
故障历史」等低频/事件型数据（见 docs/02 与 research/notes-C）。在这种数据条件下：

* 单台设备的故障次数往往只有 0~3 次，**逐台拟合没有统计意义**，必须按
  「设备型号/类别（最小可维护单元）」聚合；
* **必须处理右删失**：未发生故障的设备不能从样本中丢弃，否则 MTBF 被严重低估；
* 只有当形状参数 :math:`\\beta>1`（进入耗损期）时，退化才是"耗损性"的，
  才适合做寿命预测；:math:`\\beta\\le 1` 属于早期失效/随机失效，应判断为
  「不具备耗损性退化特征」而不是硬报一个寿命数字。

理论依据
--------
[1] Weibull W. A statistical distribution function of wide applicability.
    Journal of Applied Mechanics, 1951, 18(3): 293-297.
[2] Nelson W. Applied Life Data Analysis. Wiley, 1982.（右删失数据的 MLE 与可靠性推断）
[3] 张刘洋, 王庆梅, 屈太梅, 康娟. 基于非齐次泊松过程的康复诊疗设备可靠性建模研究.
    中国医学装备, 2024, 21(7): 122-127.  DOI: 10.3969/j.issn.1672-8270.2024.07.022
    —— 浴盆曲线 + NHPP 幂律 + 最小二乘趋势检验的工程落地案例。
[4] 杨柳青, 吴明伟, 苏立楠, 等. 基于威布尔分布的医疗设备预测性维护方法研究.
    中国数字医学, 2025, 20(4).  —— 纯故障记录驱动的 Weibull → MLE → K-S → MTBF 流程。
[5] GB/T 5080.7-1986《设备可靠性试验 恒定失效率假设下的失效率与平均无故障时间的验证试验方案》
    —— MTBF 验证方法（采标 IEC 60605-7）。
[6] GB/T 40571-2021《智能服务 预测性维护 通用要求》—— 预测性维护的功能集与流程。
"""
from __future__ import annotations

import math
from dataclasses import dataclass, asdict
from typing import Dict, List, Optional, Sequence, Tuple

import numpy as np

__all__ = [
    "WeibullFit", "weibull_fit", "weibull_cdf", "weibull_sf", "weibull_hf", "weibull_pdf",
    "b_life", "conditional_median_residual_life", "bathtub_stage",
    "mtbf", "mttr", "availability", "nhpp_power_law", "laplace_trend_test", "reliability_report",
]

_LOG2PI = math.log(2.0 * math.pi)


def _lanczos_gamma(z: float) -> float:
    """Lanczos 近似的 Γ(z)，用于 MTBF = η·Γ(1+1/β)（g=7, n=9，相对误差 <1e-13）."""
    g = 7.0
    c = [0.99999999999980993, 676.5203681218851, -1259.1392167224028,
         771.32342877765313, -176.61502916214059, 12.507343278686905,
         -0.13857109526572012, 9.9843695780195716e-6, 1.5056327351493116e-7]
    if z < 0.5:
        return math.pi / (math.sin(math.pi * z) * _lanczos_gamma(1.0 - z))
    z -= 1.0
    x = c[0]
    for i in range(1, 9):
        x += c[i] / (z + i)
    t = z + g + 0.5
    return math.sqrt(2 * math.pi) * t ** (z + 0.5) * math.exp(-t) * x


# ---------------------------------------------------------------------------
# 威布尔分布基础函数
# ---------------------------------------------------------------------------
def weibull_cdf(t, beta: float, eta: float):
    """累积失效概率 F(t) = 1 - exp(-(t/η)^β)."""
    t = np.asarray(t, dtype=float)
    return 1.0 - np.exp(-np.power(np.clip(t, 0, None) / eta, beta))


def weibull_sf(t, beta: float, eta: float):
    """可靠度（生存函数）R(t) = exp(-(t/η)^β)."""
    t = np.asarray(t, dtype=float)
    return np.exp(-np.power(np.clip(t, 0, None) / eta, beta))


def weibull_hf(t, beta: float, eta: float):
    """失效率函数 h(t) = (β/η)·(t/η)^(β-1)：β>1 递增（耗损期），β<1 递减（早期失效）."""
    t = np.asarray(t, dtype=float)
    t = np.clip(t, 1e-12, None)
    return (beta / eta) * np.power(t / eta, beta - 1.0)


def weibull_pdf(t, beta: float, eta: float):
    t = np.asarray(t, dtype=float)
    t = np.clip(t, 1e-12, None)
    return (beta / eta) * np.power(t / eta, beta - 1.0) * np.exp(-np.power(t / eta, beta))


@dataclass
class WeibullFit:
    """威布尔 MLE 拟合结果."""
    beta: float                 # 形状参数
    eta: float                  # 尺度参数（特征寿命，R(η)=e^{-1}≈36.8%）
    n_failures: int             # 失效（故障）样本数
    n_censored: int             # 右删失（未故障）样本数
    loglik: float
    mtbf: float                 # = η·Γ(1+1/β)
    b10: float                  # 10% 失效寿命
    b50: float                  # 中位寿命
    ks_stat: float              # Kolmogorov-Smirnov 统计量（拟合优度，越小越好）
    ks_critical: float          # 0.05 显著性水平下的近似临界值
    stage: str                  # 浴盆曲线阶段
    stage_note: str
    beta_at_bound: bool = False  # β 是否撞到搜索边界（说明样本间隔过于一致，形状参数不可辨识）

    def to_dict(self) -> dict:
        return asdict(self)


def _weibull_profile(beta: float, times: np.ndarray, is_fail: np.ndarray) -> Tuple[float, float, float]:
    """给定 β 的剖面似然：解析求 η 的最优值，返回 (loglik, eta, 0)。

    右删失数据的对数似然::

        l(β,η) = Σ_{失效} [ ln β - β ln η + (β-1) ln t_i - (t_i/η)^β ]
                 + Σ_{删失} [ -(t_i/η)^β ]

    对 η 求导置零得 :math:`\\hat\\eta = \\left( \\sum_{所有样本} t_i^\\beta / r \\right)^{1/\\beta}`，
    r 为失效样本数。
    """
    r = int(np.sum(is_fail))
    if r == 0:
        return -math.inf, math.nan, 0.0
    tb = np.power(np.clip(times, 1e-12, None), beta)
    eta = float((np.sum(tb) / r) ** (1.0 / beta))
    t_fail = times[is_fail]
    ll = (r * math.log(beta) - r * beta * math.log(eta)
          + (beta - 1.0) * float(np.sum(np.log(np.clip(t_fail, 1e-12, None))))
          - float(np.sum(tb)) / eta ** beta)
    return ll, eta, 0.0


def weibull_fit(times: Sequence[float], suspended: Optional[Sequence[float]] = None,
                beta_range: Tuple[float, float] = (0.05, 12.0), n_grid: int = 240) -> WeibullFit:
    """两参数威布尔 MLE（支持右删失），网格 + 黄金分割搜索 β.

    Parameters
    ----------
    times : 失效时间（故障间隔或寿命，单位任意，需一致）
    suspended : 右删失时间（到观测截止仍未故障的累计时间），可选但**强烈建议提供**，
        否则 MTBF 会被低估。
    """
    times = np.asarray([t for t in times if t is not None and t > 0], dtype=float)
    if times.size < 2:
        raise ValueError("威布尔拟合至少需要 2 个失效样本")
    cens = np.asarray([t for t in (suspended if suspended is not None else [])
                       if t is not None and t > 0], dtype=float)
    all_t = np.concatenate([times, cens]) if cens.size else times
    is_fail = np.concatenate([np.ones(times.size, bool), np.zeros(cens.size, bool)])

    grid = np.linspace(beta_range[0], beta_range[1], n_grid)
    best = (-math.inf, None, math.nan)
    for b in grid:
        ll, eta, _ = _weibull_profile(float(b), all_t, is_fail)
        if np.isfinite(ll) and ll > best[0]:
            best = (ll, float(b), eta)
    if best[1] is None:
        raise ValueError("威布尔似然搜索失败")
    step = (beta_range[1] - beta_range[0]) / (n_grid - 1)
    lo, hi = max(beta_range[0], best[1] - step), min(beta_range[1], best[1] + step)
    inv_phi = (math.sqrt(5.0) - 1.0) / 2.0
    c, d = hi - inv_phi * (hi - lo), lo + inv_phi * (hi - lo)
    fc = _weibull_profile(c, all_t, is_fail)[0]
    fd = _weibull_profile(d, all_t, is_fail)[0]
    for _ in range(80):
        if hi - lo < 1e-6:
            break
        if fc > fd:
            hi, d, fd = d, c, fc
            c = hi - inv_phi * (hi - lo)
            fc = _weibull_profile(c, all_t, is_fail)[0]
        else:
            lo, c, fc = c, d, fd
            d = lo + inv_phi * (hi - lo)
            fd = _weibull_profile(d, all_t, is_fail)[0]
    beta = 0.5 * (lo + hi)
    ll, eta, _ = _weibull_profile(beta, all_t, is_fail)

    # K-S 统计量（仅对失效样本，拟合 CDF 与经验 CDF 的最大偏差）
    t_sorted = np.sort(times)
    n = t_sorted.size
    emp = np.arange(1, n + 1) / n
    fitted = weibull_cdf(t_sorted, beta, eta)
    ks = float(np.max(np.abs(fitted - emp)))
    ks_crit = float(1.36 / math.sqrt(n))          # α=0.05 的近似临界值

    stage, note = bathtub_stage(beta)
    at_bound = bool(beta <= beta_range[0] + 1e-6 or beta >= beta_range[1] - 1e-6)
    if at_bound:
        note = ("⚠ β 撞到搜索边界（样本间隔过于一致或样本量过小），形状参数不可辨识，"
                "β 与 MTBF/B10 只能视为量级参考；" + note)
    return WeibullFit(
        beta=float(beta), eta=float(eta),
        n_failures=int(times.size), n_censored=int(cens.size), loglik=float(ll),
        mtbf=float(eta * _lanczos_gamma(1.0 + 1.0 / beta)),
        b10=float(b_life(0.10, beta, eta)), b50=float(b_life(0.50, beta, eta)),
        ks_stat=ks, ks_critical=ks_crit, stage=stage, stage_note=note,
        beta_at_bound=at_bound,
    )


def b_life(p_fail: float, beta: float, eta: float) -> float:
    """B(p) 寿命：累积失效概率达到 p 的时间，:math:`B_p=\\eta\\,(-\\ln(1-p))^{1/\\beta}`."""
    if p_fail <= 0 or p_fail >= 1:
        raise ValueError("p_fail 必须位于 (0,1)")
    return eta * ((-math.log(1.0 - p_fail)) ** (1.0 / beta))


def conditional_median_residual_life(beta: float, eta: float, t_now: float) -> float:
    """条件中位剩余寿命（中位剩余寿命，MRL）.

    定义：使 :math:`R(t_{now}+\\Delta)/R(t_{now}) = 0.5` 的 Δ，即

        Delta = eta * [ (t_now/eta)^beta + ln 2 ]^{1/beta} - t_now

    这就是工程上"再能用多久（50% 可靠度）"的依据，可用于给出建议更换时点。
    """
    if t_now <= 0:
        t_now = 1e-9
    inner = (t_now / eta) ** beta + math.log(2.0)
    return float(eta * inner ** (1.0 / beta) - t_now)


def bathtub_stage(beta: float) -> Tuple[str, str]:
    """由形状参数判定浴盆曲线阶段（工程判据，非标准条文）."""
    if beta < 0.95:
        return "EARLY_FAILURE", "β<1：失效率递减，处于早期失效/磨合期（或存在质量缺陷筛查不足），不具备耗损性退化特征"
    if beta <= 1.05:
        return "RANDOM_FAILURE", "β≈1：失效率近似恒定，处于偶然失效期，故障由外部随机因素主导，寿命预测意义有限"
    if beta <= 2.0:
        return "WEAR_OUT_EARLY", "β>1：失效率递增，处于耗损期，可进行寿命预测与预防性更换"
    return "WEAR_OUT_STRONG", "β>2：失效率明显递增，耗损特征显著，强烈建议按 B10 寿命制定预防性更换计划"


# ---------------------------------------------------------------------------
# MTBF / MTTR / 可用度
# ---------------------------------------------------------------------------
def mtbf(failure_times: Sequence[float]) -> float:
    """平均故障间隔时间 MTBF = 总运行时长 / 故障次数（无删失时的朴素估计）."""
    ft = np.asarray([t for t in failure_times if t is not None and t > 0], dtype=float)
    if ft.size == 0:
        return float("inf")
    return float(np.mean(ft))


def mttr(repair_hours: Sequence[float]) -> float:
    """平均修复时间 MTTR = 总停机时间 / 维修次数."""
    rh = np.asarray([t for t in repair_hours if t is not None and t > 0], dtype=float)
    if rh.size == 0:
        return 0.0
    return float(np.mean(rh))


def availability(mtbf_value: float, mttr_value: float) -> float:
    """固有可用度 :math:`A_i = MTBF/(MTBF+MTTR)`."""
    denom = mtbf_value + mttr_value
    if denom <= 0 or not math.isfinite(denom):
        return float("nan")
    return float(mtbf_value / denom)


def laplace_trend_test(failure_times: Sequence[float], t_end: float) -> Dict[str, float]:
    """Laplace 趋势检验统计量（判断故障率是否随时间单调变化）.

    :math:`U = \\frac{\\frac1{n-1}\\sum_{i=1}^{n-1} t_i - T/2}{T\\sqrt{1/[12(n-1)]}}`

    ``|U| > 1.96`` 表示 5% 显著性水平下存在趋势。**符号语义**（Ascher & Feingold 1984，
    必须与同模块 :func:`nhpp_power_law` 自洽）：mean(t) > T/2 说明故障点偏向观测后期，
    即故障间隔越来越短、失效率递增 ⇒ ``U>0`` 退化；反之 ``U<0`` 说明故障间隔变长、
    可靠性在改善（``m<1``）。
    """
    t = np.sort(np.asarray([x for x in failure_times if x is not None and x > 0], dtype=float))
    n = t.size
    if n < 3:
        return {"U": 0.0, "n": float(n), "trend": "样本不足"}
    T = float(max(t_end, t[-1]))
    mean_prefix = float(np.mean(t[:-1]))
    denom = T * math.sqrt(1.0 / (12.0 * (n - 1)))
    U = (mean_prefix - T / 2.0) / denom if denom > 0 else 0.0
    trend = "无显著趋势"
    if abs(U) > 1.96:
        # 修正：原实现把两个文案写反了（U>0 时故障偏向后期、间隔在变短，是劣化；
        # U<0 时间隔在变长，是可靠性改善），与 nhpp_power_law 的 m 判定互相矛盾。
        trend = "故障间隔变短（存在退化趋势）" if U > 0 else "故障间隔变长（可靠性改善）"
    return {"U": float(U), "n": float(n), "trend": trend}


def nhpp_power_law(failure_times: Sequence[float], t_end: float) -> Dict[str, float]:
    """非齐次泊松过程(NHPP)幂律模型：:math:`\\Lambda(t)=(t/\\theta)^m`.

    MLE：:math:`\\hat m = n / \\sum_{i=1}^{n}\\ln(T/t_i)`，:math:`\\hat\\theta = T/n^{1/\\hat m}`。
    ``m > 1`` 表示故障强度递增（设备在劣化），``m < 1`` 表示递减（可靠性增长）[3]。

    同时给出对数线性回归形式 :math:`\\ln \\Lambda(t) = m\\ln t - m\\ln\\theta` 的
    最小二乘估计，便于与文献[3]对比。
    """
    t = np.sort(np.asarray([x for x in failure_times if x is not None and x > 0], dtype=float))
    n = t.size
    if n < 2:
        return {"m": float("nan"), "theta": float("nan"), "n": float(n), "verdict": "样本不足"}
    T = float(max(t_end, t[-1]))
    denom = float(np.sum(np.log(T / np.clip(t, 1e-12, None))))
    if denom <= 1e-12:
        # 所有故障时刻都等于观测截止时刻（例如按"累计运行小时/故障次数"聚合出的等间隔样本），
        # 此时幂律模型不可辨识，必须显式返回而**不能**除以 0。
        return {"m": float("nan"), "theta": float("nan"), "m_least_squares": float("nan"),
                "n": float(n), "verdict": "故障间隔完全相同或退化不可辨识，NHPP 幂律不适用"}
    m = n / denom
    theta = T / (n ** (1.0 / m)) if m > 0 else float("nan")
    # 最小二乘对照：以累积故障数作 Λ 的经验估计
    cum = np.arange(1, n + 1, dtype=float)
    A = np.vstack([np.log(np.clip(t, 1e-12, None)), np.ones(n)]).T
    coef, *_ = np.linalg.lstsq(A, np.log(cum), rcond=None)
    m_ls = float(coef[0])
    verdict = ("故障强度递增，设备处于劣化过程" if m > 1.05 else
               "故障强度近似恒定（随机失效）" if m >= 0.95 else
               "故障强度递减，可靠性在增长（或早期缺陷被剔除）")
    return {"m": float(m), "theta": float(theta), "m_least_squares": m_ls,
            "n": float(n), "verdict": verdict,
            "trend_m_interp": "m>1 劣化 / m≈1 随机 / m<1 改善"}


def reliability_report(intervals: Sequence[float], censored: Optional[Sequence[float]] = None,
                       repair_hours: Optional[Sequence[float]] = None,
                       t_end: Optional[float] = None) -> Dict[str, object]:
    """低频事件数据的可靠性综合报告（技术路线"分支 A"的完整输出）.

    流程：MTBF/MTTR/可用度 → Laplace 趋势检验 → NHPP 幂律 → 威布尔 MLE（含右删失）
    → B10/B50 → 条件中位剩余寿命 → 是否可做寿命预测的结论。
    """
    times = [float(x) for x in intervals if x is not None and x > 0]
    # 注意：不能用 ``censored or []`` —— np.ndarray 的真值判断会抛
    # "truth value of an array with more than one element is ambiguous"。
    cens = [float(x) for x in (censored if censored is not None else [])
            if x is not None and x > 0]
    rep_h = [float(x) for x in (repair_hours if repair_hours is not None else [])
             if x is not None and x > 0]
    out: Dict[str, object] = {
        "nFailures": len(times), "nCensored": len(cens),
        "mtbfNaive": mtbf(times) if times else None,
        "mttr": mttr(rep_h) if rep_h else None,
    }
    if out["mtbfNaive"] and out["mttr"]:
        out["availability"] = availability(float(out["mtbfNaive"]), float(out["mttr"]))
    if times:
        # 重要：Laplace 趋势检验与 NHPP 幂律的输入必须是**故障发生时刻（累积时间）**，
        # 而不是故障间隔；把间隔直接传进去会得到错误的 m 与 U（本项目初版即犯此错，
        # 且在"间隔全相同"时会导致除零）。
        T = float(t_end) if t_end else float(np.sum(times))
        cum = np.cumsum(np.asarray(times, dtype=float))
        out["laplace"] = laplace_trend_test(cum, T)
        out["nhpp"] = nhpp_power_law(cum, T)
    if len(times) >= 2:
        w = weibull_fit(times, cens)
        out["weibull"] = w.to_dict()
        out["conditionalMedianResidualLife"] = conditional_median_residual_life(
            w.beta, w.eta, float(max(times)))
        if w.beta_at_bound:
            # R-05：β 撞界通常意味着样本间隔过于一致/样本量过小，形状参数不可辨识。
            # 此时 B10 与"更换时点"只是搜索边界的产物，不能作为业务建议。
            out["predictable"] = False
            out["conclusion"] = (
                f"形状参数β={w.beta:.3f} 撞到搜索边界（样本间隔过于一致或样本量过小），"
                "形状参数不可辨识：**不给出 B10 或更换时点建议**；"
                "请补充真实故障时间戳/扩大聚合范围后重算")
        else:
            out["predictable"] = w.beta > 1.05
            out["conclusion"] = (
                f"形状参数β={w.beta:.3f}>{1.05}，处于耗损期，可用威布尔模型做寿命预测；"
                f"建议以 B10={w.b10:.1f} 作为预防性更换参考时点"
                if w.beta > 1.05 else
                f"形状参数β={w.beta:.3f}≤{1.05}，未呈现耗损性退化特征（{w.stage}），"
                f"不建议直接外推剩余寿命，应以状态监测与维保优化为主")
    else:
        out["predictable"] = False
        out["conclusion"] = "失效样本不足（<2），无法做威布尔寿命推断，请按型号/类别聚合后再评估"
    return out
