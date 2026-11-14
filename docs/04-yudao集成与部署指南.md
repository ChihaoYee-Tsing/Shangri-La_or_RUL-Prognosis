> 历史集成笔记。当前企业版请按 [企业版接入说明](../企业版接入说明.md) 部署，使用其中列出的 SQL 与启动入口。

# 04 · yudao 集成与部署指南

> **本篇解决什么问题**：手把手把 PHM 模块挂到你的 ruoyi-vue-pro 工程里并跑起来。包含：**前置环境** → **8 个步骤**（放模块 → 加依赖 → 执行 SQL → 加配置 → 启后端前端 → 启算法服务 → 训练模型 → 验证清单）→ **Java↔Python API 对接说明（含字段映射与降级逻辑）** → **排错表** → **当前环境环境限制说明**。
>
> ⚠️ **本篇最重要的三句话**：
> 1. **当前环境已装 JDK 17.0.20.1 + Maven 3.10.0**（2026-10 实测），但**缺 yudao 源码仓库**（父 pom 与 framework/system/server 不在）、`~/.m2` 为空、**自动化环境 的命令运行环境无外网**、且无 MySQL/Redis/git → 下面所有 Java / Vue / SQL 步骤**仍未被执行过**。在可联网终端双击包内 **`构建yudao模块.cmd`** 可一键完成「下载 yudao → 集成模块 → mvn 编译 → 归类报错」。
> 2. **SQL 有 4 个脚本**：`phm_schema.sql`（14 张表）、`phm_menu.sql`（菜单+按钮权限）、`phm_dict.sql`（13 类字典）、`phm_demo_data.sql`（演示数据，53 KB）。**必须按顺序全部执行**，只建表会导致「菜单看不见、字典显示英文键、页面空白」。
> 3. **Java 侧与前端代码已写完**（143 个 Java 文件 + 21 个 Vue 文件），但**尚未编译/构建/联调过**。首次编译可能会遇到错误，请按 §11.4 逐个解决。

---

## 0. 前置环境

| 组件 | 版本要求 | 用途 | 当前环境是否有 |
| --- | --- | --- | --- |
| **JDK** | **17**（与 `master-jdk17` 分支一致） | 编译/运行后端 | ❌ 无 |
| **Maven** | 3.8+ | 构建 | ❌ 无 |
| **MySQL** | **8.0+** | 存 14 张 `phm_*` 表 | ❌ 无 |
| **Redis** | 5.0+ | yudao 缓存/令牌 | ❌ 无 |
| **Node.js** | **18+** | 前端构建 | ⚠️ 运行环境内有 Node（供 自动化环境 使用），但**未用于本项目构建** |
| **pnpm** | 8+ | 前端包管理（yudao-ui-admin-vue3 使用 pnpm） | ⚠️ 同上 |
| **Python** | 3.10+（实测 **3.12**） | 算法服务 | ✅ **有**（numpy 2.3.5） |
| **git** | 任意 | 拉取工程 | ❌ 无 |
| **外网** | gitee / maven central / npm / pypi | 拉依赖 | ❌ **全部不可达** |

**拉取工程**：

```bash
# 后端（建议 master-jdk17 分支）
git clone -b master-jdk17 https://gitee.com/zhijiantianya/ruoyi-vue-pro.git

# 前端
git clone https://gitee.com/yudaocode/yudao-ui-admin-vue3.git
```

---

## 1. 步骤 ①：放置 `yudao-module-phm` 到工程目录

### 1.1 本仓库的模块结构

`phm-system/yudao/` 下的结构是：

```
phm-system/yudao/
├── yudao-module-phm/            ← Maven 模块（artifactId = yudao-module-phm，143 个 .java）
│   ├── pom.xml                  （parent 为 cn.iocoder.yudao:yudao:${revision}，
│   │                              <relativePath>../pom.xml</relativePath>）
│   └── src/main/java/cn/iocoder/yudao/module/phm/**
├── web/                         ← Vue 前端源码片段（对应 yudao-ui-admin-vue3 的 src/）
│   └── src/{api/phm/**, views/phm/**}
└── sql/
    ├── phm_schema.sql           ← ① 14 张表
    ├── phm_menu.sql             ← ② 菜单 + 按钮权限 + 角色授权
    ├── phm_dict.sql             ← ③ 13 类字典
    └── phm_demo_data.sql        ← ④ 演示数据（设备/运行日志/维保/故障）
```

**关键点**：`yudao-module-phm/pom.xml` 里写的是 `<relativePath>../pom.xml</relativePath>`，也就是说它**期望自己与 yudao 的父 `pom.xml` 同级**。

### 1.2 放置位置（两种方案，按你的仓库实际结构调整）

**先做一步定位**：在你 clone 下来的 `ruoyi-vue-pro/` 根目录里找到**包含已有模块（如 `yudao-module-system`、`yudao-module-infra`）的那个 `pom.xml`**。那个目录就是"模块父级目录"。

| 方案 | 做法 | 适用 |
| --- | --- | --- |
| **A（推荐）** | 把 `yudao-module-phm/` 整个目录复制到**模块父级目录**下，与 `yudao-module-system` 同级。此时 `<relativePath>../pom.xml</relativePath>` **开箱可用** | 仓库把模块放在根级（如 `<repo>/yudao-module-system/`） |
| **B** | 若模块被放在 `<repo>/yudao-modules/` 之类的中间层，则把 `yudao-module-phm/` 复制到**同一中间层**，并**按需修改 `pom.xml` 的 `<relativePath>`** 指向正确的父 pom | 仓库有中间聚合层 |

> ⚠️ **诚实声明**：`<relativePath>../pom.xml</relativePath>` 是按"模块父级目录"假设写的。**请以你 clone 下来的仓库实际结构为准**；若放置后 Maven 报 `Non-resolvable parent POM`，就是 `relativePath` 不对，按实际相对路径改即可。

### 1.3 加入父 pom 的 `<modules>`

> **不登记 `<modules>` 会直接报**：`Could not find the selected project in the reactor: yudao-module-phm @`
> —— 因为 `mvn -pl <模块>` 只能在**已经登记进 reactor** 的模块里挑选，`-pl` 本身不会去扫描目录。

**先做三行自检**（在仓库根目录执行，也就是包含 `<modules>` 的那个 `pom.xml` 所在目录）：

```powershell
Get-Location                                             # 必须就是该 pom 所在目录
Test-Path .\yudao-module-phm\pom.xml                     # 应为 True（说明模块与 yudao-module-system 同级）
Select-String pom.xml -Pattern '<module>'                # 看输出里有没有 yudao-module-phm
```

**然后**在**模块父级目录的 `pom.xml`** 的 `<modules>` 中追加一行（`<module>` 的路径是**相对该 pom 所在目录**的）：

```xml
<modules>
    <module>yudao-module-system</module>
    <module>yudao-module-infra</module>
    <!-- ... 已有的其他模块 ... -->
    <module>yudao-module-phm</module>     <!-- ← 新增 -->
</modules>
```

改完重跑：`mvn -pl yudao-module-phm -am compile`

**若模块被放在了中间聚合层**（例如 `yudao-modules/` 下），则要改**那一层**的 `<modules>`，同时把它 `pom.xml` 里的
`<relativePath>` 指向同层父 pom（见 §1.2 方案 B）。**若暂不方便改 reactor**，可用绕开 reactor 的方式先验证模块自身能否编译：

```powershell
mvn -f yudao-module-phm\pom.xml compile      # 不带 -am，要求 yudao-* 依赖已 install 到本地仓库
```

---

## 2. 步骤 ②：在 `yudao-server/pom.xml` 加入模块依赖

在**启动模块**（`yudao-server`，或你的单体启动模块）的 `pom.xml` 的 `<dependencies>` 中追加：

