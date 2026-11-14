# 12 设备参数清单与采集 SOP

> **本篇解决什么问题**：回答「要预测这些设备的寿命，到底该采什么参数」——这是把算法落到
> 现场的第一步，也是论文"实验设计"一章的素材。
>
> **本文件由 `tools/gen_param_artifacts.py` 从 `algo/phm/paramspec.py` 自动生成，请勿手工修改**；
> 参数库改完后重新生成即可（`python tools/gen_param_artifacts.py`）。同源产物还有
> `yudao/sql/phm_sensor_seed.sql`（测点种子数据），二者与代码永不漂移。

## 0. 参数分类框架（按类去找，比按设备去找不易漏）

| 类别 | 作用 | 在健康指数中的角色 |
| --- | --- | --- |
| **A** 工况参数 | 工况参数（协变量，必采但不作退化指标） | **协变量**：必采，但不作为退化指标（否则「设备变忙」会被误判成「设备变差」） |
| **B** 性能输出 | 性能输出（最核心的退化指标） | **最核心的退化指标**，直接对应功能退化 |
| **C** 能耗参数 | 能耗参数（强退化指标：效率下降的直接体现） | 强退化指标：效率下降的直接体现 |
| **D** 机械/结构参数 | 机械/结构参数（强退化指标，通常需较高采样率） | 强退化指标，通常要求较高采样率 |
| **E** 耗材/介质参数 | 耗材/介质参数（部分设备的核心，如电池、光敏树脂） | 部分设备的核心（电池、光敏树脂等） |

**三条选参数原则**

1. **优先选能反映功能退化的，而不是容易测的。** 温度曲线往往只是工况的镜像；
   精度、效率、间隙才随磨损变化。
2. **工况参数必须一起采。** 不记录负载/设定值，就永远分不清「变差」和「变忙」
   （Lei 2018 §6 也把「故障引起的微弱变化被时变工况淹没」列为挑战）。
3. **先测 3–5 个，不要一次上 20 个。** 参数越多，基线期数据质量要求越高。

## 1. 设备族与参数清单

### 1.1 光固化 3D 打印机（SLA/DLP/LCD）（`sla_printer`）

**退化链条**：光源衰减 → 曝光不足 → 固化不完全 → 尺寸偏差/层间结合变差 → 打印失败

| 参数 | 代码 | 单位 | 类别 | sensor_type | 采样率 | 最小集 | 退化指标 | 可采集 | 失效模式 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| UV 光强 | `uv_intensity_mw` | mW/cm² | B | LIGHT | 按次或频率待现场确认 | ✅ | ✅ | ✅ | 光源（LCD/激光/LED）亮度衰减——主要寿命瓶颈 |
| 打印层高偏差 | `layer_height_dev_um` | μm | B | POSITION | 按次或频率待现场确认 | ✅ | ✅ | ✅ | Z 轴定位精度下降/背隙增大（功能退化的直接证据） |
| Z 轴电机电流（峰值） | `z_axis_current_a` | A | C | CURRENT | 1000 Hz | ✅ | ✅ | ✅ | 离型膜老化 + 导轨磨损 → 剥离阻力上升 |
| 单层曝光时间 | `layer_exposure_ms` | ms | A | TIME | 按次或频率待现场确认 | ✅ | 协变量 | ✅ | 工况基准（光源衰减后会被人工补偿，故不能当退化指标） |
| 累计打印小时 | `print_hours` | h | A | TIME | 按次或频率待现场确认 | ✅ | 协变量 | ✅ | 时间基准（RUL 的自变量，非退化指标） |
| Z 轴振动（加速度） | `z_axis_vibration_g` | g | D | VIBRATION | 2000 Hz | — | ✅ | ✅ | 丝杆/导轨磨损（需 ≥1 kHz 采样） |
| 重涂（recoat）时间 | `recoat_time_s` | s | B | TIME | 按次或频率待现场确认 | — | ✅ | ✅ | 树脂回流不良 → 重涂变慢（很好的退化指标） |
| LCD 亮/暗像素比 | `lcd_black_ratio` | % | B | LIGHT | 按次或频率待现场确认 | — | ✅ | ✅ | 屏幕老化、坏点增多 |
| 树脂槽温度 | `resin_temp_c` | ℃ | A | TEMPERATURE | 1 Hz | — | 协变量 | ✅ | 影响黏度与反应速率——必须作为协变量 |
| 树脂黏度 | `resin_viscosity_mpas` | mPa·s | E | VISCOSITY | 按次或频率待现场确认 | — | ✅ | ✅ | 树脂老化、颜料沉降 |
| 单次打印成功率 | `print_success_rate` | % | B | SWITCH | 按次或频率待现场确认 | — | ✅ | ⚠ 人工统计 | 慢变量但最有说服力——**需系统统计，非传感器** |

