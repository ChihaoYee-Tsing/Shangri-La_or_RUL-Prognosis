# PHM 模块 API 契约（yudao/ruoyi-vue-pro 规范）

> 本文件是 Java 后端、Vue 前端、Python 算法服务三方共同遵守的唯一接口契约。
> 任何一方改动接口，必须先改本文件。

## 0. 通用约定

| 项 | 约定 |
| --- | --- |
| 基础路径 | `/admin-api/phm/**`（后端 `yudao-module-phm`，`@RequestMapping(PREFIX + "/phm/...")`） |
| 认证 | 复用 yudao `@PreAuthenticate`/Sa-Token，前端 `request` 封装自动带 `Authorization: Bearer` |
| 权限标识 | `phm:device:query` / `phm:device:create` / `phm:device:update` / `phm:device:delete` / `phm:device:export` / `phm:health:query` / `phm:health:calc` / `phm:rul:query` / `phm:rul:predict` / `phm:model:query` / `phm:model:train` / `phm:model:publish` / `phm:model:offline` / `phm:alarm:query` / `phm:alarm:handle`；数据接入 ingest 复用 `phm:device:create`（网关/算法服务调用，未单独定义标识） |
| 响应体 | `CommonResult<T>`：`{ "code": 0, "data": ..., "msg": "" }`；分页 `PageResult<T>`：`{ "list": [...], "total": 123 }` |
| 时间格式 | `yyyy-MM-dd HH:mm:ss`（`LocalDateTime` + `@JsonFormat`，yudao 全局配置） |
| 分页参数 | `pageNo`（默认 1）、`pageSize`（默认 10） |
| 多租户 | 所有表带 `tenant_id`；算法服务走内部调用时使用 `@TenantIgnore` |

## 1. 设备台账 Device

| 方法 | 路径 | 入参 | 返回 |
| --- | --- | --- | --- |
| GET | `/admin-api/phm/device/page` | `pageNo,pageSize,deviceCode,deviceName,category,lifecycleStage,status,deptId` | `PageResult<DeviceRespVO>` |
| GET | `/admin-api/phm/device/get?id=` | `id` | `DeviceRespVO` |
| GET | `/admin-api/phm/device/simple-list` | `category?` | `List<DeviceRespVO>` |
| POST | `/admin-api/phm/device/create` | `DeviceSaveReqVO` | `Long` |
| PUT | `/admin-api/phm/device/update` | `DeviceSaveReqVO` | `Boolean` |
| DELETE | `/admin-api/phm/device/delete?id=` | `id` | `Boolean` |
| GET | `/admin-api/phm/device/export-excel` | 同 page | 文件流 |

`DeviceRespVO`（字段名与截图一致）：

```jsonc
{
  "id": 1, "deviceCode": "SLA", "deviceName": "光固化3D打印机", "deviceModel": "AsterRay",
  "category": "增材制造设备", "categoryName": "增材制造设备",
  "deptId": 100, "deptName": "总部", "location": "3F-301",
  "lifecycleStage": 3, "lifecycleStageName": "使用",
  "status": 1, "statusName": "正常",
  "importanceLevel": 4, "monitorMode": "LOW_FREQ",
  "purchaseDate": "2023-05-01", "commissionDate": "2023-06-01",
  "designLifeHours": 20000, "accumulatedHours": 4320,
  "remark": "", "createTime": "2026-01-01 10:00:00"
}
```

枚举（同时写入 `system_dict_data`，见 `sql/phm_dict.sql`）：

- `lifecycleStage`：1 采购、2 入库、3 使用、4 维修、5 停用、6 报废
- `status`：1 正常、2 关注、3 预警、4 故障、5 停用
- `monitorMode`：`HIGH_FREQ` 高频振动、`LOW_FREQ` 低频运行、`EVENT` 仅事件型
- `importanceLevel`：1–5（5 最高）

## 2. 健康评分 HealthIndex

| 方法 | 路径 | 入参 | 返回 |
| --- | --- | --- | --- |
| GET | `/admin-api/phm/health-index/page` | `pageNo,pageSize,deviceId,healthLevel,startTime,endTime` | `PageResult<HealthIndexRespVO>` |
| GET | `/admin-api/phm/health-index/latest?deviceId=` | `deviceId` | `HealthIndexRespVO`（无记录返回 `null`） |
| GET | `/admin-api/phm/health-index/trend` | `deviceId,startTime,endTime,granularity=DAY` | `List<HealthIndexTrendVO>` |
| POST | `/admin-api/phm/health-index/calculate` | `HealthCalcReqVO` | `HealthIndexRespVO` |
| GET | `/admin-api/phm/health-index/overview` | 无 | `HealthOverviewVO` |