```xml
<!-- PHM：设备健康度评估与寿命预测 -->
<dependency>
    <groupId>cn.iocoder.yudao</groupId>
    <artifactId>yudao-module-phm</artifactId>
    <version>${revision}</version>
</dependency>
```

**为什么必须加**：Maven 的 `<modules>` 只让父工程**构建**该模块，但**不会**把它打进启动包的 classpath。不加这一条，Spring 扫描不到 `cn.iocoder.yudao.module.phm` 包，`phm.*` 的 Controller / Service / Mapper 全部不会注册。

**`yudao-module-phm` 自身声明的依赖**（`yudao/yudao-module-phm/pom.xml`，已写好，无需改）：

| 依赖 | 用途 |
| --- | --- |
| `yudao-common` | `PageResult` / `CommonResult` / `ErrorCode` / `JsonUtils` / `ApiConstants` |
| `yudao-spring-boot-starter-web` | `@RestController` / springdoc `@Tag`/`@Operation` / Spring 6.1 `RestClient` |
| `yudao-spring-boot-starter-security` | `@PreAuthorize("@ss.hasPermission(...)")` / Sa-Token |
| `yudao-spring-boot-starter-mybatis` | `BaseDO` / `BaseMapperX` / `LambdaQueryWrapperX` |
| `yudao-spring-boot-starter-job` | `@TenantJob` / job 框架（`PhmHealthIndexJob` / `PhmRulPredictJob` / `PhmAlarmScanJob`） |
| `yudao-spring-boot-starter-biz-tenant` | `@TenantIgnore` / 多租户 |
| `yudao-spring-boot-starter-excel` | `device/export-excel` |
| `yudao-spring-boot-starter-monitor` | 链路追踪（可选） |
| `org.mapstruct:mapstruct`、`org.projectlombok:lombok` | Convert 层 / 样板代码 |
| `yudao-spring-boot-starter-test`（test） | 单测 |

> **Spring Boot 版本要求**：`PhmAlgorithmClientImpl` 使用 **Spring 6.1 的 `RestClient`**（`org.springframework.web.client.RestClient`）。Spring Boot 3.2.x 及以上自带，与 yudao `master-jdk17` 分支一致。

---

## 3. 步骤 ③：执行 SQL

### 3.1 按顺序执行 4 个 SQL 脚本

**执行前建议先跑静态预检**（无需安装 MySQL，可提前发现列名拼错 / 列数与值个数不一致 / JSON 非法）：

```powershell
cd <PHM>          # <PHM> = 解压后的包根目录（内含 docs/、algo/、yudao/、tools/）
python tools\sql_check.py yudao\sql\phm_schema.sql yudao\sql\phm_dict.sql yudao\sql\phm_menu.sql yudao\sql\phm_demo_data.sql
# 期望：4 个文件全部 "OK（列数一致 / 列名存在 / JSON 合法 / 括号配平）"，结论「全部通过」
```
（已实跑：14 张表、4 脚本、77+80+17 行显式数据全部通过。）

```bash
cd phm-system/yudao/sql
mysql -uroot -p yudao < phm_schema.sql        # ① 14 张表
mysql -uroot -p yudao < phm_dict.sql          # ② 13 类字典
mysql -uroot -p yudao < phm_menu.sql          # ③ 菜单 + 按钮权限 + 角色授权
mysql -uroot -p yudao < phm_demo_data.sql     # ④ 演示数据
```

> **顺序很重要**：菜单脚本末尾会按 `phm:%` 权限标识给超级管理员角色授权；字典要先于演示数据（演示数据里的状态值靠字典翻译）。

**4 个脚本概览**：

| 脚本 | 大小 | 内容 |
| --- | --- | --- |
| `phm_schema.sql` | ~25 KB | **14 张表**（含 1 张被注释掉的可选视图）。以 `DROP TABLE IF EXISTS` 开头 |
| `phm_dict.sql` | ~21 KB | **13 条 `system_dict_type`**（ID 3001~3013）+ 对应 `system_dict_data`；末尾 `ALTER TABLE system_dict_type AUTO_INCREMENT = 400000` |
| `phm_menu.sql` | ~14 KB | `system_menu` 菜单（ID 300100~300150）+ 按钮权限（ID 300101 起）+ `system_role_menu` 授权；末尾 `ALTER TABLE system_menu AUTO_INCREMENT = 300000` |
| `phm_demo_data.sql` | ~52 KB | 演示用设备 / 运行日志 / 维保记录 / 故障记录 |

**⚠️ 三个必须注意的地方**：

1. **`phm_schema.sql` 以 `DROP TABLE IF EXISTS` 开头**，在已有数据的库上执行会**清空这 14 张表**。生产库请先备份，或先去掉 `DROP TABLE` 语句。
2. **`phm_menu.sql` 与 `phm_dict.sql` 都写了 `ALTER TABLE ... AUTO_INCREMENT`**（保护性设置，避免与 yudao 官方初始化数据的 ID 冲突）。如果你的 yudao 官方菜单 ID 已经超过 300000，**请注释掉这两行**，否则会被 Maven 报错（MySQL 不允许把 AUTO_INCREMENT 调小于当前最大值，实际会静默忽略，但值得确认）。
3. **`system_menu` / `system_dict_type` / `system_dict_data` 三张表都没有 `tenant_id` 字段**（菜单与字典是全局共享的）——这一点两个脚本的头部注释都明确写了。**不要给它们硬加 `tenant_id`。**

### 3.2 菜单结构（`phm_menu.sql` 实际写入的内容）

菜单父级 ID 为 **300100**：

| 菜单 ID | 名称 | 权限标识 | component | `defineOptions` name |
| --- | --- | --- | --- | --- |
| 300100 | （父菜单） | — | — | — |
| 300101 | 设备健康管理 | `phm:health:query` | `phm/health/index` | `PhmHealth` |
| 300110 | 寿命预测 | `phm:rul:query` | `phm/rul/index` | `PhmRul` |
| 300120 | 健康告警 | `phm:alarm:query` | `phm/alarm/index` | `PhmAlarm` |
| 300130 | 模型管理 | `phm:model:query` | `phm/model/index` | `PhmModel` |
| 300140 | 设备台账 | `phm:device:query` | `phm/device/index` | `PhmDevice` |
| 300150 | 健康大屏 | `phm:health:query` | `phm/dashboard/index` | `PhmDashboard` |

> **`component` 路径必须与前端文件位置一致**（`yudao-ui-admin-vue3/src/views/phm/...`），`name` 必须与页面 `defineOptions({ name: '...' })` 一致 —— `phm_menu.sql` 的注释里也强调了这一点。**改名会导致菜单点击白屏。**

**数据量核对**（执行后自检）：

```sql
SHOW TABLES LIKE 'phm_%';                                    -- 应为 14 张
SELECT COUNT(*) FROM system_menu WHERE id BETWEEN 300100 AND 300199;   -- 菜单+按钮
SELECT COUNT(*) FROM system_dict_type WHERE id BETWEEN 3001 AND 3099;  -- 应为 13
SELECT device_code, device_name FROM phm_device;             -- 演示设备
```

### 3.3 复制前端文件

把 `phm-system/yudao/web/src/` 下的两个目录合并进 `yudao-ui-admin-vue3/src/`：

```
yudao-ui-admin-vue3/src/api/phm/          ← 8 个 .ts（index/alarm/dataset/device/healthIndex/ingest/phmModel/rul）
yudao-ui-admin-vue3/src/views/phm/        ← 6 个页面 + 6 个组件
```

**文件清单**（21 个文件）：

