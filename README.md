> 当前部署请按 [企业版接入说明](企业版接入说明.md)。本工作版本仅提供企业数据看板，旧评测记录中的演示入口与种子数据已退役。

# 设备健康度评估与寿命预测系统（PHM）— 实验室中控系统扩展

面向 **芋道源码 ruoyi-vue-pro（yudao）** 技术栈的设备健康管理（PHM）模块：
把现有实验室中控系统（[http://82.157.175.77:8083/](http://82.157.175.77:8083/)）里
「维保管理 → 健康管理 → 健康评分」的 **"功能开发中"占位**，做成**依据论文、可解释、可验证**的真实功能。

---

## 1. 这个仓库里有什么

| 目录 | 内容 | 使用条件 |
| --- | --- | --- |
| `docs/` | 系统设计、**算法公式与推导**、文献综述与选型、数据集与评测协议、yudao 集成部署指南、迭代路线、**设备参数清单与采集 SOP**、不足与优化清单 | ✅（Markdown） |
| `research/` | 三份一手文献检索笔记（`notes-A-hi-and-statistical.md`、`notes-B-dl-rul-and-benchmarks.md`、`notes-C-chinese-practice.md`，含 70+ 条带 DOI/URL 的参考文献，"未核实"条目单独标注）。已随仓库内置，保证 `docs/` 里的相对引用成立 | ✅ |
| `algo/` | **算法服务与模型实现**（仅依赖 numpy），含仿真数据、单元测试、训练评测流水线、HTTP 服务 | ✅ **已实测运行** |
| `dashboard/` | 企业数据看板（原生 JS + Canvas） | 需 Yudao PHM 接口 |
| `yudao/sql/` | 建表脚本 + 菜单/权限/字典 | 需 MySQL |
| `yudao/yudao-module-phm/` | Java 模块（Spring Boot 3 + MyBatis-Plus，含内置算法与算法服务客户端） | 需 JDK17 + Maven |
| `yudao/web/` | Vue3 + Element Plus 前端页面（21 个文件，含健康评分弹窗） | 需 yudao 前端宿主工程 |

> **运行前置条件**
> ① **Python 侧**：Python 3.10+ 与 numpy 用于运行算法服务；看板数据由 Yudao 提供；
> ② **Java 侧**：需 JDK 17+（yudao `v2026.09` 版本要求 JDK 25）与 Maven 3.9+，首次构建需联网下载依赖；
> ③ **完整启动 yudao-server**：还需 MySQL 8 与 Redis，步骤见 [`docs/04-yudao集成与部署指南.md`](docs/04-yudao集成与部署指南.md)。
>
> Java 集成由 `构建yudao模块.cmd` 一键完成：自动获取 yudao 源码、集成模块、执行 Maven 构建并按错误类型归类提示。

---

## 2. 快速开始

### 2.1 启动企业看板

双击 `启动企业看板.cmd`，或在 `algo/` 中运行 `python -m phm.serve --port 9100`。
在浏览器打开 <http://127.0.0.1:9100/>，按 [企业版接入说明](企业版接入说明.md) 连接 Yudao。
生产部署时从 `dashboard/` 发布静态页面，并由同站点网关处理 `/admin-api/phm/`。

### 2.2 跑算法与单元测试

一键自检：**双击仓库根目录的 `运行全部自检.cmd`**。

手工执行（`python` 为带 numpy 的解释器）：

```powershell
cd <PHM>\algo
python -m unittest discover -s tests -t . -v        # 320 项单元测试（含数值梯度校验）
python -m phm.train --dataset synthetic --quick     # 训练+评测流水线（仿真基准）
python -m phm.train --dataset cmapss --data-dir datasets/CMAPSS --subset FD001 --model all
                                                    # 真实 C-MAPSS（需先下载，见 docs/03）
```

### 2.3 集成到 yudao（需 JDK 与 Maven 环境）

见 **[`docs/04-yudao集成与部署指南.md`](docs/04-yudao集成与部署指南.md)**：模块挂载、SQL 初始化、
`phm.*` 配置、算法服务启停、页面验证清单与排错表。

---

## 3. 方法论：为什么这样设计（三条硬结论）

1. **实验室设备没有高频振动数据**。绝大多数设备只有运行时长、启停次数、温湿度、维保记录、故障历史。
   因此主线是 **① 可靠性统计（事件驱动）＋ ② 组合赋权多指标评价（指标驱动）**，
   深度学习 RUL 作为"数据具备时"的可插拔升级路径。依据见 `docs/02`、`research/notes-C`。
2. **单台设备算不出寿命，必须聚合 + 处理右删失**。单台故障 0~3 次时威布尔拟合统计功效极低；
   未故障设备若不作为删失样本计入，MTBF 会被严重低估；且**只有形状参数 β>1（耗损期）才允许外推寿命**，
   β≤1 时应输出"不具备耗损性退化特征"而不是硬报一个数字。见 `phm/reliability.py`。
3. **必须用论文里正确的模型与正确的统计量**。例如：
   * 单条退化轨迹的漂移估计 $\hat\mu$ 的方差是 $\sigma^2/\Lambda$ —— 漂移不显著时单机 MLE 会算出**负的退化率**，
     所以采用**随机效应 Wiener + EM + 在线贝叶斯更新**（Si et al. 2011 EJOR；Wang 2010 JMVA）；
   * RUL 分布 $=d/\mu$ 是**重尾**的，**点估计必须用中位数**，不能用均值；
   * 解析区间只含参数不确定性；修正协议下 Wiener 原始区间 PICP=0.825（名义 0.90），
     独立校准集共形校准后 **PICP=1.000、MPIW=114.5（过覆盖）** —— 详见 `docs/16`；
   * 熵权法在**常量指标**上会给出最大权重（经典病态），必须显式置零。

每一步公式、出处与**实测结论及注意事项**都写在 **[`docs/01-算法设计与公式.md`](docs/01-算法设计与公式.md)**。

---

## 4. 已实现并**实测验证**的内容

| 能力 | 实现位置 | 验证方式 |
| --- | --- | --- |
| Wiener 线性/非线性 + 首达时间（逆高斯）+ 分位数 | `algo/phm/models/wiener.py` | 15 项单元测试：参数恢复、β 搜索、$\hat\mu$ 方差与理论一致、EM 收敛到池化 MLE、RUL 均值解析核对 |
| 随机效应 EM 与在线后验更新 | 同上 | 100 台仿真单元上 μ₀ 恢复误差 <20%，且与池化 MLE 解析一致 |
| 粒子滤波 SIR | `algo/phm/models/particle_filter.py` | 线性退化下与解析解对照 |
| 相似度匹配（欧氏/DTW） | `algo/phm/models/similarity.py` | DTW 对时间伸缩的鲁棒性、分位数有序性 |
| 健康指数：AHP + 熵权组合赋权 + 模糊综合 + 马氏距离/PCA | `algo/phm/health_index.py` | 常量列熵权为 0 的回归测试、CR 一致性、权重下限、融合公式 |
| 低频五维评分（运行/维保/故障/环境/性能） | 同上 | 故障 5 次 vs 0 次的维度得分对比、缺失维度降级 |
| 可靠性：威布尔（含右删失）、MTBF/MTTR/可用度、NHPP、浴缸阶段 | `algo/phm/reliability.py` | β/η 恢复 <5%、**右删失使 MTBF 变大**的对比断言 |
| 时域/频域特征 + 单调性/趋势性/鲁棒性筛选 | `algo/phm/features.py` | 纯正弦主频恢复、常数通道被剔除 |
| numpy 手写 1D-CNN / LSTM / CNN-LSTM + 分位数回归 | `algo/phm/models/nn_numpy.py` | **数值梯度校验**（相对误差 <1e-5）、过拟合单批、端到端优于均值基线 |
| 训练评测流水线（含共形校准） | `algo/phm/train.py` | 仿真基准 60/40 单元实测（见下表） |
| 算法 HTTP 服务 + 演示看板 | `algo/phm/serve.py`、`demo/` | 起服务并实测各接口 |
| **参数级偏离度（z-score 热图数据）** | `algo/phm/degradation.py` | 稳健 MAD 标准化、**常量参数显式置 0**（不做除零）、合成数据 top-1 恒为真实退化参数 |
| **FPT（连续触发）+ K-means 多阶段划分** | 同上 | 单点尖峰不计入、常量序列退化为单阶段、编号按中心升序（1=最健康） |
| **设备参数库（什么参数值得测）** | `algo/phm/paramspec.py` | 4 族 / 30 参数定义；自动生成 `docs/12` 与 `phm_sensor_seed.sql`（36 测点），`--check` 保证不漂移 |

**仿真基准实测结果（v1.3 修正协议；⚠️ 旧数字已作废，见下方说明）**
`python -m phm.train --dataset synthetic --n-train 60 --n-test 40 --model all --epochs 8`
（60 训练 = **42 拟合 + 18 独立校准**；40 测试；RUL 截断 125；点估计=中位数；
结果文件 `algo/artifacts/review-fixed-full/metrics.json`）：

| 模型 | RMSE | MAE | NASA Score | α-λ@0.1 | PICP | MPIW |
| --- | --- | --- | --- | --- | --- | --- |
| 均值基线（**公平版**：训练标签均值，60.3） | 37.22 | 32.50 | 1877.9 | 0.100 | — | — |
| 随机效应 Wiener + 逆高斯首达（含未来扩散） | 30.73 | 21.64 | 14355.8 | 0.300 | 0.825 | 44.4 |
| Wiener + 共形校准（独立校准集） | 30.73 | 21.64 | 14355.8 | 0.300 | **1.000** | 114.5 |
| 粒子滤波 (SIR) | 29.54 | 19.91 | 12993.4 | 0.400 | 0.900 | 75.3 |
| 相似度匹配（DTW） | 46.88 | 36.15 | 75781.2 | 0.200 | 0.550 | 43.2 |
| **1D-CNN**（Li 2018 风格） | **22.67** | 18.59 | **367.2** | 0.175 | — | — |
| LSTM | 23.64 | **17.48** | 537.6 | 0.325 | — | — |
| CNN-LSTM | 23.18 | 18.37 | 468.6 | 0.275 | — | — |

**⚠️ 实验协议修正（2026-10，评审意见 #1–#3/#5）——旧表数字作废**

此前 README 的 "均值基线 61.73 / PICP 0.950" 来自三处**不成立的实验设计**，已全部修正：

1. **旧"均值基线"恒等于 125**（`mean(min(完整寿命, 125))`，而仿真寿命最短 >125），是弱基线；
   改为「训练单元按测试截断协议构造的 RUL 标签均值」后 **RMSE 37.22**。深度模型的真实优势
   因此从"61.73 → 21.9（夸大）"收缩为"**37.22 → 22.67（约 40%）**"。
2. **旧共形校准的校准设备参与过训练**（从训练集抽校准集），不满足可交换性；现在训练单元
   **三分：42 拟合 + 18 独立校准**，校准集不参与模型/标准化/阈值拟合。独立校准后
   **PICP=1.000、MPIW=114.5（过覆盖、区间很宽）** —— 旧 0.950 不能作为"校准有效"的证据。
3. **旧预处理居中平滑（`mode="same"`）会看到未来并产生末端补零伪影**；现改为**先截断原始数据、
   再因果滑动平均**。验证：同一设备截断点 114 处，两种顺序的最大差 **0.0**（完全一致）。
4. **随机效应 Wiener 的 RUL 分布此前用确定性 `d/μ`**，未抽样未来扩散；现条件于漂移 μ
   **抽样逆高斯首达时间**（`IG(mean=d/μ, shape=(d/σ)²)`），原始 PICP 从 0.225 修正为 0.825。

**读表要点（诚实解读）**：
1. 修正协议下，深度模型仍优于统计模型（CNN 22.67 vs Wiener 30.73 vs 公平基线 37.22），
   但提升幅度为 ~40%，**不是旧文档暗示的 3 倍**；且这是多通道同步退化的理想仿真场景，
   真实低频设备数据下结论可能不同。
2. **共形校准从"漂亮"变成"诚实但偏保守"**：独立校准集下 q 变大 → PICP=1.000、MPIW=114.5。
   这提示评分分布存在偏移/重尾，**不能只报 PICP**，必须同时报 MPIW 与 α-λ（0.300 仍偏差）。
3. **相似度匹配在因果预处理后明显退化**（RMSE 46.88；旧 55.74 中有一部分来自末端补零伪影），
   不再作为主力模型；DTW 是唯一保留的可用度量。
4. **Score 必须与 RMSE 成对报告**：Score 对"高估 RUL"指数惩罚，单个离群点即可主导总分。

> **这些数字来自 `phm.simulate` 的仿真数据，只证明流水线正确、模型排序合理，不是论文指标。**
> 真实 C-MAPSS 的复现协议与记录表见 [`docs/03-数据集与评测协议.md`](docs/03-数据集与评测协议.md)。

### 真实 C-MAPSS FD001 基准（2026-10-25，R-03）——**必须以此为准**

| 模型 | RMSE | MAE | NASA Score | PICP | MPIW |
| --- | --- | --- | --- | --- | --- |
| 公平均值基线 | 42.60 | 38.47 | 5517.6 | — | — |
| 随机效应 Wiener（低频融合） | 41.75 | 32.99 | 71504.9 | 0.340 | 32.7 |
| 粒子滤波（低频融合） | 35.31 | 26.96 | 20727.2 | 0.450 | 37.5 |
| 相似度 DTW（低频融合） | 31.62 | 22.52 | 8918.3 | 0.470 | 25.8 |
| 1D-CNN（滑窗 30） | 21.16 | 15.75 | 2329.5 | — | — |
| **LSTM（滑窗 30）** | **15.62** | **12.22** | **380.7** | — | — |
| CNN-LSTM（滑窗 30） | 16.66 | 12.64 | 466.9 | — | — |

> 真实 FD001（100 train / 100 test）：**滑窗 NN 路径显著优于统计与基线**（LSTM 15.62 vs 基线 42.60），
> 但**低频融合 + Wiener 路径不适用于 C-MAPSS 多通道数据**（RMSE 41.75，Score 因系统性高估 RUL 爆炸到 7 万，PICP 0.34）。
> 合成数据与真实数据不可直接比数字；此前"提升 40%"只能作为**仿真口径**的历史记录，真实口径以本表为准。
> 详见 `docs/03` 附录 F。


---

## 3.5 双线 RUL（2026-10 改造）

RUL 预测不再是"Java 或 Python 二选一"，而是**每台设备每次预测都算两条线，再由 Java 融合**：

| 环节 | 归属 | 说明 |
| --- | --- | --- |
| HI 标准化（0~100）、HS 健康阶段（1~5） | **Java 唯一权威** | uildHiFrame() 用 HealthLevelEnum.getByScore(hi) 现算，不用库里的历史等级 |
| RUL 统计模型（Wiener / PF / Weibull / 相似度） | **Java** | 作为融合锚点，也是算法服务不可用时唯一输出 |
| RUL 监督学习（HI/HS 特征 → RUL，权重落盘） | **Python** | python -m phm.train --mode supervised，服务端加载 rtifacts/supervised/latest |
| 结果融合（逆方差加权 + 偏差守卫 + 区间包络） | **Java** | usionMode 取 DUAL / DUAL_DIVERGENT / JAVA_ONLY |

响应里同时给出 
ulValue（融合值）、javaRulValue、pythonRulValue、usionWeight、
usionDivergence、usionNote，前端可直接做双线对比。完整契约与融合规则见
[docs/21-双线RUL架构.md](docs/21-双线RUL架构.md)。

> ⚠️ 诚实边界：Python 监督线目前只用**合成 HI 轨迹**训练（无现场 HI 导出），
> 指标约为 test RMSE 33 天；接入真实 HI 后需用 --hi-csv 重训，否则不能当现场精度。

---
## 4.1 自动化验收（脚本可重复执行）

| 验收项 | 命令 | 实测结果 |
| --- | --- | --- |
| Python 单元测试 | `python -m unittest discover -s tests -t .` | **Ran 320 tests — OK**（含 CNN/LSTM/CNN-LSTM 全部 300 个参数的**中心差分梯度校验**，最大相对误差 2.1e-6；以及算法服务外部数据路径 16 项回归） |
| 全模型训练评测 | `python -m phm.train --dataset synthetic --n-train 60 --n-test 40 --model all --epochs 8` | 上表 8 个模型全部跑通（123 s） |
| Java 跨文件符号一致性 | `python tools/java_symbol_check.py yudao/yudao-module-phm/src` | 143 文件、0 重名类、0 缺失 import、0 package/目录不一致、0 命名空间错位 |
| Java↔SQL 权限一致性 | `python tools/permission_check.py <src> yudao/sql/phm_menu.sql` | Java 15 个权限标识 = 菜单 15 个，**0 缺失（无 403 风险）、0 冗余** |
| **Java 类型解析**（预检 `cannot find symbol`） | `python tools/java_type_check.py yudao/yudao-module-phm/src` | 143 文件、**509 个类型引用、0 处未解析**（首版 6 处误报已核实并修正检查器） |
| **SQL 静态预检** | `python tools/sql_check.py yudao/sql/phm_schema.sql yudao/sql/phm_dict.sql yudao/sql/phm_menu.sql yudao/sql/phm_demo_data.sql yudao/sql/phm_sensor_seed.sql` | 5 个脚本全部通过（14 张表、列数一致、列名存在、JSON 合法、括号配平） |
| **API 契约漂移检查**（Java 控制器 ↔ docs/05） | `python tools/contract_check.py yudao/yudao-module-phm/src` | Java **34** 条路径 ↔ 契约 **34** 条，双向 0 差异、0 缺 `@PreAuthorize` |
| **参数派生产物一致性** | `python tools/gen_param_artifacts.py --check` | 7 个设备族、43 个参数定义和 40 个测点模板，SQL 与采集 SOP 均由参数库生成 |
| **Maven 一键集成脚本** | `tools/integrate_yudao.ps1 -RepoPath <yudao>` | 用合成 yudao 仓库验证：正确注册 `<module>`、依赖插在 `dependencyManagement` 之外、二次运行幂等、首次生成 2 个 `.bak` 备份 |
| 看板↔算法服务契约 | `python tools/demo_api_check.py`（需服务在跑） | **10 个接口**全部 200 + 参数级偏离度**外部数据模式**校验，字段逐个存在 |

这些脚本均为本次交付编写、可重复执行；其中 `java_symbol_check.py` 与 `permission_check.py`
在集成过程中**实际发现并修复了真实缺陷**（7 行包名错位、3 个菜单冗余按钮、2 张表缺审计列）。

### 4.2 本轮修复的一个真实集成缺陷（值得单独说明）

**问题**：Java 的 `PhmAlgorithmClient` 会带**真实设备数据**（`dimScores`/`features`/`series`/`rule`）调用算法服务；
而原始下 `serve.py` 只认 `deviceId`，会回退到内置的 9 台**仿真设备**去算分——于是**仿真分数会覆盖真实分数**。

**修复**：新增 `_external_payload()` 判定 + `evaluate_external_payload()`：
请求一旦携带外部数据就**只按请求计算、绝不查询演示设备**，并返回 `partial`/`missingDims`/`note`
（Java 的 `mergeAlgoResult` 只覆盖非空字段，因此缺失维度不会污染 Java 结果）。
权重优先级 `rule.weights` → `rule.dimWeights` → `rule.ahpMatrix` → 默认 AHP，**单台设备不启用熵权**（需要多设备样本矩阵）。
RUL 同理：带 `series` 时按请求序列做单轨迹拟合，`threshold` **必填**（缺失直接返回业务错误码，不用演示阈值兜底，避免尺度静默错配），
并返回"单轨迹方差约 σ²/Λ"的诚实告警。契约细节见 [`docs/05`](docs/05-API契约.md) §7.1/§7.2，回归测试 `algo/tests/test_serve_payload.py`。

---

## 5. 与本项目契约相关的五个文件（改动前必读）

1. [`docs/05-API契约.md`](docs/05-API契约.md) —— Java / Vue / Python 三方唯一接口契约（含 §7.1/§7.2 的"演示模式 vs 外部数据模式"）；
2. [`docs/06-代码规范与包结构.md`](docs/06-代码规范与包结构.md) —— 包结构、16 个枚举、yudao 编码约定；
3. [`yudao/sql/phm_schema.sql`](yudao/sql/phm_schema.sql) —— 14 张表结构（设备/测点/时序/运行/维保/故障/规则/健康指数/RUL/模型/训练任务/数据集/告警）；
4. [`docs/08-引用核验记录.md`](docs/08-引用核验记录.md) —— **写论文前必读**：哪些文献已核实到 DOI、哪些条目"勿引用"、三处事实纠正、引用纪律；
5. [`docs/09-当前待办与分工.md`](docs/09-当前待办与分工.md) —— **当前进度与待办**：已完成并验证的、需在开发机执行的（含 Maven 一键集成脚本用法）、待决策的（含可选改动的精确改法）。

---

## 6. 下一轮可以直接提的修改建议（供参考）

* 健康等级阈值改为**按设备历史分位数标定**（`quantile_thresholds`），或接入专家打分表；
* 按 **"最小可维护单元"** 建模（同一型号的激光头/泵组作为一个可修单元），提升可靠性统计功效；
* 补齐 GB/T 40571-2021 功能集中缺失的 **FMEA** 与**预测性维护可行性分析**模块；
* 维保/故障由工单**自动触发并回写健康库**（闭环），接入告警自动派单；
* 引入 **Conformal 按类别校准**、Deep Ensembles 不确定性、删失数据下的序数回归（LSTM-OR）；
* 接入真实数据后重训 CNN-LSTM，并用 `docs/03` 的记录表填论文指标。

完整路线见 [`docs/07-迭代路线与待办.md`](docs/07-迭代路线与待办.md)。

---

## 8. 开源仓库（GitHub）

仓库地址：<https://github.com/ChihaoYee-Tsing/Shangri-La_or_RUL-Prognosis>

- **首次推送**：`powershell -NoProfile -ExecutionPolicy Bypass -File tools\push_github.ps1` —— 自动 `git init` → 配置 remote → 提交 → `push`；
  需先安装 Git（`winget install -e --id Git.Git`，装完重开终端）。
- **只打印将执行的命令**：`powershell -NoProfile -ExecutionPolicy Bypass -File tools\push_github.ps1 -DryRun`
- 详细说明（认证方式 / 日常更新 / 仓库设置 / 常见错误）：[`docs/14-GitHub仓库发布与协作指南.md`](docs/14-GitHub仓库发布与协作指南.md)
- **CI**：`.github/workflows/ci.yml` —— Python 320 项单测 + 契约/权限/SQL/参数产物一致性 + 前端 JS 语法与绘图断言。
- **发布新版本**：`powershell -NoProfile -ExecutionPolicy Bypass -File tools\create_release.ps1`（先 `-DryRun` 预览）→ 打 annotated tag 并推送 → 按提示在网页创建 Release；
  本版发布说明已备好：[`docs/releases/v1.2.0.md`](docs/releases/v1.2.0.md)，流程见
  [`docs/15-GitHub-Releases发布说明.md`](docs/15-GitHub-Releases发布说明.md)。
- 文档导航：[`docs/README.md`](docs/README.md)

**仓库整洁约定**：根目录只保留 4 个交付脚本（`启动演示看板.cmd`、`运行全部自检.cmd`、
`构建yudao模块.cmd`、`集成到yudao仓库.cmd`）；其余工具/发布/上传类脚本统一放在 `tools/`，
不在项目根目录生成辅助 `.cmd`。

仓库已按开源惯例整理：`README.md`、`LICENSE`（MIT）、`.gitignore`（排除 `dist/`、`artifacts/`、`yudao-src/`、
`_incoming/`、`algo/datasets/` 等）、`.gitattributes`（`.cmd/.ps1` 固定 CRLF，其余 LF）、
`.github/workflows/ci.yml`。

## 9. 最近进展（2026-10-18）

- ⚠️ **Java 模块代码已修正，编译待宿主环境验证**：`mvn -pl yudao-module-phm -am compile`（需 yudao v2026.09 + JDK 25；本机未执行，不声称 BUILD SUCCESS）
  （yudao `v2026.09` / JDK 25 / Spring Boot 4.1.1）。过程中修复的版本差异：Maven `groupId` 由
  `cn.iocoder.yudao` 改为 `cn.iocoder.boot`（集成脚本已自适应）、EasyExcel → FastExcel
  (`cn.idev.excel`)、`ExcelUtils.write` 参数顺序、MapStruct 与 Lombok `@Builder` 的继承字段冲突。
- ✅ **演示看板七项增强**：①数据来源徽标（明确"仿真演示"）②评估窗口 30/90/180/365 天
  （后端 `windowDays`）③维度依据可展开 + 数据口径面板 ④设备对比视图（2–3 台雷达/趋势）
  ⑤告警 ↔ 评分联动 ⑥RUL 合并退化阶段与 FPT ⑦评分报告 PNG 导出。
- ⚠️ **尚未启动 yudao-server**：完整运行需 MySQL 8 + Redis；Java 侧当前仅完成静态检查与代码修正，未验证编译/运行，
  运行时联调步骤见 [`docs/04-yudao集成与部署指南.md`](docs/04-yudao集成与部署指南.md)。
- ⚠️ 演示数字仍来自仿真数据；「维保依从」恒为 100.0 是**口径缺陷 + 理想化仿真**叠加，
  修法与数据拟真路线见 [`docs/13-进一步发展建议.md`](docs/13-进一步发展建议.md) 附录 B。


### v1.4 真 Wiener 仿真器重跑（2026-10-25，R-04）

旧仿真器是"确定性曲线 + `np.sort`"，并让所有通道共享同一退化量——会人为强化单调性、
偏袒能利用多通道同步性的深度模型。R-04 改为**未排序的 Wiener 增量累积 + 通道异质斜率/噪声**后，
60/40 单元、seed=0、5 epochs 的结果：

| 模型 | RMSE | MAE | NASA Score | PICP | MPIW | RMSE_raw |
| --- | --- | --- | --- | --- | --- | --- |
| 公平均值基线 | 39.49 | 35.57 | 5887.1 | — | — | 46.00 |
| 随机效应 Wiener | 28.95 | 20.68 | 43198.4 | 0.710 | 43.1 | 31.69 |
| Wiener + 独立共形 | 28.95 | 20.68 | 43198.4 | 0.950 | 78.8 | 31.69 |
| 粒子滤波 | 30.38 | 21.17 | 47172.6 | 0.860 | 72.1 | 33.17 |
| 相似度（DTW） | 54.60 | 44.32 | 197545.9 | 0.530 | 59.2 | 57.32 |
| 1D-CNN | **27.87** | 21.80 | 6714.7 | — | — | 32.65 |
| LSTM | 28.90 | 22.15 | 7348.4 | — | — | 33.62 |
| CNN-LSTM | 28.05 | 22.89 | 4053.6 | — | — | 32.63 |

> **结论变化（必须如实说明）**：
> 1. 真 Wiener 仿真器下，**深度模型与统计 Wiener/PF 基本持平**（27.9–30.4 vs 28.0–28.9），
>    不再有"CNN 比 Wiener 好 26%/40%"的优势——旧优势主要来自生成器的排序与同源通道偏置；
> 2. 所有模型仍优于平均值基线（约 25–30%），但**不能宣称深度模型更优**；
> 3. 相似度（DTW）在噪声更大的真 Wiener 数据上明显退化（54.6），只保留为对照；
> 4. 真实 C-MAPSS 上滑窗 NN 的优势（LSTM 15.62 vs Wiener 41.75）来自**多通道路径**，
>    与这里"低频融合 + 统计模型"不是同一条管线，不能混引。
> 验收指标：增量 PC1=0.054（<0.30）、平滑增量 lag-1 自相关=0.032（≈0）、敏感通道方向 15/15。