```jsonc
// HealthIndexRespVO —— 直接驱动截图中的「设备健康评分」弹窗
{
  "id": 99, "deviceId": 1, "deviceCode": "SLA", "deviceName": "光固化3D打印机",
  "deviceModel": "AsterRay", "deptName": "总部", "lifecycleStageName": "使用",
  "calcTime": "2026-10-14 09:52:00",
  "hiScore": 82.4,            // 0-100
  "healthLevel": 2,           // 1 优 2 良 3 中 4 差 5 故障
  "healthLevelName": "良",
  "degradationStage": "NORMAL", // NORMAL 平稳 / DEGRADING 退化 / CRITICAL 临界
  "method": "COMBINED_WEIGHT", // ENTROPY | AHP | COMBINED_WEIGHT | MAHALANOBIS | PCA_FUSION
  "modelVersion": "hi-combined-v1",
  "subScores": [              // 维度得分，前端雷达图
    {"key": "run",      "name": "运行状态", "score": 88.0, "weight": 0.30, "detail": "累计运行 4320h / 设计 20000h"},
    {"key": "maint",    "name": "维保依从", "score": 79.5, "weight": 0.25, "detail": "近 12 月保养 4/4 次"},
    {"key": "fault",    "name": "故障历史", "score": 74.2, "weight": 0.25, "detail": "近 12 月故障 2 次, MTBF 1560h"},
    {"key": "env",      "name": "环境工况", "score": 90.1, "weight": 0.10, "detail": "温湿度越限 3 次"},
    {"key": "perf",     "name": "性能趋势", "score": 81.3, "weight": 0.10, "detail": "RMS 单调性 0.71"}
  ],
  "topFactors": [             // 主要扣分项（前端高亮）
    {"name": "故障频次", "contribution": -12.5, "suggestion": "缩短点检周期至 7 天"}
  ],
  "featureSnapshot": {"rms": 0.412, "kurtosis": 3.18, "mtbfHours": 1560},
  "windowStart": "2026-04-14 00:00:00", "windowEnd": "2026-10-14 00:00:00"
}
```

```jsonc
// HealthCalcReqVO
{ "deviceId": 1, "method": "COMBINED_WEIGHT", "windowDays": 180, "save": true }
```

```jsonc
// HealthOverviewVO（数据大屏 / 首页卡片）
{ "deviceTotal": 9, "levelCounts": {"1": 2, "2": 4, "3": 2, "4": 1, "5": 0},
  "avgHiScore": 81.6, "warningCount": 3, "faultCount": 0,
  "lifecycleCounts": {"3": 8, "4": 1}, "avgRulDays": 213.5 }
```

## 3. 寿命预测 RUL

| 方法 | 路径 | 入参 | 返回 |
| --- | --- | --- | --- |
| GET | `/admin-api/phm/rul/page` | `pageNo,pageSize,deviceId,modelCode,warningLevel,startTime,endTime` | `PageResult<RulPredictionRespVO>` |
| GET | `/admin-api/phm/rul/latest?deviceId=` | `deviceId` | `RulPredictionRespVO` |
| GET | `/admin-api/phm/rul/trend` | `deviceId,limit=30` | `List<RulTrendVO>` |
| POST | `/admin-api/phm/rul/predict` | `RulPredictReqVO` | `RulPredictionRespVO` |
| GET | `/admin-api/phm/rul/curve?deviceId=&modelCode=` | — | `RulCurveVO`（退化轨迹 + 阈值 + 预测分布） |

