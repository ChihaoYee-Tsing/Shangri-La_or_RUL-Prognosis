"""退化阶段判定：首次预测时刻（FPT）+ 多阶段划分 + 参数级偏离度。

来源
----
* FPT 与"告警阈值 + 连续触发"：Lei et al. (2018), MSSP 104:799–834，§4.1 两阶段划分；
  连续触发是为了抗噪（单点尖峰不算"退化开始"），这一点在同事修订版里也验证过。
* 多阶段划分（K-means 聚类）：同文 §4.2；1D 情形用一维 Lloyd 迭代即可，无需 sklearn。
* 参数级偏离度（逐参数 z-score 热图）：回答"到底是什么参数在恶化"，弥补只看综合分的不足。
  规范化用**稳健统计（中位数/MAD）**，因为基线期常有心跳尖峰；常量参数显式置 0
  （否则除零会造出无穷大，这是本项目在熵权法上踩过的同类坑）。

与"我们的旧实现"的关系
----------------------
旧实现只按规则给出 NORMAL/DEGRADING/CRITICAL 三档；本模块提供更严谨的替代：
FPT 给出"退化从哪一刻开始"，K-means 给出"数据驱动的阶段边界"，两者都带降级处理。
"""
from __future__ import annotations

from typing import Dict, List, Optional, Sequence, Tuple

import numpy as np

#: 稳健标准化的常数：MAD → σ 的一致性系数（正态下 MAD ≈ 0.6745σ）
MAD_SCALE = 1.4826


def _as_1d(x: Sequence[float], name: str = "hi") -> np.ndarray:
    arr = np.asarray(x, dtype=float).ravel()
    if arr.size == 0:
        raise ValueError(f"{name} 为空")
    if not np.all(np.isfinite(arr)):
        raise ValueError(f"{name} 含 NaN/Inf")
    return arr


def detect_fpt(hi: Sequence[float], alarm_threshold: float, consecutive: int = 5,
               index_offset: int = 0) -> Dict[str, object]:
    """首次预测时刻（First Predicting Time）检测。

    规则：连续 `consecutive` 个点 ≥ `alarm_threshold` 才确认 FPT；单点/少点尖峰不算。
    这是抗噪的关键——否则一次测量尖峰就会把"退化起点"提前几十个采样点。

    参数
    ----
    hi : 健康指标序列（0=健康，1=失效），或任意单调可比的退化指标
    alarm_threshold : 告警阈值（> 0）
    consecutive : 连续触发点数（≥1）
    index_offset : 返回的 fpt_index 是否加上偏移（如序列从第 100 天开始则传 100）

    返回
    ----
    dict: confirmed / fptIndex(全区间的绝对下标，未检出为 None) / fptStep(序列内下标)
          / alarmThreshold / consecutive / nTriggered(越界点总数) / reason
          （键名统一 camelCase，与全项目 API 契约一致）
    """
    arr = _as_1d(hi)
    thr = float(alarm_threshold)
    if not np.isfinite(thr) or thr <= 0:
        raise ValueError("alarm_threshold 必须为正的有限数")
    k = int(consecutive)
    if k < 1:
        raise ValueError("consecutive 至少为 1")

    above = arr >= thr
    n_triggered = int(above.sum())
    run = 0
    fpt_step: Optional[int] = None
    for i, flag in enumerate(above):
        run = run + 1 if flag else 0
        if run >= k:
            fpt_step = i - k + 1          # 这一段连续越界的**起点**
            break

    if fpt_step is None:
        reason = (f"未检出：连续 {k} 点越界未出现" if n_triggered else "未检出：无任何点越界")
        return {"confirmed": False, "fptIndex": None, "fptStep": None,
                "alarmThreshold": thr, "consecutive": k,
                "nTriggered": n_triggered, "reason": reason}

    return {"confirmed": True, "fptStep": int(fpt_step),
            "fptIndex": int(fpt_step + int(index_offset)),
            "alarmThreshold": thr, "consecutive": k, "nTriggered": n_triggered,
            "reason": f"连续 {k} 点首次越界，退化起点确认"}