| 目录 | 文件 |
| --- | --- |
| `src/api/phm/` | `index.ts`、`alarm.ts`、`dataset.ts`、`device.ts`、`healthIndex.ts`、`ingest.ts`、`phmModel.ts`、`rul.ts` |
| `src/views/phm/` | `alarm/index.vue`、`dashboard/index.vue`、`device/index.vue`、`health/index.vue`、`model/index.vue`、`rul/index.vue`、`components/HealthLevelTag.vue` |
| `src/views/phm/health/components/` | `HealthGaugeChart.vue`、`HealthRadarChart.vue`、`HealthScoreDialog.vue`、`HealthTrendChart.vue` |
| `src/views/phm/model/components/` | `ModelTrainDialog.vue` |
| `src/views/phm/rul/components/` | `RulCurveChart.vue` |

> **图表依赖**：这些页面用 **ECharts**（`echarts` 已是 yudao-ui-admin-vue3 的依赖）。主题用 CSS 变量（`var(--el-bg-color)` 等），兼容暗色模式。
>
> **`src/views/phm/health/index.vue` 的表格列顺序**：序号 / 设备编码 / 设备名称 / 设备类别 / 状态 / 生命周期阶段 / 操作（健康评分 | 详情）—— 与现网截图一致。

### 3.4 可选：复用现网已有设备表

`phm_schema.sql` 文末提供了被注释的视图方案：

```sql
-- CREATE OR REPLACE VIEW `phm_device_view` AS
-- SELECT d.id, d.code AS device_code, d.name AS device_name, d.model AS device_model,
--        d.category, d.dept_id, d.status, d.purchase_date, d.remark
-- FROM `device` d WHERE d.deleted = 0;
```

**三条路线的取舍**见 `docs/00-系统总体设计.md` §6.1。**本轮采用"独立建 `phm_device` 表"**（方案 A），因为**现网表结构未获取、DDL 权限未确认**。合并是 `docs/07` 的待办项。

---

## 4. 步骤 ④：`application.yaml` 加入 `phm.*` 配置

在 `yudao-server/src/main/resources/application.yaml`（或 `application-local.yaml`）追加：

```yaml
phm:
  algorithm:
    enabled: true                       # 是否启用 Python 算法服务（关闭则用 Java 内置轻量模型）
    base-url: http://127.0.0.1:9100
    connect-timeout: 2000
    read-timeout: 60000
    train-read-timeout: 600000
  health:
    default-window-days: 180
    rul-threshold: 60                   # HI 失效阈值（0-100 口径）
    rul-warning-days: 90                # 剩余寿命低于该值触发预警
```

（此段与 `docs/06-代码规范与包结构.md` 第 1 节完全一致。）

**逐项说明**：

| 配置项 | 默认值 | 作用 |
| --- | --- | --- |
| `enabled` | **`false`**（`PhmAlgorithmProperties.enabled` 的 Java 默认值） | `true` → 注册 `PhmAlgorithmClientImpl`；`false`/缺省 → 注册 `DisabledPhmAlgorithmClient`（**绝不发任何网络请求**） |
| `base-url` | `http://127.0.0.1:9100` | 算法服务地址；末尾 `/` 会被自动去掉（`trimBaseUrl`） |
| `connect-timeout` | `2000` ms | 连接超时 |
| `read-timeout` | `60000` ms | 在线计算（健康评分 / RUL / 威布尔）读超时 |
| `train-read-timeout` | `600000` ms | **仅模型训练**使用的长读超时 |
| `default-window-days` | `180` | 健康评分默认评估窗口 |
| `rul-threshold` | `60` | HI 口径的失效阈值（FHT 用） |
| `rul-warning-days` | `90` | 剩余寿命预警线 |

> ⚠️ **`enabled` 的默认值是 `false`**（`private Boolean enabled = false;`）。**不显式写 `enabled: true` 就不会调用算法服务**，健康评分会走 Java 内置算法（`HealthIndexServiceImpl` 已完整实现五维评分 + 四类计算器，见 `docs/00` §3.2 的职责边界表）。
>
> **建议**：先用 `enabled: false` 验证 Java 内置路径能出分（不依赖算法服务，排查面更小），**再**打开 `enabled: true` 接入算法服务。两条路径的分数应当接近（`docs/01` §5 声明了两侧采用同一组公式与默认参数）；若差异明显，请作为"数值一致性问题"反馈（`docs/07` T8）。

---

## 5. 步骤 ⑤：启动后端与前端

```bash
# 后端（在 yudao-server 或你的启动模块目录）
mvn -pl yudao-server -am spring-boot:run
# 或先打包再运行
mvn clean package -DskipTests
java -jar yudao-server/target/yudao-server.jar

# 前端（在 yudao-ui-admin-vue3 目录）
pnpm install
pnpm dev
```

**预期**：菜单出现「维保管理 → 健康管理 / 寿命预测 / 健康告警 / 模型管理」以及「设备接入管理 → 设备台账」（前提是 §3.2 的菜单已录入）。

> ✅ **代码已就位**：Java 侧 6 个 Controller（`DeviceController` / `HealthIndexController` / `RulPredictionController` / `PhmModelController` / `PhmAlarmController` / `PhmIngestController`）、对应 Service 与 `ServiceImpl`、3 个定时任务、以及 `DeviceConvert` / `HealthIndexConvert` / `RulPredictionConvert` / `PhmModelConvert` / `AlarmConvert` 全部已实现。所以接口**不应**返回 404。
>
> 但由于**尚未联调**，仍可能有接口路径、字段名或权限标识不匹配的问题。**若遇到 404，请先看后端启动日志有没有 `[initialize][PHM RUL 内置模型注册完成...]`** —— 没有这行说明 PHM 模块根本没加载（`yudao-server/pom.xml` 依赖或组件扫描有问题）。

---

## 6. 步骤 ⑥：启动 Python 算法服务

**推荐用一键脚本**（会自动挑选带 numpy 的解释器；当前环境 PATH 里的 `python` 可能是 WindowsApps 占位符）：

```powershell
& "<PHM>\tools\serve.cmd"          # 默认 9100；也可 serve.cmd 9200 指定端口
# 如需指定解释器：set PHM_PYTHON=C:\path\to\python.exe
```

**或手工启动**：

```bash
cd phm-system/algo
python -m phm.serve --port 9100
```

> ⚠️ `tools/serve.cmd` 必须保持**纯 ASCII**：cmd.exe 按 OEM 代码页（中文 Windows 为 GBK）解析 `.cmd`，
> 写成 UTF-8 中文会让中文字节被拆成非法命令、脚本静默启动失败（本项目实际踩过）。

**命令行参数**（核对自 `serve.py` 的 `argparse`）：

| 参数 | 默认值 | 说明 |
| --- | --- | --- |
| `--host` | `C.SERVE_HOST`（环境变量 `PHM_HOST`，默认 `127.0.0.1`） | 监听地址 |
| `--port` | `C.SERVE_PORT`（环境变量 `PHM_PORT`，默认 `9100`） | 监听端口 |
| `--rebuild` | 关 | 强制重建演示数据 |

**启动后**：

- 算法接口：`http://127.0.0.1:9100/api/v1/**`
- **离线演示看板：`http://127.0.0.1:9100/`**（`serve.py` 同时托管 `demo/index.html`）—— 打开后左侧「健康管理」页就是截图里的布局，点设备行的 `健康评分` 按钮会弹出**真实计算**的「设备健康评分」窗口。

**环境变量配置**（`algo/phm/config.py`）：

| 变量 | 默认 | 说明 |
| --- | --- | --- |
| `PHM_HOST` | `127.0.0.1` | 等价于 `--host` 的默认值 |
| `PHM_PORT` | `9100` | 等价于 `--port` 的默认值 |

**依赖**：仅 **numpy**（`phm/__init__.py` 声明"只依赖 numpy，不依赖 scipy / pytorch / sklearn，以保证在离线环境可运行"），HTTP 服务用标准库 `http.server.ThreadingHTTPServer`。