```jsonc
// RulPredictionRespVO
{
  "id": 501, "deviceId": 1, "deviceCode": "SLA", "deviceName": "光固化3D打印机",
  "calcTime": "2026-10-14 09:52:00",
  "rulValue": 186.0, "rulUnit": "DAY",        // DAY | HOUR | CYCLE
  "rulLower": 121.0, "rulUpper": 268.0, "confidence": 0.90,
  "healthIndex": 82.4, "failureThreshold": 60.0,
  "degradationModel": "WIENER_NONLINEAR",     // WIENER | WIENER_NONLINEAR | GAMMA | IG | PF | CNN_LSTM | SIMILARITY | WEIBULL
  "modelCode": "wiener-nl-sla-v2", "modelVersion": "v2",
  "warningLevel": 2,                          // 1 正常 2 关注 3 预警 4 紧急
  "warningLevelName": "关注",
  "params": {"mu": 0.00042, "sigma": 0.031, "beta": 1.35, "x0": 0.18, "threshold": 0.40},
  "metrics": {"rmse": 14.2, "mae": 10.8, "score": 412.5, "picp": 0.91},
  "suggestion": "预计 2027-04 触及失效阈值，建议 2027-02 前安排预防性更换"
}
```

```jsonc
// RulPredictReqVO
{ "deviceId": 1, "horizonDays": 365, "degradationModel": "WIENER_NONLINEAR",
  "modelCode": "wiener-nl-sla-v2", "confidence": 0.9, "save": true }
```

```jsonc
// RulCurveVO —— 注意 threshold 是**退化量尺度**的 Y 值（低频设备 D=1 表示设计寿命耗尽）
{ "deviceId": 1, "historyX": [0,1,2], "historyY": [0.10,0.12,0.14],
  "predictX": [3,4,5], "predictY": [0.16,0.18,0.20],
  "lowerY": [0.15,0.16,0.17], "upperY": [0.17,0.20,0.23],
  "threshold": 1.0, "percentiles": {"p05": 120, "p50": 186, "p95": 268} }
```

> **两处阈值尺度必须分清（工程上极易混淆）**：
> | 字段 | 尺度 | 默认值 | 含义 |
> | --- | --- | --- | --- |
> | `RulPredictionRespVO.failureThreshold` | **HI 尺度**（0~100） | `60` | 健康指数低于 60 视为功能失效（对应 `phm_rule.rul_threshold`） |
> | `RulCurveVO.threshold` | **退化量尺度** | `1.0` | 退化量 D 的首达阈值；低频设备 D=1 即"设计寿命耗尽"（见 `docs/01` §2） |
> | `phm_rul_prediction.failure_threshold` 列 | 与 `failureThreshold` 同尺度 | 60 | — |

## 4. 模型管理 Model

| 方法 | 路径 | 入参 | 返回 |
| --- | --- | --- | --- |
| GET | `/admin-api/phm/model/page` | `pageNo,pageSize,modelCode,algorithmType,status` | `PageResult<ModelRespVO>` |
| GET | `/admin-api/phm/model/get?id=` | `id` | `ModelRespVO` |
| POST | `/admin-api/phm/model/create` | `ModelSaveReqVO` | `Long` |
| PUT | `/admin-api/phm/model/update` | `ModelSaveReqVO` | `Boolean` |
| DELETE | `/admin-api/phm/model/delete?id=` | `id` | `Boolean` |
| POST | `/admin-api/phm/model/train` | `ModelTrainReqVO` | `ModelTrainRespVO`（异步：返回 `taskId`） |
| GET | `/admin-api/phm/model/train-status?taskId=` | — | `{status,progress,metrics,log}` |
| PUT | `/admin-api/phm/model/publish?id=` | — | `Boolean`（发布后成为该设备类别默认模型） |
| PUT | `/admin-api/phm/model/offline?id=` | — | `Boolean` |
| GET | `/admin-api/phm/model/metrics?id=` | — | `{rmse,mae,score,picp,curves:{...}}` |

```jsonc
// ModelRespVO
{ "id": 7, "modelCode": "cnn-lstm-fd001-v1", "modelName": "CNN-LSTM 涡扇发动机RUL",
  "algorithmType": "CNN_LSTM", "deviceCategory": "旋转机械",
  "datasetCode": "C-MAPSS-FD001", "version": "v1", "status": 2,
  "params": {"window": 30, "channels": 14, "hidden": 64, "dropout": 0.2, "lr": 0.001, "epochs": 80},
  "metrics": {"rmse": 13.87, "mae": 10.42, "score": 388.1, "picp": 0.90, "coverageAlpha": 0.9},
  "artifactPath": "algo/artifacts/cnn-lstm-fd001-v1", "publishedTime": "2026-10-14 10:00:00",
  "trainStartTime": "2026-10-14 09:10:00", "trainEndTime": "2026-10-14 09:58:00" }
```