def kmeans_1d(values: Sequence[float], k: int = 3, seed: int = 0, max_iter: int = 100,
              tol: float = 1e-9) -> Dict[str, object]:
    """一维 K-means（Lloyd 迭代 + k-means++ 初始化），结果按簇中心升序编号。

    为什么自己写：本项目算法层刻意只依赖 numpy（离线可复现、无 sklearn 版本漂移）。
    一维聚类不需要完整 K-means 实现，排序后按**簇中心**编号可保证"1=最健康"的语义稳定。

    返回
    ----
    dict: labels(1..k，按中心升序) / centers(升序) / boundaries(阶段跃变处的下标列表)
          / n_stages(实际簇数，数据不足以分 k 簇时会退化) / inertia / reason
    """
    arr = _as_1d(values).astype(float)
    n = arr.size
    k_req = int(k)
    if k_req < 1:
        raise ValueError("k 至少为 1")
    uniq = np.unique(arr)
    if k_req == 1 or uniq.size == 1:
        return {"labels": np.ones(n, dtype=int), "centers": [float(arr.mean())],
                "boundaries": [], "nStages": 1, "inertia": 0.0,
                "reason": "数据只有一个取值或 k=1，退化为单阶段"}

    k_eff = min(k_req, uniq.size)
    rng = np.random.default_rng(seed)

    # ---- k-means++ 初始化（一维特化）----
    centers = [float(rng.choice(arr))]
    for _ in range(1, k_eff):
        d2 = np.min((arr[:, None] - np.asarray(centers)[None, :]) ** 2, axis=1)
        total = float(d2.sum())
        if total <= 0:
            break
        probs = d2 / total
        centers.append(float(rng.choice(arr, p=probs)))
    C = np.sort(np.asarray(centers, dtype=float))
    k_eff = C.size

    labels = np.zeros(n, dtype=int)
    for _ in range(int(max_iter)):
        # 分配
        dist = np.abs(arr[:, None] - C[None, :])
        new_labels = np.argmin(dist, axis=1)
        # 更新（空簇保留原中心）
        new_C = C.copy()
        for j in range(k_eff):
            mask = new_labels == j
            if mask.any():
                new_C[j] = float(arr[mask].mean())
        new_C.sort()
        # `sort` 之后要重新分配一次才能判断收敛
        dist2 = np.abs(arr[:, None] - new_C[None, :])
        new_labels = np.argmin(dist2, axis=1)
        if np.allclose(new_C, C, rtol=0.0, atol=tol) and np.array_equal(new_labels, labels):
            C = new_C
            labels = new_labels
            break
        C, labels = new_C, new_labels

    # ---- 按中心升序重编号：1=最健康 ----
    order = np.argsort(C)
    remap = np.empty_like(order)
    remap[order] = np.arange(1, C.size + 1)
    labels = remap[labels]
    centers_sorted = C[order]

    boundaries = [int(i) for i in range(1, n) if labels[i] != labels[i - 1]]
    inertia = float(np.sum((arr - centers_sorted[labels - 1]) ** 2))
    return {"labels": labels, "centers": [float(c) for c in centers_sorted],
            "boundaries": boundaries, "nStages": int(k_eff), "inertia": inertia,
            "reason": f"{k_eff} 阶段（按中心升序编号，1=最健康）"}


def segment_stages(hi: Sequence[float], n_stages: int = 3, seed: int = 0) -> Dict[str, object]:
    """对健康指标序列做多阶段划分，并给出可读的阶段名与边界时间。

    返回的 `stageNames` 按健康程度从高到低命名（健康/轻度退化/中度退化/严重退化/失效），
    与 `kmeans_1d` 的编号方向一致（编号 1 = 最健康）。
    """
    arr = _as_1d(hi)
    res = kmeans_1d(arr, k=n_stages, seed=seed)
    names_all = ["健康", "轻度退化", "中度退化", "严重退化", "失效", "末期"]
    k = int(res["nStages"])
    names = names_all[:k] if k <= len(names_all) else [f"阶段{i + 1}" for i in range(k)]
    res["stageNames"] = names
    res["labels"] = [int(v) for v in res["labels"]]          # type: ignore[index]
    res["currentStage"] = int(res["labels"][-1]) if k > 0 else 1   # type: ignore[index]
    res["currentStageName"] = names[res["currentStage"] - 1]
    return res