**第一期最小可行集（5 个）**：`uv_intensity_mw`、`layer_height_dev_um`、`z_axis_current_a`、`layer_exposure_ms`、`print_hours`

**二期扩展（5 个）**：`z_axis_vibration_g`、`recoat_time_s`、`lcd_black_ratio`、`resin_temp_c`、`resin_viscosity_mpas`

**不进测点表（1 个，需人工/系统统计）**：`print_success_rate`（单次打印成功率）

### 1.2 力测试台（材料/结构力学试验）（`force_bench`）

**退化链条**：力传感器零点漂移 → 标定失效 → 位移/加载误差增大 → 试验数据不可信

| 参数 | 代码 | 单位 | 类别 | sensor_type | 采样率 | 最小集 | 退化指标 | 可采集 | 失效模式 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 力传感器零点漂移 | `load_cell_zero_drift_n` | N | B | PRESSURE | 按次或频率待现场确认 | ✅ | ✅ | ✅ | 应变片/电桥老化——计量可信度的核心 |
| 位移误差 | `displacement_error_um` | μm | B | POSITION | 按次或频率待现场确认 | ✅ | ✅ | ✅ | 丝杠/导轨磨损、编码器精度下降 |
| 作动器电流 | `actuator_current_a` | A | C | CURRENT | 1000 Hz | ✅ | ✅ | ✅ | 摩擦/阻力上升（效率下降的直接体现） |
| 力传感器灵敏度 | `load_cell_sensitivity_mv_v` | mV/V | B | VOLTAGE | 按次或频率待现场确认 | — | ✅ | ✅ | 应变片粘贴/弹性体疲劳导致灵敏度衰减 |
| 累计循环次数 | `cycle_count` | 次 | A | SWITCH | 按次或频率待现场确认 | — | 协变量 | ✅ | 时间/寿命基准（由接近开关或编码器计数得到） |
| 机架温度 | `frame_temp_c` | ℃ | A | TEMPERATURE | 1 Hz | — | 协变量 | ✅ | 工况协变量（长时间加载会升温） |
| 液压压力 | `hydraulic_pressure_mpa` | MPa | D | PRESSURE | 100 Hz | — | ✅ | ✅ | 密封老化、油液劣化 |
| 噪声 RMS（力信号） | `noise_rms_n` | N | D | VIBRATION | 2000 Hz | — | ✅ | ✅ | 连接松动、结构裂纹（高频特征） |

**第一期最小可行集（3 个）**：`load_cell_zero_drift_n`、`displacement_error_um`、`actuator_current_a`

**二期扩展（5 个）**：`load_cell_sensitivity_mv_v`、`cycle_count`、`frame_temp_c`、`hydraulic_pressure_mpa`、`noise_rms_n`

### 1.3 实验性助力外骨骼（`exoskeleton`）

**退化链条**：电机/减速器磨损 → 关节背隙与跟踪误差增大 → 助力精度下降；电池内阻上升 → 续航衰减