```jsonc
// ModelTrainReqVO
{ "modelCode": "cnn-lstm-fd001-v1", "modelName": "CNN-LSTM 涡扇发动机RUL",
  "algorithmType": "CNN_LSTM", "datasetCode": "C-MAPSS-FD001",
  "params": {"window": 30, "epochs": 80, "lr": 0.001, "batchSize": 64, "hidden": 64, "dropout": 0.2},
  "deviceCategory": "旋转机械" }
```

## 5. 告警 Alarm

| 方法 | 路径 | 入参 | 返回 |
| --- | --- | --- | --- |
| GET | `/admin-api/phm/alarm/page` | `pageNo,pageSize,deviceId,alarmType,level,status,startTime,endTime` | `PageResult<AlarmRespVO>` |
| PUT | `/admin-api/phm/alarm/handle` | `{id, handleRemark}` | `Boolean` |
| GET | `/admin-api/phm/alarm/unhandled-count` | — | `Long` |

`alarmType`（6 种，与 `AlarmTypeEnum`、`phm_schema.sql` 一致）：`HI_DROP` 健康度骤降、`HI_LOW` 健康度低于阈值、`RUL_SHORT` 剩余寿命不足、`TREND_ABNORMAL` 退化趋势异常、`DATA_MISSING` 数据缺失、`FAULT_PREDICTED` 故障预测。

`phm_alarm.level` 语义为 **1 提示 / 2 一般 / 3 严重 / 4 紧急**，与 `phm_rul_prediction.warning_level`
（**1 正常 / 2 关注 / 3 预警 / 4 紧急**）**不是同一套等级**，前后端均不得混用
（Java 侧 `AlarmConvert` 与 Python 侧 `ALARM_LEVEL_NAMES` 已分别按此实现）。

## 6. 数据接入 Ingest（供采集服务/边缘网关/算法服务回写）

| 方法 | 路径 | 入参 | 返回 |
| --- | --- | --- | --- |
| POST | `/admin-api/phm/ingest/measurement` | `{deviceId, items:[{sensorId|sensorCode, ts, metricKey, value, quality}]}` | `{accepted, rejected}` |
| POST | `/admin-api/phm/ingest/run-log` | `{deviceId, runDate, runHours, startCount, loadRatio, envTemp, envHumidity}` | `Boolean` |
| POST | `/admin-api/phm/ingest/maintenance` | `MaintenanceRecordIngestReqVO` | `Long` |
| POST | `/admin-api/phm/ingest/fault` | `FaultRecordIngestReqVO` | `Long` |

> **实施说明（与初版契约的两处偏差，已按实现同步）**：
> 1. 维保/故障接入的 VO 定名为 `MaintenanceRecordIngestReqVO` / `FaultRecordIngestReqVO`，
>    位于 `controller/admin/ingest/vo/`，仅由 `PhmIngestService` 消费
>    （避免与未来「维保管理」模块的 `MaintenanceSaveReqVO` 同名冲突）。
> 2. ingest 接口权限沿用 `phm:device:create`（契约 §0 未定义 ingest 专用标识）；
>    若后续新增 `phm:ingest:write`，Java 侧只需改 4 处 `@PreAuthorize`，并同步 `phm_menu.sql`。

## 7. Python 算法服务内部契约（`algo/phm/serve.py`）

算法服务默认监听 `127.0.0.1:9100`，仅内网调用，无鉴权（由 Java 侧网关保护）。

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| GET | `/api/v1/health` | 服务存活 + 已加载模型清单 |
| POST | `/api/v1/health-index/calculate` | **两种模式**（见下） |
| GET | `/api/v1/health-index/trend?deviceId=&days=` | 健康指数趋势（`[{calcTime, hiScore, healthLevel, healthLevelName}]`，演示模式按月滚动窗口） |
| POST | `/api/v1/rul/predict` | 入参 `{deviceId, series, threshold, model, confidence, horizonDays}`（见下） |
| POST | `/api/v1/model/train` | 入参 `{datasetCode, algorithmType, params}` → `{taskId}` |
| GET | `/api/v1/model/train-status?taskId=` | `{status, progress, metrics, log}` |
| GET | `/api/v1/model/list` | 已加载模型 |
| POST | `/api/v1/reliability/weibull` | 入参二选一：`{deviceId}`（演示/内部）或 `{intervals, suspended, repairHours}`（外部原始数据，Java 侧走这条） |

