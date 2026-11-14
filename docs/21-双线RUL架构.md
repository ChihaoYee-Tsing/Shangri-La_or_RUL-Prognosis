# 21 · 双线 RUL 架构（Java 统计线 + Python 监督学习线）

> 2026-11-13 更新。实物接入见 [23 · AI 实验室设备数据映射与快速适配](23-AI实验室设备数据映射与快速适配.md)。本机 Java/Yudao 联调已验证可返回寿命曲线，当前 `dashboard/` 已接入双线字段。以下保留历次设计和评审记录，接口状态按最新源码与 [24 · Demo 系统详细设计](24-Demo系统详细设计.md) 核对。

> 日期：2026-10-25　范围：RUL 预测链路重构 + 上一轮评审未修项的收敛
> 原则：**一条边界只由一个实现负责**。HI/HS 归 Java，统计模型归 Java，监督学习归 Python，
> 融合与决策归 Java。任何一侧缺位都必须显式降级，不允许静默替换。

---

## 1. 为什么要分两条线

上一版是"二选一"结构：Java 内置统计模型作为兜底，Python 服务只在前者不支持时被调用。
这带来三个后果：

1. **只有在 Python 侧存在的模型（CNN/LSTM）永远无法上线**——训练产物不落权重，
   服务端明确拒绝，于是"最好的模型"只活在表格里；
2. **打开算法服务会污染健康分**——Java 不发维度分，Python 只能算出单维 perf，
   再被 Java 整体替换；
3. **两条线的结果不可对比**——一次请求只会走其中一条，没有并行对照。

双线架构把"二选一"改成"同时在线"：**每次预测都算两条线，再由 Java 融合**。

```
                       ┌──────────────────────────────┐
   phm_health_index ──► │ Java: HI 标准化 + HS 划分     │  ← 唯一权威
                       │      （HealthLevelEnum 现算） │
                       └──────────┬───────────────────┘
                                  │ hiSeries {t, hi, hs, thresholdHi}
             ┌────────────────────┴─────────────────────┐
             ▼                                          ▼
  ┌────────────────────────┐               ┌────────────────────────────┐
  │ Java 统计线（必算）     │               │ Python 监督学习线（可用则算）│
  │ Wiener / PF / Weibull  │               │ HI/HS 特征 → RUL（ridge/MLP）│
  │ 输出 point + interval  │               │ 权重落盘，服务端只加载推理   │
  └───────────┬────────────┘               └─────────────┬──────────────┘
              │                                          │
              └──────────────► Java 融合 ◄───────────────┘
                       逆方差加权 + 偏差守卫 + 区间包络
                                  │
                                  ▼
                 RulPredictionRespVO：fused + java* + python* + fusion*
```

## 2. 职责边界（强制）

| 能力 | Java | Python | 说明 |
| --- | --- | --- | --- |
| HI 标准化（0~100） | ✅ 唯一实现 | ❌ 不再参与业务结果 | `phm.algorithm.hi-enabled=true` 才允许 Python 覆盖，仅用于对照 |
| HS 健康阶段（1~5） | ✅ `HealthLevelEnum.getByScore` 现算 | ❌ 只消费 | 不用库里的历史 `health_level`，避免旧阈值污染 |
| RUL 统计模型 | ✅ Wiener/PF/Weibull/相似度 | ❌ 已从运行时移除 | Python 的 `series` 旧协议默认拒绝 |
| RUL 监督学习 | ❌ 不做 | ✅ `phm/supervised.py` | 特征 → RUL，权重落盘 `artifacts/supervised/latest` |
| 结果融合 | ✅ `fusePredictions` | ❌ | 权重、守卫、区间包络都在 Java |
| 训练任务 | 触发/状态 | 执行 | 训练产物必须落盘才允许发布 |

## 3. 契约

### 3.1 Java → Python（`POST /api/v1/rul/predict`）

```json
{
  "deviceId": 1,
  "hiSeries": {
    "t":  [0, 1, 2, ...],
    "hi": [96.4, 96.1, ..., 62.0],
    "hs": [1, 1, 2, ..., 3],
    "unit": "DAY",
    "thresholdHi": 60.0,
    "source": "JAVA"
  },
  "thresholdHi": 60.0,
  "confidence": 0.9,
  "horizonDays": 365
}
```

- `t/hi/hs` 全部由 Java 计算；`hi` 取 `phm_health_index.hi_score`，`hs` 由
  `HealthLevelEnum.getByScore(hi)` 现算。
