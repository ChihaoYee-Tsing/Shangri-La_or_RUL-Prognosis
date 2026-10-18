"""数据读写：C-MAPSS 官方格式、通用 CSV/JSON、统一序列结构.

统一序列结构（与 `docs/05-API契约.md` §7 一致，低频设备与 C-MAPSS 共用）::

    {"unit": "DAY"|"HOUR"|"CYCLE",
     "t": [0, 1, 2, ...],                  # 时间轴（整数或浮点）
     "x": [0.10, 0.12, ...],               # 一维退化量（0=健康，1=阈值）
     "features": {"rms": [...], ...},      # 可选，多通道原始特征
     "eventFlags": [0, 1, 0, ...]}         # 可选，是否发生事件（故障/维修）
"""
from __future__ import annotations

import csv
import json
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

import numpy as np

from phm.simulate import CmapssDataset, SENSORS

__all__ = ["load_cmapss", "to_series", "save_series_json", "load_series_json",
           "load_csv_series", "compose_degradation"]


def _parse_cmapss_file(path: Path) -> Dict[int, np.ndarray]:
    """解析 C-MAPSS 文本文件 → {unit_id: 数组 (T, 24)}（列 = op1..3 + s1..s21）."""
    rows: List[List[float]] = []
    units: List[int] = []
    with path.open("r", encoding="utf-8", errors="ignore") as f:
        for line in f:
            parts = line.split()
            if len(parts) < 26:
                continue
            try:
                vals = [float(v) for v in parts]
            except ValueError:
                continue
            units.append(int(vals[0]))
            rows.append(vals[1:])          # 去掉 unit 列，保留 cycle + 24 列
    if not rows:
        raise ValueError(f"{path} 未解析到有效数据行（期望每行 26 列）")
    arr = np.asarray(rows, dtype=float)
    unit_arr = np.asarray(units, dtype=int)
    out: Dict[int, np.ndarray] = {}
    for uid in np.unique(unit_arr):
        sub = arr[unit_arr == uid]
        order = np.argsort(sub[:, 0])      # 按 cycle 排序
        out[int(uid)] = sub[order][:, 1:]  # 去掉 cycle 列 → 24 列
    return out


def load_cmapss(data_dir: str | Path, subset: str = "FD001") -> CmapssDataset:
    """读取 NASA C-MAPSS 数据（真实数据或 :func:`phm.simulate.write_cmapss` 生成的仿真数据）.

    Parameters
    ----------
    data_dir : 含 ``train_FD001.txt / test_FD001.txt / RUL_FD001.txt`` 的目录
    subset : FD001 | FD002 | FD003 | FD004

    数据下载：https://data.nasa.gov/docs/legacy/CMAPSSData.zip
    （镜像 DOI: 10.5281/zenodo.15346912；规范引用 DOI: 10.1109/PHM.2008.4711414）
    """
    d = Path(data_dir)
    tr = _parse_cmapss_file(d / f"train_{subset}.txt")
    te = _parse_cmapss_file(d / f"test_{subset}.txt")
    rul_path = d / f"RUL_{subset}.txt"
    rul = np.asarray([float(x) for x in rul_path.read_text(encoding="utf-8").split()], dtype=float)
    ds = CmapssDataset(
        train_units=[(uid, X.shape[0], X) for uid, X in sorted(tr.items())],
        test_units=[(uid, X.shape[0], X) for uid, X in sorted(te.items())],
        test_rul=rul,
    )
    if len(ds.test_units) != rul.size:
        raise ValueError(f"测试单元数({len(ds.test_units)})与 RUL 行数({rul.size})不一致")
    return ds


def to_series(t: Sequence[float], x: Sequence[float],
              features: Optional[Dict[str, Sequence[float]]] = None,
              event_flags: Optional[Sequence[int]] = None, unit: str = "DAY") -> dict:
    """构造统一序列结构（算法服务与 Java 侧共用）."""
    out = {"unit": unit,
           "t": [float(v) for v in np.asarray(t, dtype=float)],
           "x": [float(v) for v in np.asarray(x, dtype=float)]}
    if features:
        out["features"] = {k: [float(v) for v in np.asarray(v_, dtype=float)]
                           for k, v_ in features.items()}
    if event_flags is not None:
        out["eventFlags"] = [int(v) for v in np.asarray(event_flags, dtype=int)]
    return out


def save_series_json(path: str | Path, series: dict) -> Path:
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(series, ensure_ascii=False, indent=2), encoding="utf-8")
    return p