### 7.1 健康评分：演示模式 vs 外部数据模式（**关键**）

| 模式 | 触发条件 | 行为 |
| --- | --- | --- |
| **演示/内部模式** | 请求只有 `deviceId`（可带 `method`/`windowDays`） | 用服务内置的 9 台仿真设备数据完整计算五维得分 |
| **外部数据模式** | 请求带 `dimScores` / `features` / `series` / `rule` / `deviceCode` **任一** | **只按请求数据计算，绝不查询演示设备**；返回 `source:"request"`、`partial`、`missingDims`、`note` |

外部数据模式的维度来源优先级（后者不覆盖前者）：

1. `dimScores`：`{"run":88,"maint":79,"fault":74,"env":90,"perf":81}` —— **推荐**，Java 侧已算好五维分时直接传；
2. `features.dimScores` 或 `features.subScores`（`[{key,score}]`）—— 兼容 `AlgoHealthIndexReqDTO.features` 直接塞入；
3. `series`：`{t,x}` —— 只能合法推出 `perf` 维度（单调性/趋势性/鲁棒性 + 退化幅度），其余维度进入 `missingDims`。

权重来源优先级：`rule.weights`（Java 已标定）→ `rule.dimWeights` → `rule.ahpMatrix`（AHP 幂法，返回体 note 里给出 CR）→ 默认 AHP 权重。
**单台设备不启用熵权**（熵权需要多设备样本矩阵，单台上在数学上没有意义）。

> **调用方契约**：Java 的 `mergeAlgoResult` 只覆盖非空字段，因此 `partial=true` 时未计算的维度不会污染 Java 自己的结果。若请求完全无数据，返回 `{error, code:1050000011, partial:true}` 而**不会**用演示数据兜底。

### 7.2 RUL 预测的两种模式

* 带 `series` → **外部模式**：按请求序列做单轨迹 Wiener 拟合；`threshold` **必填**（与 `series.x` 同尺度，缺失返回 `code 1050000021`），`confidence`/`horizonDays` 生效；返回体带 `warning` 说明单轨迹漂移估计方差约 `σ²/Λ`，建议先训练并发布总体模型。
* 不带 `series` → 演示/内部模式：用内置随机效应 Wiener + 首达时间，按 `deviceId` 返回；`degradationModel` 会被回显为 `requestedModel`，非统计模型时附说明（PF/CNN 在线推理尚未接入，见 `docs/07` P2）。

**可靠性出参（与 `algo/phm/serve.py` 实现逐字一致，演示看板依赖这些字段名）**：

```jsonc
{ "beta": 2.272, "eta": 1247.6, "mtbf": 1105.1, "b10": 463.4, "b50": 1050.0,
  "ksStat": 0.12, "ksCritical": 0.55, "betaAtBound": false,
  "stage": "WEAR_OUT_EARLY", "stageNote": "β>1：失效率递增，处于耗损期…",
  "nFailures": 3, "poolLevel": "CATEGORY", "poolNote": "类别「医学检测仪器」",
  "pooledDevices": 3, "pooledIntervals": 6, "pooledCensored": 0,
  "mttr": 12.5, "availability": 0.988, "nhpp": {"m": 1.31, "verdict": "…"},
  "laplace": {"U": -0.02, "trend": "无显著趋势"}, "predictable": true,
  "curveX": [0.01, …], "curveY": [0.999, …],   // 生存函数 R(t)，**不是** `curve` 对象
  "conclusion": "…", "note": "…" }
```

> 两个必须注意的字段语义（演示看板已按此实现）：
> 1. 威布尔曲线用 **`curveX` / `curveY` 两个数组**（`curveX` 为时间、`curveY` 为生存函数 R(t)），
>    不存在 `curve` 对象；
> 2. `POST /api/v1/rul/predict` 返回的 `curve.threshold` 是**退化量阈值（Y 值，默认 1.0）**，
>    不是天数；RUL 天数阈值在 `warningLevel`/`suggestion` 里体现。