**启动时会做什么**（`ensure_state()`）：用 `lab_lowfreq(days=540, seed=1)` 生成 9 台实验室设备的仿真数据 → 用 `LowFreqHealthEvaluator.calibrate` 标定组合权重 → 计算全部设备的健康评分、12 个月健康趋势、RUL（随机效应 Wiener）、告警、可靠性报告。**这些是仿真数据**（`serve.py` docstring 原文："**这些是仿真数据，用于验证流水线**；接入现场数据后，把 `/api/v1/demo/devices` 换成数据库查询即可（Java 侧已实现）"）。

> **关于 `serve.py` docstring 里"（Java 侧已实现）"这句**：Java 侧的设备查询链路（`DeviceController` → `DeviceServiceImpl` → `DeviceMapper`）与数据接入链路（`PhmIngestController` → `PhmIngestServiceImpl`）都已实现，所以这句话现在成立。**但 `serve.py` 本身仍然读的是内存里的仿真数据**（`ensure_state()`），两边是两套独立数据源 —— 这正是 §9.3 陷阱 1 要解决的问题。

---

## 7. 步骤 ⑦：训练模型

```bash
cd phm-system/algo

# 离线自检：用仿真数据跑通全部模型（含 numpy CNN-LSTM）
python -m phm.train --dataset synthetic --model all --epochs 30 --out artifacts/synth-all

# 真实 NASA C-MAPSS（先把官方文件放到 algo/datasets/CMAPSS/ 下）
python -m phm.train --dataset cmapss --data-dir datasets/CMAPSS --subset FD001 --model all

# 只跑统计模型（秒级）
python -m phm.train --dataset synthetic --model wiener,pf,similarity,mean
```

**完整参数表**（逐项核对自 `train.py` 的 `argparse`，**实际参数名**）：

| 参数 | 默认 | 说明 |
| --- | --- | --- |
| `--dataset` | `synthetic` | `synthetic` \| `cmapss` |
| `--data-dir` | `None` | CMAPSS 数据目录；`--dataset cmapss` 时**必填** |
| `--subset` | `FD001` | C-MAPSS 子集 |
| `--n-train` / `--n-test` | `100` / `100` | 仿真单元数 |
| `--seed` | `0` | 随机种子 |
| `--model` | `all` | `all` 或逗号分隔：`mean,wiener,pf,similarity,cnn,lstm,cnn_lstm` |
| `--clip` | `C.RUL_CLIP`（**125**） | RUL 分段线性截断上限 |
| `--window` | `30` | 深度学习滑窗 |
| `--epochs` | `30` | 训练轮数 |
| `--lr` | `1e-3` | 学习率 |
| `--batch-size` | `64` | 批大小 |
| `--hidden` | `32` | 隐层宽度 |
| `--dropout` | `0.3` | Dropout |
| `--confidence` | `0.90` | 区间置信水平 |
| `--calibrate` / `--no-calibrate` | **默认开启** | 对 Wiener 区间做分裂共形校准 |
| `--quick` | 关 | `n_train=40, n_test=30, epochs=8` |
| `--out` | `artifacts/<时间戳>-<dataset>` | 输出目录 |
| `--no-nn` | 关 | 跳过深度学习模型 |

**输出**：`<out>/metrics.json`。`serve.py` 的 `/api/v1/model/list` 会**扫描 `artifacts/*/metrics.json`** 自动形成模型清单，所以**训练结果不需要手工登记**即可在「模型管理」页展示（这也是 `phm_model` 表与 `artifacts/` 的双轨设计）。

> **提示**：`README.md` 里写的是 `python -m phm.train --dataset synthetic --quick`，`--quick` 与上表一致。
>
> ⚠️ **注意**：`README.md` §2.2 还写了一条 `--dataset cmapss --data-dir datasets/CMAPSS --subset FD001 --model all` —— 这条与 `argparse` 定义一致，可用。

---

## 8. 步骤 ⑧：验证清单

按顺序逐项验证，**每一项都要拿到预期结果再进下一项**：

| # | 检查项 | 命令 / 操作 | 预期 |
| --- | --- | --- | --- |
| 1 | Python 算法内核 | `cd algo && python -m unittest tests.test_wiener -v` | `Ran 15 tests ... OK`（**已实测通过**） |
| 2 | numpy 手写网络梯度 | `python -m unittest tests.test_nn -v` | 通过（含数值梯度校验，相对误差 < 1e-5） |
| 3 | 算法服务存活 | `curl http://127.0.0.1:9100/api/v1/health` | `{"status":"UP","version":"0.1.0","models":[...],"deviceCount":9,...}` |
| 4 | 演示看板 | 浏览器打开 `http://127.0.0.1:9100/` | 出现健康管理页；点 `健康评分` 弹出真实分数 |
| 5 | 健康评分接口 | `curl -X POST http://127.0.0.1:9100/api/v1/health-index/calculate -H "Content-Type: application/json" -d '{"deviceId":1}'` | 返回含 `hiScore` / `healthLevel` / `subScores` / `topFactors` / `thresholdSource` |
| 6 | RUL 接口 | `curl -X POST http://127.0.0.1:9100/api/v1/rul/predict -H "Content-Type: application/json" -d '{"deviceId":1,"horizonDays":365}'` | 返回含 `rulValue`（中位数）/ `rulLower` / `rulUpper` / `percentiles` / `curve` |
| 7 | 可靠性接口 | `curl -X POST http://127.0.0.1:9100/api/v1/reliability/weibull -H "Content-Type: application/json" -d '{"deviceId":1}'` | 返回含 `beta` / `eta` / `mtbf` / `b10` / `nhpp` / `predictable`；`predictable` 为 `false` 时 `conclusion` 说明原因 |
| 8 | 训练流水线 | `python -m phm.train --dataset synthetic --quick` | 打印模型对比表，生成 `artifacts/*/metrics.json` |
| 9 | MySQL 建表 | `SHOW TABLES LIKE 'phm_%';` | **14 张表** |
| 10 | 菜单与字典 | `SELECT COUNT(*) FROM system_dict_type WHERE id BETWEEN 3001 AND 3099;` | **13** |
| 11 | 后端编译 | `mvn -pl yudao-module-phm -am compile` | `BUILD SUCCESS`（**当前环境未验证**） |
| 12 | 后端启动 | 启动 `yudao-server` | 日志出现 `[initialize][PHM RUL 内置模型注册完成，共 5 个：[WIENER, WIENER_NONLINEAR, PF, WEIBULL, SIMILARITY]]` |
| 13 | 权限标识 | 给角色分配 `phm:health:calc` 等权限 | 未授权访问健康评分接口返回 403（而不是 500） |
| 14 | **Java 内置路径出分** | `enabled: false` 时点「健康评分」 | **能出分**（四类计算器 + 五维评分在 Java 侧已完整实现） |
| 15 | **关键验收：页面不再是"开发中"** | 打开「维保管理 → 健康管理」，点某台设备的 **`健康评分`** 按钮 | **弹出「设备健康评分」窗口，显示真实分数**（仪表盘 + 维度雷达图 + 主要扣分项 + 健康趋势），**不再有「功能开发中」占位** |
| 16 | 数据不足的错误码 | 对一台没有任何运行/维保/故障数据的设备点评分 | 前端提示"数据不足，无法评分，请先接入运行/维保/故障数据"（错误码 **1050000011** = `HEALTH_INDEX_NO_DATA`） |
| 17 | Java↔Python 数值一致性 | 同一台设备分别用 `enabled=false` / `enabled=true` 评分 | 两次 `hiScore` 应当接近（若差异明显，作为一致性问题反馈，见 `docs/07` T8） |
| 18 | 定时任务 | 在「基础设施 → 定时任务」新增并手工触发 | 健康评分按计划自动重算（**job 配置 SQL 未提供，需手工新增**） |

