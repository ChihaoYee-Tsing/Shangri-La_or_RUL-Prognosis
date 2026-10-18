-- =====================================================================
--  PHM（设备健康度评估与寿命预测）模块建表脚本
--  目标库：MySQL 8.0+，兼容 yudao/ruoyi-vue-pro 规范
--  约定：id 自增主键；deleted 逻辑删除；tenant_id 多租户；
--        creator/create_time/updater/update_time 审计字段
--  执行：mysql -uroot -p yudao < phm_schema.sql
-- =====================================================================
SET NAMES utf8mb4;

-- ---------------------------------------------------------------------
-- 1. 设备台账（可独立使用；若已接入既有设备表，见文末 phm_device_view）
-- ---------------------------------------------------------------------
DROP TABLE IF EXISTS `phm_device`;
CREATE TABLE `phm_device` (
  `id`                  BIGINT       NOT NULL AUTO_INCREMENT COMMENT '主键',
  `device_code`         VARCHAR(64)  NOT NULL COMMENT '设备编码，如 SLA',
  `device_name`         VARCHAR(128) NOT NULL COMMENT '设备名称，如 光固化3D打印机',
  `device_model`        VARCHAR(128) DEFAULT NULL COMMENT '设备型号，如 AsterRay',
  `category`            VARCHAR(64)  DEFAULT NULL COMMENT '设备类别（旋转机械/增材制造/测量仪器/环境设备…）',
  `dept_id`             BIGINT       DEFAULT NULL COMMENT '使用部门ID',
  `dept_name`           VARCHAR(128) DEFAULT NULL COMMENT '使用部门名称（冗余，便于列表展示）',
  `location`            VARCHAR(128) DEFAULT NULL COMMENT '存放/安装位置',
  `lifecycle_stage`     TINYINT      NOT NULL DEFAULT 3 COMMENT '生命周期阶段：1采购 2入库 3使用 4维修 5停用 6报废',
  `status`              TINYINT      NOT NULL DEFAULT 1 COMMENT '设备状态：1正常 2关注 3预警 4故障 5停用',
  `monitor_mode`        VARCHAR(16)  NOT NULL DEFAULT 'LOW_FREQ' COMMENT '监测方式：HIGH_FREQ高频振动 LOW_FREQ低频运行 EVENT仅事件',
  `importance_level`    TINYINT      NOT NULL DEFAULT 3 COMMENT '重要度 1-5，5最高',
  `purchase_date`       DATE         DEFAULT NULL COMMENT '采购日期',
  `commission_date`     DATE         DEFAULT NULL COMMENT '投运日期',
  `design_life_hours`   INT          DEFAULT NULL COMMENT '设计寿命(小时)',
  `accumulated_hours`   INT          NOT NULL DEFAULT 0 COMMENT '累计运行小时',
  `rated_params`        VARCHAR(1024) DEFAULT NULL COMMENT '额定参数 JSON，如 {"power":"3kW","speed":"12000rpm"}',
  `asset_no`            VARCHAR(64)  DEFAULT NULL COMMENT '资产编号',
  `supplier`            VARCHAR(128) DEFAULT NULL COMMENT '供应商',
  `remark`              VARCHAR(500) DEFAULT NULL COMMENT '备注',
  `creator`             VARCHAR(64)  DEFAULT '' COMMENT '创建者',
  `create_time`         DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '创建时间',
  `updater`             VARCHAR(64)  DEFAULT '' COMMENT '更新者',
  `update_time`         DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP COMMENT '更新时间',
  `deleted`             BIT(1)       NOT NULL DEFAULT b'0' COMMENT '是否删除',
  `tenant_id`           BIGINT       NOT NULL DEFAULT 0 COMMENT '租户编号',
  PRIMARY KEY (`id`),
  UNIQUE KEY `uk_phm_device_code` (`device_code`, `tenant_id`, `deleted`),
  KEY `idx_phm_device_status` (`status`),
  KEY `idx_phm_device_category` (`category`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='PHM-设备台账';

-- ---------------------------------------------------------------------
-- 2. 传感器 / 测点
-- ---------------------------------------------------------------------
DROP TABLE IF EXISTS `phm_sensor`;
CREATE TABLE `phm_sensor` (
  `id`            BIGINT      NOT NULL AUTO_INCREMENT COMMENT '主键',
  `device_id`     BIGINT      NOT NULL COMMENT '设备ID',
  `sensor_code`   VARCHAR(64) NOT NULL COMMENT '测点编码，如 SLA-VIB-01',
  `sensor_name`   VARCHAR(128) NOT NULL COMMENT '测点名称',
  `sensor_type`   VARCHAR(32) NOT NULL COMMENT '类型：VIBRATION振动 TEMPERATURE温度 CURRENT电流 SPEED转速 HUMIDITY湿度 SWITCH开关量 POWER功率 LIGHT光强 POSITION位置/位移 PRESSURE压力/力/扭矩 VOLTAGE电压 TIME时间类 VISCOSITY黏度（后 6 类为 v1.1 新增，见 algo/phm/paramspec.py）',
  `metric_key`    VARCHAR(64) NOT NULL COMMENT '指标键，如 rms/kurtosis/temp/current',
  `unit`          VARCHAR(16) DEFAULT NULL COMMENT '单位，如 mm/s、℃、A',
  `sample_rate`   INT         DEFAULT NULL COMMENT '采样率(Hz)，低频设备可为空',
  `position`      VARCHAR(128) DEFAULT NULL COMMENT '安装位置',
  `normal_range`  VARCHAR(64) DEFAULT NULL COMMENT '正常范围 JSON [min,max]',
  `enabled`       BIT(1)      NOT NULL DEFAULT b'1' COMMENT '是否启用',
  `creator`       VARCHAR(64) DEFAULT '',
  `create_time`   DATETIME    NOT NULL DEFAULT CURRENT_TIMESTAMP,
  `updater`       VARCHAR(64) DEFAULT '',
  `update_time`   DATETIME    NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  `deleted`       BIT(1)      NOT NULL DEFAULT b'0',
  `tenant_id`     BIGINT      NOT NULL DEFAULT 0,
  PRIMARY KEY (`id`),
  UNIQUE KEY `uk_phm_sensor_code` (`sensor_code`, `tenant_id`, `deleted`),
  KEY `idx_phm_sensor_device` (`device_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='PHM-传感器测点';

-- ---------------------------------------------------------------------
-- 3. 时序测量数据（窄表：metric_key + ts）
--    高频场景建议按 phm_measurement_YYYYMM 分区或落 TDengine/InfluxDB，
--    本表保留最近 N 个月的明细，历史聚合到 phm_measurement_daily
-- ---------------------------------------------------------------------
DROP TABLE IF EXISTS `phm_measurement`;
CREATE TABLE `phm_measurement` (
  `id`          BIGINT       NOT NULL AUTO_INCREMENT COMMENT '主键',
  `device_id`   BIGINT       NOT NULL COMMENT '设备ID',
  `sensor_id`   BIGINT       DEFAULT NULL COMMENT '测点ID',
  `metric_key`  VARCHAR(64)  NOT NULL COMMENT '指标键',
  `ts`          DATETIME     NOT NULL COMMENT '采样时间',
  `value`       DOUBLE       NOT NULL COMMENT '测量值',
  `quality`     TINYINT      NOT NULL DEFAULT 1 COMMENT '质量：1有效 0无效 2可疑',
  -- 审计列：MyBatis-Plus 的 BaseDO 会在插入/查询时带上这些列，
  -- 缺失会导致运行期 `Unknown column 'creator'`（本项目交叉审查中发现并修正）
  `creator`     VARCHAR(64)  DEFAULT '' COMMENT '创建者',
  `create_time` DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '创建时间',
  `updater`     VARCHAR(64)  DEFAULT '' COMMENT '更新者',
  `update_time` DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP COMMENT '更新时间',
  `deleted`     BIT(1)       NOT NULL DEFAULT b'0' COMMENT '是否删除',
  `tenant_id`   BIGINT       NOT NULL DEFAULT 0,
  PRIMARY KEY (`id`),
  KEY `idx_phm_meas_device_ts` (`device_id`, `ts`),
  KEY `idx_phm_meas_metric_ts` (`metric_key`, `ts`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='PHM-时序测量数据';

DROP TABLE IF EXISTS `phm_measurement_daily`;
CREATE TABLE `phm_measurement_daily` (
  `id`          BIGINT      NOT NULL AUTO_INCREMENT,
  `device_id`   BIGINT      NOT NULL COMMENT '设备ID',
  `metric_key`  VARCHAR(64) NOT NULL COMMENT '指标键',
  `stat_date`   DATE        NOT NULL COMMENT '统计日期',
  `val_avg`     DOUBLE      DEFAULT NULL COMMENT '均值',
  `val_max`     DOUBLE      DEFAULT NULL COMMENT '最大值',
  `val_min`     DOUBLE      DEFAULT NULL COMMENT '最小值',
  `val_std`     DOUBLE      DEFAULT NULL COMMENT '标准差',
  `val_p95`     DOUBLE      DEFAULT NULL COMMENT '95分位',
  `sample_count` INT        NOT NULL DEFAULT 0 COMMENT '样本数',
  `creator`     VARCHAR(64) DEFAULT '' COMMENT '创建者',
  `create_time` DATETIME    NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '创建时间',
  `updater`     VARCHAR(64) DEFAULT '' COMMENT '更新者',
  `update_time` DATETIME    NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP COMMENT '更新时间',
  `deleted`     BIT(1)      NOT NULL DEFAULT b'0' COMMENT '是否删除',
  `tenant_id`   BIGINT      NOT NULL DEFAULT 0,
  PRIMARY KEY (`id`),
  UNIQUE KEY `uk_phm_daily` (`device_id`, `metric_key`, `stat_date`, `tenant_id`),
  KEY `idx_phm_daily_date` (`stat_date`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='PHM-测量数据日聚合';

-- ---------------------------------------------------------------------
-- 4. 运行记录（低频设备主要数据源）
-- ---------------------------------------------------------------------
DROP TABLE IF EXISTS `phm_run_log`;
CREATE TABLE `phm_run_log` (
  `id`            BIGINT   NOT NULL AUTO_INCREMENT,
  `device_id`     BIGINT   NOT NULL COMMENT '设备ID',
  `run_date`      DATE     NOT NULL COMMENT '运行日期',
  `run_hours`     DOUBLE   NOT NULL DEFAULT 0 COMMENT '当日运行小时',
  `start_count`   INT      NOT NULL DEFAULT 0 COMMENT '当日启停次数',
  `load_ratio`    DOUBLE   DEFAULT NULL COMMENT '平均负载率 0-1',
  `env_temp`      DOUBLE   DEFAULT NULL COMMENT '环境温度℃',
  `env_humidity`  DOUBLE   DEFAULT NULL COMMENT '环境湿度%',
  `power_kwh`     DOUBLE   DEFAULT NULL COMMENT '当日耗电',
  `output_count`  INT      DEFAULT NULL COMMENT '当日产出（打印件数/测试次数等）',
  `abnormal_flag` TINYINT  NOT NULL DEFAULT 0 COMMENT '是否异常日',
  `remark`        VARCHAR(255) DEFAULT NULL,
  `creator`       VARCHAR(64) DEFAULT '',
  `create_time`   DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  `updater`       VARCHAR(64) DEFAULT '',
  `update_time`   DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  `deleted`       BIT(1)   NOT NULL DEFAULT b'0',
  `tenant_id`     BIGINT   NOT NULL DEFAULT 0,
  PRIMARY KEY (`id`),
  UNIQUE KEY `uk_phm_runlog` (`device_id`, `run_date`, `tenant_id`, `deleted`),
  KEY `idx_phm_runlog_date` (`run_date`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='PHM-设备运行记录(日)';

-- ---------------------------------------------------------------------
-- 5. 维保记录（TPM/点检定修，低频健康度的重要输入）
-- ---------------------------------------------------------------------
DROP TABLE IF EXISTS `phm_maintenance_record`;
CREATE TABLE `phm_maintenance_record` (
  `id`              BIGINT      NOT NULL AUTO_INCREMENT,
  `device_id`       BIGINT      NOT NULL COMMENT '设备ID',
  `maint_no`        VARCHAR(64) DEFAULT NULL COMMENT '维保单号',
  `maint_type`      VARCHAR(32) NOT NULL COMMENT '类型：INSPECT点检 MAINTAIN保养 REPAIR维修 REPLACE更换 CALIBRATE校准',
  `plan_flag`       TINYINT     NOT NULL DEFAULT 0 COMMENT '是否计划内 1是 0否',
  `start_time`      DATETIME    NOT NULL COMMENT '开始时间',
  `end_time`        DATETIME    DEFAULT NULL COMMENT '结束时间',
  `downtime_hours`  DOUBLE      DEFAULT NULL COMMENT '停机小时',
  `cost`            DECIMAL(12,2) DEFAULT NULL COMMENT '费用',
  `content`         VARCHAR(1000) DEFAULT NULL COMMENT '维保内容',
  `parts_replaced`  VARCHAR(500) DEFAULT NULL COMMENT '更换备件',
  `fault_id`        BIGINT      DEFAULT NULL COMMENT '关联故障ID',
  `executor`        VARCHAR(64) DEFAULT NULL COMMENT '执行人',
  `result`          VARCHAR(32) DEFAULT NULL COMMENT '结果：OK合格 NG不合格',
  `source`          VARCHAR(16) NOT NULL DEFAULT 'MANUAL' COMMENT '来源：MANUAL手工 WORK_ORDER工单 IOT自动',
  `creator`         VARCHAR(64) DEFAULT '',
  `create_time`     DATETIME    NOT NULL DEFAULT CURRENT_TIMESTAMP,
  `updater`         VARCHAR(64) DEFAULT '',
  `update_time`     DATETIME    NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  `deleted`         BIT(1)      NOT NULL DEFAULT b'0',
  `tenant_id`       BIGINT      NOT NULL DEFAULT 0,
  PRIMARY KEY (`id`),
  KEY `idx_phm_maint_device` (`device_id`, `start_time`),
  KEY `idx_phm_maint_type` (`maint_type`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='PHM-维保记录';

-- ---------------------------------------------------------------------
-- 6. 故障历史
-- ---------------------------------------------------------------------
DROP TABLE IF EXISTS `phm_fault_record`;
CREATE TABLE `phm_fault_record` (
  `id`              BIGINT      NOT NULL AUTO_INCREMENT,
  `device_id`       BIGINT      NOT NULL COMMENT '设备ID',
  `fault_code`      VARCHAR(64) DEFAULT NULL COMMENT '故障码',
  `fault_name`      VARCHAR(128) NOT NULL COMMENT '故障名称',
  `fault_level`     TINYINT     NOT NULL DEFAULT 2 COMMENT '故障等级 1轻微 2一般 3严重 4致命',
  `fault_mode`      VARCHAR(64) DEFAULT NULL COMMENT '故障模式（FMEA：磨损/松动/过热/堵塞…）',
  `occur_time`      DATETIME    NOT NULL COMMENT '发生时间',
  `recover_time`    DATETIME    DEFAULT NULL COMMENT '恢复时间',
  `downtime_hours`  DOUBLE      DEFAULT NULL COMMENT '停机小时',
  `cause`           VARCHAR(500) DEFAULT NULL COMMENT '原因',
  `solution`        VARCHAR(500) DEFAULT NULL COMMENT '处理措施',
  `creator`         VARCHAR(64) DEFAULT '',
  `create_time`     DATETIME    NOT NULL DEFAULT CURRENT_TIMESTAMP,
  `updater`         VARCHAR(64) DEFAULT '',
  `update_time`     DATETIME    NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  `deleted`         BIT(1)      NOT NULL DEFAULT b'0',
  `tenant_id`       BIGINT      NOT NULL DEFAULT 0,
  PRIMARY KEY (`id`),
  KEY `idx_phm_fault_device` (`device_id`, `occur_time`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='PHM-故障历史';

-- ---------------------------------------------------------------------
-- 7. 健康评分规则（权重与分级阈值可配置，避免硬编码）
-- ---------------------------------------------------------------------
DROP TABLE IF EXISTS `phm_rule`;
CREATE TABLE `phm_rule` (
  `id`            BIGINT      NOT NULL AUTO_INCREMENT,
  `rule_code`     VARCHAR(64) NOT NULL COMMENT '规则编码',
  `rule_name`     VARCHAR(128) NOT NULL COMMENT '规则名称',
  `category`      VARCHAR(64) DEFAULT NULL COMMENT '适用设备类别，NULL为通用',
  `method`        VARCHAR(32) NOT NULL DEFAULT 'COMBINED_WEIGHT' COMMENT 'ENTROPY|AHP|COMBINED_WEIGHT|MAHALANOBIS|PCA_FUSION|FUZZY',
  `dim_weights`   VARCHAR(1024) NOT NULL COMMENT '维度权重 JSON {"run":0.3,"maint":0.25,"fault":0.25,"env":0.1,"perf":0.1}',
  `ahp_matrix`    VARCHAR(2048) DEFAULT NULL COMMENT 'AHP 判断矩阵 JSON（可选）',
  `level_thresholds` VARCHAR(512) NOT NULL DEFAULT '{"1":[90,100],"2":[75,90],"3":[60,75],"4":[40,60],"5":[0,40]}' COMMENT '健康等级阈值 JSON',
  `metric_bounds` VARCHAR(2048) DEFAULT NULL COMMENT '指标归一化上下限 JSON',
  `window_days`   INT         NOT NULL DEFAULT 180 COMMENT '评估窗口(天)',
  `rul_threshold` DOUBLE      NOT NULL DEFAULT 60 COMMENT 'RUL 失效阈值（HI 低于该值视为失效，用于 FHT）',
  `enabled`       BIT(1)      NOT NULL DEFAULT b'1',
  `creator`       VARCHAR(64) DEFAULT '',
  `create_time`   DATETIME    NOT NULL DEFAULT CURRENT_TIMESTAMP,
  `updater`       VARCHAR(64) DEFAULT '',
  `update_time`   DATETIME    NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  `deleted`       BIT(1)      NOT NULL DEFAULT b'0',
  `tenant_id`     BIGINT      NOT NULL DEFAULT 0,
  PRIMARY KEY (`id`),
  UNIQUE KEY `uk_phm_rule_code` (`rule_code`, `tenant_id`, `deleted`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='PHM-健康评分规则';

-- ---------------------------------------------------------------------
-- 8. 健康指数结果
-- ---------------------------------------------------------------------
DROP TABLE IF EXISTS `phm_health_index`;
CREATE TABLE `phm_health_index` (
  `id`               BIGINT      NOT NULL AUTO_INCREMENT,
  `device_id`        BIGINT      NOT NULL COMMENT '设备ID',
  `calc_time`        DATETIME    NOT NULL COMMENT '计算时间',
  `window_start`     DATETIME    DEFAULT NULL COMMENT '数据窗口起',
  `window_end`       DATETIME    DEFAULT NULL COMMENT '数据窗口止',
  `hi_score`         DOUBLE      NOT NULL COMMENT '健康指数 0-100',
  `health_level`     TINYINT     NOT NULL COMMENT '1优 2良 3中 4差 5故障',
  `degradation_stage` VARCHAR(16) NOT NULL DEFAULT 'NORMAL' COMMENT 'NORMAL|DEGRADING|CRITICAL',
  `method`           VARCHAR(32) NOT NULL DEFAULT 'COMBINED_WEIGHT' COMMENT '评估方法',
  `sub_scores`       VARCHAR(2048) DEFAULT NULL COMMENT '维度得分 JSON',
  `top_factors`      VARCHAR(1024) DEFAULT NULL COMMENT '主要扣分项 JSON',
  `feature_snapshot` VARCHAR(2048) DEFAULT NULL COMMENT '特征快照 JSON',
  `monotonicity`     DOUBLE      DEFAULT NULL COMMENT '退化特征单调性指标',
  `trendability`     DOUBLE      DEFAULT NULL COMMENT '趋势性指标',
  `robustness`       DOUBLE      DEFAULT NULL COMMENT '鲁棒性指标',
  `model_version`    VARCHAR(64) DEFAULT NULL COMMENT '模型/规则版本',
  `creator`          VARCHAR(64) DEFAULT '',
  `create_time`      DATETIME    NOT NULL DEFAULT CURRENT_TIMESTAMP,
  `updater`          VARCHAR(64) DEFAULT '',
  `update_time`      DATETIME    NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  `deleted`          BIT(1)      NOT NULL DEFAULT b'0',
  `tenant_id`        BIGINT      NOT NULL DEFAULT 0,
  PRIMARY KEY (`id`),
  KEY `idx_phm_hi_device_time` (`device_id`, `calc_time`),
  KEY `idx_phm_hi_level` (`health_level`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='PHM-健康指数结果';

-- ---------------------------------------------------------------------
-- 9. 剩余寿命预测结果
-- ---------------------------------------------------------------------
DROP TABLE IF EXISTS `phm_rul_prediction`;
CREATE TABLE `phm_rul_prediction` (
  `id`                 BIGINT      NOT NULL AUTO_INCREMENT,
  `device_id`          BIGINT      NOT NULL COMMENT '设备ID',
  `calc_time`          DATETIME    NOT NULL COMMENT '计算时间',
  `rul_value`          DOUBLE      NOT NULL COMMENT '剩余寿命点估计',
  `rul_unit`           VARCHAR(16) NOT NULL DEFAULT 'DAY' COMMENT 'DAY|HOUR|CYCLE',
  `rul_lower`          DOUBLE      DEFAULT NULL COMMENT '置信下界',
  `rul_upper`          DOUBLE      DEFAULT NULL COMMENT '置信上界',
  `confidence`         DOUBLE      DEFAULT NULL COMMENT '置信水平，如0.9',
  `health_index`       DOUBLE      DEFAULT NULL COMMENT '当前健康指数',
  `failure_threshold`  DOUBLE      DEFAULT NULL COMMENT '失效阈值',
  `degradation_model`  VARCHAR(32) NOT NULL COMMENT 'WIENER|WIENER_NONLINEAR|GAMMA|IG|PF|CNN_LSTM|SIMILARITY|WEIBULL',
  `model_code`         VARCHAR(64) DEFAULT NULL COMMENT '模型编码',
  `model_version`      VARCHAR(32) DEFAULT NULL COMMENT '模型版本',
  `warning_level`      TINYINT     NOT NULL DEFAULT 1 COMMENT '1正常 2关注 3预警 4紧急',
  `params_json`        VARCHAR(1024) DEFAULT NULL COMMENT '模型参数 JSON',
  `metrics_json`       VARCHAR(1024) DEFAULT NULL COMMENT '精度指标 JSON',
  `percentiles`        VARCHAR(512) DEFAULT NULL COMMENT 'RUL分位数 JSON {"p05":..,"p50":..,"p95":..}',
  `curve_json`         TEXT        DEFAULT NULL COMMENT '退化轨迹与预测区间 JSON（供前端画图）',
  `suggestion`         VARCHAR(500) DEFAULT NULL COMMENT '维护建议',
  `creator`            VARCHAR(64) DEFAULT '',
  `create_time`        DATETIME    NOT NULL DEFAULT CURRENT_TIMESTAMP,
  `updater`            VARCHAR(64) DEFAULT '',
  `update_time`        DATETIME    NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  `deleted`            BIT(1)      NOT NULL DEFAULT b'0',
  `tenant_id`          BIGINT      NOT NULL DEFAULT 0,
  PRIMARY KEY (`id`),
  KEY `idx_phm_rul_device_time` (`device_id`, `calc_time`),
  KEY `idx_phm_rul_warning` (`warning_level`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='PHM-剩余寿命预测结果';

-- ---------------------------------------------------------------------
-- 10. 模型注册表
-- ---------------------------------------------------------------------
DROP TABLE IF EXISTS `phm_model`;
CREATE TABLE `phm_model` (
  `id`               BIGINT      NOT NULL AUTO_INCREMENT,
  `model_code`       VARCHAR(64) NOT NULL COMMENT '模型编码',
  `model_name`       VARCHAR(128) NOT NULL COMMENT '模型名称',
  `algorithm_type`   VARCHAR(32) NOT NULL COMMENT 'WIENER|WIENER_NONLINEAR|GAMMA|IG|PF|CNN|LSTM|CNN_LSTM|TRANSFORMER|SIMILARITY|WEIBULL',
  `task_type`        VARCHAR(16) NOT NULL DEFAULT 'RUL' COMMENT 'HI|RUL|BOTH',
  `device_category`  VARCHAR(64) DEFAULT NULL COMMENT '适用设备类别',
  `dataset_code`     VARCHAR(64) DEFAULT NULL COMMENT '训练数据集编码',
  `version`          VARCHAR(32) NOT NULL DEFAULT 'v1',
  `status`           TINYINT     NOT NULL DEFAULT 1 COMMENT '1待训练 2训练中 3已训练 4已发布 5已下线 6训练失败',
  `params_json`      VARCHAR(2048) DEFAULT NULL COMMENT '超参数 JSON',
  `metrics_json`     VARCHAR(1024) DEFAULT NULL COMMENT '指标 JSON {rmse,mae,score,picp}',
  `artifact_path`    VARCHAR(255) DEFAULT NULL COMMENT '模型产物路径',
  `remark`           VARCHAR(500) DEFAULT NULL,
  `train_start_time` DATETIME    DEFAULT NULL,
  `train_end_time`   DATETIME    DEFAULT NULL,
  `published_time`   DATETIME    DEFAULT NULL,
  `creator`          VARCHAR(64) DEFAULT '',
  `create_time`      DATETIME    NOT NULL DEFAULT CURRENT_TIMESTAMP,
  `updater`          VARCHAR(64) DEFAULT '',
  `update_time`      DATETIME    NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  `deleted`          BIT(1)      NOT NULL DEFAULT b'0',
  `tenant_id`        BIGINT      NOT NULL DEFAULT 0,
  PRIMARY KEY (`id`),
  UNIQUE KEY `uk_phm_model_code` (`model_code`, `version`, `tenant_id`, `deleted`),
  KEY `idx_phm_model_status` (`status`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='PHM-模型注册';

-- ---------------------------------------------------------------------
-- 11. 训练任务（异步训练进度）
-- ---------------------------------------------------------------------
DROP TABLE IF EXISTS `phm_train_task`;
CREATE TABLE `phm_train_task` (
  `id`            BIGINT      NOT NULL AUTO_INCREMENT,
  `task_id`       VARCHAR(64) NOT NULL COMMENT '任务ID（算法服务生成）',
  `model_code`    VARCHAR(64) DEFAULT NULL COMMENT '模型编码',
  `dataset_code`  VARCHAR(64) DEFAULT NULL COMMENT '数据集编码',
  `algorithm_type` VARCHAR(32) DEFAULT NULL,
  `params_json`   VARCHAR(2048) DEFAULT NULL,
  `status`        TINYINT     NOT NULL DEFAULT 1 COMMENT '1排队 2运行中 3成功 4失败',
  `progress`      INT         NOT NULL DEFAULT 0 COMMENT '进度 0-100',
  `metrics_json`  VARCHAR(1024) DEFAULT NULL,
  `log_text`      TEXT        DEFAULT NULL,
  `start_time`    DATETIME    DEFAULT NULL,
  `end_time`      DATETIME    DEFAULT NULL,
  `creator`       VARCHAR(64) DEFAULT '',
  `create_time`   DATETIME    NOT NULL DEFAULT CURRENT_TIMESTAMP,
  `updater`       VARCHAR(64) DEFAULT '',
  `update_time`   DATETIME    NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  `deleted`       BIT(1)      NOT NULL DEFAULT b'0',
  `tenant_id`     BIGINT      NOT NULL DEFAULT 0,
  PRIMARY KEY (`id`),
  UNIQUE KEY `uk_phm_task_id` (`task_id`, `tenant_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='PHM-模型训练任务';

-- ---------------------------------------------------------------------
-- 12. 数据集登记
-- ---------------------------------------------------------------------
DROP TABLE IF EXISTS `phm_dataset`;
CREATE TABLE `phm_dataset` (
  `id`             BIGINT      NOT NULL AUTO_INCREMENT,
  `dataset_code`   VARCHAR(64) NOT NULL COMMENT '如 C-MAPSS-FD001 / PRONOSTIA / XJTU-SY / LAB-LOWFREQ',
  `dataset_name`   VARCHAR(128) NOT NULL,
  `source`         VARCHAR(32) NOT NULL COMMENT 'NASA|FEMTO|XJTU|FIELD|SYNTHETIC',
  `device_category` VARCHAR(64) DEFAULT NULL,
  `unit`           VARCHAR(16) DEFAULT NULL COMMENT 'CYCLE|HOUR|DAY',
  `channel_count`  INT         DEFAULT NULL,
  `unit_count`     INT         DEFAULT NULL,
  `storage_path`   VARCHAR(255) DEFAULT NULL,
  `download_url`   VARCHAR(255) DEFAULT NULL,
  `description`    VARCHAR(1000) DEFAULT NULL,
  `creator`        VARCHAR(64) DEFAULT '',
  `create_time`    DATETIME    NOT NULL DEFAULT CURRENT_TIMESTAMP,
  `updater`        VARCHAR(64) DEFAULT '',
  `update_time`    DATETIME    NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  `deleted`        BIT(1)      NOT NULL DEFAULT b'0',
  `tenant_id`      BIGINT      NOT NULL DEFAULT 0,
  PRIMARY KEY (`id`),
  UNIQUE KEY `uk_phm_dataset_code` (`dataset_code`, `tenant_id`, `deleted`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='PHM-数据集登记';

-- ---------------------------------------------------------------------
-- 13. 健康告警
-- ---------------------------------------------------------------------
DROP TABLE IF EXISTS `phm_alarm`;
CREATE TABLE `phm_alarm` (
  `id`            BIGINT      NOT NULL AUTO_INCREMENT,
  `device_id`     BIGINT      NOT NULL COMMENT '设备ID',
  `alarm_type`    VARCHAR(32) NOT NULL COMMENT 'HI_DROP|HI_LOW|RUL_SHORT|TREND_ABNORMAL|DATA_MISSING|FAULT_PREDICTED',
  `level`         TINYINT     NOT NULL DEFAULT 2 COMMENT '1提示 2一般 3严重 4紧急',
  `message`       VARCHAR(500) NOT NULL COMMENT '告警内容',
  `trigger_time`  DATETIME    NOT NULL COMMENT '触发时间',
  `metric_value`  DOUBLE      DEFAULT NULL COMMENT '触发值',
  `threshold`     DOUBLE      DEFAULT NULL COMMENT '阈值',
  `status`        TINYINT     NOT NULL DEFAULT 0 COMMENT '0未处理 1已处理 2已忽略',
  `handle_by`     BIGINT      DEFAULT NULL COMMENT '处理人ID',
  `handle_time`   DATETIME    DEFAULT NULL,
  `handle_remark` VARCHAR(500) DEFAULT NULL,
  `creator`       VARCHAR(64) DEFAULT '',
  `create_time`   DATETIME    NOT NULL DEFAULT CURRENT_TIMESTAMP,
  `updater`       VARCHAR(64) DEFAULT '',
  `update_time`   DATETIME    NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  `deleted`       BIT(1)      NOT NULL DEFAULT b'0',
  `tenant_id`     BIGINT      NOT NULL DEFAULT 0,
  PRIMARY KEY (`id`),
  KEY `idx_phm_alarm_device` (`device_id`, `trigger_time`),
  KEY `idx_phm_alarm_status` (`status`, `level`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='PHM-健康告警';

-- ---------------------------------------------------------------------
-- 14. 可选视图：复用既有设备表（若中控系统已有 device/equipment 表）
--     仅当不使用 phm_device 时启用；列名需按实际表调整。
-- ---------------------------------------------------------------------
-- CREATE OR REPLACE VIEW `phm_device_view` AS
-- SELECT d.id, d.code AS device_code, d.name AS device_name, d.model AS device_model,
--        d.category, d.dept_id, d.status, d.purchase_date, d.remark
-- FROM `device` d WHERE d.deleted = 0;