| 参数 | 代码 | 单位 | 类别 | sensor_type | 采样率 | 最小集 | 退化指标 | 可采集 | 失效模式 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 助力跟踪误差 | `assist_tracking_error_deg` | ° | B | POSITION | 按次或频率待现场确认 | ✅ | ✅ | ✅ | 控制与执行综合性能退化（最直接的助力效果指标） |
| 关节背隙 | `joint_backlash_deg` | ° | B | POSITION | 按次或频率待现场确认 | ✅ | ✅ | ✅ | 减速器/谐波齿轮磨损 |
| 电机电流 | `motor_current_a` | A | C | CURRENT | 1000 Hz | ✅ | ✅ | ✅ | 摩擦上升 / 助力效率下降 |
| 电池内阻 | `battery_internal_res_mohm` | mΩ | E | VOLTAGE | 按次或频率待现场确认 | ✅ | ✅ | ✅ | 电芯老化——续航衰减的直接原因 |
| 电池电压 | `battery_voltage_v` | V | E | VOLTAGE | 1 Hz | — | — | ✅ | 与内阻互补的电池状态量（受负载影响，需作协变量） |
| IMU 零偏 | `imu_bias_deg` | ° | B | POSITION | 按次或频率待现场确认 | — | ✅ | ✅ | 惯性单元零偏漂移（影响步态识别） |
| 执行器温度 | `actuator_temp_c` | ℃ | A | TEMPERATURE | 1 Hz | — | 协变量 | ✅ | 工况协变量（负载与散热条件） |
| 关节扭矩 | `joint_torque_nm` | N·m | C | PRESSURE | 1000 Hz | — | ✅ | ✅ | 输出能力（与电流互相印证） |

**第一期最小可行集（4 个）**：`assist_tracking_error_deg`、`joint_backlash_deg`、`motor_current_a`、`battery_internal_res_mohm`

**二期扩展（4 个）**：`battery_voltage_v`、`imu_bias_deg`、`actuator_temp_c`、`joint_torque_nm`

### 1.4 熔融沉积打印机（Raise Touch 示例）（`fdm_printer`）

**退化链条**：喷嘴磨损或堵塞 → 挤出不稳 → 标准试件线宽偏差

> HTTP GET；轮询间隔待现场测定。按作业记录状态和秒数，维保/换件由工单记录。手册响应不是实物寿命数据。

| 参数 | 代码 | 单位 | 类别 | sensor_type | 采样率 | 最小集 | 退化指标 | 可采集 | 失效模式 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 喷嘴实测温度 | `nozzle1_temp_c` | ℃ | A | TEMPERATURE | 按次或频率待现场确认 | ✅ | 协变量 | ✅ | 工况 |
| 喷嘴目标温度 | `nozzle1_target_c` | ℃ | A | TEMPERATURE | 按次或频率待现场确认 | ✅ | 协变量 | ✅ | 工况 |
| 稳定打印段喷嘴绝对温差 | `nozzle1_temp_error_c` | ℃ | B | TEMPERATURE | 按次或频率待现场确认 | ✅ | ✅ | ✅ | 温控异常 |
| 标准试件线宽绝对误差 | `coupon_line_width_error_mm` | mm | B | POSITION | 按次或频率待现场确认 | — | ✅ | ⚠ 人工统计 | 堵塞/磨损 |

**第一期最小可行集（3 个）**：`nozzle1_temp_c`、`nozzle1_target_c`、`nozzle1_temp_error_c`

**不进测点表（1 个，需人工/系统统计）**：`coupon_line_width_error_mm`（标准试件线宽绝对误差）

### 1.5 振动台（`shaker`）

**退化链条**：驱动或结构异常 → 同频同载下振幅跟踪误差升高

> 以太网地址表仅确认地址与数据类型。协议、访问功能、量纲、缩放、轮询率须现场确认；未确认不得入模型。

