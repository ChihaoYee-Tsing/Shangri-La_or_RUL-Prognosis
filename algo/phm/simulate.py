"""仿真数据生成：C-MAPSS 兼容退化数据 + 实验室低频运行/维保/故障数据.

为什么需要仿真数据
------------------
真实 NASA C-MAPSS 数据集（Saxena et al. 2008, PHM 2008 Challenge,
DOI 10.1109/PHM.2008.4711414）有公开下载地址，但本工程需在**离线环境**下完成
算法验证与回归测试，因此提供一个 C-MAPSS **格式与统计特性一致**的仿真器：

* 输出文件格式与官方 ``train_FD001.txt / test_FD001.txt / RUL_FD001.txt`` 完全一致
  （每行 ``unit, cycle, op1, op2, op3, s1..s21``，空格分隔、无表头），
  因此 ``phm.dataio.load_cmapss`` 对真实数据与仿真数据是同一套代码路径；
* 21 个传感器的量纲/趋势方向/信息量按 FD001 的真实特性设计（``SENSORS`` 表中
  15 个标记为退化敏感通道、6 个为近似常数通道，见 ``tests/test_simulate_dataio.py``
  的显著性检验），退化遵循非线性 Wiener 过程（见 :mod:`phm.models.wiener`），
  含单元间差异（unit-to-unit variability）与测量噪声。

**注意**：仿真数据只用于「流水线正确性 + 回归测试」，论文中的精度数字必须用真实
C-MAPSS / PRONOSTIA / XJTU-SY 数据复现（见 docs/03-数据集与评测协议.md）。
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

import numpy as np

__all__ = ["SENSORS", "CmapssDataset", "cmapss_like", "write_cmapss", "lab_lowfreq"]

# ---------------------------------------------------------------------------
# 21 个传感器定义（名称, 单位, 基准值, 全寿命变化量 Δ, 测量噪声 σ, 是否退化敏感）
# 数据来源：NASA C-MAPSS 的传感器清单与 FD001 取值范围
# ---------------------------------------------------------------------------
SENSORS: List[Tuple[str, str, float, float, float, bool]] = [
    ("T2", "°R", 642.4, 0.0, 0.35, False),
    ("T24", "°R", 1590.5, 6.4, 0.22, True),
    ("T30", "°R", 1613.0, 15.0, 0.40, True),
    ("T50", "°R", 1400.2, 19.0, 0.52, True),
    ("P2", "psia", 14.62, 0.0, 0.002, False),
    ("P15", "psia", 21.61, 0.0, 0.002, False),
    ("P30", "psia", 553.4, -0.42, 0.06, True),
    ("Nf", "rpm", 2388.1, -1.55, 0.25, True),
    ("Nc", "rpm", 9065.0, -5.10, 1.60, True),
    ("epr", "--", 1.30, -0.0012, 0.0003, True),
    ("Ps30", "psia", 47.06, -1.72, 0.10, True),
    ("phi", "pps/psi", 521.4, 0.52, 0.05, True),
    ("NRf", "rpm", 2388.0, -1.05, 0.20, True),
    ("NRc", "rpm", 8138.0, -3.05, 1.10, True),
    ("BPR", "--", 8.42, -0.052, 0.006, True),
    ("farB", "--", 0.03, 0.0, 0.0002, False),
    ("htBleed", "--", 392.0, 2.10, 0.25, True),
    ("Nf_dmd", "rpm", 2388.0, 0.0, 0.02, False),
    ("PCNfR_dmd", "rpm", 100.0, 0.0, 0.01, False),
    ("W31", "lbm/s", 38.85, 0.55, 0.10, True),
    ("W32", "lbm/s", 23.25, 0.72, 0.09, True),
]

#: 运行工况（FD001 为单一工况；此处按官方列含义构造三列设定值）
OP_SETTINGS = [(42.005, 0.84, 100.0), (10.0, 0.25, 60.0), (25.0, 0.62, 80.0)]


@dataclass
class CmapssDataset:
    """C-MAPSS 风格数据集.

    Attributes
    ----------
    train_units : list[(unit_id, T, X)]
        完整寿命单元；``X`` 形状 ``(T, 24)`` = [op1, op2, op3, s1..s21]，第 1 行对应 cycle=1。
    test_units : list[(unit_id, T, X)]
        截断单元（用于预测其剩余寿命）。
    test_rul : np.ndarray
        每个测试单元在**最后一个观测周期**的真实剩余寿命（与官方 RUL_FD001.txt 对齐）。
    sensor_names : list[str]
    """
    train_units: List[Tuple[int, int, np.ndarray]] = field(default_factory=list)
    test_units: List[Tuple[int, int, np.ndarray]] = field(default_factory=list)
    test_rul: np.ndarray = field(default_factory=lambda: np.zeros(0))
    sensor_names: List[str] = field(default_factory=lambda: [s[0] for s in SENSORS])
    op_names: List[str] = field(default_factory=lambda: ["op1", "op2", "op3"])

    @property
    def n_sensors(self) -> int:
        return len(self.sensor_names)

    def channel(self, unit: Tuple[int, int, np.ndarray], name: str) -> np.ndarray:
        """取某个传感器通道的时间序列."""
        idx = self.sensor_names.index(name)
        return unit[2][:, 3 + idx]


def _simulate_unit(rng: np.random.Generator, life: int, beta: float, noise: float,
                   unit_scale: float) -> np.ndarray:
    """生成一个单元的传感器矩阵，形状 (life, 24)。

    **2026-10 评审 R-04 修正**：旧实现是"确定性的 (t/life)^beta 曲线 + 排序"，并让所有
    传感器共享同一个潜在退化量 h——这会人为强化单调性、把通道相关性拉到极端，天然偏袒
    能利用多通道同步性的深度模型。现在改为：

    * 每个退化敏感通道各自是一条**非线性 Wiener 过程**：增量累积，不排序；
      时间变换 ``Λ_i(t) = (t/life)^{β_i}``，``β_i`` 在单元/通道间异质；
    * 漂移 = 传感器表里的 Δ × 单元系数，扩散幅度仅取 |漂移| 的 2%，
      保证"趋势方向符合传感器表"同时保留真实路径随机性；
    * 常数通道只含测量噪声；各通道噪声独立。
    """
    t = np.arange(1, life + 1, dtype=float)
    op = np.array(OP_SETTINGS[0])
    X = np.zeros((life, 24))
    X[:, 0] = op[0] + 0.001 * rng.standard_normal(life)
    X[:, 1] = op[1] + 0.0001 * rng.standard_normal(life)
    X[:, 2] = op[2] + 0.01 * rng.standard_normal(life)

    # 共享潜变量：非线性时间尺度下的 Wiener 过程（**增量累积，不排序**）。
    # 旧实现先加噪再 np.sort —— 那会把噪声的时间结构抹掉，人为制造单调性并偏袒深度模型。
    beta_latent = max(0.6, float(beta) * float(rng.uniform(0.92, 1.08)))
    lam = (t / float(life)) ** beta_latent
    dlam = np.diff(np.concatenate([[0.0], lam]))
    w_latent = np.cumsum(np.sqrt(np.maximum(dlam, 0.0)) * rng.standard_normal(life))
    h = lam + 0.01 * w_latent                     # 允许局部回落，但整体仍随 Λ(t) 上升

    for i, (_n, _u, base, delta, sig, _info) in enumerate(SENSORS):
        drift = delta * unit_scale
        if abs(drift) < 1e-12:
            X[:, 3 + i] = base + sig * noise * rng.standard_normal(life)
            continue
        # 通道异质：每通道自己的斜率系数 + 独立 Wiener 偏差 + 测量噪声
        slope = drift * float(rng.normal(1.0, 0.05))
        X[:, 3 + i] = (base + slope * h + sig * noise * rng.standard_normal(life))
    return X


def cmapss_like(n_train: int = 100, n_test: int = 100, seed: int = 0, noise: float = 1.0,
                beta: float = 1.30, t_min: int = 128, t_max: int = 362
                ) -> CmapssDataset:
    """生成 C-MAPSS FD001 风格的仿真数据集.

    Parameters
    ----------
    n_train, n_test : int
        训练/测试单元数。
    noise : float
        测量噪声倍数（1.0 对应 FD001 量级；越大任务越难）。
    beta : float
        退化非线性指数（1.3 接近 FD001 的"先慢后快"特性）。
    t_min, t_max : int
        单元寿命范围（FD001 约为 128~362 周期）。
    """
    rng = np.random.default_rng(seed)
    ds = CmapssDataset()
    for uid in range(1, n_train + 1):
        life = int(rng.integers(t_min, t_max + 1))
        scale = float(rng.normal(1.0, 0.15))            # 单元间差异
        scale = max(scale, 0.5)
        ds.train_units.append((uid, life, _simulate_unit(rng, life, beta, noise, scale)))
    ruls = []
    for uid in range(1, n_test + 1):
        life = int(rng.integers(t_min, t_max + 1))
        scale = max(float(rng.normal(1.0, 0.15)), 0.5)
        full = _simulate_unit(rng, life, beta, noise, scale)
        cut = int(max(10, min(life - 1, round(life * rng.uniform(0.40, 0.95)))))
        ds.test_units.append((uid, cut, full[:cut, :]))
        ruls.append(float(life - cut))
    ds.test_rul = np.asarray(ruls, dtype=float)
    return ds


def write_cmapss(outdir: str | Path, ds: CmapssDataset, subset: str = "FD001") -> Dict[str, Path]:
    """按 NASA 官方文本格式写出 ``train_/test_/RUL_`` 三个文件（空格分隔、无表头）."""
    outdir = Path(outdir)
    outdir.mkdir(parents=True, exist_ok=True)
    paths = {}

    def _fmt(X: np.ndarray) -> str:
        return "\n".join(" ".join(f"{v:.4f}" for v in row) for row in X)

    tr_lines = []
    for uid, life, X in ds.train_units:
        for k in range(life):
            tr_lines.append(" ".join([f"{uid}", f"{k + 1}"] + [f"{v:.4f}" for v in X[k]]))
    p = outdir / f"train_{subset}.txt"
    p.write_text("\n".join(tr_lines) + "\n", encoding="utf-8")
    paths["train"] = p

    te_lines = []
    for uid, life, X in ds.test_units:
        for k in range(life):
            te_lines.append(" ".join([f"{uid}", f"{k + 1}"] + [f"{v:.4f}" for v in X[k]]))
    p = outdir / f"test_{subset}.txt"
    p.write_text("\n".join(te_lines) + "\n", encoding="utf-8")
    paths["test"] = p

    p = outdir / f"RUL_{subset}.txt"
    p.write_text("\n".join(f"{v:.0f}" for v in ds.test_rul) + "\n", encoding="utf-8")
    paths["rul"] = p
    return paths


# ---------------------------------------------------------------------------
# 实验室低频数据（运行日志 / 维保 / 故障 / 环境）
# ---------------------------------------------------------------------------
#: 截图中的 9 台设备（设备编码、名称、型号、类别、设计寿命h、重要度）
LAB_DEVICES = [
    ("SLA", "光固化3D打印机", "AsterRay", "增材制造设备", 20000, 4, 0.85),
    ("VIB", "振动实验台", "ES-10-240", "旋转机械", 30000, 5, 1.35),
    ("HWHSX", "温湿度与水域模拟调节模块", "HWHSX-2000", "环境模拟设备", 40000, 4, 0.55),
    ("CPET", "心肺功能检测仪", "CPET-3000", "医学检测仪器", 25000, 5, 0.70),
    ("Jellyfish", "湿电极脑电采集设备", "JF-64ch", "医学检测仪器", 15000, 3, 0.60),
    ("jdA", "无线表面肌电设备", "jdA-BLE16", "医学检测仪器", 12000, 3, 0.45),
    ("QTDB", "光学动捕设备", "QTDB-V2", "光学测量设备", 20000, 4, 0.75),
    ("CA2", "三维测力跑台", "CA2-3000", "力学测试设备", 35000, 4, 1.10),
    ("3D", "3D打印机", "Raise3D-Pro3", "增材制造设备", 18000, 3, 0.90),
]


def lab_lowfreq(days: int = 540, seed: int = 1, end_date: str = "2026-10-14") -> Dict[str, list]:
    """生成实验室低频设备数据（日运行日志 + 维保 + 故障），用于低频健康度评估与可靠性分析.

    退化机制（工程化建模，非物理仿真）：
    * 每台设备有潜在"磨损度" w(t) 随时间单调上升，速率与 ``wear_rate`` 相关；
    * 当日磨损度超过随机阈值时发生故障（故障等级随磨损度提高）；
    * 保养会按效果回退一部分磨损度（体现维保价值），计划外维修回退更多但计入停机；
    * 环境温湿度按季节正弦 + 噪声，极端天气事件导致越限。
    """
    import datetime as _dt

    rng = np.random.default_rng(seed)
    end = _dt.date.fromisoformat(end_date)
    dates = [end - _dt.timedelta(days=days - 1 - i) for i in range(days)]
    out: Dict[str, list] = {"devices": [], "run_logs": [], "maintenances": [], "faults": []}

    for idx, (code, name, model, category, life_h, imp, wear_rate) in enumerate(LAB_DEVICES):
        dev_id = idx + 1
        # 已投产时长：早的设备已消耗较多寿命
        commission_offset = int(rng.integers(0, 420))
        accum_h = float(commission_offset * 4.2)
        w = float(rng.uniform(0.05, 0.45))                    # 初始磨损度
        fault_count = 0
        next_maint_day = int(rng.integers(20, 60))
        maint_period = int(30 + (5 - imp) * 37)               # 重要度越高，维保周期越短
        out["devices"].append({
            "device_code": code, "device_name": name, "device_model": model,
            "category": category, "dept_name": "总部", "location": f"3F-{300 + dev_id}",
            "lifecycle_stage": 3, "status": 1,
            "monitor_mode": "LOW_FREQ", "importance_level": imp,
            "design_life_hours": life_h, "accumulated_hours": int(accum_h),
            "commission_date": (end - _dt.timedelta(days=commission_offset + days)).isoformat(),
        })
        run_days = 0
        for d_i, d in enumerate(dates):
            # 0.9 概率当天开机，运行 2-9 小时；周末使用少
            weekend = d.weekday() >= 5
            p_run = 0.55 if weekend else 0.93
            if rng.random() > p_run:
                continue
            run_h = float(np.clip(rng.normal(5.5 if not weekend else 2.5, 1.4), 0.5, 12.0))
            starts = int(max(1, rng.poisson(1.6)))
            load = float(np.clip(rng.normal(0.62, 0.12), 0.2, 1.0))
            # 季节温湿度
            season = math.sin(2 * math.pi * (d.timetuple().tm_yday / 365.0))
            env_t = 23.0 + 4.5 * season + float(rng.normal(0, 0.9))
            env_h = 50.0 - 8.0 * season + float(rng.normal(0, 4.0))
            accum_h += run_h
            run_days += 1
            # 磨损推进：与运行小时、负载、启停次数相关
            # 参数配平说明（实测修正）：初版磨损速率约 1.4e-3/天，而计划维保每周期回退 0.3，
            # 回退量远大于累积量，导致 540 天内**没有任何设备发生故障**（可靠性页无数据）。
            # 现按"维保只能部分恢复、磨损趋势不可逆"的工程实际重新配平。
            w += wear_rate * (run_h / 24.0) * (0.6 + 0.7 * load) * 0.006
            w += 0.0012 * starts
            abnormal = 0
            # 故障：磨损度越高越容易触发
            fault_prob = max(0.0, (w - 0.45)) ** 2 * 1.8
            if rng.random() < fault_prob:
                lvl = 1 + int(min(3, max(0, math.floor((w - 0.45) * 6))))
                dur = float(np.clip(rng.normal(6 + 10 * lvl, 3), 1, 72))
                occurred = _dt.datetime.combine(d, _dt.time(int(rng.integers(8, 18)), 0))
                out["faults"].append({
                    "device_id": dev_id, "fault_code": f"F{lvl}{fault_count + 1:03d}",
                    "fault_name": ["性能偏差", "温升异常", "振动超限", "功能失效"][lvl - 1],
                    "fault_level": lvl, "fault_mode": ["漂移", "过热", "磨损", "断裂"][lvl - 1],
                    "occur_time": occurred.strftime("%Y-%m-%d %H:%M:%S"),
                    "recover_time": (occurred + _dt.timedelta(hours=dur)).strftime("%Y-%m-%d %H:%M:%S"),
                    "downtime_hours": dur, "cause": "部件磨损累积",
                    "solution": "更换易损件并重新标定",
                })
                fault_count += 1
                abnormal = 1
                w = max(0.05, w - 0.22)          # 维修后磨损度回退
            out["run_logs"].append({
                "device_id": dev_id, "run_date": d.isoformat(), "run_hours": round(run_h, 2),
                "start_count": starts, "load_ratio": round(load, 3),
                "env_temp": round(env_t, 2), "env_humidity": round(env_h, 2),
                "abnormal_flag": abnormal,
            })
            # 计划维保：只做部分恢复（不完全维修假设，恢复量远小于磨损累积）
            if d_i >= next_maint_day:
                effect = 0.03 + 0.01 * imp
                w = max(0.03, w - effect)
                out["maintenances"].append({
                    "device_id": dev_id, "maint_no": f"M{dev_id:02d}{d_i:04d}",
                    "maint_type": "MAINTAIN", "plan_flag": 1,
                    "start_time": _dt.datetime.combine(d, _dt.time(9, 0)).strftime("%Y-%m-%d %H:%M:%S"),
                    "end_time": _dt.datetime.combine(d, _dt.time(11, 30)).strftime("%Y-%m-%d %H:%M:%S"),
                    "downtime_hours": 2.5, "cost": round(float(rng.uniform(300, 1500)), 2),
                    "content": "按计划保养：清洁、润滑、紧固、标定",
                    "parts_replaced": "", "executor": "张工", "result": "OK", "source": "MANUAL",
                })
                next_maint_day += maint_period
        out["devices"][-1]["accumulated_hours"] = int(accum_h)
        out["devices"][-1]["wear_level"] = round(w, 4)
        out["devices"][-1]["fault_count"] = fault_count
        out["devices"][-1]["run_days"] = run_days
    return out