> **第 15 项是本项目的验收标准**：`phm-system` 让现网那张截图里的「健康管理 → 健康评分 → 功能开发中」变成真功能。
>
> **前端如何判断"数据不足"**：`src/api/phm/healthIndex.ts` 导出 `HEALTH_INDEX_NO_DATA = 1050000011` 与 `isHealthNoDataError(error)`；`HealthScoreDialog.vue` 捕获后显示友好提示并提供「重新评分」按钮。

---

## 9. API 对接说明（Java `PhmAlgorithmClient` ↔ Python `/api/v1/*`）

### 9.1 Java 侧调用链

```
HealthIndexServiceImpl
  └─ if (phmAlgorithmClient.isEnabled())         ← 第一层判断：服务是否启用
       └─ phmAlgorithmClient.calculateHealthIndex(AlgoHealthIndexReqDTO)
            └─ PhmAlgorithmClientImpl.doPost("/api/v1/health-index/calculate", ...)
                 └─ RestClient（connect 2s / read 60s）
                      └─ Python phm/serve.py
     else
       └─ Java 内置 HiCalculator 体系             ← 降级路径
```

**Bean 注册互斥**（Spring `@ConditionalOnProperty`）：

| 条件 | 注册的 Bean | 行为 |
| --- | --- | --- |
| `phm.algorithm.enabled=true` | `PhmAlgorithmClientImpl` | 真实发起 HTTP 调用；异常统一抛 `ALGORITHM_SERVICE_ERROR`(1050000050) |
| `enabled=false` **或未配置**（`matchIfMissing=true`） | `DisabledPhmAlgorithmClient` | `isEnabled()` 恒 `false`，**绝不发任何网络请求**；业务方法一律抛 `ALGORITHM_SERVICE_ERROR`，用于暴露"调用方没先判断 `isEnabled()`"的编码问题 |

### 9.2 Java 方法 → Python 路径 → 字段映射

| Java 方法 | HTTP | Python 路径 | 请求 DTO → Python 读取的字段 |
| --- | --- | --- | --- |
| `isEnabled()` | — | — | 本地判断，不发请求 |
| `calculateHealthIndex(req)` | POST | `/api/v1/health-index/calculate` | `AlgoHealthIndexReqDTO`：`deviceId`、`deviceCode`、`category`、`features`、`series`(AlgoSeriesDTO)、`method`、`windowDays`、`rule`。Python 只读 **`deviceId`** 与 **`series`**（见 §9.3 的重要提醒） |
| `predictRul(req)` | POST | `/api/v1/rul/predict` | `AlgoRulReqDTO`：`deviceId`、`series`、`threshold`、`degradationModel`、`modelCode`、`confidence`、`horizonDays`。Python 只读 **`deviceId`** 与 **`horizonDays`** |
| `trainModel(req)` | POST | `/api/v1/model/train` | `AlgoTrainReqDTO`。Python 读 `dataset`、`nTrain`、`nTest`、`model`、`epochs`、`window`。**返回 `{"taskId": "..."}`** |
| `getTrainStatus(taskId)` | GET | `/api/v1/model/train-status?taskId=` | 返回 `{taskId, status, progress, metrics, log, startTime}` |
| `weibull(req)` | POST | `/api/v1/reliability/weibull` | `AlgoWeibullReqDTO`：`intervals`、`suspended`。Python 只读 **`deviceId`**（返回预计算的整份可靠性报告） |

**响应映射（Python → Java DTO → 前端 VO）**：

| Python 响应字段 | `AlgoHealthIndexRespDTO` | 前端 `HealthIndexVO` | 用途 |
| --- | --- | --- | --- |
| `hiScore` | ✅ `hiScore` | ✅ `hiScore` | 仪表盘 |
| `healthLevel` | ✅ | ✅ | 等级标签 |
| `healthLevelName` | ✅ | ✅ | 等级名 |
| `degradationStage` | ✅ | ✅ | 退化阶段 |
| `method` | ✅ | ✅ | 评分方法 |
| `subScores[]` | ✅ `List<AlgoSubScoreDTO>` | ✅ | 雷达图 + 维度表 |
| `topFactors[]` | ✅ `List<AlgoTopFactorDTO>` | ✅ | 主要扣分项 |
| `featureSnapshot` | ✅ `Map` | ✅ | 特征快照 |
| `monotonicity` / `trendability` / `robustness` | ✅ | ❌ **VO 无此三字段** | 会丢失（见 §9.3） |
| `modelVersion` | ✅ | ✅ | 版本展示 |
| `missingDims` / `thresholdSource` / `weights` | ❌ **DTO 无此字段** | ❌ | 会丢失（见 §9.3） |
| `rulValue` / `rulMedian` | ✅ `rulValue` | `rulValue` | RUL 点估计（**中位数**） |
| `rulLower` / `rulUpper` / `confidence` | ✅ | ✅ | 置信区间 |
| `percentiles` / `curve` | ✅ | `RulCurveVO` | 前端画带 |

### 9.3 ⚠️ 四个必须知道的对接陷阱（**当前代码的真实行为**）

> ### 🔧 本节状态更新：陷阱 1 与陷阱 2 **已在本轮修复**（下面保留原始分析作为历史与原理说明）
>
> **陷阱 1（算法服务用演示数据覆盖真实结果）—— 已修复。** `serve.py` 新增 `_external_payload(body)`：
> 只要请求携带 `dimScores` / `features` / `series` / `rule` / `deviceCode` 之一，就判定为**外部真实数据调用**，
> 走 `evaluate_external_payload()`，**只按请求数据计算、绝不查询演示设备**，并返回
> `partial` / `missingDims` / `note`（调用方 `mergeAlgoResult` 只覆盖非空字段，因此缺失维度不会污染 Java 结果）。
> 支持三种入参来源：① `dimScores`（推荐，Java 已算好五维分时直接传）；② `features.subScores` / `features.dimScores`（兼容现有 DTO）；
> ③ `series`（只能合法推出 `perf` 维度）。权重取 `rule.weights` → `rule.dimWeights` → `rule.ahpMatrix` → 默认 AHP，
> **单台设备不启用熵权**（熵权需要多设备样本矩阵，单台上数学无意义）。仅传 `deviceId` 的演示/内部调用行为不变。
> 回归测试：`algo/tests/test_serve_payload.py`（16 项）。
>
> **陷阱 2（RUL 接口忽略入参）—— 部分修复。** 请求带 `series` 时走新的 `predict_rul_from_payload()`：
> `threshold` **必填**（缺省直接返回业务错误码 1050000021，**不再用演示阈值兜底**，避免尺度静默错配）、
> `confidence`/`horizonDays` 生效，并按**单条轨迹**做 Wiener 拟合（返回体带 `warning` 说明单轨迹漂移估计方差约 σ²/Λ，
> 建议先训练并发布总体模型）。不带 `series` 的路径沿用统计模型，但如实回显 `requestedModel` 与说明文案。
> **仍未做**：PF/CNN 等模型的在线推理（需要已发布模型 + 特征管道，属 P2）。
>

#### 陷阱 1：算法服务的 `deviceId` 是**演示数据的自增 ID**，不是你的数据库 ID

**先说 Java 侧已经做对的部分**：`HealthIndexServiceImpl.buildAlgoRequest` 会**完整传递** `deviceId` + `deviceCode` + `category` + `features`（特征快照）+ `series`（`unit="DAY"`、`t`、`x`、`features`、`eventFlags`）+ `method` + `windowDays` + `rule`（规则快照）。这个入参组装是**正确且完整**的。

**问题在算法服务侧**：`serve.py::ensure_state()` 用 `lab_lowfreq()` 生成 9 台设备，并**按列表顺序赋 `device_id = index + 1`**：

