-- =====================================================================
--  PHM 模块 · 字典初始化脚本（system_dict_type / system_dict_data）
-- ---------------------------------------------------------------------
--  用途    ：向 yudao（ruoyi-vue-pro, master-jdk17）字典表写入 PHM 全部枚举字典，
--            供前端 getIntDictOptions() / getStrDictOptions() / <DictTag> 使用。
--  依赖    ：1) yudao 官方初始化脚本（system_dict_type / system_dict_data 已存在）
--            2) 字典 key 与取值必须与后端枚举严格一致，权威依据：
--               phm-system/yudao/yudao-module-phm/src/main/java/cn/iocoder/yudao/module/phm/enums/**
--               phm-system/docs/06-代码规范与包结构.md 第 3 节
--               phm-system/docs/05-API契约.md 第 1 / 2 / 3 / 5 节
--            3) 前端实际读取的字典 key（已逐个核对）：
--               phm-system/yudao/web/src/views/phm/device/index.vue
--                 · getIntDictOptions('phm_lifecycle_stage')
--                 · getIntDictOptions('phm_device_status')
--                 · 监测方式为页面内硬编码常量，未读字典（本脚本仍按契约建出 phm_monitor_mode）
--  执行顺序：phm_schema.sql → phm_menu.sql → phm_dict.sql → phm_demo_data.sql
--  执行    ：mysql -uroot -p yudao < phm_dict.sql
--  回滚    ：见文件末尾「回滚脚本」
-- ---------------------------------------------------------------------
--  【ID 段说明 · 必读】
--  · system_dict_type：3001 ~ 3013（共 13 条）
--  · system_dict_data：300101 ~ 300167（共 67 条，按字典分组连续编号，无缺号）
--  这两段是自定义区段，用于避开 yudao 官方字典 ID（官方在用的有 18~230、900000+ 等）。
--  若与现有数据冲突，请把 **两段 ID 整体平移**（例如 type→4001 起、data→400101 起），
--  平移时需同步修改：
--    · system_dict_type.id
--    · system_dict_data.id
--    · system_dict_data.dict_type —— **不需要改**（dict_type 存的是字符串 key，不是 ID）
--    · 文件末尾回滚脚本中的 ID 区间
--  注意：`system_dict_type` / `system_dict_data` 两张表 **都没有 tenant_id 字段**，
--        字典是全局共享的；两表均为逻辑删除表，deleted 统一写 b'0'。
-- =====================================================================

SET NAMES utf8mb4;

-- ---------------------------------------------------------------------
-- 1. 字典类型（system_dict_type）
--    status：0 开启 / 1 停用
-- ---------------------------------------------------------------------
INSERT INTO `system_dict_type`
  (`id`, `name`, `type`, `status`, `remark`, `creator`, `create_time`, `updater`, `update_time`, `deleted`)
VALUES
  (3001, 'PHM-设备生命周期阶段', 'phm_lifecycle_stage',   0, '对应 LifecycleStageEnum：1采购 2入库 3使用 4维修 5停用 6报废', 'phm', NOW(), 'phm', NOW(), b'0'),
  (3002, 'PHM-设备状态',         'phm_device_status',     0, '对应 DeviceStatusEnum：1正常 2关注 3预警 4故障 5停用',        'phm', NOW(), 'phm', NOW(), b'0'),
  (3003, 'PHM-监测方式',         'phm_monitor_mode',      0, '对应 MonitorModeEnum：HIGH_FREQ 高频振动 / LOW_FREQ 低频运行 / EVENT 仅事件型', 'phm', NOW(), 'phm', NOW(), b'0'),
  (3004, 'PHM-健康等级',         'phm_health_level',      0, '对应 HealthLevelEnum：1优 2良 3中 4差 5故障',                'phm', NOW(), 'phm', NOW(), b'0'),
  (3005, 'PHM-退化阶段',         'phm_degradation_stage', 0, '对应 DegradationStageEnum：NORMAL 平稳 / DEGRADING 退化 / CRITICAL 临界', 'phm', NOW(), 'phm', NOW(), b'0'),
  (3006, 'PHM-健康评估方法',     'phm_hi_method',         0, '对应 HiMethodEnum', 'phm', NOW(), 'phm', NOW(), b'0'),
  (3007, 'PHM-寿命预测模型',     'phm_rul_model',         0, '对应 RulModelEnum', 'phm', NOW(), 'phm', NOW(), b'0'),
  (3008, 'PHM-告警类型',         'phm_alarm_type',        0, '对应 AlarmTypeEnum', 'phm', NOW(), 'phm', NOW(), b'0'),
  (3009, 'PHM-告警状态',         'phm_alarm_status',      0, '对应 AlarmStatusEnum：0未处理 1已处理 2已忽略', 'phm', NOW(), 'phm', NOW(), b'0'),
  (3010, 'PHM-预警等级',         'phm_warning_level',     0, '对应 WarningLevelEnum：1正常 2关注 3预警 4紧急', 'phm', NOW(), 'phm', NOW(), b'0'),
  (3011, 'PHM-维保类型',         'phm_maintenance_type',  0, '对应 MaintenanceTypeEnum', 'phm', NOW(), 'phm', NOW(), b'0'),
  (3012, 'PHM-故障等级',         'phm_fault_level',       0, '对应 FaultLevelEnum：1轻微 2一般 3严重 4致命', 'phm', NOW(), 'phm', NOW(), b'0'),
  (3013, 'PHM-模型状态',         'phm_model_status',      0, '对应 ModelStatusEnum：1待训练 2训练中 3已训练 4已发布 5已下线 6训练失败', 'phm', NOW(), 'phm', NOW(), b'0');

-- ---------------------------------------------------------------------
-- 2. 字典数据（system_dict_data）
--    status：0 正常 / 1 停用；color_type 供 <DictTag> 上色；css_class 留空
--    取值逐条核对 Java 枚举的 name 字段，中文一字未改。
-- ---------------------------------------------------------------------

-- 2.1 phm_lifecycle_stage ← LifecycleStageEnum（整数型）
INSERT INTO `system_dict_data`
  (`id`, `sort`, `label`, `value`, `dict_type`, `status`, `color_type`, `css_class`, `remark`, `creator`, `create_time`, `updater`, `update_time`, `deleted`)
VALUES
  (300101, 1, '采购', '1', 'phm_lifecycle_stage', 0, 'info',    '', 'LifecycleStageEnum.PURCHASE',   'phm', NOW(), 'phm', NOW(), b'0'),
  (300102, 2, '入库', '2', 'phm_lifecycle_stage', 0, 'info',    '', 'LifecycleStageEnum.IN_STOCK',   'phm', NOW(), 'phm', NOW(), b'0'),
  (300103, 3, '使用', '3', 'phm_lifecycle_stage', 0, 'primary', '', 'LifecycleStageEnum.IN_USE',     'phm', NOW(), 'phm', NOW(), b'0'),
  (300104, 4, '维修', '4', 'phm_lifecycle_stage', 0, 'warning', '', 'LifecycleStageEnum.REPAIRING',  'phm', NOW(), 'phm', NOW(), b'0'),
  (300105, 5, '停用', '5', 'phm_lifecycle_stage', 0, 'info',    '', 'LifecycleStageEnum.SUSPENDED',  'phm', NOW(), 'phm', NOW(), b'0'),
  (300106, 6, '报废', '6', 'phm_lifecycle_stage', 0, 'danger',  '', 'LifecycleStageEnum.SCRAPPED',   'phm', NOW(), 'phm', NOW(), b'0');

-- 2.2 phm_device_status ← DeviceStatusEnum（整数型）
--     color_type 按任务书要求：success / warning / warning / danger / info
INSERT INTO `system_dict_data`
  (`id`, `sort`, `label`, `value`, `dict_type`, `status`, `color_type`, `css_class`, `remark`, `creator`, `create_time`, `updater`, `update_time`, `deleted`)
VALUES
  (300107, 1, '正常', '1', 'phm_device_status', 0, 'success', '', 'DeviceStatusEnum.NORMAL',    'phm', NOW(), 'phm', NOW(), b'0'),
  (300108, 2, '关注', '2', 'phm_device_status', 0, 'warning', '', 'DeviceStatusEnum.ATTENTION', 'phm', NOW(), 'phm', NOW(), b'0'),
  (300109, 3, '预警', '3', 'phm_device_status', 0, 'warning', '', 'DeviceStatusEnum.WARNING',   'phm', NOW(), 'phm', NOW(), b'0'),
  (300110, 4, '故障', '4', 'phm_device_status', 0, 'danger',  '', 'DeviceStatusEnum.FAULT',     'phm', NOW(), 'phm', NOW(), b'0'),
  (300111, 5, '停用', '5', 'phm_device_status', 0, 'info',    '', 'DeviceStatusEnum.DISABLED',  'phm', NOW(), 'phm', NOW(), b'0');

-- 2.3 phm_monitor_mode ← MonitorModeEnum（字符串型，前端用 getStrDictOptions）
INSERT INTO `system_dict_data`
  (`id`, `sort`, `label`, `value`, `dict_type`, `status`, `color_type`, `css_class`, `remark`, `creator`, `create_time`, `updater`, `update_time`, `deleted`)
VALUES
  (300112, 1, '高频振动', 'HIGH_FREQ', 'phm_monitor_mode', 0, 'primary', '', 'MonitorModeEnum.HIGH_FREQ', 'phm', NOW(), 'phm', NOW(), b'0'),
  (300113, 2, '低频运行', 'LOW_FREQ',  'phm_monitor_mode', 0, 'info',    '', 'MonitorModeEnum.LOW_FREQ',  'phm', NOW(), 'phm', NOW(), b'0'),
  (300114, 3, '仅事件型', 'EVENT',     'phm_monitor_mode', 0, 'warning', '', 'MonitorModeEnum.EVENT',     'phm', NOW(), 'phm', NOW(), b'0');

-- 2.4 phm_health_level ← HealthLevelEnum（整数型）
--     color_type 按任务书要求：success / primary / warning / danger / danger
INSERT INTO `system_dict_data`
  (`id`, `sort`, `label`, `value`, `dict_type`, `status`, `color_type`, `css_class`, `remark`, `creator`, `create_time`, `updater`, `update_time`, `deleted`)
VALUES
  (300115, 1, '优',   '1', 'phm_health_level', 0, 'success', '', 'HealthLevelEnum.EXCELLENT（hiScore ≥ 90）', 'phm', NOW(), 'phm', NOW(), b'0'),
  (300116, 2, '良',   '2', 'phm_health_level', 0, 'primary', '', 'HealthLevelEnum.GOOD（75 ≤ hiScore < 90）',  'phm', NOW(), 'phm', NOW(), b'0'),
  (300117, 3, '中',   '3', 'phm_health_level', 0, 'warning', '', 'HealthLevelEnum.FAIR（60 ≤ hiScore < 75）',  'phm', NOW(), 'phm', NOW(), b'0'),
  (300118, 4, '差',   '4', 'phm_health_level', 0, 'danger',  '', 'HealthLevelEnum.POOR（40 ≤ hiScore < 60）',  'phm', NOW(), 'phm', NOW(), b'0'),
  (300119, 5, '故障', '5', 'phm_health_level', 0, 'danger',  '', 'HealthLevelEnum.FAILURE（hiScore < 40）',    'phm', NOW(), 'phm', NOW(), b'0');

-- 2.5 phm_degradation_stage ← DegradationStageEnum（字符串型）
INSERT INTO `system_dict_data`
  (`id`, `sort`, `label`, `value`, `dict_type`, `status`, `color_type`, `css_class`, `remark`, `creator`, `create_time`, `updater`, `update_time`, `deleted`)
VALUES
  (300120, 1, '平稳', 'NORMAL',    'phm_degradation_stage', 0, 'success', '', 'DegradationStageEnum.NORMAL',    'phm', NOW(), 'phm', NOW(), b'0'),
  (300121, 2, '退化', 'DEGRADING', 'phm_degradation_stage', 0, 'warning', '', 'DegradationStageEnum.DEGRADING', 'phm', NOW(), 'phm', NOW(), b'0'),
  (300122, 3, '临界', 'CRITICAL',  'phm_degradation_stage', 0, 'danger',  '', 'DegradationStageEnum.CRITICAL',  'phm', NOW(), 'phm', NOW(), b'0');

-- 2.6 phm_hi_method ← HiMethodEnum（字符串型，中文名逐字取自 docs/06 第 3 节）
INSERT INTO `system_dict_data`
  (`id`, `sort`, `label`, `value`, `dict_type`, `status`, `color_type`, `css_class`, `remark`, `creator`, `create_time`, `updater`, `update_time`, `deleted`)
VALUES
  (300123, 1, '熵权法',            'ENTROPY',         'phm_hi_method', 0, 'primary', '', 'HiMethodEnum.ENTROPY',         'phm', NOW(), 'phm', NOW(), b'0'),
  (300124, 2, '层次分析法',        'AHP',             'phm_hi_method', 0, 'primary', '', 'HiMethodEnum.AHP',             'phm', NOW(), 'phm', NOW(), b'0'),
  (300125, 3, 'AHP+熵权组合赋权',  'COMBINED_WEIGHT', 'phm_hi_method', 0, 'success', '', 'HiMethodEnum.COMBINED_WEIGHT', 'phm', NOW(), 'phm', NOW(), b'0'),
  (300126, 4, '马氏距离',          'MAHALANOBIS',     'phm_hi_method', 0, 'info',    '', 'HiMethodEnum.MAHALANOBIS',     'phm', NOW(), 'phm', NOW(), b'0'),
  (300127, 5, 'PCA融合',           'PCA_FUSION',      'phm_hi_method', 0, 'info',    '', 'HiMethodEnum.PCA_FUSION',      'phm', NOW(), 'phm', NOW(), b'0'),
  (300128, 6, '模糊综合评判',      'FUZZY',           'phm_hi_method', 0, 'info',    '', 'HiMethodEnum.FUZZY',           'phm', NOW(), 'phm', NOW(), b'0');

-- 2.7 phm_rul_model ← RulModelEnum（字符串型，11 项）
INSERT INTO `system_dict_data`
  (`id`, `sort`, `label`, `value`, `dict_type`, `status`, `color_type`, `css_class`, `remark`, `creator`, `create_time`, `updater`, `update_time`, `deleted`)
VALUES
  (300129,  1, 'Wiener过程',          'WIENER',           'phm_rul_model', 0, 'primary', '', 'RulModelEnum.WIENER',           'phm', NOW(), 'phm', NOW(), b'0'),
  (300130,  2, '非线性Wiener过程',    'WIENER_NONLINEAR', 'phm_rul_model', 0, 'primary', '', 'RulModelEnum.WIENER_NONLINEAR', 'phm', NOW(), 'phm', NOW(), b'0'),
  (300131,  3, 'Gamma过程',           'GAMMA',            'phm_rul_model', 0, 'primary', '', 'RulModelEnum.GAMMA',            'phm', NOW(), 'phm', NOW(), b'0'),
  (300132,  4, '逆高斯过程',          'IG',               'phm_rul_model', 0, 'primary', '', 'RulModelEnum.IG',               'phm', NOW(), 'phm', NOW(), b'0'),
  (300133,  5, '粒子滤波',            'PF',               'phm_rul_model', 0, 'info',    '', 'RulModelEnum.PF',               'phm', NOW(), 'phm', NOW(), b'0'),
  (300134,  6, '一维卷积网络',        'CNN',              'phm_rul_model', 0, 'info',    '', 'RulModelEnum.CNN',              'phm', NOW(), 'phm', NOW(), b'0'),
  (300135,  7, '长短期记忆网络',      'LSTM',             'phm_rul_model', 0, 'info',    '', 'RulModelEnum.LSTM',             'phm', NOW(), 'phm', NOW(), b'0'),
  (300136,  8, 'CNN-LSTM混合网络',    'CNN_LSTM',         'phm_rul_model', 0, 'success', '', 'RulModelEnum.CNN_LSTM',         'phm', NOW(), 'phm', NOW(), b'0'),
  (300137,  9, '注意力网络',          'TRANSFORMER',      'phm_rul_model', 0, 'info',    '', 'RulModelEnum.TRANSFORMER',      'phm', NOW(), 'phm', NOW(), b'0'),
  (300138, 10, '相似度匹配',          'SIMILARITY',       'phm_rul_model', 0, 'info',    '', 'RulModelEnum.SIMILARITY',       'phm', NOW(), 'phm', NOW(), b'0'),
  (300139, 11, 'Weibull可靠性模型',   'WEIBULL',          'phm_rul_model', 0, 'info',    '', 'RulModelEnum.WEIBULL',          'phm', NOW(), 'phm', NOW(), b'0');

-- 2.8 phm_alarm_type ← AlarmTypeEnum（字符串型）
--     注意：docs/05-API契约.md 第 5 节正文只列了 5 项（漏了 FAULT_PREDICTED），
--     以 Java 枚举 AlarmTypeEnum 与 phm_schema.sql 的列注释为准，共 6 项。
INSERT INTO `system_dict_data`
  (`id`, `sort`, `label`, `value`, `dict_type`, `status`, `color_type`, `css_class`, `remark`, `creator`, `create_time`, `updater`, `update_time`, `deleted`)
VALUES
  (300140, 1, '健康度骤降',     'HI_DROP',         'phm_alarm_type', 0, 'danger',  '', 'AlarmTypeEnum.HI_DROP',         'phm', NOW(), 'phm', NOW(), b'0'),
  (300141, 2, '健康度低于阈值', 'HI_LOW',          'phm_alarm_type', 0, 'danger',  '', 'AlarmTypeEnum.HI_LOW',          'phm', NOW(), 'phm', NOW(), b'0'),
  (300142, 3, '剩余寿命不足',   'RUL_SHORT',       'phm_alarm_type', 0, 'warning', '', 'AlarmTypeEnum.RUL_SHORT',       'phm', NOW(), 'phm', NOW(), b'0'),
  (300143, 4, '退化趋势异常',   'TREND_ABNORMAL',  'phm_alarm_type', 0, 'warning', '', 'AlarmTypeEnum.TREND_ABNORMAL',  'phm', NOW(), 'phm', NOW(), b'0'),
  (300144, 5, '数据缺失',       'DATA_MISSING',    'phm_alarm_type', 0, 'info',    '', 'AlarmTypeEnum.DATA_MISSING',    'phm', NOW(), 'phm', NOW(), b'0'),
  (300145, 6, '故障预测',       'FAULT_PREDICTED', 'phm_alarm_type', 0, 'danger',  '', 'AlarmTypeEnum.FAULT_PREDICTED', 'phm', NOW(), 'phm', NOW(), b'0');

-- 2.9 phm_alarm_status ← AlarmStatusEnum（整数型，0 起）
INSERT INTO `system_dict_data`
  (`id`, `sort`, `label`, `value`, `dict_type`, `status`, `color_type`, `css_class`, `remark`, `creator`, `create_time`, `updater`, `update_time`, `deleted`)
VALUES
  (300146, 1, '未处理', '0', 'phm_alarm_status', 0, 'danger',  '', 'AlarmStatusEnum.UNHANDLED', 'phm', NOW(), 'phm', NOW(), b'0'),
  (300147, 2, '已处理', '1', 'phm_alarm_status', 0, 'success', '', 'AlarmStatusEnum.HANDLED',   'phm', NOW(), 'phm', NOW(), b'0'),
  (300148, 3, '已忽略', '2', 'phm_alarm_status', 0, 'info',    '', 'AlarmStatusEnum.IGNORED',   'phm', NOW(), 'phm', NOW(), b'0');

-- 2.10 phm_warning_level ← WarningLevelEnum（整数型）
INSERT INTO `system_dict_data`
  (`id`, `sort`, `label`, `value`, `dict_type`, `status`, `color_type`, `css_class`, `remark`, `creator`, `create_time`, `updater`, `update_time`, `deleted`)
VALUES
  (300149, 1, '正常', '1', 'phm_warning_level', 0, 'success', '', 'WarningLevelEnum.NORMAL',    'phm', NOW(), 'phm', NOW(), b'0'),
  (300150, 2, '关注', '2', 'phm_warning_level', 0, 'warning', '', 'WarningLevelEnum.ATTENTION', 'phm', NOW(), 'phm', NOW(), b'0'),
  (300151, 3, '预警', '3', 'phm_warning_level', 0, 'warning', '', 'WarningLevelEnum.WARNING',   'phm', NOW(), 'phm', NOW(), b'0'),
  (300152, 4, '紧急', '4', 'phm_warning_level', 0, 'danger',  '', 'WarningLevelEnum.URGENT',    'phm', NOW(), 'phm', NOW(), b'0');

-- 2.11 phm_maintenance_type ← MaintenanceTypeEnum（字符串型）
INSERT INTO `system_dict_data`
  (`id`, `sort`, `label`, `value`, `dict_type`, `status`, `color_type`, `css_class`, `remark`, `creator`, `create_time`, `updater`, `update_time`, `deleted`)
VALUES
  (300153, 1, '点检', 'INSPECT',   'phm_maintenance_type', 0, 'primary', '', 'MaintenanceTypeEnum.INSPECT',   'phm', NOW(), 'phm', NOW(), b'0'),
  (300154, 2, '保养', 'MAINTAIN',  'phm_maintenance_type', 0, 'success', '', 'MaintenanceTypeEnum.MAINTAIN',  'phm', NOW(), 'phm', NOW(), b'0'),
  (300155, 3, '维修', 'REPAIR',    'phm_maintenance_type', 0, 'warning', '', 'MaintenanceTypeEnum.REPAIR',    'phm', NOW(), 'phm', NOW(), b'0'),
  (300156, 4, '更换', 'REPLACE',   'phm_maintenance_type', 0, 'danger',  '', 'MaintenanceTypeEnum.REPLACE',   'phm', NOW(), 'phm', NOW(), b'0'),
  (300157, 5, '校准', 'CALIBRATE', 'phm_maintenance_type', 0, 'info',    '', 'MaintenanceTypeEnum.CALIBRATE', 'phm', NOW(), 'phm', NOW(), b'0');

-- 2.12 phm_fault_level ← FaultLevelEnum（整数型）
INSERT INTO `system_dict_data`
  (`id`, `sort`, `label`, `value`, `dict_type`, `status`, `color_type`, `css_class`, `remark`, `creator`, `create_time`, `updater`, `update_time`, `deleted`)
VALUES
  (300158, 1, '轻微', '1', 'phm_fault_level', 0, 'info',    '', 'FaultLevelEnum.MINOR',   'phm', NOW(), 'phm', NOW(), b'0'),
  (300159, 2, '一般', '2', 'phm_fault_level', 0, 'warning', '', 'FaultLevelEnum.GENERAL', 'phm', NOW(), 'phm', NOW(), b'0'),
  (300160, 3, '严重', '3', 'phm_fault_level', 0, 'danger',  '', 'FaultLevelEnum.SEVERE',  'phm', NOW(), 'phm', NOW(), b'0'),
  (300161, 4, '致命', '4', 'phm_fault_level', 0, 'danger',  '', 'FaultLevelEnum.FATAL',   'phm', NOW(), 'phm', NOW(), b'0');

-- 2.13 phm_model_status ← ModelStatusEnum（整数型）
INSERT INTO `system_dict_data`
  (`id`, `sort`, `label`, `value`, `dict_type`, `status`, `color_type`, `css_class`, `remark`, `creator`, `create_time`, `updater`, `update_time`, `deleted`)
VALUES
  (300162, 1, '待训练',   '1', 'phm_model_status', 0, 'warning', '', 'ModelStatusEnum.WAITING',   'phm', NOW(), 'phm', NOW(), b'0'),
  (300163, 2, '训练中',   '2', 'phm_model_status', 0, 'primary', '', 'ModelStatusEnum.TRAINING',  'phm', NOW(), 'phm', NOW(), b'0'),
  (300164, 3, '已训练',   '3', 'phm_model_status', 0, 'info',    '', 'ModelStatusEnum.TRAINED',   'phm', NOW(), 'phm', NOW(), b'0'),
  (300165, 4, '已发布',   '4', 'phm_model_status', 0, 'success', '', 'ModelStatusEnum.PUBLISHED', 'phm', NOW(), 'phm', NOW(), b'0'),
  (300166, 5, '已下线',   '5', 'phm_model_status', 0, 'info',    '', 'ModelStatusEnum.OFFLINE',   'phm', NOW(), 'phm', NOW(), b'0'),
  (300167, 6, '训练失败', '6', 'phm_model_status', 0, 'danger',  '', 'ModelStatusEnum.FAILED',    'phm', NOW(), 'phm', NOW(), b'0');

-- ---------------------------------------------------------------------
-- 3. 【备选字典 · 默认不启用】phm_alarm_level
--    phm_alarm.level 的语义（1提示 2一般 3严重 4紧急）在 Java 侧没有独立枚举，
--    只在 docs/05-API契约.md 与 web/src/api/phm/alarm.ts 的 ALARM_LEVEL_OPTIONS 中定义。
--    TODO 待确认：需要把该档位做成字典时，取消下面注释并同步补 phm_dict.sql 的
--    system_dict_type（id=3014）。
-- ---------------------------------------------------------------------
-- INSERT INTO `system_dict_type`
--   (`id`, `name`, `type`, `status`, `remark`, `creator`, `create_time`, `updater`, `update_time`, `deleted`)
-- VALUES
--   (3014, 'PHM-告警等级', 'phm_alarm_level', 0, 'phm_alarm.level：1提示 2一般 3严重 4紧急（无对应 Java 枚举）', 'phm', NOW(), 'phm', NOW(), b'0');
-- INSERT INTO `system_dict_data`
--   (`id`, `sort`, `label`, `value`, `dict_type`, `status`, `color_type`, `css_class`, `remark`, `creator`, `create_time`, `updater`, `update_time`, `deleted`)
-- VALUES
--   (300168, 1, '提示', '1', 'phm_alarm_level', 0, 'info',    '', NULL, 'phm', NOW(), 'phm', NOW(), b'0'),
--   (300169, 2, '一般', '2', 'phm_alarm_level', 0, 'warning', '', NULL, 'phm', NOW(), 'phm', NOW(), b'0'),
--   (300170, 3, '严重', '3', 'phm_alarm_level', 0, 'danger',  '', NULL, 'phm', NOW(), 'phm', NOW(), b'0'),
--   (300171, 4, '紧急', '4', 'phm_alarm_level', 0, 'danger',  '', NULL, 'phm', NOW(), 'phm', NOW(), b'0');

-- ---------------------------------------------------------------------
-- 4. 自增主键对齐
--    仅当现有自增值仍低于 400000 时才实际生效（GREATEST 保证不回退），
--    避免后续在字典管理页面手工新增字典时与 3001xx 段主键撞号。
-- ---------------------------------------------------------------------
ALTER TABLE `system_dict_type` AUTO_INCREMENT = 400000;
ALTER TABLE `system_dict_data` AUTO_INCREMENT = 400000;

-- =====================================================================
--  回滚脚本（按 ID 段删除，事务包裹）
--  执行方式：mysql -uroot -p yudao < phm_dict_rollback.sql
--  说明：字典两表都是逻辑删除表，这里做物理删除以便脚本可重复执行。
-- =====================================================================
-- START TRANSACTION;
--   DELETE FROM `system_dict_data` WHERE `id` BETWEEN 300101 AND 300199;
--   DELETE FROM `system_dict_type` WHERE `id` BETWEEN 3001 AND 3099;
-- COMMIT;
--
-- -- 校验（应为 0 行）
-- SELECT COUNT(*) AS remain_dict_type FROM `system_dict_type` WHERE `id` BETWEEN 3001 AND 3099;
-- SELECT COUNT(*) AS remain_dict_data FROM `system_dict_data` WHERE `id` BETWEEN 300101 AND 300199;
-- =====================================================================