**演示看板额外使用的只读接口**（`demo/index.html` 依赖，Java 侧可选实现）：

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| GET | `/api/v1/demo/devices` | 9 台实验室设备的台账 + 最新健康评分（演示用；接入现场后由 Java 侧 `/phm/device/page` 取代） |
| GET | `/api/v1/alarm/list?deviceId=` | 告警列表（Java 侧对应 `/phm/alarm/page`） |
| GET | `/api/v1/model/list` | 模型清单（Java 侧对应 `/phm/model/page`） |
| GET | `/api/v1/health` | 服务存活 + 已加载模型 |

`series` 统一格式（低频设备与 C-MAPSS 共用）：

```jsonc
{ "unit": "DAY", "t": [0,1,2,3], "x": [0.10,0.12,0.14,0.16],
  "features": {"rms": [...], "temp": [...]}, "eventFlags": [0,0,1,0] }
```

## 8. 前端页面清单（`yudao/web/src/views/phm/`）

| 页面 | 路径 | 对应截图/菜单 |
| --- | --- | --- |
| 设备健康管理（列表+评分弹窗） | `health/index.vue` + `components/HealthScoreDialog.vue` | 截图主体：搜索(设备名称/设备编码) + 表格(序号/设备编码/设备名称/…/状态/生命周期阶段/操作[详情|健康评分]) + 「设备健康评分」弹窗 |
| 寿命预测 | `rul/index.vue` | 退化轨迹 + RUL 区间 + 分位数 |
| 设备台账 | `device/index.vue` | 设备接入管理-设备台账 |
| 模型管理 | `model/index.vue` | 训练/发布/指标对比 |
| 健康告警 | `alarm/index.vue` | 告警管理-健康告警 |
| 健康大屏 | `dashboard/index.vue` | 数据大屏(8084) 复用卡片 |

菜单父子关系（`sql/phm_menu.sql` 实际实现）：`健康管理` 目录（ID 300100，**当前为顶级目录**，`parent_id=0`）→ 设备健康管理 `phm/health/index`、寿命预测 `phm/rul/index`、健康告警 `phm/alarm/index`、模型管理 `phm/model/index`、设备台账 `phm/device/index`、健康大屏 `phm/dashboard/index`。

> **与现网菜单的对接 TODO**：现网（截图）的层级是「维保管理 → 健康管理」与「设备接入管理 → 设备台账」。
> 但 yudao 官方初始化数据里没有这两个目录，其真实菜单 ID 需在现网库中查
> （`SELECT id,name FROM system_menu WHERE name IN ('维保管理','设备接入管理');`），
> 查到后把 300100 / 300140 的 `parent_id` 改为对应值即可，脚本中已用 `-- TODO 待确认` 标注。

---

## 8. 参数级诊断接口（v1.1 新增）

参数级偏离度与退化阶段判定是"能不能定位到具体原因"的关键，单独列出。两者都支持
**演示数据模式**（GET，合成多参数序列）与**外部数据模式**（POST，请求自带原始数据，
绝不回退演示数据）。

### 8.1 参数级标准化偏离度（热图数据）

`GET /api/v1/health/deviations?deviceId={id}[&family=...&n=...&baselineRows=...]`

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| `mode` | string | `demo-synthetic` / `external` |
| `family` | string | 参数族：`sla_printer` / `force_bench` / `exoskeleton` / `generic` |
| `params` | array | 参数元信息（`code/name/unit/category/sensorType/degrades/minimal`） |
| `t` | int[] | 采样序号 |
| `z` | number[][] | 偏离度矩阵（行=时间，列=参数；以基线为参照） |
| `currentZ` / `trend` | number[] | 当前偏离度 / 末段趋势（每步斜率） |
| `topOffenders` | array | 按 `|currentZ|` 降序的前 3 名（含 `code/name/unit/currentZ/peakZ/trend`） |
| `scaleType` | string | `mad`（稳健，默认）/ `std` |
| `degenerate` | int[] | 基线期无变化的常量参数下标（**显式置 0，不做除零**） |
| `maxAbsZ` | number | 全矩阵最大绝对偏离度，供前端定色阶 |
| `baselineRows` | int | 基线行数（前 N 行） |

外部数据模式请求体：`{"baseline": [[...]], "readings": [[...]], "codes": ["uv_intensity_mw", ...], "robust": true}`
——`baseline` 与 `readings` 列数必须一致，返回 `mode=external`。