| `deviceId` | `device_code` | `device_name` |
| --- | --- | --- |
| 1 | SLA | 光固化3D打印机 |
| 2 | VIB | 振动实验台 |
| 3 | HWHSX | 温湿度与水域模拟调节模块 |
| 4 | CPET | 心肺功能检测仪 |
| 5 | Jellyfish | 湿电极脑电采集设备 |
| 6 | jdA | 无线表面肌电设备 |
| 7 | QTDB | 光学动捕设备 |
| 8 | CA2 | 三维测力跑台 |
| 9 | 3D | 3D打印机 |

而 Java 侧会把自己 MySQL `phm_device` 表里的 `deviceId` 直接发过去。**如果两边 ID 不对应（几乎必然不对应），算法服务会返回"别的设备"的健康分，而且不会报错。**

**✅ 正确做法**：Java 侧**必须同时传 `features` 与 `series`**。`serve.py` 的 `/api/v1/health-index/calculate` 在 `body["series"]` 的 `x` 长度 ≥ 5 时，会**用传入的序列覆盖演示设备的 `perf_series`**：

```python
if body.get("series"):
    ser = body["series"]
    t = np.asarray(ser.get("t", []), dtype=float)
    x = np.asarray(ser.get("x", []), dtype=float)
    if x.size >= 5:
        dev = DeviceEventData(**{**dev.__dict__, "perf_series": (t, x)})
```

⚠️ **但这个覆盖只作用于 `perf` 维度**（`perf_series`）——`run` / `maint` / `fault` / `env` 四个维度**仍然来自演示设备的仿真运行日志、维保与故障记录**，`deviceId` 仍用于在演示数据里查这台设备。

**所以当前的准确结论是**：

| 场景 | 结果 |
| --- | --- |
| Java 侧 `enabled=false`（纯内置算法） | ✅ **正确**：五维得分全部由 Java 从 `phm_run_log` / `phm_maintenance_record` / `phm_fault_record` / `phm_measurement_daily` 真实计算 |
| Java 侧 `enabled=true`（走算法服务） | ⚠️ **部分正确**：`perf` 维度用传入的真实序列；**`run`/`maint`/`fault`/`env` 四个维度是演示设备的仿真值**，且会**覆盖** Java 内置的这四个维度 |

> **⚠️ 这是当前最需要用户知晓的一条限制。**
>
> **推荐的临时做法**：**上线初期把 `phm.algorithm.enabled` 设为 `false`**，让健康评分完全走 Java 内置算法（正确、可解释、无跨服务依赖）；**算法服务用于离线评测、模型训练与演示看板**（`http://127.0.0.1:9100/`），不要接入在线的健康评分链路。
>
> **要让算法服务真正上线**，必须先做 `docs/07` §3 的生产化改造：让 `/api/v1/health-index/calculate` 接收**五维的完整原始统计量**，而不再查演示数据。这是 P1-8 项。

#### 陷阱 2：`/api/v1/rul/predict` **忽略** `degradationModel` / `series` / `threshold` / `confidence`

`serve.py` 的 RUL 接口**只读 `deviceId` 与 `horizonDays`**，模型**硬编码为** `WIENER_NONLINEAR`：

```python
"degradationModel": "WIENER_NONLINEAR", "modelCode": "wiener-nl-lab-v1",
```

**后果**：Java 侧请求 `PF` / `SIMILARITY` / `CNN_LSTM` 等模型时，算法服务**照样返回 Wiener 的结果，且不报错**。

**✅ 缓解**：Java 侧若必须用其他模型，应**走 Java 内置路径**（`RulModelRegistry` 支持 `WIENER` / `WIENER_NONLINEAR` / `PF` / `WEIBULL` / `SIMILARITY`），或先改造 `serve.py`（`docs/07` 待办）。

#### 陷阱 3：算法服务返回 **HTTP 200 + 错误码**，而不是 HTTP 4xx

```
"数据不足" → HTTP 200，body = {"error": "...", "code": 1050000011}
"序列不足" → HTTP 200，body = {"error": "...", "code": 1050000021}
"设备不存在" → HTTP 404，body = {"error": "设备 1 不存在"}
```

**后果**：Java 的 `RestClient.retrieve().body(...)` **不会抛异常**（因为状态码是 200），而是把 `{"error":..., "code":...}` 反序列化成一个**各字段为 null 的 DTO**。前端会看到"评分成功但没有分数"，而不会看到"数据不足"的提示。

> ⚠️ **这是当前实现的一个真实缺陷（需要你确认或反馈）。** `HealthScoreDialog.vue` 已经写好了对 `1050000011` 的处理逻辑（显示"数据不足，无法评分，请先接入运行/维保/故障数据"），Java 侧 `HealthIndexServiceImpl` 在**内置路径**下也会主动抛 `HEALTH_INDEX_NO_DATA`（第 391 行 `throw exception(HEALTH_INDEX_NO_DATA)`）。
>
> **但走算法服务路径时**：Python 返回 HTTP 200 + `{error, code}`，`PhmAlgorithmClientImpl.doPost` **不会抛异常**，`mergeAlgoResult` 只覆盖非空字段，所以**会保留 Java 内置结果**（不会变成空 DTO）。也就是说——**降级是安全的**，但用户看到的会是"Java 内的分数"，而不是"数据不足"的提示。
>
> **值得验证的一点**：数据确实不足时，Java 内置路径应当先抛 `HEALTH_INDEX_NO_DATA`（第 391 行在调用算法服务之前），所以前端仍能收到正确错误码。**请在验证清单里专门测这一条。**

#### 陷阱 4：`trainModel` 的返回格式兼容性

`PhmAlgorithmClientImpl.trainModel` **同时兼容两种返回格式**：

```java
// 兼容算法服务直接返回 {taskId} 或统一包装体 {code,data:{taskId}} 两种形式
JsonNode taskIdNode = node.get("taskId");
if (taskIdNode == null && node.get("data") != null) {
    taskIdNode = node.get("data").get("taskId");
}
```

`serve.py` 返回的是**裸 `{"taskId": "..."}`**（`uuid4().hex[:12]`），走第一个分支，**可以正常工作**。这是一个已经处理好的差异，记录在此以免日后误改。

### 9.4 CORS

`serve.py` 的 `_send_json` 对**所有响应**都加了：

```
Access-Control-Allow-Origin: *
Access-Control-Allow-Headers: Content-Type,Authorization
Access-Control-Allow-Methods: GET,POST,PUT,DELETE,OPTIONS
```

并且 `do_OPTIONS` 直接返回 `{"ok": true}`。**所以从浏览器直接访问算法服务不会有跨域问题**（这也是 `demo/index.html` 能在 `9100` 端口直接跑起来的原因）。

> ⚠️ **安全提醒**：算法服务**无鉴权**、CORS 全开，`docs/05` 明确写了"仅内网调用，无鉴权（由 Java 侧网关保护）"。**不要把它暴露到公网。** 默认绑定 `127.0.0.1` 就是出于这个考虑。

---

## 10. 排错表

