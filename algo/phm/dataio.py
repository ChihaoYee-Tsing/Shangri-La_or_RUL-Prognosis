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


def compose_degradation(ds: CmapssDataset, informative_only: bool = True,
                        smooth: int = 5) -> Tuple[Dict[int, np.ndarray], Dict[int, np.ndarray], float]:
    """把多通道传感器数据融合为**一维退化量**（数据级融合，参考 Liu et al. 2013[TASE] 复合健康指数）.

    步骤::

        1. 通道筛选：取 ``SENSORS`` 中标记为退化敏感的通道（FD001 中 14 个）；
        2. 方向统一：用训练集各单元"末 10 周期均值 - 首 10 周期均值"的符号确定退化方向；
        3. z 标准化：用**训练集全体**的均值/标准差（避免信息泄漏）；
        4. 融合：x_raw = mean_k( sign_k * z_k )，再 5 点滑动平均；
        5. 归一化：按训练集单元首值归零、末值均值归一，使失效时刻 x≈1。

    Returns
    -------
    (train_series, test_series, threshold)
        ``train_series[uid] = x``（相对各自首值、未截断）；``threshold`` 为训练集失效时刻
        退化量的均值，作为首达时间(FHT)的阈值 w。
    """
    names = list(ds.sensor_names)
    keep_idx = [i for i, s in enumerate(SENSORS) if (s[5] or not informative_only)]
    # 训练集统计量
    all_tr = np.vstack([X for _u, _T, X in ds.train_units])
    cols = [3 + i for i in keep_idx]
    subset = all_tr[:, cols]
    mu = subset.mean(axis=0)
    sd = subset.std(axis=0)
    sd = np.where(sd > 1e-9, sd, 1.0)
    # 方向
    signs = []
    for j, _i in enumerate(keep_idx):
        first = np.mean([X[:10, cols[j]].mean() for _u, _T, X in ds.train_units])
        last = np.mean([X[-10:, cols[j]].mean() for _u, _T, X in ds.train_units])
        signs.append(1.0 if last >= first else -1.0)
    signs = np.asarray(signs)

    def _fuse(X: np.ndarray, first_val: Optional[float] = None) -> np.ndarray:
        z = (X[:, cols] - mu) / sd
        raw = (z * signs).mean(axis=1)
        if smooth > 1 and raw.size >= smooth:
            k = np.ones(smooth) / smooth
            raw = np.convolve(raw, k, mode="same")
            for i in range(min(smooth // 2, raw.size)):
                raw[i] = float(np.mean(raw[:i + 1]))
        return raw

    train_series: Dict[int, np.ndarray] = {}
    ends = []
    for uid, _T, X in ds.train_units:
        raw = _fuse(X)
        raw = raw - raw[0]                      # 首值归零
        train_series[uid] = raw
        ends.append(float(raw[-1]))
    scale = float(np.mean(ends)) if ends else 1.0
    scale = scale if abs(scale) > 1e-9 else 1.0
    for uid in train_series:
        train_series[uid] = train_series[uid] / scale

    test_series: Dict[int, np.ndarray] = {}
    for uid, _T, X in ds.test_units:
        raw = _fuse(X)
        raw = (raw - raw[0]) / scale
        test_series[uid] = raw
    return train_series, test_series, 1.0