| 参数 | 代码 | 单位 | 类别 | sensor_type | 采样率 | 最小集 | 退化指标 | 可采集 | 失效模式 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 监控频率 | `shaker_freq_hz` | Hz | A | SPEED | 按次或频率待现场确认 | ✅ | 协变量 | ✅ | 工况 |
| 监控振幅 | `shaker_amp_mm` | mm | A | VIBRATION | 按次或频率待现场确认 | ✅ | 协变量 | ✅ | 工况 |
| 监控电流 | `shaker_current_a` | A | A | CURRENT | 按次或频率待现场确认 | ✅ | 协变量 | ✅ | 工况 |
| 同工况振幅绝对跟踪误差 | `shaker_amp_error_mm` | mm | B | VIBRATION | 按次或频率待现场确认 | ✅ | ✅ | ✅ | 驱动/结构异常 |

**第一期最小可行集（4 个）**：`shaker_freq_hz`、`shaker_amp_mm`、`shaker_current_a`、`shaker_amp_error_mm`

### 1.6 CNC 加工中心（`cnc`）

**退化链条**：刀具或主轴退化 → 标准切削偏差增加 → 超出加工验收限

> 串口地址表 V1.0。状态 26、程序行 34、进度 38 与切削时间 192 用于运行分段；报警须去重并人工确认。通讯参数、缩放与采样率待现场确认。

| 参数 | 代码 | 单位 | 类别 | sensor_type | 采样率 | 最小集 | 退化指标 | 可采集 | 失效模式 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 主轴速率寄存器原值 | `cnc_spindle_rate_raw` | raw | A | SPEED | 按次或频率待现场确认 | ✅ | 协变量 | ✅ | 工况 |
| 进给倍率寄存器原值 | `cnc_feed_override_raw` | raw | A | SPEED | 按次或频率待现场确认 | ✅ | 协变量 | ✅ | 工况 |
| 主轴倍率寄存器原值 | `cnc_spindle_override_raw` | raw | A | SPEED | 按次或频率待现场确认 | ✅ | 协变量 | ✅ | 工况 |
| 稳态切削转速绝对误差 | `cnc_spindle_speed_error_rpm` | rpm | B | SPEED | 按次或频率待现场确认 | ✅ | ✅ | ✅ | 主轴跟踪异常 |
| 刀具后刀面磨损量 | `cnc_tool_wear_mm` | mm | B | POSITION | 按次或频率待现场确认 | — | ✅ | ⚠ 人工统计 | 刀具磨损 |

**第一期最小可行集（4 个）**：`cnc_spindle_rate_raw`、`cnc_feed_override_raw`、`cnc_spindle_override_raw`、`cnc_spindle_speed_error_rpm`

**不进测点表（1 个，需人工/系统统计）**：`cnc_tool_wear_mm`（刀具后刀面磨损量）

### 1.7 通用实验室低频设备（`generic`）

**退化链条**：无高频监测条件时，用运行时长/环境/维保/故障四类事件做可靠性统计与加权评分

> 该类设备通常没有过程量数据，走「事件驱动可靠性 + 指标驱动加权」双主线。

| 参数 | 代码 | 单位 | 类别 | sensor_type | 采样率 | 最小集 | 退化指标 | 可采集 | 失效模式 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 环境温度 | `env_temp_c` | ℃ | A | TEMPERATURE | 1 Hz | ✅ | 协变量 | ✅ | 环境协变量（影响多数设备寿命） |
| 环境湿度 | `env_humidity_pct` | %RH | A | HUMIDITY | 1 Hz | ✅ | 协变量 | ✅ | 环境协变量（潮湿加速腐蚀/绝缘老化） |
| 单日运行小时 | `run_hours` | h | A | TIME | 按次或频率待现场确认 | ✅ | 协变量 | ✅ | 工况/强度基准（RUL 与可用度的自变量） |

**第一期最小可行集（3 个）**：`env_temp_c`、`env_humidity_pct`、`run_hours`

## 2. 采集 SOP（基线期 → 退化期）

1. **基线期采集**：设备处于正常状态，至少 **2 周 / ≥100 个采样点**，覆盖典型工况；
   同时记录工况参数（负载、设定值、环境温湿度），否则后续无法剥离工况影响。
2. **采样频率**：结构类原始波形的采样率由诊断频带决定，网关先提取窗口特征；协议轮询率按现场验证，按次数据随工艺节拍；
   低频设备（无过程量）只采运行、维保、故障三类事件，走可靠性统计主线。