| 现象 | 可能原因 | 排查 / 解决 |
| --- | --- | --- |
| **健康评分弹窗提示"算法服务调用失败"** | `enabled=true` 但算法服务没启动，或端口不对 | ① `curl http://127.0.0.1:9100/api/v1/health` 看服务是否存活；② 核对 `phm.algorithm.base-url` 与 `--port`；③ **临时降级**：把 `enabled` 设为 `false`（走 Java 内置算法，不发请求） |
| **改了 `enabled=false` 后仍然报算法服务错误** | 业务层没先判断 `isEnabled()` | `DisabledPhmAlgorithmClient` 的业务方法会主动抛 `ALGORITHM_SERVICE_ERROR`。**调用方必须先 `if (client.isEnabled())`**。日志里能看到"算法服务未启用（phm.algorithm.enabled=false）" |
| **`Table 'yudao.phm_device' doesn't exist`** | 没执行 `phm_schema.sql` | `SHOW TABLES LIKE 'phm_%';` 应返回 14 张表；按 §3.1 执行 |
| **执行 SQL 后原来的 `phm_*` 数据没了** | 脚本以 `DROP TABLE IF EXISTS` 开头 | **这是设计行为**。生产库请先备份或去掉 `DROP TABLE` 语句 |
| **菜单里看不到「健康管理」** | 没执行 `phm_menu.sql`，或没给角色授权 | 执行 `phm_menu.sql`；`SELECT COUNT(*) FROM system_menu WHERE id BETWEEN 300100 AND 300199;` 应有数据；再在「系统管理 → 角色管理」确认超级管理员已绑定这些菜单 |
| **`<DictTag>` 显示原始值（如 `LOW_FREQ`）而不是中文** | 没执行 `phm_dict.sql`，或前端传的字典类型名与脚本里的不一致 | 执行 `phm_dict.sql`；`SELECT COUNT(*) FROM system_dict_type WHERE id BETWEEN 3001 AND 3099;` 应为 **13**；核对前端 `getStrDictOptions(DICT_TYPE.XXX)` 里的类型名 |
| **菜单点了但页面 404 / 白屏** | ① 前端文件没复制到 `yudao-ui-admin-vue3/src/views/phm/`；② `phm_menu.sql` 里的 `component` 路径或 `name` 与页面 `defineOptions` 不一致 | 核对 §3.2 的 component / name 对照表；确认 `src/views/phm/health/index.vue` 存在且 `defineOptions({ name: 'PhmHealth' })` |
| **访问接口返回 403** | 角色没有 `phm:*` 权限 | 在「系统管理 → 角色管理」给角色勾选 `phm:device:query` / `phm:health:query` / `phm:health:calc` 等；权限标识清单见 `docs/05` §0 |
| **返回 500 且日志有 `TenantContextHolder` 相关异常** | 算法服务/定时任务无租户上下文 | 无租户上下文场景（算法服务内部调用、定时任务）需加 `@TenantIgnore`（`docs/06` §4.7） |
| **多租户下查不到刚插入的设备** | 手工 `INSERT` 时 `tenant_id` 写错 | 手工插入必须显式给 `tenant_id`（默认租户为 `0`）；后台新增的设备由框架自动填充 |
| **浏览器直接调算法服务被 CORS 拦** | 极少数情况（如自定义了 header） | `serve.py` 已全开 CORS；若仍被拦，把自定义 header 加进 `Access-Control-Allow-Headers` |
| **时间显示差 8 小时** | 时区不一致 | ① MySQL 连接串加 `serverTimezone=Asia/Shanghai`；② JVM 加 `-Duser.timezone=Asia/Shanghai`；③ 契约统一用 `yyyy-MM-dd HH:mm:ss`（`LocalDateTime` + `@JsonFormat`，yudao 全局配置） |
| **健康评分提示"数据不足"（错误码 1050000011）** | 该设备在窗口内没有运行/维保/故障数据 | ① 先通过 `/admin-api/phm/ingest/run-log` 等接口录入数据；② 检查 `phm_rule.window_days`（默认 180）是否覆盖了数据区间；③ **注意**：算法服务侧的 run/maint/fault 维度来自**仿真演示数据**，见 §9.3 陷阱 1 |
| **RUL 返回的模型与请求的不一致** | `/api/v1/rul/predict` 硬编码 `WIENER_NONLINEAR` | 见 §9.3 陷阱 2。改用 Java 内置路径，或改造 `serve.py` |
| **健康评分"成功"但 `hiScore` 为 null** | 算法服务返回 HTTP 200 + `{error, code}`，被反序列化成空 DTO | 见 §9.3 陷阱 3。需要 Java 侧翻译业务码 |
| **`mvn` 报 `Non-resolvable parent POM`** | `yudao-module-phm/pom.xml` 的 `<relativePath>../pom.xml</relativePath>` 与实际位置不符 | 按 §1.2 把模块放到"模块父级目录"，或修改 `relativePath` |
| **`mvn` 报 `Could not find the selected project in the reactor: yudao-module-phm @`** | ① **最常见**：忘了把模块加进父 pom 的 `<modules>`（`-pl` 只能在**已登记**的 reactor 模块里选）；② 命令不是在包含 `<modules>` 的那个 `pom.xml` 所在目录执行的；③ 模块被放进了中间聚合层，而只改了最外层 pom | 三行自检：`Test-Path .\yudao-module-phm\pom.xml`（应为 True）→ `Select-String pom.xml -Pattern '<module>'`（看里面有没有 `yudao-module-phm`）→ `Get-Location`（必须是该 pom 所在目录）。修法见 §1.3；若模块在中间层，就改**那一层**的 `<modules>`。另可用绕开 reactor 的写法：`mvn -f yudao-module-phm/pom.xml compile`（但不带 `-am`，依赖需已在本地仓库） |
| **`-pl yudao-module-phm` 能编译，但启动模块找不到 PHM 的 Bean** | 只加进了 `<modules>`，没加进 `yudao-server/pom.xml` 的 `<dependencies>` | 见步骤 ②。`<modules>` 只负责构建，不负责进 classpath |
| **Spring 启动后没有 PHM 的 Bean** | 忘了在 `yudao-server/pom.xml` 加模块依赖 | 见步骤 ②。检查启动日志是否有 `PHM RUL 内置模型注册完成` |
| **`RestClient` 编译报"找不到符号"** | Spring Boot 版本低于 3.2 | `PhmAlgorithmClientImpl` 用 Spring 6.1 的 `RestClient`；升级到 Spring Boot 3.2.x+ |
| **`python -m phm.serve` 报 `ModuleNotFoundError: No module named 'phm'`** | 工作目录不对 | 必须在 **`algo/` 目录下**执行（`phm` 包的父目录） |
| **`python -m phm.train --dataset cmapss` 报 `SystemExit: --dataset cmapss 需要 --data-dir`** | 忘了 `--data-dir` | 加上 `--data-dir datasets/CMAPSS` |
| **`build_windows` / 训练时报内存不足** | `--dataset synthetic` 默认 100+100 单元、全滑窗 | 用 `--quick`（40/30/8）或减小 `--n-train` / `--n-test` |
| **相似度匹配模型报 `ValueError`** | 历史轨迹库为空或在线序列过短 | `train.py` 已捕获并回退为 `clip` 值；真实使用时需保证库里有足够的历史全寿命轨迹（`tail + 5` 以上） |

---

## 11. ⚠️ 当前环境环境限制说明（必读）

### 11.1 当前环境有什么、没有什么

| | 状态 |
| --- | --- |
| ✅ **有** | Python 3.12 + numpy 2.3.5；完整的 Python 算法包（`algo/phm/**`）；单测；训练 CLI；HTTP 服务；离线演示看板 |
| ❌ **没有** | JDK、Maven、git、MySQL、Redis、Docker |
| ❌ **没有** | 外网（gitee / npm / maven central / pypi 全部不可达；只有中控系统 IP 能通） |

### 11.2 因此哪些东西**从未被验证过**

| 从未验证的东西 | 风险 |
| --- | --- |
| `yudao-module-phm` 的 **Java 代码编译**（143 个文件） | 可能存在编译错误（**最可能的问题点**：yudao API 签名差异、MapStruct 映射、Lombok 注解处理） |
| **Vue 页面的构建与运行**（21 个文件） | 可能存在类型错误或组件引用问题 |
| **`phm_schema.sql` 在真实 MySQL 8 上执行** | 可能存在 DDL 兼容问题（如 `BIT(1)` 默认值、`utf8mb4` 排序规则） |
| **`phm_menu.sql` / `phm_dict.sql` 的 ID 与 AUTO_INCREMENT 设置** | 可能与你的 yudao 官方初始化数据冲突 |
| **`phm_demo_data.sql` 的外键式引用**（设备 ID + 运行日志 + 维保 + 故障） | 若你手工改过 `phm_device` 的 ID，演示数据可能挂错设备 |
| **Java ↔ Python 的真实 HTTP 联调** | `docs/04` §9.3 的四个陷阱是**从代码读出来的**，未在真实联调中复现 |
| **Spring 上下文能否正常启动** | Bean 依赖、`@ConditionalOnProperty` 的实际效果、`@TenantJob` 的调度注册 |
| **Java 与 Python 两侧算法的数值一致性** | `docs/01` §5 声明两侧"采用同一组公式与默认参数"，但**从未做过数值对比测试**（`docs/07` T8） |
| **三个定时任务的实际调度** | `PhmHealthIndexJob` / `PhmRulPredictJob` / `PhmAlarmScanJob` 已实现，但**没有对应的 job 配置 SQL**（`phm_task` 或 `infra_job` 记录），需在后台手工新增或补 SQL |

