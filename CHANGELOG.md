# 变更记录（CHANGELOG）

> 用途：让导师/合作者**一眼看出每一轮改了什么、为什么改、怎么验证的**。
> 规则：每次提交只追加，不改历史；"验证"一栏必须是可重跑的命令或可复核的数字。

---

## v1.1.2 · 修复一键构建脚本的两个引号/网络问题（2026-10-18）

**修复**

1. `构建yudao模块.cmd` 报 `Processing -File 'C:\...\Desktop\big' failed because the file does not
   have a '.ps1' extension`：原因是 install 路径含空格（`big new`），而脚本用变量拼接 PowerShell
   参数、多套了一层双引号，导致路径在空格处被截断。已改为**直接调用、每条路径单独加引号**，
   并用「带空格的长路径」回归验证（三种场景全过）。
2. 自动下载 yudao 失败：实测当前环境**有网**，但 **受限运行环境的凭据无法完成 TLS 握手**
   （`SEC_E_NO_CREDENTIALS`）；且 Windows PowerShell 可能默认 TLS 1.0。已改为：
   强制 TLS 1.2/1.3 → **本地 `yudao-src\yudao.zip` 优先** → `curl.exe`/`Invoke-WebRequest`
   双策略（Gitee 两个分支 + GitHub 两个分支）→ 失败时打印**浏览器下载地址与保存路径**。

**验证**：本地 zip 路径端到端实测（解压 → 识别仓库根 → 进入集成步骤）；四个 `.cmd` 仍为纯 ASCII；
包自检 PASS。

---

## v1.1.1 · 重新打包 + 发展路线图（2026-10-18）

**新增**

* `docs/13-进一步发展建议.md`：三阶段路线图（0–2 周 / 2–6 周 / 1–3 个月）、每阶段验收判据、
  风险登记册（6 条）、7 天计划、需拍板的 4 件事、可立即接手的 5 项工作。
* 汇报文档新增「九、进一步发展建议（路线图）」；阅读指引增加该文档的阅读入口。

**环境事实更正（重要）**

* 早前文档写「当前环境无 JDK/Maven」——**2026-10 实测已安装 JDK 17.0.20.1 + Maven 3.10.0**。
  真正的阻塞是：缺 yudao 源码仓库（父 pom 与 framework/system/server 不在）、`~/.m2` 为空、
  自动化环境无法访问外网。已在 README / docs/00 / docs/04 / docs/07 / docs/08 / docs/09 /
  docs/10 / docs/11 / 汇报文档 / 阅读指引中统一更正（22 处）。
* 新增 `构建yudao模块.cmd` + `tools/build_yudao.ps1`：自动下载 yudao 源码 → 集成模块 →
  `mvn -pl yudao-module-phm -am compile` → 归类 8 类常见报错，日志落 `artifacts/java-build.log`。

**验证**：一键自检 9/9 PASS；提交包 246 文件 / 0.95 MB；DOCX 结构校验 pass。

---

## v1.1 · 吸收同事修订版精华（本轮）

**背景**：收到同事的另一套独立实现（Python + FastAPI + 静态前端，基于 Lei et al. 2018 四环节框架）。
评测结论：其数据前提（必须有连续多参数时序）与现场条件（多数设备只有运行/维保/故障事件）不匹配，
且无法接入 yudao 中控系统。故按「以本项目为正式系统、吸收其精华」处理。

**新增**

| 类别 | 内容 |
| --- | --- |
| 参数库 | `algo/phm/paramspec.py`：4 个设备族 / 30 个参数定义（代码、单位、类别、类型、采样率、最小集、是否退化、是否可采集、失效模式） |
| 派生产物 | `tools/gen_param_artifacts.py` 生成 `docs/12-设备参数清单与采集SOP.md`（166 行）与 `yudao/sql/phm_sensor_seed.sql`（36 测点），`--check` 保证与参数库逐字节一致 |
| 算法 | `algo/phm/degradation.py`：稳健 MAD 参数偏离度（常量列显式置 0）、FPT（连续 5 点触发）、一维 K-means 多阶段划分 |
| 接口 | `GET /api/v1/health/deviations`（含外部数据模式 POST）、`GET /api/v1/health/degradation` |
| 前端 | `demo/deviation.js`（独立绘制模块）+ 健康评分弹窗内**参数级偏离度热图**面板、FPT 说明、偏离最大参数条 |
| 检查 | `tools/contract_check.py`（Java 34 路径 ↔ 契约 34 双向一致）、`tools/demo_draw_check.js`（25 项绘制断言）；一键自检 8→**9 项** |
| 文档 | `docs/12`、`docs/05` §8、`docs/01` 附录 A、`docs/06` §6、`docs/11` §6 |
| 模式扩展 | `phm_sensor.sensor_type` 新增 6 个物理量类型（LIGHT/POSITION/PRESSURE/VOLTAGE/TIME/VISCOSITY），纯增量、无兼容风险 |

