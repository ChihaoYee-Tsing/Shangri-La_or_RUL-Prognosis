"""设备参数库（Parameter Catalog）——"该采什么参数"的单一事实源。

来源与定位
----------
本模块把三份调研笔记（`research/notes-*.md`）与同事修订版《实验室设备预测参数清单.md》
中**经得起工程检验的部分**沉淀成结构化数据，提供三件事：

1. 参数分类框架（工况/性能/能耗/结构/耗材），以及"这个参数反映哪种失效模式"；
2. 最小可行参数集（第一期该上哪些），避免"一次上 20 个参数"的常见失误；
3. 派生产物：`phm_sensor` 种子 SQL 与参数清单文档都**由本文件生成**，避免文档与代码漂移。

关键设计判断（与纯文档版本的区别）
----------------------------------
* **不是所有健康指标都是传感器**：如"单次打印成功率"要靠人工/系统统计，故 `measurable=False`，
  只出现在文档里、不进 `phm_sensor` 表——避免造出无法采集的测点。
* **工况参数 `degrades=False`**：负载/设定值/环境温度是**协变量**，必须采但不作为退化指标，
  否则"设备变忙"会被误判成"设备变差"（同事版与文献 §6 都强调了这一点）。
* 采样率按参数分别给出：结构类（振动）需要高频，性能/能耗类通常按层/按次即可。

单位与类型严格对齐 `phm_sensor` 既有列：
`sensor_code / sensor_name / sensor_type / metric_key / unit / sample_rate / position / normal_range`。

用法::

    from phm.paramspec import families, get_family, minimal_set, simulate_series, to_sensor_rows

    fam = get_family("sla_printer")
    minimal_set("sla_printer")                 # 第一期必上的参数
    rows = to_sensor_rows(device_id=1, family="sla_printer")
    params, X = simulate_series("sla_printer", n=420, seed=0)   # 用于热图/偏离度演示
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Sequence, Tuple

import numpy as np

#: `phm_sensor.sensor_type` 允许值。前 7 个是 schema 原有枚举，
#: 后 6 个是本次为真实物理量新增（schema 注释与 docs/06 已同步）。
SENSOR_TYPES = (
    "VIBRATION", "TEMPERATURE", "CURRENT", "SPEED", "HUMIDITY", "SWITCH", "POWER",
    "LIGHT", "POSITION", "PRESSURE", "VOLTAGE", "TIME", "VISCOSITY",
)

#: 参数类别（与同事版一致，按"角色"分类，用于决定进不进 HI）
CATEGORIES = {
    "A": "工况参数（协变量，必采但不作退化指标）",
    "B": "性能输出（最核心的退化指标）",
    "C": "能耗参数（强退化指标：效率下降的直接体现）",
    "D": "机械/结构参数（强退化指标，通常需较高采样率）",
    "E": "耗材/介质参数（部分设备的核心，如电池、光敏树脂）",
}


@dataclass(frozen=True)
class ParamSpec:
    """单个参数的规格。`center`/`sigma`/`drift_frac` 只用于合成演示数据。"""

    code: str                       # 参数代码（= metric_key，便于与 measurement 表对齐）
    name: str                       # 中文名
    unit: str
    category: str                   # A/B/C/D/E
    sensor_type: str                # 必须是 SENSOR_TYPES 之一
    sample_rate: Optional[int]      # Hz；按层/按次采集的元素为 None
    minimal: bool                   # 是否第一期最小可行集
    degrades: bool                  # 是否作为退化指标（False=协变量）
    measurable: bool                # 是否可由在线传感器采集（False=人工统计指标）
    failure_mode: str               # 该参数反映的失效模式
    center: float = 1.0             # 健康期典型值（合成用）
    sigma: float = 0.02             # 健康期波动（合成用，日尺度）
    drift_frac: float = 0.3         # 退化期末相对漂移（合成用，相对 center）
    position: str = ""              # 安装/采集位置


@dataclass(frozen=True)
class DeviceFamily:
    """一类设备及其参数集。

    `event_driven=True` 表示这类设备**本来就没有过程量退化参数**（只有运行/维保/故障事件），
    此时不要求存在 `degrades=True` 的参数——它走的是可靠性统计主线，不是指标退化主线。
    """

    code: str
    name: str
    degradation_chain: str
    params: Tuple[ParamSpec, ...] = field(default_factory=tuple)
    note: str = ""
    event_driven: bool = False


# ---------------------------------------------------------------------------
# 参数库（三类典型设备 + 通用低频设备）
# ---------------------------------------------------------------------------
_SLA = DeviceFamily(
    code="sla_printer",
    name="光固化 3D 打印机（SLA/DLP/LCD）",
    degradation_chain="光源衰减 → 曝光不足 → 固化不完全 → 尺寸偏差/层间结合变差 → 打印失败",
    params=(
        ParamSpec("uv_intensity_mw", "UV 光强", "mW/cm²", "B", "LIGHT", None, True, True, True,
                  "光源（LCD/激光/LED）亮度衰减——主要寿命瓶颈", center=25.0, sigma=0.25,
                  drift_frac=-0.22, position="树脂槽上方"),
        ParamSpec("layer_height_dev_um", "打印层高偏差", "μm", "B", "POSITION", None, True, True, True,
                  "Z 轴定位精度下降/背隙增大（功能退化的直接证据）", center=2.0, sigma=0.12,
                  drift_frac=1.2, position="Z 轴光栅/编码器"),
        ParamSpec("z_axis_current_a", "Z 轴电机电流（峰值）", "A", "C", "CURRENT", 1000, True, True, True,
                  "离型膜老化 + 导轨磨损 → 剥离阻力上升", center=1.25, sigma=0.035,
                  drift_frac=0.42, position="Z 轴电机驱动器"),
        ParamSpec("layer_exposure_ms", "单层曝光时间", "ms", "A", "TIME", None, True, False, True,
                  "工况基准（光源衰减后会被人工补偿，故不能当退化指标）", center=2.5, sigma=0.02,
                  drift_frac=0.0),
        ParamSpec("print_hours", "累计打印小时", "h", "A", "TIME", None, True, False, True,
                  "时间基准（RUL 的自变量，非退化指标）", center=500.0, sigma=1.0, drift_frac=0.0),
        ParamSpec("z_axis_vibration_g", "Z 轴振动（加速度）", "g", "D", "VIBRATION", 2000, False, True, True,
                  "丝杆/导轨磨损（需 ≥1 kHz 采样）", center=0.08, sigma=0.006, drift_frac=1.5,
                  position="Z 轴滑块"),
        ParamSpec("recoat_time_s", "重涂（recoat）时间", "s", "B", "TIME", None, False, True, True,
                  "树脂回流不良 → 重涂变慢（很好的退化指标）", center=4.2, sigma=0.10,
                  drift_frac=0.55),
        ParamSpec("lcd_black_ratio", "LCD 亮/暗像素比", "%", "B", "LIGHT", None, False, True, True,
                  "屏幕老化、坏点增多", center=99.2, sigma=0.15, drift_frac=-0.03),
        ParamSpec("resin_temp_c", "树脂槽温度", "℃", "A", "TEMPERATURE", 1, False, False, True,
                  "影响黏度与反应速率——必须作为协变量", center=26.0, sigma=0.9, drift_frac=0.0),
        ParamSpec("resin_viscosity_mpas", "树脂黏度", "mPa·s", "E", "VISCOSITY", None, False, True, True,
                  "树脂老化、颜料沉降", center=180.0, sigma=4.0, drift_frac=0.6),
        ParamSpec("print_success_rate", "单次打印成功率", "%", "B", "SWITCH", None, False, True, False,
                  "慢变量但最有说服力——**需系统统计，非传感器**", center=97.0, sigma=1.0,
                  drift_frac=-0.25),
    ),
)

_FORCE = DeviceFamily(
    code="force_bench",
    name="力测试台（材料/结构力学试验）",
    degradation_chain="力传感器零点漂移 → 标定失效 → 位移/加载误差增大 → 试验数据不可信",
    params=(
        ParamSpec("load_cell_zero_drift_n", "力传感器零点漂移", "N", "B", "PRESSURE", None, True, True, True,
                  "应变片/电桥老化——计量可信度的核心", center=0.35, sigma=0.02,
                  drift_frac=2.2, position="力传感器"),
        ParamSpec("displacement_error_um", "位移误差", "μm", "B", "POSITION", None, True, True, True,
                  "丝杠/导轨磨损、编码器精度下降", center=3.0, sigma=0.15, drift_frac=1.1,
                  position="作动器编码器"),
        ParamSpec("actuator_current_a", "作动器电流", "A", "C", "CURRENT", 1000, True, True, True,
                  "摩擦/阻力上升（效率下降的直接体现）", center=6.5, sigma=0.12,
                  drift_frac=0.35, position="作动器驱动器"),
        ParamSpec("load_cell_sensitivity_mv_v", "力传感器灵敏度", "mV/V", "B", "VOLTAGE", None, False, True, True,
                  "应变片粘贴/弹性体疲劳导致灵敏度衰减", center=2.0, sigma=0.01,
                  drift_frac=-0.06, position="力传感器"),
        ParamSpec("cycle_count", "累计循环次数", "次", "A", "SWITCH", None, False, False, True,
                  "时间/寿命基准（由接近开关或编码器计数得到）", center=80000.0, sigma=1.0,
                  drift_frac=0.0),
        ParamSpec("frame_temp_c", "机架温度", "℃", "A", "TEMPERATURE", 1, False, False, True,
                  "工况协变量（长时间加载会升温）", center=28.0, sigma=1.2, drift_frac=0.0),
        ParamSpec("hydraulic_pressure_mpa", "液压压力", "MPa", "D", "PRESSURE", 100, False, True, True,
                  "密封老化、油液劣化", center=12.0, sigma=0.15, drift_frac=0.18),
        ParamSpec("noise_rms_n", "噪声 RMS（力信号）", "N", "D", "VIBRATION", 2000, False, True, True,
                  "连接松动、结构裂纹（高频特征）", center=0.9, sigma=0.05, drift_frac=1.4),
    ),
)

_EXO = DeviceFamily(
    code="exoskeleton",
    name="实验性助力外骨骼",
    degradation_chain="电机/减速器磨损 → 关节背隙与跟踪误差增大 → 助力精度下降；电池内阻上升 → 续航衰减",
    params=(
        ParamSpec("assist_tracking_error_deg", "助力跟踪误差", "°", "B", "POSITION", None, True, True, True,
                  "控制与执行综合性能退化（最直接的助力效果指标）", center=0.8, sigma=0.05,
                  drift_frac=1.3, position="关节编码器"),
        ParamSpec("joint_backlash_deg", "关节背隙", "°", "B", "POSITION", None, True, True, True,
                  "减速器/谐波齿轮磨损", center=0.15, sigma=0.01, drift_frac=2.0,
                  position="关节输出端"),
        ParamSpec("motor_current_a", "电机电流", "A", "C", "CURRENT", 1000, True, True, True,
                  "摩擦上升 / 助力效率下降", center=3.2, sigma=0.08, drift_frac=0.4,
                  position="电机驱动器"),
        ParamSpec("battery_internal_res_mohm", "电池内阻", "mΩ", "E", "VOLTAGE", None, True, True, True,
                  "电芯老化——续航衰减的直接原因", center=42.0, sigma=0.5, drift_frac=0.85,
                  position="电池管理系统"),
        ParamSpec("battery_voltage_v", "电池电压", "V", "E", "VOLTAGE", 1, False, False, True,
                  "与内阻互补的电池状态量（受负载影响，需作协变量）", center=24.6, sigma=0.15,
                  drift_frac=0.0),
        ParamSpec("imu_bias_deg", "IMU 零偏", "°", "B", "POSITION", None, False, True, True,
                  "惯性单元零偏漂移（影响步态识别）", center=0.05, sigma=0.004, drift_frac=2.5),
        ParamSpec("actuator_temp_c", "执行器温度", "℃", "A", "TEMPERATURE", 1, False, False, True,
                  "工况协变量（负载与散热条件）", center=38.0, sigma=1.5, drift_frac=0.0),
        ParamSpec("joint_torque_nm", "关节扭矩", "N·m", "C", "PRESSURE", 1000, False, True, True,
                  "输出能力（与电流互相印证）", center=45.0, sigma=0.6, drift_frac=0.1),
    ),
)

_GENERIC = DeviceFamily(
    code="generic",
    name="通用实验室低频设备",
    degradation_chain="无高频监测条件时，用运行时长/环境/维保/故障四类事件做可靠性统计与加权评分",
    params=(
        ParamSpec("env_temp_c", "环境温度", "℃", "A", "TEMPERATURE", 1, True, False, True,
                  "环境协变量（影响多数设备寿命）", center=24.0, sigma=1.5, drift_frac=0.0),
        ParamSpec("env_humidity_pct", "环境湿度", "%RH", "A", "HUMIDITY", 1, True, False, True,
                  "环境协变量（潮湿加速腐蚀/绝缘老化）", center=50.0, sigma=5.0, drift_frac=0.0),
        ParamSpec("run_hours", "单日运行小时", "h", "A", "TIME", None, True, False, True,
                  "工况/强度基准（RUL 与可用度的自变量）", center=6.0, sigma=0.8, drift_frac=0.0),
    ),
    note="该类设备通常没有过程量数据，走「事件驱动可靠性 + 指标驱动加权」双主线。",
    event_driven=True,
)

_FDM = DeviceFamily(
    "fdm_printer", "熔融沉积打印机（Raise Touch 示例）", "喷嘴磨损或堵塞 → 挤出不稳 → 标准试件线宽偏差",
    (
        ParamSpec("nozzle1_temp_c", "喷嘴实测温度", "℃", "A", "TEMPERATURE", None, True, False, True, "工况", position="Raise Touch /v1/printer/nozzle1"),
        ParamSpec("nozzle1_target_c", "喷嘴目标温度", "℃", "A", "TEMPERATURE", None, True, False, True, "工况", position="Raise Touch /v1/printer/nozzle1"),
        ParamSpec("nozzle1_temp_error_c", "稳定打印段喷嘴绝对温差", "℃", "B", "TEMPERATURE", None, True, True, True, "温控异常", position="网关计算；预热和停机不入性能特征"),
        ParamSpec("coupon_line_width_error_mm", "标准试件线宽绝对误差", "mm", "B", "POSITION", None, False, True, False, "堵塞/磨损", position="离线量测"),
    ),
    "HTTP GET；轮询间隔待现场测定。按作业记录状态和秒数，维保/换件由工单记录。手册响应不是实物寿命数据。",
)
_SHAKER = DeviceFamily(
    "shaker", "振动台", "驱动或结构异常 → 同频同载下振幅跟踪误差升高",
    (
        ParamSpec("shaker_freq_hz", "监控频率", "Hz", "A", "SPEED", None, True, False, True, "工况", position="地址表 D20；现场核对端序与缩放"),
        ParamSpec("shaker_amp_mm", "监控振幅", "mm", "A", "VIBRATION", None, True, False, True, "工况", position="D40/D42/D44；先确认是峰值、峰峰值还是其他量"),
        ParamSpec("shaker_current_a", "监控电流", "A", "A", "CURRENT", None, True, False, True, "工况", position="D4；以校准后的口径上报"),
        ParamSpec("shaker_amp_error_mm", "同工况振幅绝对跟踪误差", "mm", "B", "VIBRATION", None, True, True, True, "驱动/结构异常", position="网关按同轴向、频率和载荷计算"),
    ),
    "以太网地址表仅确认地址与数据类型。协议、访问功能、量纲、缩放、轮询率须现场确认；未确认不得入模型。",
)
_CNC = DeviceFamily(
    "cnc", "CNC 加工中心", "刀具或主轴退化 → 标准切削偏差增加 → 超出加工验收限",
    (
        ParamSpec("cnc_spindle_rate_raw", "主轴速率寄存器原值", "raw", "A", "SPEED", None, True, False, True, "工况", position="地址 188；物理含义和缩放待校验"),
        ParamSpec("cnc_feed_override_raw", "进给倍率寄存器原值", "raw", "A", "SPEED", None, True, False, True, "工况", position="地址 189；倍率缩放待校验"),
        ParamSpec("cnc_spindle_override_raw", "主轴倍率寄存器原值", "raw", "A", "SPEED", None, True, False, True, "工况", position="地址 190；倍率缩放待校验"),
        ParamSpec("cnc_spindle_speed_error_rpm", "稳态切削转速绝对误差", "rpm", "B", "SPEED", None, True, True, True, "主轴跟踪异常", position="经校验的实测/有效设定与倍率对齐后计算"),
        ParamSpec("cnc_tool_wear_mm", "刀具后刀面磨损量", "mm", "B", "POSITION", None, False, True, False, "刀具磨损", position="离线量测；按刀具和更换时间分段"),
    ),
    "串口地址表 V1.0。状态 26、程序行 34、进度 38 与切削时间 192 用于运行分段；报警须去重并人工确认。通讯参数、缩放与采样率待现场确认。",
)
_FAMILIES: Dict[str, DeviceFamily] = {
    f.code: f for f in (_SLA, _FORCE, _EXO, _FDM, _SHAKER, _CNC, _GENERIC)
}


# ---------------------------------------------------------------------------
# 查询辅助
# ---------------------------------------------------------------------------
def families() -> Dict[str, DeviceFamily]:
    return dict(_FAMILIES)


def get_family(code: str) -> DeviceFamily:
    fam = _FAMILIES.get(code)
    if fam is None:
        raise ValueError(f"未知设备族 {code!r}，可选: {sorted(_FAMILIES)}")
    return fam


#: 演示/现场设备的 device_code → 参数族（按"这台设备实际能测什么"归类）
FAMILY_BY_DEVICE_CODE = {
    "SLA": "sla_printer", "FDM": "fdm_printer", "CNC": "cnc",
    "CA2": "force_bench", "VIB": "shaker", "EXO": "exoskeleton",
}
#: 设备类别 → 参数族（设备编码未登记时的回退依据）
FAMILY_BY_CATEGORY = {
    "光固化3D打印机": "sla_printer", "FDM打印机": "fdm_printer",
    "振动台": "shaker", "CNC加工中心": "cnc",
    "力学测试设备": "force_bench",
}


def family_for_device(device_code: Optional[str] = None,
                      category: Optional[str] = None) -> str:
    """按设备编码/类别推断参数族；都匹配不上则回退 `generic`（事件驱动主线）。"""
    code = (device_code or "").strip().upper()
    if code in FAMILY_BY_DEVICE_CODE:
        return FAMILY_BY_DEVICE_CODE[code]
    cat = (category or "").strip()
    return FAMILY_BY_CATEGORY.get(cat, "generic")


def minimal_set(code: str) -> List[ParamSpec]:
    """第一期最小可行集（只含可采集的参数）。"""
    return [p for p in get_family(code).params if p.minimal and p.measurable]


def degrading_params(code: str) -> List[ParamSpec]:
    """真正参与退化判定的参数（排除工况协变量与不可采集项）。"""
    return [p for p in get_family(code).params if p.degrades and p.measurable]


def check_catalog() -> List[str]:
    """自检参数库：类型合法 / 代码唯一 / 最小集非空 / 数值范围合理。返回问题列表。"""
    problems: List[str] = []
    seen_global: Dict[str, str] = {}
    for fcode, fam in _FAMILIES.items():
        if not fam.params:
            problems.append(f"{fcode}: 参数为空")
        if not minimal_set(fcode):
            problems.append(f"{fcode}: 最小可行集为空")
        if not fam.event_driven and not degrading_params(fcode):
            problems.append(f"{fcode}: 无退化参数（非事件驱动设备必须有过程量退化指标）")
        for p in fam.params:
            if p.sensor_type not in SENSOR_TYPES:
                problems.append(f"{fcode}/{p.code}: sensor_type {p.sensor_type} 不在枚举内")
            if p.category not in CATEGORIES:
                problems.append(f"{fcode}/{p.code}: category {p.category} 非法")
            if p.sigma <= 0:
                problems.append(f"{fcode}/{p.code}: sigma 必须为正")
            key = f"{fcode}/{p.code}"
            if key in seen_global:
                problems.append(f"{key}: 参数重复")
            seen_global[key] = fcode
    return problems


# ---------------------------------------------------------------------------
# 派生产物 1：phm_sensor 行
# ---------------------------------------------------------------------------
def sensor_code(family: str, p: ParamSpec, index: int) -> str:
    """生成测点编码，如 SLA-UV_INTENSITY_MW-01（≤64 字符）。"""
    prefix = {"sla_printer": "SLA", "force_bench": "FRC", "exoskeleton": "EXO",
              "fdm_printer": "FDM", "shaker": "SHK", "cnc": "CNC", "generic": "GEN"}.get(family, "PHM")
    short = p.code.upper()
    if len(short) > 24:
        short = short[:24]
    return f"{prefix}-{short}-{index + 1:02d}"


def to_sensor_rows(device_id: int, family: str, include_extended: bool = True) -> List[Dict[str, object]]:
    """生成可直接写入 `phm_sensor` 的行（只含可采集参数）。"""
    fam = get_family(family)
    rows: List[Dict[str, object]] = []
    idx = 0
    for p in fam.params:
        if not p.measurable:
            continue
        if not include_extended and not p.minimal:
            continue
        rows.append({
            "device_id": device_id,
            "sensor_code": sensor_code(family, p, idx),
            "sensor_name": p.name,
            "sensor_type": p.sensor_type,
            "metric_key": p.code,
            "unit": p.unit,
            "sample_rate": p.sample_rate,
            "position": p.position or None,
            "normal_range": None,
            "enabled": 1,
        })
        idx += 1
    return rows


# ---------------------------------------------------------------------------
# 派生产物 2：合成多参数退化序列（供偏离度热图/演示）
# ---------------------------------------------------------------------------
def simulate_series(family: str, n: int = 420, seed: int = 0, baseline_n: int = 120
                    ) -> Tuple[List[Dict[str, object]], np.ndarray]:
    """合成一条多参数退化序列。

    结构：前 `baseline_n` 个点为健康期（只含噪声），之后按 `drift_frac` **线性/二次混合**
    漂移（幂律加速，贴近真实磨损）。工况协变量只随季节/负载波动、不漂移——这样
    偏离度热图能直观地显示"哪些参数在恶化、哪些只是设备变忙"。

    返回 ``(params_meta, X)``，`X` 形状 ``(n, len(params))``，列顺序与 `params_meta` 一致。
    """
    if n < 10:
        raise ValueError("n 至少为 10")
    if not 0 < baseline_n < n:
        raise ValueError("baseline_n 必须在 (0, n) 之间")
    fam = get_family(family)
    params = [p for p in fam.params if p.measurable]
    rng_ss = np.random.SeedSequence(seed)
    children = rng_ss.spawn(len(params))
    t = np.arange(n, dtype=float)
    t0 = float(baseline_n)
    span = max(1.0, float(n - baseline_n))
    X = np.empty((n, len(params)), dtype=float)
    for j, p in enumerate(params):
        rng = np.random.default_rng(children[j])
        base = p.center + rng.normal(0.0, p.sigma, size=n)
        # 健康期的缓慢工况波动（低幅正弦），让基线看起来"像真的"
        base += p.sigma * 0.4 * np.sin(2 * np.pi * t / max(60.0, n / 6.0) + j)
        if p.degrades and p.drift_frac != 0.0:
            # 退化量：归一化进度 u∈[0,1]，用 u^1.6 表现"加速退化"。
            # 幅度上限按 12σ 截断：否则中心值大、噪声小的参数（如 UV 光强 25±0.25）
            # 会被算出 z≈29 这种不真实的偏离度，热图直接饱和、失去可读性。
            # 12σ 表示"末期已明显可检测"，与真实设备失效前的信噪比量级一致。
            drift = p.drift_frac * p.center
            cap = 12.0 * p.sigma
            drift = math.copysign(min(abs(drift), cap), drift)
            u = np.clip((t - t0) / span, 0.0, 1.0) ** 1.6
            base = base + drift * u
        X[:, j] = base
    meta: List[Dict[str, object]] = [
        {"code": p.code, "name": p.name, "unit": p.unit, "category": p.category,
         "sensorType": p.sensor_type, "degrades": p.degrades, "minimal": p.minimal}
        for p in params
    ]
    return meta, X