### 11.3 建议的执行顺序（**别跳步**）

```
① 先在 Python 侧跑通（30 秒～几分钟，当前环境可完成）
   cd algo
   python -m unittest tests.test_wiener -v          # 算法内核
   python -m unittest tests.test_nn -v              # numpy 手写网络
   python -m phm.train --dataset synthetic --quick  # 训练评测流水线
   python -m phm.serve --port 9100                  # 服务 + 演示看板
   → 浏览器打开 http://127.0.0.1:9100/ 点「健康评分」看到真实分数
   ⇒ 这一步通过，说明"算法"是真的能跑；后面出问题一定在 Java/Vue 侧

② 再验证数据库
   mysql -uroot -p yudao < phm_schema.sql
   SHOW TABLES LIKE 'phm_%';      → 应为 14 张表

③ 再编译 Java（不要直接 spring-boot:run）
   mvn -pl yudao-module-phm -am compile
   ⇒ 先解决编译错误，再谈启动

④ 最后启动全链路
   启后端 → 看日志有无 "PHM RUL 内置模型注册完成" → 录菜单/字典/设备 → 启前端
   → 完成 §8 的验证清单（重点是第 13 项）
```

**为什么这个顺序**：Python 侧是**唯一已经验证过能跑**的部分。先把它作为"基准"，后面任何失败都能立刻定位到是 Java/Vue 侧的问题，而不是"算法本身有问题"。

### 11.4 如果 Java 侧编译失败怎么办

**最快的排查方式**：从最底层往上编，逐个击破。

```bash
# ① 先编模块自己（不编依赖的其他模块）
mvn -pl yudao-module-phm -o compile        # -o 离线，依赖已缓存时可用

# ② 若报"找不到 yudao-xxx"，说明本地仓库没装依赖，改为带上 -am
mvn -pl yudao-module-phm -am compile

# ③ 若报 MapStruct / Lombok 问题，检查 maven-compiler-plugin 的注解处理器配置
#    （yudao 父 pom 已配好；若你的父 pom 未继承，需自行补 annotationProcessorPaths）
```

**按错误类型定位**：

| 编译错误 | 大概率原因 | 做法 |
| --- | --- | --- |
| 找不到 `cn.iocoder.yudao.framework.*` | 模块依赖没起来 | 用 `-am`；确认模块与 `yudao-module-system` 同级 |
| `Non-resolvable parent POM` | `<relativePath>` 不对 | 见 §1.2 |
| MapStruct 生成的 `*ConvertImpl` 缺方法 | `@Mapping` 字段不匹配 | 看 `docs/06` §4.6 的 Convert 约定 |
| `RestClient` 找不到符号 | Spring Boot < 3.2 | 升级到 3.2.x+（`master-jdk17` 分支满足） |
| `jakarta.*` 与 `javax.*` 混用 | 误引了旧版依赖 | 统一用 `jakarta.*`（`docs/06` §1） |
| Lombok 注解不生效（`getXxx()` 找不到） | IDE 未启用注解处理 | IDE 设置里启用 Annotation Processing；Maven 命令行一般正常 |

**`docs/07-迭代路线与待办.md` §5 的技术债登记表**列出了已知风险点（T1~T20），可作为排查索引。

---

## 12. 本篇相关文件索引

| 用途 | 路径 |
| --- | --- |
| 接口契约（三方唯一事实来源） | `docs/05-API契约.md` |
| 包结构 / 类名 / 16 个枚举（禁止改名） | `docs/06-代码规范与包结构.md` |
| 数据库 DDL（14 张表） | `yudao/sql/phm_schema.sql` |
| Maven 模块定义与依赖 | `yudao/yudao-module-phm/pom.xml` |
| 算法服务客户端与降级实现 | `yudao/yudao-module-phm/src/main/java/cn/iocoder/yudao/module/phm/framework/algorithm/` |
| 算法服务配置属性 | `.../framework/algorithm/PhmAlgorithmProperties.java` |
| RUL 模型路由与降级 | `.../service/rul/model/RulModelRegistry.java` |
| 错误码定义（1_050_000_000 段） | `.../enums/ErrorCodeConstants.java` |
| 算法服务 + 演示看板 | `algo/phm/serve.py`、`demo/index.html` |
| 训练评测 CLI | `algo/phm/train.py` |
| Python 全局配置与阈值 | `algo/phm/config.py` |
| 前端健康评分弹窗 | `yudao/web/src/views/phm/health/components/HealthScoreDialog.vue` |
| 前端健康评分 API 与错误码 | `yudao/web/src/api/phm/healthIndex.ts` |
| 迭代路线与 Java 侧缺口清单 | `docs/07-迭代路线与待办.md` |

**网络诊断补充（2026-10-18 实测）**：当前环境**有网**（DNS 正常、`http://82.157.175.77:8083/` 返回 200），
但 **当前受限运行环境无法完成 TLS 握手**（`curl` 报
`schannel: AcquireCredentialsHandle failed: SEC_E_NO_CREDENTIALS`，`Invoke-WebRequest` 报
`基础连接已经关闭`；强制 TLS1.2 亦同），因此 HTTPS 下载（Gitee / Maven Central / PyPI）在 自动化环境不可行。
**用户自己的终端与浏览器可正常联网**。结论：需要 HTTPS 的动作（下载 yudao、`mvn` 拉依赖、`pip install`、下数据集）
必须由用户在本地终端执行；包内脚本已改为「本地 zip 优先 + curl/IWR 双策略 + GitHub 备用源」，
并在失败时打印**浏览器下载路径**作为兜底。

---

## 附录：与 yudao 版本对齐的注意事项（2026-10 实测）

以 `ruoyi-vue-pro v2026.09 (jdk25)` 为例，该版本相对早期版本有三处不同，集成脚本已适配：

| 项 | 早期版本 | v2026.09 | 本项目处理 |
| --- | --- | --- | --- |
| Maven `groupId` | `cn.iocoder.yudao` | **`cn.iocoder.boot`** | `integrate_yudao.ps1` 从目标仓库根 pom **自动探测**并改写模块 pom 与注入依赖 |
| Java 包名 | `cn.iocoder.yudao.*` | **不变**（仍为 `cn.iocoder.yudao.*`） | 源码无需改 |
| JDK / Spring Boot | 17 / 3.x | **25 / 4.1.1** | 需安装 JDK 25；`build_yudao.ps1` 会检测并提示 |
| API 路径前缀 | 控制器写 `ApiConstants.ADMIN_API_PREFIX + ...` | **控制器写纯路径**，框架按 `WebProperties(adminApi.prefix="/admin-api", controller="**.controller.admin.**")` 统一加前缀 | 模块控制器已改为纯路径（`/phm/...`），实际对外路径仍是 `/admin-api/phm/...` |

> 若换用其它 yudao 版本：先看该版本根 pom 的 `groupId` 与 `java.version`，再运行
> `构建yudao模块.cmd <源码目录>`，脚本会自动做 groupId 对齐与 JDK 版本提示。