- `thresholdHi` 必须与训练时一致（默认 60）；不一致时 Python 直接返回错误，
  提示"改阈值后需重训 Python 模型"——阈值口径属于 Java，不能由 Python 猜。
- 只给 `series`（退化量 + 阈值）的旧协议**默认拒绝**；兼容开关
  `PHM_ALLOW_LEGACY_SERIES=1` 仅用于复现历史行为。

### 3.2 Python → Java（`AlgoRulRespDTO`）

复用既有字段：`rulValue / rulLower / rulUpper / percentiles / metrics /
modelCode / modelVersion / suggestion`；新增 `hiSource / hsSource / partial`
供审计（`hiSource` 恒为 `JAVA`）。

### 3.3 Java → 前端（`RulPredictionRespVO`）

顶层 `rulValue/rulLower/rulUpper/percentiles` = **融合结果**；另加：

| 字段 | 含义 |
| --- | --- |
| `javaRulValue/Lower/Upper/javaModel` | Java 统计线原始输出 |
| `pythonRulValue/Lower/Upper/pythonModel` | Python 监督线原始输出（未参与时为空） |
| `fusionMode` | `DUAL` / `DUAL_DIVERGENT` / `JAVA_ONLY` |
| `fusionWeight` | 融合权重里 Java 的占比 |
| `fusionDivergence` | 两线相对偏差 `|j-p| / max(j,p)` |
| `fusionNote` | 降级原因 / 偏差告警文案 |

## 4. 融合规则（写死，便于审计）

1. Python 线缺失（服务未启用 / 调用失败 / HI 序列不足）→ `JAVA_ONLY`，权重 1.0，
   原因写入 `fusionNote`；
2. 两条线都有回测 RMSE → **逆方差加权** `w_java = (1/rmse_j²) / (1/rmse_j² + 1/rmse_p²)`；
   否则按 0.5；
3. 单侧权重夹在 `[0.2, 0.8]`，不让任何一条线被完全抹掉；
4. 相对偏差 > 60% → `DUAL_DIVERGENT`：仍然融合（避免单点抖动导致跳变），
   但要求人工复核，并在 note 里写清两线数值；
5. 融合区间取两线**包络**（min 下界、max 上界）——宁可宽，不假装更确定；
6. 分位数按同一权重线性混合。

> 为什么用逆方差：两条线的误差量级差异很大（Java 统计线在 HI 序列上通常
> 10~40 天，监督线 20~60 天），固定 0.5 会让噪声大的那侧拖累结果。
> 权重可被回测指标自动校正，也可由 `fusionWeight` 字段反查。

## 5. Python 监督学习线

### 5.1 特征（27 维，顺序固定，`FEATURE_VERSION=hi-sup-v1`）

HI 水平/极值/均值/标准差/极差、到阈值的归一化距离、全程与近端斜率、
曲率、线性残差、单调性、趋势性、观测天数、HS 末值与变化、低于 90/80/70 的占比、
粗估到阈天数、近 5 点下降量、五维分（缺失回填 60）。

> 训练与推理共用同一个 `build_features`；改顺序必须递增 `FEATURE_VERSION`，
> 加载模型时版本不符会直接报错，避免"旧权重喂新特征"。

### 5.2 模型

- `ridge`：闭式解，可解释的线性基线；
- `mlp`：1 隐层（tanh）+ Adam + 全局范数梯度裁剪；
- 默认按验证集 RMSE 自动选优（`--mode supervised`），权重与预处理统计量
  落盘 `model.json`，元信息落盘 `meta.json`；
- 区间来自**验证集残差分位数**（split conformal 的简化版），
  `meta.interval.covered` 记录实际覆盖率。

### 5.3 训练数据

- 默认 `synthetic`：首达时间语义下的 HI 轨迹（随机效应 Wiener 的 HI 投影，
  β∈[0.7,2.0]、噪声从 0 到 0.05、采样间隔 1/2/3/7 天），单元寿命 40~900 天；
- 有真实 HI 导出时用 `--hi-csv` 覆盖：CSV 列 `device_id,t,hi[,hs]`，
  每个设备必须是 run-to-failure 轨迹；
- **诚实边界**：没有真实 HI 轨迹时，监督线只在合成数据上验证过，
  指标（当前 120 单元：test RMSE ≈ 33 天）不能当作现场精度。

### 5.4 复现命令

