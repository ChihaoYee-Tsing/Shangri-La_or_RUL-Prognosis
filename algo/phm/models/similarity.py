"""相似度匹配法 RUL 预测（trajectory similarity matching）.

理论依据
--------
[1] Wang T, Yu J, Siegel D, Lee J. A similarity-based prognostics approach for Remaining
    Useful Life estimation of engineered systems. International Conference on Prognostics
    and Health Management (PHM), 2008: 1-6.  DOI: 10.1109/PHM.2008.4711421
    —— 相似度匹配 RUL 的开创性工作：把在线退化轨迹片段与历史（run-to-failure）
    轨迹库做匹配，用匹配位置处的剩余寿命加权估计当前 RUL。
[2] Wang T, Yu J, Siegel D, Lee J. 同上的工程化扩展与多方法融合见
    PHM-Qingdao 2019 会议论文（DOI: 10.1109/PHM-Qingdao46334.2019.8943006）。

方法要点
--------
1. 历史库 :math:`\\{(t^{(m)}, x^{(m)}, r^{(m)})\\}_{m=1}^{M}`：完整 run-to-failure 轨迹，
   :math:`r^{(m)}_i` 为第 m 条轨迹在时刻 :math:`t^{(m)}_i` 的真实剩余寿命；
2. 取在线轨迹**末尾 L 个点**作为查询片段，与每条历史轨迹的**所有等长窗口**比对；
3. 距离度量：z 标准化后的欧氏距离，或带 Sakoe-Chiba 带的 DTW（DTW 对时间轴伸缩更鲁棒）；
4. 每条历史轨迹取距离最小的窗口，得到候选 RUL :math:`r_i^{cand}` 与距离 :math:`d_i`；
5. 高斯核加权（Wang 2008 的加权思想，用核函数替代硬阈值）::

       w_i = exp(-d_i^2 / (2 * sigma^2)),   sigma = std(d)  （退化为 1e-9 时取最小距离）

6. 点估计 :math:`\\widehat{RUL}=\\sum w_i r_i^{cand}/\\sum w_i`，并用加权分位数给出区间。

优势与局限：无需训练、可解释（能指出"最像哪台设备"），但**强依赖历史库覆盖度**；
若在线工况与历史库差异大（外推/新设备），结果不可靠，需配合域适应或统计模型。
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Sequence, Tuple

import numpy as np

__all__ = ["dtw_distance", "z_normalize", "SimilarityRulModel"]


def z_normalize(x: Sequence[float]) -> np.ndarray:
    """零均值单位方差标准化（只做形状匹配，消除不同设备的量级差异）."""
    x = np.asarray(x, dtype=float)
    s = float(np.std(x))
    if s < 1e-12:
        return x - float(np.mean(x))
    return (x - float(np.mean(x))) / s


def dtw_distance(a: Sequence[float], b: Sequence[float], band: Optional[int] = None) -> float:
    """动态时间规整距离（欧氏局部代价 + Sakoe-Chiba 带约束）.

    :math:`D(i,j)=\\sqrt{(a_i-b_j)^2 + \\min\\{D(i-1,j),D(i,j-1),D(i-1,j-1)\\}}`
    （此处累加平方代价后开方，便于与欧氏距离同量纲）。
    """
    a = np.asarray(a, dtype=float)
    b = np.asarray(b, dtype=float)
    n, m = a.size, b.size
    if n == 0 or m == 0:
        return float("inf")
    band = band if band is not None else max(n, m)
    INF = float("inf")
    D = np.full((n + 1, m + 1), INF)
    D[0, 0] = 0.0
    for i in range(1, n + 1):
        lo = max(1, i - band)
        hi = min(m, i + band)
        for j in range(lo, hi + 1):
            cost = (a[i - 1] - b[j - 1]) ** 2
            D[i, j] = cost + min(D[i - 1, j], D[i, j - 1], D[i - 1, j - 1])
    return float(math.sqrt(D[n, m]))


def _euclid(a: np.ndarray, b: np.ndarray) -> float:
    return float(np.sqrt(np.mean((a - b) ** 2)))


@dataclass
class SimilarityRulModel:
    """相似度匹配 RUL 模型."""

    library: List[Dict[str, np.ndarray]] = field(default_factory=list)
    metric: str = "euclidean"           # euclidean | dtw
    band_ratio: float = 0.15            # DTW 带宽度（占片段长度比例）
    tail: int = 20                      # 使用在线轨迹末尾多少个点参与匹配
    top_k: Optional[int] = None         # 只保留最好的前 k 条历史轨迹（None=全部）

    # ------------------------------------------------------------------
    @classmethod
    def from_trajectories(cls, trajectories: Sequence[Tuple[Sequence[float], Sequence[float]]],
                          **kwargs) -> "SimilarityRulModel":
        """由 run-to-failure 轨迹库构建模型.

        ``trajectories``：``[(t, x), ...]``，每条轨迹最后一次观测视为寿命终点（RUL=0）。
        自动生成每点的真实剩余寿命 ``r_i = t[-1] - t_i``。
        """
        lib = []
        for t, x in trajectories:
            t = np.asarray(t, dtype=float)
            x = np.asarray(x, dtype=float)
            if t.size < 5:
                continue
            o = np.argsort(t)
            t, x = t[o], x[o]
            lib.append({"t": t, "x": x, "r": t[-1] - t})
        return cls(library=lib, **kwargs)

    # ------------------------------------------------------------------
    def predict(self, t_query: Sequence[float], x_query: Sequence[float],
                confidence: float = 0.90) -> Dict[str, object]:
        """对一条在线轨迹给出 RUL 点估计、区间与匹配详情.

        Returns
        -------
        dict
            ``rulValue``（加权均值）、``rulMedian``、``rulLower/upper``、``percentiles``、
            ``matches``（最相似的历史轨迹片段，用于可解释性展示）、
            ``distanceStd``、``warning``（匹配质量提示）。
        """
        if not self.library:
            raise ValueError("相似度模型的历史轨迹库为空")
        t_q = np.asarray(t_query, dtype=float)
        x_q = np.asarray(x_query, dtype=float)
        if t_q.size < 3 or x_q.size < 3:
            raise ValueError("在线轨迹点数不足（<3）")
        L = int(min(self.tail, x_q.size))
        seg = z_normalize(x_q[-L:])
        band = max(1, int(round(self.band_ratio * L)))

        cands: List[Tuple[float, float, int, int]] = []   # (dist, rul, lib_idx, end_idx)
        for m, item in enumerate(self.library):
            xs, rs = item["x"], item["r"]
            if xs.size < L:
                continue
            best = (float("inf"), -1)
            for end in range(L, xs.size + 1):
                win = z_normalize(xs[end - L:end])
                d = dtw_distance(seg, win, band) if self.metric == "dtw" else _euclid(seg, win)
                if d < best[0]:
                    best = (d, end)
            if best[1] > 0:
                cands.append((best[0], float(rs[best[1] - 1]), m, best[1] - 1))
        if not cands:
            raise ValueError("历史轨迹库中没有足够长的匹配窗口")
        cands.sort(key=lambda c: c[0])
        if self.top_k:
            cands = cands[:self.top_k]
        d = np.asarray([c[0] for c in cands], dtype=float)
        r = np.asarray([c[1] for c in cands], dtype=float)
        sigma = float(np.std(d))
        if sigma < 1e-9:
            # 所有距离几乎相同：退化为等权
            w = np.full(d.size, 1.0 / d.size)
            sigma = 0.0
        else:
            w = np.exp(-(d ** 2) / (2 * sigma ** 2))
            w = w / float(np.sum(w))
        order = np.argsort(r)
        r_s, w_s = r[order], w[order]
        cum = np.cumsum(w_s)

        def wq(q: float) -> float:
            return float(np.interp(q, cum, r_s))

        lo_p, hi_p = (1 - confidence) / 2, 1 - (1 - confidence) / 2
        pct = {f"p{int(p * 100):02d}": wq(p) for p in (0.05, 0.10, 0.25, 0.50, 0.75, 0.90, 0.95)}
        matches = []
        for c, wt in zip(cands[:5], w[:5]):
            dist_v, rul_v, m, end = c
            matches.append({"libraryIndex": int(m), "distance": round(float(dist_v), 4),
                            "matchedRul": round(float(rul_v), 2),
                            "matchedEndTime": float(self.library[m]["t"][end]),
                            "weight": round(float(wt), 4)})
        return {
            "rulValue": float(np.sum(w * r)),
            "rulMedian": wq(0.5),
            "rulLower": wq(lo_p), "rulUpper": wq(hi_p),
            "percentiles": pct, "confidence": confidence,
            "distanceStd": sigma, "nCandidates": len(cands),
            "matches": matches,
            "warning": ("历史库覆盖不足或在线工况与历史差异较大，匹配质量偏低，建议谨慎使用"
                        if sigma > 0.5 * max(float(np.mean(d)), 1e-9) else ""),
            "params": {"metric": self.metric, "tail": L, "librarySize": len(self.library),
                       "bandRatio": self.band_ratio},
        }