3. **标定锚点**：至少等到**一台设备跑到失效**后回头标定 `scale`（多少倍基线波动算失效）；
   在此之前用 `explicit` 模式手工填「失效时的指标值」，并标注为经验值。
4. **数据治理**：统一单位/时区；缺失值显式标注（不要填充后再算）；
   异常值先区分「传感器故障」与「设备真实异常」，前者剔除、后者必须保留。
5. **维保后重采基线**：更换光源/离型膜/传感器后，基线统计量必须重算，
   否则会把「刚修好」误判成「还在退化」。

## 3. 与数据库表结构的映射

| `paramspec` 字段 | `phm_sensor` 列 | 说明 |
| --- | --- | --- |
| `code` | `metric_key` | 指标键，与 `phm_measurement.metric_key` 对应 |
| `name` | `sensor_name` | 测点中文名 |
| `sensor_type` | `sensor_type` | 见下表枚举 |
| `unit` | `unit` | 单位 |
| `sample_rate` | `sample_rate` | Hz；按层/按次采集为 NULL |
| `position` | `position` | 安装位置 |
| 现场标定结果 | `normal_range` | 初始为 NULL；合成参数不进入生产正常范围 |

**`sensor_type` 枚举（本次扩展了 6 个物理量类型）**：

| 值 | 含义 | 典型参数 |
| --- | --- | --- |
| `VIBRATION` | 振动（加速度/速度/RMS） | `z_axis_vibration_g`、`noise_rms_n` |
| `TEMPERATURE` | 温度 | `resin_temp_c`、`frame_temp_c` |
| `CURRENT` | 电流 | `z_axis_current_a`、`actuator_current_a` |
| `SPEED` | 转速 | `shaker_freq_hz`、`cnc_spindle_rate_raw` |
| `HUMIDITY` | 湿度 | `env_humidity_pct` |
| `SWITCH` | 开关量/计数 | `print_success_rate`、`cycle_count` |
| `POWER` | 功率 | — |
| `LIGHT` | 光强/亮度/透光率（新增） | `uv_intensity_mw`、`lcd_black_ratio` |
| `POSITION` | 位置/位移/角度偏差（新增） | `layer_height_dev_um`、`displacement_error_um` |
| `PRESSURE` | 压力/力/扭矩（新增） | `load_cell_zero_drift_n`、`hydraulic_pressure_mpa` |
| `VOLTAGE` | 电压/电学量（新增） | `load_cell_sensitivity_mv_v`、`battery_internal_res_mohm` |
| `TIME` | 时间类（曝光时间/重涂时间等，新增） | `layer_exposure_ms`、`print_hours` |
| `VISCOSITY` | 黏度（新增） | `resin_viscosity_mpas` |

## 4. 与同事修订版的差异（为什么不是照搬）

| 项 | 同事版 | 本版处理 |
| --- | --- | --- |
| 参数清单形态 | 一份 398 行 Markdown | **结构化数据（`paramspec.py`）**，同时生成 SQL 与本文档，不会漂移 |
| 人工统计指标 | 与传感器参数混列 | 用 `measurable=False` 显式区分，**不进测点表**、只进文档 |
| 工况参数 | 标注为 A 类 | 结构化 `degrades=False`，并加**单元测试**保证协变量不参与退化判定 |
| sensor_type | 无（走自有模型） | 映射到本项目 `phm_sensor.sensor_type`，并把缺的 6 类物理量补进枚举 |
| 测点编码 | 无 | 自动生成 `SLA-UV_INTENSITY_MW-01` 形式，带唯一性测试 |

## 5. 自检

```powershell
cd <PHM>
python tools/gen_param_artifacts.py --check   # 文档/SQL 是否与参数库一致
python tools/sql_check.py yudao\sql\*.sql     # 种子 SQL 静态校验
cd algo && python -m unittest tests.test_degradation   # 参数库 + 退化算法测试
```