### 8.2 首次预测时刻（FPT）与多阶段划分

`GET /api/v1/health/degradation?deviceId={id}[&alarmFraction=0.18&consecutive=5&stages=3]`

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| `fpt.confirmed` | bool | 是否检出退化起点 |
| `fpt.fptIndex` / `fpt.fptStep` | int | 退化起点（全区间下标 / 序列内下标） |
| `fpt.nTriggered` | int | 越界点总数（用于判断"偶发尖峰"还是"持续越界"） |
| `alarmThreshold` | number | 告警阈值（默认 `0.18 × 失效阈值`） |
| `stages.labels` | int[] | 阶段编号（1=最健康，按簇中心升序） |
| `stages.boundaries` | int[] | 阶段跃变处的下标 |
| `stages.stageNames` | string[] | 健康/轻度退化/中度退化/… |
| `stages.currentStageName` | string | 当前阶段 |
| `t` / `x` | array | 退化量与时间（`x` 为退化量 D，D=1 表示设计寿命耗尽） |

**注意**：`fpt` 与阶段判断只用于"什么时候开始退化、现在处在哪个阶段"，不用于替代 RUL；
点估计仍以 `/api/v1/rul/predict` 的中位数为准。

---

## 附录 D · RUL 模型来源字段（2026-10 评审 #4 增补）

`/admin-api/phm/rul/predict` 与 `/admin-api/phm/rul/curve` 响应新增：

| 字段 | 取值 | 含义 |
| --- | --- | --- |
| `modelSource` | `ALGORITHM_SERVICE` / `BUILT_IN` / `INTERNAL_FALLBACK` | 实际执行主体 |
| `requestedModel` | 字符串 | 调用方请求的模型（可能为 null） |
| `actualModel` | 字符串 | 实际执行的模型 |
| `fallbackReason` | 字符串 | 回退原因（仅 `INTERNAL_FALLBACK` 非空） |
| `traceId` | 字符串 | 与后端 WARN 日志对应的追踪 ID |

**约定**：当算法服务拒绝请求模型（例如 CNN/LSTM 无可用权重）时，Java 回退内置
`WIENER_NONLINEAR`，**必须**在响应中标记 `INTERNAL_FALLBACK` 并给出原因与 traceId，
不得把内置预测伪装成请求模型的结果；内置模型也不可用时应显式报错（`ALGORITHM_SERVICE_ERROR`）。


---

## 附录 E · 算法服务安全与错误状态码（2026-10 评审 #2 增补）

| 项 | 默认 | 环境变量 |
| --- | --- | --- |
| 监听地址 | `127.0.0.1` | `--host` |
| 跨源 | **默认不开放**；仅回显白名单 | `PHM_CORS_ORIGINS=http://a,http://b` |
| 请求体上限 | 2 MB（超出 413） | `PHM_MAX_BODY_BYTES` |
| 训练并发上限 | 2（超出 429） | `PHM_MAX_TRAIN_CONCURRENCY` |
| 训练任务保留 | 50 条 / 1 小时（可清理） | `PHM_TRAIN_TASKS_MAX`、`PHM_TRAIN_TASKS_TTL` |
| 服务间鉴权 | 关闭（演示）；开启后 POST 需 `Authorization: Bearer <token>` | `PHM_API_TOKEN` |

**方法与状态码**：`/health-index/calculate`、`/rul/predict`、`/reliability/weibull`、`/model/train` 只允许 POST（GET→405）；
参数错误→400；请求体过大→413；并发超限→429；未鉴权→401；未知路径→404。


---

## 附录 F · 健康指数算法服务入参（R-28）

- Java 调 `POST /api/v1/health-index/calculate` 时必须同时传 **`dimScores`**（五维：run/maint/fault/env/perf）
  与 **`rule.weights`**（或 `rule.dimWeights`）；
- 只传 `series` 时：算法侧**只能**计算 `perf` 维度，返回 `partial=true` 与 `missingDims`，不得把该单维分数当综合 HI；
- Java 侧合并加保护：算法 HI 与内置 HI 偏差 **> 20 分**时拒绝覆盖，保留内置结果，并在
  `featureSnapshot` 记录 `algorithmMismatch/algorithmHiScore/builtinHiScore`；
- 兼容旧快照：`features.runScore/maintScore/...` 扁平键会被识别为对应维度分。