**修复**

1. **前端热图布局方向错误**：首版按 `[参数][样本]` 绘制，而契约规定 `z` 为 `[样本][参数]`；
   由 Node 绘制单测即刻发现，修正后把该布局契约写进 `demo_api_check.py`。
2. FPT 返回字段是 snake_case，与全项目 camelCase 契约不一致 → 统一为 `fptIndex`/`fptStep`。
3. 合成退化信号强度不合理（z≈29）→ 漂移幅度按 12σ 截断，并加 `maxAbsZ` 上界回归测试。
4. 参数库自检把「通用低频设备（事件驱动）」误判为"缺退化参数" → 引入 `event_driven` 标记区分。

**验证**（可重跑）

```powershell
cd <PHM>
.\运行全部自检.cmd          # 9 项：270 单元测试 + 7 静态/契约检查 + 前端绘制断言 + 包完整性
```

结果：**9/9 PASS**；提交包 243 文件 / 0.94 MB。

---

## v1.0 · 首个可交付版本

**内容**：算法层（15 模块，仅依赖 numpy，238 项测试）、Java 模块 143 文件、Vue 13 页面 + 8 TS、
SQL 4 脚本（14 张表）、中文文档 11 篇（00–10）、零依赖演示看板、5 个自研静态检查器、Maven 一键集成脚本。

**验证**：238 测试 OK；8 个 RUL 模型对比评测；Java 侧通过符号/类型/权限/SQL/接口 5 类静态检查
（143 文件、509 类型引用 0 未解析、权限 15=15）。

**已知边界**：Java/Vue/SQL 已完成编译、尚未运行（当时当前环境无 JDK/Maven；**2026-10 实测已装 JDK 17 + Maven 3.10**，现缺的是 yudao 源码仓库与 MySQL，编译改用包内 `构建yudao模块.cmd`）；精度数字全部来自仿真数据；
前端排版未经视觉验证。

## v1.2 · 演示看板七项增强 + 数据拟真路线图（2026-10-18）

### 演示看板（demo/）
- **#1 数据来源徽标**：顶栏常显「演示数据 · 仿真」，避免把演示数字误当真实采集数据。
- **#2 评估窗口选择器**：健康管理工具栏可切 30/90/180/365 天；`/health-index/calculate` 与
  `/health-index/trend` 均支持 `windowDays`（后端按窗口缓存 evaluator，趋势按窗口重算）。
- **#3 维度依据可展开**：雷达图下方维度行可点击展开 `detail`（如「累计运行 3008h / 设计 20000h」）；
  弹窗新增「数据口径与样本量」面板（运行/维保/故障记录数、评估窗口）。
- **#5 设备对比视图**：新路由 `#/compare`，勾选 2–3 台设备对比雷达图与健康趋势，并给出对比明细表。
- **#6 告警 ↔ 评分联动**：告警表格任意行可点击直接打开该设备健康评分；评分弹窗内新增「相关告警」面板。
- **#7 RUL 合并退化阶段**：寿命预测结果新增「退化阶段与 FPT」面板（FPT 时刻、阶段时间轴、当前阶段、
  健康趋势子图）。
- **#8 一键导出评分报告 PNG**：评分弹窗底部「导出报告 PNG」，生成含评分、雷达、维度、扣分项与趋势的报告图。

### 算法服务（algo/phm/serve.py）
- `health-index/calculate` 支持 `windowDays`，返回 `windowDays` 与 `dataCounts`；
- `health-index/trend` 支持 `windowDays`（新增 `_build_trend`，按月回溯窗口）。
- 回归：`python -m unittest discover -s tests -t .` → **270 tests OK**。

### 已知问题（待决策）
- 「维保依从」维度仍恒为 100.0：`_score_maint` 的 `planned` 按 180 天折算、`actual` 统计全量记录，
  口径不一致；叠加仿真维保"从不超期"，导致封顶。修法见 `docs/13` 附录 B（拟真方案）与 `docs/11`。
- 演示端 `#4 排序筛选批量算分 / #9 窄屏与无障碍 / #10 演示脚本模式` 本期未做（按需求跳过）。