def load_series_json(path: str | Path) -> dict:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def load_csv_series(path: str | Path, t_col: str = "t", x_col: str = "x",
                    feature_cols: Optional[Sequence[str]] = None,
                    event_col: Optional[str] = None, unit: str = "DAY") -> dict:
    """读取用户自有 CSV（列名可通过参数指定）为统一序列结构."""
    t, x, feats, flags = [], [], {}, []
    with Path(path).open("r", encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        for row in reader:
            if row.get(t_col) in (None, ""):
                continue
            t.append(float(row[t_col]))
            x.append(float(row.get(x_col) or 0.0))
            for c in (feature_cols or []):
                feats.setdefault(c, []).append(float(row.get(c) or 0.0))
            if event_col:
                flags.append(int(float(row.get(event_col) or 0)))
    return to_series(t, x, feats or None, flags if event_col else None, unit=unit)


def _causal_ma(x: np.ndarray, window: int) -> np.ndarray:
    """因果滑动平均：只使用当前及更早的观测（在线可用，无未来信息泄漏）.

    与 ``np.convolve(..., mode="same")`` 的居中平滑不同，本实现满足
    ``y[i] = f(x[0..i])``，因此在任意截断点截断后再处理，与"用全轨迹处理后截断"
    得到完全一致的前缀 —— 这是校准/评测必须的一致处理方式。
    """
    w = max(int(window), 1)
    if w <= 1 or x.size <= 1:
        return np.asarray(x, dtype=float).copy()
    c = np.cumsum(np.concatenate([[0.0], np.asarray(x, dtype=float)]))
    out = np.empty(x.size, dtype=float)
    for i in range(x.size):
        lo = max(0, i - w + 1)
        out[i] = (c[i + 1] - c[lo]) / float(i + 1 - lo)
    return out


def fusion_stats(train_units, informative_only: bool = True) -> dict:
    """只用**拟合用**训练单元估计融合统计量（通道/标准化/方向），返回可复用字典."""
    keep_idx = [i for i, s in enumerate(SENSORS) if (s[5] or not informative_only)]
    cols = [3 + i for i in keep_idx]
    all_tr = np.vstack([X for _u, _T, X in train_units])
    subset = all_tr[:, cols]
    mu = subset.mean(axis=0)
    sd = subset.std(axis=0)
    sd = np.where(sd > 1e-9, sd, 1.0)
    signs = []
    for j, _i in enumerate(keep_idx):
        first = np.mean([X[:10, cols[j]].mean() for _u, _T, X in train_units])
        last = np.mean([X[-10:, cols[j]].mean() for _u, _T, X in train_units])
        signs.append(1.0 if last >= first else -1.0)
    return {"cols": cols, "mu": mu, "sd": sd, "signs": np.asarray(signs),
            "smooth": 5, "scale": 1.0}


def fuse_raw(X: np.ndarray, stats: dict) -> np.ndarray:
    """原始多通道 → 一维退化量（因果平滑，未做首值归零/尺度归一）."""
    z = (X[:, stats["cols"]] - stats["mu"]) / stats["sd"]
    raw = (z * stats["signs"]).mean(axis=1)
    return _causal_ma(raw, int(stats.get("smooth") or 5))


def preprocess_slice(X: np.ndarray, stats: dict, first_val: Optional[float] = None) -> np.ndarray:
    """对**任意可见历史切片**执行与在线完全一致的预处理（先截断、再处理）.

    ``first_val=None`` 时用切片首点归零（在线首点），否则用给定固定首值。
    """
    raw = fuse_raw(X, stats)
    fv = float(raw[0]) if first_val is None else float(first_val)
    return (raw - fv) / float(stats.get("scale") or 1.0)


def compose_degradation_ex(ds: CmapssDataset, informative_only: bool = True, smooth: int = 5,
                           train_units=None) -> Tuple[Dict[int, np.ndarray],
                                                      Dict[int, np.ndarray], float, dict]:
    """多通道融合为退化量，返回 ``(train_series, test_series, threshold, stats)``.

    ``train_units`` 显式指定**拟合用**单元（默认全部训练单元）。标准化、方向、归一化尺度
    与阈值都只由这些单元估计；``stats`` 可交给 :func:`preprocess_slice` 处理任意截断切片，
    保证"校准/在线/测试"三者预处理一致。
    """
    units = list(train_units) if train_units is not None else list(ds.train_units)
    stats = fusion_stats(units, informative_only=informative_only)
    stats["smooth"] = int(smooth)

    train_series: Dict[int, np.ndarray] = {}
    ends = []
    for uid, _T, X in units:
        raw = fuse_raw(X, stats)
        raw = raw - raw[0]
        train_series[uid] = raw
        ends.append(float(raw[-1]))
    scale = float(np.mean(ends)) if ends else 1.0
    scale = scale if abs(scale) > 1e-9 else 1.0
    stats["scale"] = scale
    for uid in train_series:
        train_series[uid] = train_series[uid] / scale

    test_series: Dict[int, np.ndarray] = {}
    for uid, _T, X in ds.test_units:
        test_series[uid] = preprocess_slice(X, stats)

    thr = float(np.mean([v[-1] for v in train_series.values()])) if train_series else 1.0
    thr = max(thr, 1e-6)
    return train_series, test_series, thr, stats


def compose_degradation(ds: CmapssDataset, informative_only: bool = True,
                        smooth: int = 5, train_units=None
                        ) -> Tuple[Dict[int, np.ndarray], Dict[int, np.ndarray], float]:
    """兼容三返回值的包装（见 :func:`compose_degradation_ex`）."""
    tr, te, thr, _stats = compose_degradation_ex(
        ds, informative_only=informative_only, smooth=smooth, train_units=train_units)
    return tr, te, thr