```powershell
cd algo
python -m phm.train --mode supervised --sup-units 120 --seed 0     # 训练并发布 latest
python tools/dual_contract_check.py                                # Java DTO ↔ Python 契约
python -m unittest discover -s tests -t .                          # 320 项
```

## 6. Java 编译（本机无宿主，已用离线桩验证）

本仓库不含 yudao 父 pom，正式验收必须在宿主工程执行：

```powershell
# 1) 取宿主（git clone 或已有 checkout）
# 2) 把 yudao/yudao-module-phm 复制进宿主模块目录
# 3) 编译
mvn -pl yudao-module-phm -am compile
```

作为过渡，本轮用 JDK 21 + 17 个宿主桩把「编译正确性」先验掉（详见
[`docs/22-Java离线编译验证.md`](22-Java离线编译验证.md)）：

- 主代码 **136 文件 → 0 错误**，产出 200 个 class；
- Java 单测 **66 项 → 66 通过**（基线在同流程下 8 项失败，且因语法错误无法编译）；
- 该流程同时抓出并修复了 4 个真实缺陷：`HealthIndexServiceImpl` 缺 `+`、
  `RulMath.gamma` 的 Lanczos 偏移错、Wiener 非线性拟合用 Δt 当绝对时间、
  Similarity 用整条历史轨迹对前缀取 RUL。

**桩通过不等于宿主构建通过**：CI 的 `java-compile` 任务默认跳过，设仓库变量
`PHM_JAVA_COMPILE=true` 并配 `PHM_YUDAO_REF`（固定 commit）后启用。

## 7. 本轮同时修掉的缺陷（对应评审条目）

| 条目 | 处理 |
| --- | --- |
| R-22 token 只护训练接口 | `_api` 入口统一鉴权，仅 `/api/v1/health` 公开 |
| R-32 训练权重不落盘 | 监督模型 `model.json + meta.json` 落盘，服务端加载；`latest` 仅生产训练可发布（`publish=False` 防测试覆盖） |
| R-23/24 外部输入校验 | `hiSeries` 长度、阈值一致性、`hs` 缺失标注 `DERIVED` |
| R-40 CI 不编译 Java | 新增 `java-compile` job（宿主变量开关）+ 静态预检入 CI |
| R-33 端到端未测 | 新增 HTTP 层测试（真实 `ThreadingHTTPServer`）与 `dual_contract_check` |
| 相似度空库返回 0 | Java 侧显式换用 `WIENER_NONLINEAR` 并在 params 留痕 |
| RUL 阈值尺度错配 | 原始测量量回退时按 `max*1.05` 重算阈值，不再复用 HI 尺度常数 40 |
| 数字口径（60.3/286 等） | 测试数改 320；自检脚本步骤同步；双线指标以 `metrics.json` 为准 |

## 8. 仍未做（不要当成已完成）

1. **Java 真编译**：本机无 JDK，仅静态检查 + 人工复核；
2. **真实 HI 轨迹训练**：没有现场 HI 导出，监督线仍是合成数据；
3. **HS 的业务定义**：当前 HS = `health_level`（1~5），若要与 OSA-CBM 的
   health stage 对齐，需要补一版映射与验收；
4. **前端展示**：响应已带双线字段，Vue 页面尚未接入对比视图；
5. **融合权重学习**：现在是逆方差 + 硬守卫，未做基于历史回测的在线校正。

## 9. 接入新设备时的模型参数校验

1. 从接口获取可验证的工况与性能量，例如打印温控、跑台零点漂移或振动台在标准工况的振幅误差。按设备、部件和校准版本生成 HI，签核失效定义和时间口径。
2. Java 在 HI 路径拟合 `D=100−HI`，HI 阈值 60 对应退化阈值 40。样例 `HI_last=79.26` 对应 `D_last=20.74`，余量 19.26 点。天轴拟合得到 `μ≈0.2325 点/天`、`σ≈0.08017 点/√天`、`β=1`。
3. Python 在同一个 HI 前缀提取特征。该样例的近期斜率约为 `−0.2517 点/天`，`hi_norm_last=0.4815`。正式部署验证特征版本、时钟、阈值和训练域，再由已确认失效与删失记录评估模型。两线的训练和评测按设备或寿命段分组。

上述数值来自本机合成序列复算。附件的原始示例、跑台实录和参数映射见 [23 §3–4](23-AI实验室设备数据映射与快速适配.md#3-三台设备的数据映射)。