def parameter_deviations(X: Sequence[Sequence[float]], baseline_rows: int,
                         codes: Optional[Sequence[str]] = None,
                         robust: bool = True) -> Dict[str, object]:
    """逐参数的标准化偏离度（z-score），用于"到底是什么参数在恶化"的热图。

    X 形状 (n_samples, n_params)，前 `baseline_rows` 行为健康基线。
    z 以基线为参照：z[i,j] = (X[i,j] - loc_j) / scale_j

    * `robust=True` 用中位数/MAD（抗基线期尖峰）；MAD=0 时回退到标准差，仍为 0 则显式置 0；
    * `robust=False` 用均值/标准差（仅用于对照）。
    * 常量参数（基线期无变化）**显式置 0**——不做除零，也不造 inf。

    返回
    ----
    dict: codes / z(二维 list) / loc / scale / degenerate(常量参数下标) / currentZ /
          peakZ / trend(末段斜率，每步) / topOffenders(按 |currentZ| 降序，最多 5 个)
    """
    arr = np.asarray(X, dtype=float)
    if arr.ndim != 2:
        raise ValueError("X 必须是二维 (n_samples, n_params)")
    n, p = arr.shape
    b = int(baseline_rows)
    # 至少 2 行基线才有"波动"可言，且必须至少 1 行基线之后的数据才算"当前"
    if not 2 <= b < n:
        raise ValueError(f"baseline_rows 需满足 2 <= baseline_rows < {n}，实际 {b}")
    if not np.all(np.isfinite(arr)):
        raise ValueError("X 含 NaN/Inf")
    base = arr[:b]
    codes_list = list(codes) if codes is not None else [f"p{j}" for j in range(p)]
    if len(codes_list) != p:
        raise ValueError(f"codes 长度 {len(codes_list)} 与列数 {p} 不一致")

    if robust:
        loc = np.median(base, axis=0)
        mad = np.median(np.abs(base - loc), axis=0) * MAD_SCALE
        std = base.std(axis=0, ddof=0)
        scale = np.where(mad > 0, mad, np.where(std > 0, std, 0.0))
    else:
        loc = base.mean(axis=0)
        scale = base.std(axis=0, ddof=0)

    degenerate = np.where(scale <= 0)[0]
    safe_scale = np.where(scale > 0, scale, 1.0)
    z = (arr - loc) / safe_scale
    if degenerate.size:
        z[:, degenerate] = 0.0

    current_z = z[-1]
    peak_z = z[np.argmax(np.abs(z), axis=0), np.arange(p)]
    # 末段趋势：最后 20% 样本对 z 的线性斜率（每步）；样本太少时自动截断
    tail = min(n, max(2, int(round(n * 0.2))))
    t_tail = np.arange(tail, dtype=float)
    z_tail = z[-tail:]
    trend = np.array([np.polyfit(t_tail, z_tail[:, j], 1)[0] if tail >= 2 else 0.0
                      for j in range(p)])

    order = np.argsort(-np.abs(current_z))
    top = [{"code": codes_list[j], "currentZ": round(float(current_z[j]), 4),
            "peakZ": round(float(peak_z[j]), 4), "trend": round(float(trend[j]), 6)}
           for j in order[:5]]
    max_abs = float(np.max(np.abs(z))) if z.size else 0.0
    return {
        "codes": codes_list,
        "z": [[round(float(v), 4) for v in row] for row in z],
        "loc": [round(float(v), 6) for v in loc],
        "scale": [round(float(v), 6) for v in scale],
        "degenerate": [int(i) for i in degenerate],
        "currentZ": [round(float(v), 4) for v in current_z],
        "peakZ": [round(float(v), 4) for v in peak_z],
        "trend": [round(float(v), 6) for v in trend],
        "topOffenders": top,
        "scaleType": "mad" if robust else "std",
        "maxAbsZ": round(max_abs, 4),
    }


def top_offenders(deviations: Dict[str, object], codes_meta: Optional[Sequence[Dict[str, object]]] = None,
                  top_k: int = 3) -> List[Dict[str, object]]:
    """把 topOffenders 与参数元信息（名称/单位）合并，供前端直接展示。"""
    meta = {m["code"]: m for m in (codes_meta or [])}
    out: List[Dict[str, object]] = []
    for item in list(deviations.get("topOffenders") or [])[:top_k]:
        m = meta.get(item["code"], {})
        out.append({**item, "name": m.get("name"), "unit": m.get("unit"),
                    "degrades": m.get("degrades")})
    return out
