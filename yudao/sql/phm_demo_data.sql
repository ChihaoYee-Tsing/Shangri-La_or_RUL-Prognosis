-- =====================================================================
--  PHM 模块 · 演示数据初始化脚本
-- ---------------------------------------------------------------------
--  用途    ：写入 9 台实验室真实设备的台账 + 近 90 天运行记录 + 计划保养记录 +
--            故障历史 + 健康评分 / 寿命预测结果 + 健康告警 + 评分规则 + 数据集 + 模型，
--            使 phm-system/yudao/web/src/views/phm/** 的 6 个页面开箱即有数据。
--  依赖    ：1) phm_schema.sql 已执行（14 张 phm_* 表存在）
--            2) phm_dict.sql / phm_menu.sql 已执行（字典与菜单，非本脚本强依赖）
--            3) 时间基准：脚本使用 CURDATE()，无需手工改日期即可得到「最近 90 天」数据
--  执行顺序：phm_schema.sql → phm_menu.sql → phm_dict.sql → phm_demo_data.sql
--  执行    ：mysql -uroot -p yudao < phm_demo_data.sql
--  回滚    ：见文件末尾「回滚脚本」
-- ---------------------------------------------------------------------
--  【ID 段说明 · 必读】
--  所有插入均使用 **显式主键**，落在 3001 ~ 3199 区段，避开自增默认值，便于回滚：
--    phm_device              3001 ~ 3009   （9 台设备）
--    phm_sensor              3101 ~ 3114   （14 个测点）
--    phm_run_log             3901 ~ 4800   （9 台 × 90 天 = 810 条，900+DEVICE_SEQ*100+DAY_SEQ+1）
--    phm_maintenance_record  4151 ~ 4154（纠正性维保，手工编号）+ 4311 ~ 4366（计划保养 48 条）
--    phm_fault_record        4201 ~ 4220   （20 条故障）
--    phm_rule                3001
--    phm_health_index        3301 ~ 3309
--    phm_rul_prediction      3401 ~ 3409
--    phm_alarm               3501 ~ 3510
--    phm_dataset             3001 ~ 3005
--    phm_model               3001 ~ 3005
--    phm_train_task
--      注：phm_model 表已同时存在 id=3003（WAITING 待训练）与 model_code='cnn-lstm-fd001-v1'
--      且 status=4（已发布）的记录，二者不冲突；
--      'phm_train_task' 表本脚本 **不插入** 数据（训练任务由算法服务运行时产生）。
--  若与现有数据冲突，请把上述各表 ID 整体平移（例如 +10000），并同步修改
--  模块内所有 `device_id`（本脚本按 3001~3009 关联）与回滚脚本的 ID 区间。
--  注意：phm_* 表的 deleted 统一写 b'0'；tenant_id 统一显式写 0。
-- ---------------------------------------------------------------------

SET NAMES utf8mb4;

-- ---------------------------------------------------------------------
-- 1. 设备台账（phm_device）
--    9 台设备的「设备编码 / 设备名称 / 设备型号」按截图与任务书逐字录入。
--    dept_name 统一「总部」；lifecycle_stage 统一 3（使用）；
--    monitor_mode 按设备性质选择；commission_date 取 2023~2025 之间。
-- ---------------------------------------------------------------------
INSERT INTO `phm_device`
  (`id`, `device_code`, `device_name`, `device_model`, `category`, `dept_id`, `dept_name`, `location`,
   `lifecycle_stage`, `status`, `monitor_mode`, `importance_level`, `purchase_date`, `commission_date`,
   `design_life_hours`, `accumulated_hours`, `rated_params`, `asset_no`, `supplier`, `remark`,
   `creator`, `create_time`, `updater`, `update_time`, `deleted`, `tenant_id`)
VALUES
  -- 1) 增材制造设备：SLA 光固化打印机（存在过热故障 → 状态 4 故障，故生命周期为 4 维修）
  (3001, 'SLA', '光固化3D打印机', 'AsterRay', '增材制造设备', 100, '总部', '3F-301',
   4, 4, 'EVENT', 3, '2023-05-01', '2023-06-01',
   20000, 8420, '{"power":"1.2kW","wavelength":"405nm","buildSize":"298x165x300mm"}', 'ZC-2023-0001', 'AsterRay 增材科技',
   '紫外光机功率衰减，已安排更换光源模组', 'phm', NOW(), 'phm', NOW(), b'0', 0),
  -- 2) 旋转机械：振动实验台（核心退化研究对象，高频振动监测）
  (3002, 'VIB', '振动实验台', 'ES-10-240', '旋转机械', 100, '总部', '1F-105 振动实验室',
   3, 3, 'HIGH_FREQ', 5, '2023-03-15', '2023-04-10',
   50000, 12860, '{"power":"7.5kW","speed":"3000rpm","maxLoad":"10kN"}', 'ZC-2023-0002', '东菱振动',
   '轴承外圈早期退化，已进入退化期监测', 'phm', NOW(), 'phm', NOW(), b'0', 0),
  -- 3) 环境模拟设备：温湿度与水域模拟调节模块（湿度控制阀卡滞 → 状态 3 预警）
  (3003, 'HWHSX', '温湿度与水域模拟调节模块', 'HWHSX-2000', '环境模拟设备', 100, '总部', '1F-108 环境模拟室',
   3, 3, 'LOW_FREQ', 4, '2023-08-20', '2023-09-15',
   40000, 9640, '{"power":"9kW","tempRange":"-10~80C","humidityRange":"20~98%RH"}', 'ZC-2023-0003', '华威环境',
   '加湿阀响应迟缓，湿度波动偏大', 'phm', NOW(), 'phm', NOW(), b'0', 0),
  -- 4) 医学检测仪器：心肺功能检测仪（校准类设备）
  (3004, 'CPET', '心肺功能检测仪', 'CPET-3000', '医学检测仪器', 100, '总部', '2F-204 运动心肺实验室',
   3, 1, 'LOW_FREQ', 4, '2024-01-10', '2024-02-01',
   30000, 3260, '{"power":"1.5kW","flowRange":"0~300L/min","calibrationCycle":"12month"}', 'ZC-2024-0004', '康泰医学',
   '年度流量/气体校准已完成', 'phm', NOW(), 'phm', NOW(), b'0', 0),
  -- 5) 医学检测仪器：湿电极脑电采集设备
  (3005, 'Jellyfish', '湿电极脑电采集设备', 'JF-64ch', '医学检测仪器', 100, '总部', '2F-206 脑电实验室',
   3, 1, 'LOW_FREQ', 4, '2024-04-18', '2024-05-06',
   25000, 2140, '{"power":"0.15kW","channels":64,"sampleRate":"1000Hz"}', 'ZC-2024-0005', '博睿康',
   '电极阻抗正常，需定期更换导电膏', 'phm', NOW(), 'phm', NOW(), b'0', 0),
  -- 6) 医学检测仪器：无线表面肌电设备
  (3006, 'jdA', '无线表面肌电设备', 'jdA-BLE16', '医学检测仪器', 100, '总部', '2F-207 肌电实验室',
   3, 1, 'LOW_FREQ', 3, '2024-09-05', '2024-09-25',
   20000, 1420, '{"power":"0.05kW","channels":16,"wireless":"BLE5.0"}', 'ZC-2024-0006', '肌电科技',
   '蓝牙通道偶发丢包，属正常范围', 'phm', NOW(), 'phm', NOW(), b'0', 0),
  -- 7) 光学测量设备：光学动捕设备
  (3007, 'QTDB', '光学动捕设备', 'QTDB-V2', '光学测量设备', 100, '总部', '2F-210 运动捕捉实验室',
   3, 2, 'EVENT', 4, '2025-01-08', '2025-02-01',
   30000, 1860, '{"power":"0.8kW","cameras":12,"frameRate":"200fps"}', 'ZC-2025-0007', '青瞳视觉',
   '1 号相机标定漂移，已列入关注', 'phm', NOW(), 'phm', NOW(), b'0', 0),
  -- 8) 力学测试设备：三维测力跑台
  (3008, 'CA2', '三维测力跑台', 'CA2-3000', '力学测试设备', 100, '总部', '2F-211 生物力学实验室',
   3, 2, 'HIGH_FREQ', 4, '2025-03-20', '2025-04-15',
   25000, 1120, '{"power":"11kW","speedRange":"0~25km/h","forceRange":"0~5kN"}', 'ZC-2025-0008', '贝斯特',
   '跑带张紧度下降，已列入关注', 'phm', NOW(), 'phm', NOW(), b'0', 0),
  -- 9) 增材制造设备：FDM 打印机（喷嘴堵塞故障 → 状态 2 关注）
  (3009, '3D', '3D打印机', 'Raise3D-Pro3', '增材制造设备', 100, '总部', '3F-303 增材制造区',
   3, 2, 'LOW_FREQ', 3, '2025-06-01', '2025-06-20',
   15000, 680, '{"power":"0.35kW","nozzleTemp":"300C","buildSize":"300x300x300mm"}', 'ZC-2025-0009', 'Raise3D',
   '喷嘴曾堵塞，更换喷嘴后恢复', 'phm', NOW(), 'phm', NOW(), b'0', 0);

-- ---------------------------------------------------------------------
-- 2. 传感器 / 测点（phm_sensor）
--    高频设备给振动+温度+转速，低频设备给温度+电流，事件型设备给温度+开关量。
--    normal_range 为 JSON 数组 [min,max]。
-- ---------------------------------------------------------------------
INSERT INTO `phm_sensor`
  (`id`, `device_id`, `sensor_code`, `sensor_name`, `sensor_type`, `metric_key`, `unit`, `sample_rate`,
   `position`, `normal_range`, `enabled`, `creator`, `create_time`, `updater`, `update_time`, `deleted`, `tenant_id`)
VALUES
  -- 3001 SLA 光固化3D打印机（EVENT）
  (3101, 3001, 'SLA-TEMP-01', '料槽温度测点', 'TEMPERATURE', 'temp',   '℃',   NULL, '树脂料槽底部', '[20,35]',  b'1', 'phm', NOW(), 'phm', NOW(), b'0', 0),
  (3102, 3001, 'SLA-PWR-01',  '紫外光机功率测点', 'POWER',    'power',  'W',    NULL, '光机电源柜',   '[35,55]',  b'1', 'phm', NOW(), 'phm', NOW(), b'0', 0),
  -- 3002 VIB 振动实验台（HIGH_FREQ）
  (3103, 3002, 'VIB-VIB-01',  '驱动端径向振动', 'VIBRATION',   'rms',      'mm/s', 12800, '轴承座驱动端 X 向', '[0,4.5]',  b'1', 'phm', NOW(), 'phm', NOW(), b'0', 0),
  (3104, 3002, 'VIB-VIB-02',  '非驱动端径向振动', 'VIBRATION', 'kurtosis', '-',    12800, '轴承座非驱动端 Y 向', '[2.5,4.0]', b'1', 'phm', NOW(), 'phm', NOW(), b'0', 0),
  (3105, 3002, 'VIB-TEMP-01', '轴承座温度',     'TEMPERATURE', 'temp',     '℃',    10,    '驱动端轴承座', '[25,65]',  b'1', 'phm', NOW(), 'phm', NOW(), b'0', 0),
  (3106, 3002, 'VIB-SPD-01',  '主轴转速',       'SPEED',       'speed',    'rpm',  10,    '主轴编码器',   '[0,3200]', b'1', 'phm', NOW(), 'phm', NOW(), b'0', 0),
  -- 3003 HWHSX 温湿度与水域模拟调节模块（LOW_FREQ）
  (3107, 3003, 'HWHSX-TEMP-01', '箱体温度',   'TEMPERATURE', 'temp',     '℃', NULL, '试验箱中部',   '[5,75]',   b'1', 'phm', NOW(), 'phm', NOW(), b'0', 0),
  (3108, 3003, 'HWHSX-HUM-01',  '箱体湿度',   'HUMIDITY',    'humidity', '%',  NULL, '试验箱中部',   '[30,90]',  b'1', 'phm', NOW(), 'phm', NOW(), b'0', 0),
  -- 3004 CPET 心肺功能检测仪（LOW_FREQ）
  (3109, 3004, 'CPET-TEMP-01', '机箱温度',   'TEMPERATURE', 'temp',    '℃', NULL, '主机机箱',     '[15,40]',  b'1', 'phm', NOW(), 'phm', NOW(), b'0', 0),
  -- 3005 Jellyfish 湿电极脑电采集设备（LOW_FREQ）
  (3110, 3005, 'JF-TEMP-01',  '放大器温度',  'TEMPERATURE', 'temp',    '℃', NULL, '放大器机箱',   '[15,45]',  b'1', 'phm', NOW(), 'phm', NOW(), b'0', 0),
  -- 3006 jdA 无线表面肌电设备（LOW_FREQ）
  (3111, 3006, 'JDA-TEMP-01', '采集盒温度',  'TEMPERATURE', 'temp',    '℃', NULL, '无线采集盒',   '[15,45]',  b'1', 'phm', NOW(), 'phm', NOW(), b'0', 0),
  -- 3007 QTDB 光学动捕设备（EVENT）
  (3112, 3007, 'QTDB-SW-01',  '相机同步开关', 'SWITCH',     'switch',  '-',  NULL, '同步控制器',   '[1,1]',    b'1', 'phm', NOW(), 'phm', NOW(), b'0', 0),
  -- 3008 CA2 三维测力跑台（HIGH_FREQ）
  (3113, 3008, 'CA2-VIB-01',  '跑带振动',    'VIBRATION',   'rms',     'mm/s', 2560, '跑台前辊轴承座', '[0,3.5]', b'1', 'phm', NOW(), 'phm', NOW(), b'0', 0),
  -- 3009 3D 打印机（LOW_FREQ）
  (3114, 3009, '3D-TEMP-01',  '喷嘴温度',    'TEMPERATURE', 'temp',    '℃', NULL, '挤出机喷嘴',   '[190,300]', b'1', 'phm', NOW(), 'phm', NOW(), b'0', 0);

-- ---------------------------------------------------------------------
-- 3. 运行记录（phm_run_log）：每台设备最近 90 天，共 9 × 90 = 810 条
--    生成方式：设备表 LEFT JOIN 一个包含 0~89 的派生数字表（MySQL 8 VALUES 构造器），
--    用确定性取模函数生成 运行小时 2~9 / 启停 1~4 / 温湿度 / 负载 / 产出，并让部分日期越限。
-- ---------------------------------------------------------------------
INSERT INTO `phm_run_log`
  (`id`, `device_id`, `run_date`, `run_hours`, `start_count`, `load_ratio`, `env_temp`, `env_humidity`,
   `power_kwh`, `output_count`, `abnormal_flag`, `remark`,
   `creator`, `create_time`, `updater`, `update_time`, `deleted`, `tenant_id`)
SELECT
  3900 + (d.`id` - 3000) * 100 + (n.`n` + 1)                                       AS `id`,
  d.`id`                                                                            AS `device_id`,
  DATE_SUB(CURDATE(), INTERVAL n.`n` DAY)                                           AS `run_date`,
  ROUND(2 + MOD(n.`n` * 7 + d.`id`, 8) + MOD(n.`n` * 3 + d.`id`, 10) / 10, 2)       AS `run_hours`,
  1 + MOD(n.`n` * 5 + d.`id`, 4)                                                    AS `start_count`,
  ROUND(0.30 + MOD(n.`n` * 11 + d.`id` * 3, 60) / 100, 2)                           AS `load_ratio`,
  -- 环境温度：基准 22~28℃，每 17 天出现一次高温越限（>30℃）
  ROUND(22 + MOD(n.`n` * 3 + d.`id`, 7) + IF(MOD(n.`n`, 17) = 0, 6.5, 0), 1)        AS `env_temp`,
  -- 环境湿度：40~70%，每 13 天出现一次高湿越限（>75%）
  ROUND(40 + MOD(n.`n` * 5 + d.`id`, 31) + IF(MOD(n.`n`, 13) = 0, 14.0, 0), 1)      AS `env_humidity`,
  -- 耗电 = 运行小时 × 设备功率系数
  ROUND((2 + MOD(n.`n` * 7 + d.`id`, 8) + MOD(n.`n` * 3 + d.`id`, 10) / 10)
        * CASE d.`device_code`
            WHEN 'VIB'    THEN 5.8
            WHEN 'HWHSX'  THEN 6.5
            WHEN 'CA2'    THEN 8.2
            WHEN 'SLA'    THEN 1.1
            WHEN 'CPET'   THEN 1.4
            WHEN 'Jellyfish' THEN 0.2
            WHEN 'jdA'    THEN 0.1
            WHEN 'QTDB'   THEN 0.7
            ELSE 0.4
          END, 2)                                                                   AS `power_kwh`,
  -- 当日产出（打印件数 / 测试次数 / 采集时长折算）
  1 + MOD(n.`n` * 3 + d.`id` * 7, 9)                                                AS `output_count`,
  -- 异常日标记：与温湿度越限对齐
  IF(MOD(n.`n`, 17) = 0 OR MOD(n.`n`, 13) = 0, 1, 0)                                AS `abnormal_flag`,
  IF(MOD(n.`n`, 17) = 0 OR MOD(n.`n`, 13) = 0, '环境温湿度越限，需关注', NULL)          AS `remark`,
  'phm', NOW(), 'phm', NOW(), b'0', 0
FROM `phm_device` d
CROSS JOIN (
  SELECT 0 AS n UNION ALL SELECT 1 UNION ALL SELECT 2 UNION ALL SELECT 3 UNION ALL SELECT 4
  UNION ALL SELECT 5 UNION ALL SELECT 6 UNION ALL SELECT 7 UNION ALL SELECT 8 UNION ALL SELECT 9
  UNION ALL SELECT 10 UNION ALL SELECT 11 UNION ALL SELECT 12 UNION ALL SELECT 13 UNION ALL SELECT 14
  UNION ALL SELECT 15 UNION ALL SELECT 16 UNION ALL SELECT 17 UNION ALL SELECT 18 UNION ALL SELECT 19
  UNION ALL SELECT 20 UNION ALL SELECT 21 UNION ALL SELECT 22 UNION ALL SELECT 23 UNION ALL SELECT 24
  UNION ALL SELECT 25 UNION ALL SELECT 26 UNION ALL SELECT 27 UNION ALL SELECT 28 UNION ALL SELECT 29
  UNION ALL SELECT 30 UNION ALL SELECT 31 UNION ALL SELECT 32 UNION ALL SELECT 33 UNION ALL SELECT 34
  UNION ALL SELECT 35 UNION ALL SELECT 36 UNION ALL SELECT 37 UNION ALL SELECT 38 UNION ALL SELECT 39
  UNION ALL SELECT 40 UNION ALL SELECT 41 UNION ALL SELECT 42 UNION ALL SELECT 43 UNION ALL SELECT 44
  UNION ALL SELECT 45 UNION ALL SELECT 46 UNION ALL SELECT 47 UNION ALL SELECT 48 UNION ALL SELECT 49
  UNION ALL SELECT 50 UNION ALL SELECT 51 UNION ALL SELECT 52 UNION ALL SELECT 53 UNION ALL SELECT 54
  UNION ALL SELECT 55 UNION ALL SELECT 56 UNION ALL SELECT 57 UNION ALL SELECT 58 UNION ALL SELECT 59
  UNION ALL SELECT 60 UNION ALL SELECT 61 UNION ALL SELECT 62 UNION ALL SELECT 63 UNION ALL SELECT 64
  UNION ALL SELECT 65 UNION ALL SELECT 66 UNION ALL SELECT 67 UNION ALL SELECT 68 UNION ALL SELECT 69
  UNION ALL SELECT 70 UNION ALL SELECT 71 UNION ALL SELECT 72 UNION ALL SELECT 73 UNION ALL SELECT 74
  UNION ALL SELECT 75 UNION ALL SELECT 76 UNION ALL SELECT 77 UNION ALL SELECT 78 UNION ALL SELECT 79
  UNION ALL SELECT 80 UNION ALL SELECT 81 UNION ALL SELECT 82 UNION ALL SELECT 83 UNION ALL SELECT 84
  UNION ALL SELECT 85 UNION ALL SELECT 86 UNION ALL SELECT 87 UNION ALL SELECT 88 UNION ALL SELECT 89
) n
WHERE d.`id` BETWEEN 3001 AND 3009;

-- ---------------------------------------------------------------------
-- 4. 维保记录（phm_maintenance_record）：计划内保养（plan_flag = 1）
--    最近 6 个月每月一条（30/60/90/120/150/180 天前），共 9 台 × 6 = 54 条。
--    保养内容 / 备件按设备类别区分；计划保养在线完成、不停机，downtime_hours 置 NULL。
-- ---------------------------------------------------------------------
INSERT INTO `phm_maintenance_record`
  (`id`, `device_id`, `maint_no`, `maint_type`, `plan_flag`, `start_time`, `end_time`, `downtime_hours`,
   `cost`, `content`, `parts_replaced`, `fault_id`, `executor`, `result`, `source`,
   `creator`, `create_time`, `updater`, `update_time`, `deleted`, `tenant_id`)
SELECT
  4300 + (d.`id` - 3000) * 10 + m.`n`                                  AS `id`,
  d.`id`                                                               AS `device_id`,
  CONCAT('PM-', d.`device_code`, '-', DATE_FORMAT(DATE_SUB(CURDATE(), INTERVAL m.`n` * 30 DAY), '%Y%m%d')) AS `maint_no`,
  'MAINTAIN'                                                           AS `maint_type`,
  1                                                                    AS `plan_flag`,
  DATE_ADD(DATE_SUB(CURDATE(), INTERVAL m.`n` * 30 DAY), INTERVAL 9 HOUR)  AS `start_time`,
  DATE_ADD(DATE_SUB(CURDATE(), INTERVAL m.`n` * 30 DAY), INTERVAL 11 HOUR) AS `end_time`,
  NULL                                                                 AS `downtime_hours`,  -- 计划保养在线完成，不停机
  200 + m.`n` * 30                                                     AS `cost`,
  CASE d.`category`
    WHEN '旋转机械'     THEN '润滑加注、轴承间隙复测、联轴器同心度检查、振动频谱比对'
    WHEN '增材制造设备' THEN '光路/喷嘴清洁、导轨润滑、料槽与树脂过滤网更换、层厚标定'
    WHEN '环境模拟设备' THEN '加湿/制冷回路检查、水位与水质检测、温湿度传感器校准'
    WHEN '医学检测仪器' THEN '电极与导联线检查、流量/气体定标、导电膏与贴片耗材更换'
    WHEN '光学测量设备' THEN '镜头清洁、相机标定、同步触发信号校验'
    ELSE '整机清洁、紧固件检查、运行参数复核'
  END                                                                  AS `content`,
  CASE d.`category`
    WHEN '旋转机械'     THEN '润滑脂 2kg'
    WHEN '增材制造设备' THEN '过滤网 / 刮刀'
    WHEN '环境模拟设备' THEN '加湿滤芯'
    WHEN '医学检测仪器' THEN '电极贴片 / 导电膏'
    WHEN '光学测量设备' THEN '标定靶标'
    ELSE '清洁耗材'
  END                                                                  AS `parts_replaced`,
  NULL                                                                 AS `fault_id`,
  CASE MOD(m.`n`, 3) WHEN 0 THEN '张工' WHEN 1 THEN '李工' ELSE '王工' END AS `executor`,
  'OK'                                                                 AS `result`,
  'MANUAL'                                                             AS `source`,
  'phm', NOW(), 'phm', NOW(), b'0', 0
FROM `phm_device` d
CROSS JOIN (
  SELECT 1 AS n UNION ALL SELECT 2 UNION ALL SELECT 3
  UNION ALL SELECT 4 UNION ALL SELECT 5 UNION ALL SELECT 6
) m
WHERE d.`id` BETWEEN 3001 AND 3009;

-- ---------------------------------------------------------------------
-- 5. 故障历史（phm_fault_record）
--    9 台设备共 20 条；其中 SLA（3001）3 条、VIB（3002）3 条，
--    其余设备各 1~2 条。downtime_hours 供 MTBF / MTTR / 可用度计算使用，
--    故每条故障均给出发生时间、恢复时间与停机小时。
-- ---------------------------------------------------------------------
INSERT INTO `phm_fault_record`
  (`id`, `device_id`, `fault_code`, `fault_name`, `fault_level`, `fault_mode`, `occur_time`, `recover_time`,
   `downtime_hours`, `cause`, `solution`, `creator`, `create_time`, `updater`, `update_time`, `deleted`, `tenant_id`)
VALUES
  -- 3001 SLA 光固化3D打印机（3 条）
  (4201, 3001, 'F-SLA-001', '树脂料槽温度传感器漂移', 2, '传感器漂移',
   DATE_ADD(DATE_SUB(CURDATE(), INTERVAL 118 DAY), INTERVAL 9 HOUR),
   DATE_ADD(DATE_SUB(CURDATE(), INTERVAL 118 DAY), INTERVAL 13 HOUR),
   4.0, '料槽温度传感器长期处于高湿环境，输出零点漂移', '重新标定并更换传感器，增加料槽密封',
   'phm', NOW(), 'phm', NOW(), b'0', 0),
  (4202, 3001, 'F-SLA-002', '紫外光机功率衰减', 3, '光源老化',
   DATE_ADD(DATE_SUB(CURDATE(), INTERVAL 62 DAY), INTERVAL 8 HOUR),
   DATE_ADD(DATE_SUB(CURDATE(), INTERVAL 61 DAY), INTERVAL 16 HOUR),
   32.0, '紫外 LED 累计点亮时间接近寿命上限，辐照度下降约 18%', '更换紫外光源模组并重新标定曝光参数',
   'phm', NOW(), 'phm', NOW(), b'0', 0),
  (4203, 3001, 'F-SLA-003', '料槽液位低报警停机', 1, '堵塞/泄漏',
   DATE_ADD(DATE_SUB(CURDATE(), INTERVAL 26 DAY), INTERVAL 14 HOUR),
   DATE_ADD(DATE_SUB(CURDATE(), INTERVAL 26 DAY), INTERVAL 17 HOUR),
   3.0, '回料管路轻微渗漏导致液位下降', '更换回料软管并补充树脂',
   'phm', NOW(), 'phm', NOW(), b'0', 0),
  -- 3002 VIB 振动实验台（3 条）
  (4204, 3002, 'F-VIB-001', '驱动端轴承外圈早期点蚀', 3, '磨损',
   DATE_ADD(DATE_SUB(CURDATE(), INTERVAL 150 DAY), INTERVAL 10 HOUR),
   DATE_ADD(DATE_SUB(CURDATE(), INTERVAL 148 DAY), INTERVAL 12 HOUR),
   50.0, '润滑不足导致外圈滚道出现早期点蚀，包络谱出现 BPFO 特征频率', '更换驱动端轴承并恢复润滑脂加注周期',
   'phm', NOW(), 'phm', NOW(), b'0', 0),
  (4205, 3002, 'F-VIB-002', '加速度传感器松动', 1, '松动',
   DATE_ADD(DATE_SUB(CURDATE(), INTERVAL 97 DAY), INTERVAL 11 HOUR),
   DATE_ADD(DATE_SUB(CURDATE(), INTERVAL 97 DAY), INTERVAL 12 HOUR),
   1.0, '测点安装螺栓预紧力不足，振动信号出现异常高频分量', '按规定扭矩重新紧固并涂抹耦合剂',
   'phm', NOW(), 'phm', NOW(), b'0', 0),
  (4206, 3002, 'F-VIB-003', '激振器功放过流保护', 2, '过热',
   DATE_ADD(DATE_SUB(CURDATE(), INTERVAL 41 DAY), INTERVAL 13 HOUR),
   DATE_ADD(DATE_SUB(CURDATE(), INTERVAL 41 DAY), INTERVAL 17 HOUR),
   4.0, '长时间满载运行导致功放模块温升过高触发过流保护', '清理散热风道、降低连续满载时长',
   'phm', NOW(), 'phm', NOW(), b'0', 0),
  -- 3003 HWHSX 温湿度与水域模拟调节模块（2 条）
  (4207, 3003, 'F-HWHSX-001', '加湿阀卡滞导致湿度控制超差', 3, '堵塞',
   DATE_ADD(DATE_SUB(CURDATE(), INTERVAL 74 DAY), INTERVAL 9 HOUR),
   DATE_ADD(DATE_SUB(CURDATE(), INTERVAL 73 DAY), INTERVAL 15 HOUR),
   30.0, '水质偏硬造成加湿阀结垢卡滞，湿度长时间无法升到设定值', '更换加湿阀并加装软化水预处理',
   'phm', NOW(), 'phm', NOW(), b'0', 0),
  (4208, 3003, 'F-HWHSX-002', '除湿压缩机启动异常', 2, '电气故障',
   DATE_ADD(DATE_SUB(CURDATE(), INTERVAL 33 DAY), INTERVAL 16 HOUR),
   DATE_ADD(DATE_SUB(CURDATE(), INTERVAL 33 DAY), INTERVAL 20 HOUR),
   4.0, '启动电容容量衰减，压缩机启动电流偏高', '更换启动电容',
   'phm', NOW(), 'phm', NOW(), b'0', 0),
  -- 3004 CPET 心肺功能检测仪（2 条）
  (4209, 3004, 'F-CPET-001', '流量传感器定标漂移', 2, '传感器漂移',
   DATE_ADD(DATE_SUB(CURDATE(), INTERVAL 132 DAY), INTERVAL 9 HOUR),
   DATE_ADD(DATE_SUB(CURDATE(), INTERVAL 132 DAY), INTERVAL 12 HOUR),
   3.0, '流量传感器受温湿度影响产生零点漂移，定标超差', '执行三点定标并更换干燥管',
   'phm', NOW(), 'phm', NOW(), b'0', 0),
  (4210, 3004, 'F-CPET-002', '面罩漏气导致测试无效', 1, '密封失效',
   DATE_ADD(DATE_SUB(CURDATE(), INTERVAL 55 DAY), INTERVAL 15 HOUR),
   DATE_ADD(DATE_SUB(CURDATE(), INTERVAL 55 DAY), INTERVAL 16 HOUR),
   1.0, '硅胶面罩老化变形，密封性下降', '更换面罩密封圈',
   'phm', NOW(), 'phm', NOW(), b'0', 0),
  -- 3005 Jellyfish 湿电极脑电采集设备（2 条）
  (4211, 3005, 'F-JF-001', '电极阻抗普遍升高', 1, '接触不良',
   DATE_ADD(DATE_SUB(CURDATE(), INTERVAL 103 DAY), INTERVAL 10 HOUR),
   DATE_ADD(DATE_SUB(CURDATE(), INTERVAL 103 DAY), INTERVAL 11 HOUR),
   1.0, '导电膏干结导致电极阻抗升高至 20kΩ 以上', '清洁电极并重新涂敷导电膏',
   'phm', NOW(), 'phm', NOW(), b'0', 0),
  (4212, 3005, 'F-JF-002', '采集软件通道丢包', 2, '通信异常',
   DATE_ADD(DATE_SUB(CURDATE(), INTERVAL 47 DAY), INTERVAL 14 HOUR),
   DATE_ADD(DATE_SUB(CURDATE(), INTERVAL 47 DAY), INTERVAL 17 HOUR),
   3.0, '采集主机 USB 总线供电不足导致通道间歇丢包', '改用带独立供电的 USB 集线器',
   'phm', NOW(), 'phm', NOW(), b'0', 0),
  -- 3006 jdA 无线表面肌电设备（2 条）
  (4213, 3006, 'F-JDA-001', '无线通道间歇丢包', 1, '通信异常',
   DATE_ADD(DATE_SUB(CURDATE(), INTERVAL 86 DAY), INTERVAL 13 HOUR),
   DATE_ADD(DATE_SUB(CURDATE(), INTERVAL 86 DAY), INTERVAL 14 HOUR),
   1.0, '2.4GHz 频段与实验室 Wi-Fi 相互干扰', '调整采集频道避开 Wi-Fi 信道',
   'phm', NOW(), 'phm', NOW(), b'0', 0),
  (4214, 3006, 'F-JDA-002', '采集盒电池续航不足', 1, '电池老化',
   DATE_ADD(DATE_SUB(CURDATE(), INTERVAL 29 DAY), INTERVAL 16 HOUR),
   DATE_ADD(DATE_SUB(CURDATE(), INTERVAL 29 DAY), INTERVAL 17 HOUR),
   1.0, '锂电池循环次数接近上限，容量衰减至 65%', '更换采集盒电池',
   'phm', NOW(), 'phm', NOW(), b'0', 0),
  -- 3007 QTDB 光学动捕设备（2 条）
  (4215, 3007, 'F-QTDB-001', '1 号相机标定漂移', 2, '标定失效',
   DATE_ADD(DATE_SUB(CURDATE(), INTERVAL 68 DAY), INTERVAL 9 HOUR),
   DATE_ADD(DATE_SUB(CURDATE(), INTERVAL 67 DAY), INTERVAL 13 HOUR),
   28.0, '相机支架受振动影响轻微位移，重建残差超限', '重新执行全场标定并加固相机支架',
   'phm', NOW(), 'phm', NOW(), b'0', 0),
  (4216, 3007, 'F-QTDB-002', '同步触发信号丢失', 3, '电气故障',
   DATE_ADD(DATE_SUB(CURDATE(), INTERVAL 22 DAY), INTERVAL 10 HOUR),
   DATE_ADD(DATE_SUB(CURDATE(), INTERVAL 22 DAY), INTERVAL 15 HOUR),
   5.0, '同步线缆接头氧化导致触发脉冲丢失', '更换同步线缆并清洁接头',
   'phm', NOW(), 'phm', NOW(), b'0', 0),
  -- 3008 CA2 三维测力跑台（2 条）
  (4217, 3008, 'F-CA2-001', '跑带张力下降打滑', 2, '磨损',
   DATE_ADD(DATE_SUB(CURDATE(), INTERVAL 79 DAY), INTERVAL 8 HOUR),
   DATE_ADD(DATE_SUB(CURDATE(), INTERVAL 79 DAY), INTERVAL 12 HOUR),
   4.0, '跑带长期使用伸长，前辊处出现打滑', '重新张紧跑带并调整前后辊平行度',
   'phm', NOW(), 'phm', NOW(), b'0', 0),
  (4218, 3008, 'F-CA2-002', '三维测力台零点漂移', 3, '传感器漂移',
   DATE_ADD(DATE_SUB(CURDATE(), INTERVAL 19 DAY), INTERVAL 14 HOUR),
   DATE_ADD(DATE_SUB(CURDATE(), INTERVAL 18 DAY), INTERVAL 20 HOUR),
   30.0, '压电式测力传感器受温漂影响，Fx 通道零点偏置超限', '执行全量程标定并加装温度补偿',
   'phm', NOW(), 'phm', NOW(), b'0', 0),
  -- 3009 3D打印机（2 条）
  (4219, 3009, 'F-3D-001', '喷嘴堵塞导致挤出不足', 2, '堵塞',
   DATE_ADD(DATE_SUB(CURDATE(), INTERVAL 58 DAY), INTERVAL 11 HOUR),
   DATE_ADD(DATE_SUB(CURDATE(), INTERVAL 58 DAY), INTERVAL 14 HOUR),
   3.0, '打印耗材含杂质，喷嘴内壁积碳', '更换喷嘴并清理热端',
   'phm', NOW(), 'phm', NOW(), b'0', 0),
  (4220, 3009, 'F-3D-002', '热床温度不达标', 1, '电气故障',
   DATE_ADD(DATE_SUB(CURDATE(), INTERVAL 24 DAY), INTERVAL 15 HOUR),
   DATE_ADD(DATE_SUB(CURDATE(), INTERVAL 24 DAY), INTERVAL 16 HOUR),
   1.0, '热床加热线端子接触电阻偏大', '重新压接端子',
   'phm', NOW(), 'phm', NOW(), b'0', 0);

-- ---------------------------------------------------------------------
-- 6. 与故障关联的纠正性维保记录（phm_maintenance_record，plan_flag = 0）
--    fault_id 直接引用第 5 节已插入的故障主键（不能改用
--    `(SELECT id FROM phm_fault_record ...)` 子查询 —— MySQL 不允许
--    INSERT 目标表的同时在子查询中读取同一张表）。对应关系标注在每行旁：
--      F-SLA-002   → 4202      F-VIB-001   → 4204
--      F-HWHSX-001 → 4207      F-CA2-002   → 4218
--    共 4 条：SLA 光源更换、VIB 轴承更换、HWHSX 加湿阀更换、CA2 测力台标定。
-- ---------------------------------------------------------------------
INSERT INTO `phm_maintenance_record`
  (`id`, `device_id`, `maint_no`, `maint_type`, `plan_flag`, `start_time`, `end_time`, `downtime_hours`,
   `cost`, `content`, `parts_replaced`, `fault_id`, `executor`, `result`, `source`,
   `creator`, `create_time`, `updater`, `update_time`, `deleted`, `tenant_id`)
VALUES
  (4151, 3001, 'CM-SLA-001', 'REPLACE', 0,
   DATE_ADD(DATE_SUB(CURDATE(), INTERVAL 62 DAY), INTERVAL 9 HOUR),
   DATE_ADD(DATE_SUB(CURDATE(), INTERVAL 61 DAY), INTERVAL 16 HOUR),
   32.0, 8600.00, '更换紫外光源模组，重新标定曝光时间与层厚参数', '紫外 LED 模组 ×1',
   4202,  -- F-SLA-002
   '张工', 'OK', 'MANUAL', 'phm', NOW(), 'phm', NOW(), b'0', 0),
  (4152, 3002, 'CM-VIB-001', 'REPLACE', 0,
   DATE_ADD(DATE_SUB(CURDATE(), INTERVAL 150 DAY), INTERVAL 10 HOUR),
   DATE_ADD(DATE_SUB(CURDATE(), INTERVAL 148 DAY), INTERVAL 12 HOUR),
   50.0, 3200.00, '更换驱动端轴承（SKF 6208），恢复润滑脂加注周期', '深沟球轴承 ×2 / 润滑脂 1kg',
   4204,  -- F-VIB-001
   '李工', 'OK', 'MANUAL', 'phm', NOW(), 'phm', NOW(), b'0', 0),
  (4153, 3003, 'CM-HWHSX-001', 'REPLACE', 0,
   DATE_ADD(DATE_SUB(CURDATE(), INTERVAL 74 DAY), INTERVAL 9 HOUR),
   DATE_ADD(DATE_SUB(CURDATE(), INTERVAL 73 DAY), INTERVAL 15 HOUR),
   30.0, 2400.00, '更换加湿阀并加装软化水预处理装置', '加湿阀 ×1 / 软水滤芯 ×1',
   4207,  -- F-HWHSX-001
   '王工', 'OK', 'MANUAL', 'phm', NOW(), 'phm', NOW(), b'0', 0),
  (4154, 3008, 'CM-CA2-001', 'CALIBRATE', 0,
   DATE_ADD(DATE_SUB(CURDATE(), INTERVAL 19 DAY), INTERVAL 14 HOUR),
   DATE_ADD(DATE_SUB(CURDATE(), INTERVAL 18 DAY), INTERVAL 20 HOUR),
   30.0, 5600.00, '三维测力台全量程标定并加装温度补偿', '标定工装耗材',
   4218,  -- F-CA2-002
   '李工', 'OK', 'MANUAL', 'phm', NOW(), 'phm', NOW(), b'0', 0);

-- ---------------------------------------------------------------------
-- 7. 健康评分规则（phm_rule）—— 一条默认规则
--    dim_weights / level_thresholds 为合法 JSON 字符串（单引号内直接写双引号）。
--    phm_rule.method 取值必须属于 HiMethodEnum，此处用默认的 COMBINED_WEIGHT。
-- ---------------------------------------------------------------------
INSERT INTO `phm_rule`
  (`id`, `rule_code`, `rule_name`, `category`, `method`, `dim_weights`, `ahp_matrix`, `level_thresholds`,
   `metric_bounds`, `window_days`, `rul_threshold`, `enabled`,
   `creator`, `create_time`, `updater`, `update_time`, `deleted`, `tenant_id`)
VALUES
  (3001, 'lab-default', '实验室设备默认健康评分规则', NULL, 'COMBINED_WEIGHT',
   '{"run":0.2727,"maint":0.2727,"fault":0.2727,"env":0.0909,"perf":0.0909}',
   NULL,
   '{"1":[90,100],"2":[75,90],"3":[60,75],"4":[40,60],"5":[0,40]}',
   '{"rms":[0,4.5],"kurtosis":[2.5,4.5],"temp":[15,70],"humidity":[30,90],"loadRatio":[0,1]}',
   180, 60, b'1',
   'phm', NOW(), 'phm', NOW(), b'0', 0);

-- ---------------------------------------------------------------------
-- 8. 健康评分结果（phm_health_index）—— 每台设备一条最新结果
--    hi_score 用确定性公式生成，health_level / degradation_stage 严格按
--    HealthLevelEnum（≥90优 ≥75良 ≥60中 ≥40差 <40故障）与
--    DegradationStageEnum（HI<60 → CRITICAL，HI≥75 且单调性<0.3 → NORMAL，其余 DEGRADING）推导。
--    sub_scores / top_factors / feature_snapshot 为 JSON 字符串，供前端雷达图与详情展示。
-- ---------------------------------------------------------------------
INSERT INTO `phm_health_index`
  (`id`, `device_id`, `calc_time`, `window_start`, `window_end`, `hi_score`, `health_level`,
   `degradation_stage`, `method`, `sub_scores`, `top_factors`, `feature_snapshot`,
   `monotonicity`, `trendability`, `robustness`, `model_version`,
   `creator`, `create_time`, `updater`, `update_time`, `deleted`, `tenant_id`)
SELECT
  3300 + (d.`id` - 3000)                                            AS `id`,
  d.`id`                                                            AS `device_id`,
  DATE_SUB(NOW(), INTERVAL 2 HOUR)                                  AS `calc_time`,
  DATE_SUB(DATE_SUB(CURDATE(), INTERVAL 180 DAY), INTERVAL 0 SECOND) AS `window_start`,
  DATE_SUB(CURDATE(), INTERVAL 0 SECOND)                            AS `window_end`,
  h.`hi`                                                            AS `hi_score`,
  CASE WHEN h.`hi` >= 90 THEN 1 WHEN h.`hi` >= 75 THEN 2 WHEN h.`hi` >= 60 THEN 3
       WHEN h.`hi` >= 40 THEN 4 ELSE 5 END                          AS `health_level`,
  CASE WHEN h.`hi` < 60 THEN 'CRITICAL'
       WHEN h.`hi` >= 75 AND h.`mono` < 0.30 THEN 'NORMAL'
       ELSE 'DEGRADING' END                                         AS `degradation_stage`,
  'COMBINED_WEIGHT'                                                 AS `method`,
  -- 维度得分也夹取到 [0,100]，避免 hi_score 偏高时算出 >100 的维度分
  CONCAT('{"run":',       LEAST(ROUND(h.`hi` + 5.4, 1), 100),
         ',"maint":',     LEAST(ROUND(h.`hi` - 3.1, 1), 100),
         ',"fault":',     LEAST(ROUND(h.`hi` - 4.7, 1), 100),
         ',"env":',       LEAST(ROUND(h.`hi` + 3.2, 1), 100),
         ',"perf":',      LEAST(ROUND(h.`hi` + 1.1, 1), 100), '}')   AS `sub_scores`,
  CONCAT('[{"name":"故障频次","contribution":-4.7,"suggestion":"缩短点检周期至 7 天"},',
         '{"name":"维保依从","contribution":-3.1,"suggestion":"按 PM 计划执行并留痕"}]') AS `top_factors`,
  CONCAT('{"mtbfHours":',   ROUND(1200 + MOD(d.`id` * 37, 900), 0),
         ',"mttrHours":',   ROUND(18 + MOD(d.`id` * 7, 25), 1),
         ',"envOverLimit":', 3 + MOD(d.`id`, 5),
         ',"abnormalDays":', 8 + MOD(d.`id` * 2, 7), '}')           AS `feature_snapshot`,
  h.`mono`                                                          AS `monotonicity`,
  ROUND(0.55 + MOD(d.`id`, 4) * 0.06, 2)                            AS `trendability`,
  ROUND(0.80 + MOD(d.`id`, 3) * 0.03, 2)                            AS `robustness`,
  'hi-combined-v1'                                                  AS `model_version`,
  'phm', NOW(), 'phm', NOW(), b'0', 0
FROM `phm_device` d
LEFT JOIN (
  SELECT 3001 AS did, 82.4 AS hi, 0.18 AS mono UNION ALL
  SELECT 3002, 61.8, 0.62 UNION ALL
  SELECT 3003, 68.5, 0.55 UNION ALL
  SELECT 3004, 88.1, 0.22 UNION ALL
  SELECT 3005, 91.3, 0.15 UNION ALL
  SELECT 3006, 86.7, 0.24 UNION ALL
  SELECT 3007, 71.2, 0.58 UNION ALL
  SELECT 3008, 66.4, 0.66 UNION ALL
  SELECT 3009, 74.6, 0.41
) h ON h.`did` = d.`id`
WHERE d.`id` BETWEEN 3001 AND 3009;

-- ---------------------------------------------------------------------
-- 9. 剩余寿命预测结果（phm_rul_prediction）—— 每台设备一条最新结果
--    degradation_model 必须属于 RulModelEnum；warning_level 属于 WarningLevelEnum。
--    model_code 与第 12 节的 phm_model 记录保持引用一致。
--    curve_json 为退化轨迹与预测区间 JSON（字段在 schema 中为 TEXT，供前端画图）。
-- ---------------------------------------------------------------------
INSERT INTO `phm_rul_prediction`
  (`id`, `device_id`, `calc_time`, `rul_value`, `rul_unit`, `rul_lower`, `rul_upper`, `confidence`,
   `health_index`, `failure_threshold`, `degradation_model`, `model_code`, `model_version`,
   `warning_level`, `params_json`, `metrics_json`, `percentiles`, `curve_json`, `suggestion`,
   `creator`, `create_time`, `updater`, `update_time`, `deleted`, `tenant_id`)
VALUES
  -- 3001 SLA（已发生光源故障，RUL 偏短 → 预警）
  (3401, 3001, DATE_SUB(NOW(), INTERVAL 1 HOUR), 96, 'DAY', 58, 152, 0.90, 82.4, 60, 'WIENER_NONLINEAR', 'wiener-nl-lab-v1', 'v1', 3,
   '{"mu":0.00042,"sigma":0.031,"beta":1.35,"x0":0.18,"threshold":0.40}',
   NULL, '{"p05":58,"p50":96,"p95":152}',
   '{"historyX":[0,30,60,90,120,150],"historyY":[0.18,0.22,0.27,0.33,0.38,0.44],"threshold":0.40,"note":"占位轨迹，待算法服务按真实数据回填"}',
   '预计 3 个月内触及失效阈值，建议优先安排光源与料槽温度链路点检', 'phm', NOW(), 'phm', NOW(), b'0', 0),
  -- 3002 VIB（早期退化，RUL 长 → 关注）
  (3402, 3002, DATE_SUB(NOW(), INTERVAL 1 HOUR), 268, 'DAY', 176, 382, 0.90, 61.8, 60, 'WIENER_NONLINEAR', 'wiener-nl-lab-v1', 'v1', 2,
   '{"mu":0.00018,"sigma":0.022,"beta":1.20,"x0":0.12,"threshold":0.40}',
   NULL, '{"p05":176,"p50":268,"p95":382}',
   '{"historyX":[0,30,60,90,120,150],"historyY":[0.12,0.14,0.17,0.20,0.23,0.26],"threshold":0.40,"note":"占位轨迹，待算法服务按真实数据回填"}',
   '轴承外圈退化处于早期，建议保持 30 天频谱比对频次', 'phm', NOW(), 'phm', NOW(), b'0', 0),
  -- 3003 HWHSX（加湿阀故障后恢复，关注）
  (3403, 3003, DATE_SUB(NOW(), INTERVAL 1 HOUR), 205, 'DAY', 128, 298, 0.90, 68.5, 60, 'WIENER', 'wiener-lab-v1', 'v1', 2,
   '{"mu":0.00026,"sigma":0.028,"beta":1.00,"x0":0.15,"threshold":0.40}',
   NULL, '{"p05":128,"p50":205,"p95":298}',
   '{"historyX":[0,30,60,90,120,150],"historyY":[0.15,0.18,0.21,0.25,0.28,0.31],"threshold":0.40,"note":"占位轨迹，待算法服务按真实数据回填"}',
   '加湿回路已恢复，建议复核水质并保持软化水预处理', 'phm', NOW(), 'phm', NOW(), b'0', 0),
  -- 3004 CPET（健康，RUL 长 → 正常）
  (3404, 3004, DATE_SUB(NOW(), INTERVAL 1 HOUR), 512, 'DAY', 362, 690, 0.90, 88.1, 60, 'WIENER', 'wiener-lab-v1', 'v1', 1,
   '{"mu":0.00011,"sigma":0.018,"beta":1.00,"x0":0.08,"threshold":0.40}',
   NULL, '{"p05":362,"p50":512,"p95":690}',
   '{"historyX":[0,30,60,90,120,150],"historyY":[0.08,0.10,0.11,0.13,0.14,0.16],"threshold":0.40,"note":"占位轨迹，待算法服务按真实数据回填"}',
   '状态良好，按年度校准周期执行即可', 'phm', NOW(), 'phm', NOW(), b'0', 0),
  -- 3005 Jellyfish（最优，RUL 最长 → 正常）
  (3405, 3005, DATE_SUB(NOW(), INTERVAL 1 HOUR), 648, 'DAY', 470, 862, 0.90, 91.3, 60, 'WIENER', 'wiener-lab-v1', 'v1', 1,
   '{"mu":0.00008,"sigma":0.015,"beta":1.00,"x0":0.06,"threshold":0.40}',
   NULL, '{"p05":470,"p50":648,"p95":862}',
   '{"historyX":[0,30,60,90,120,150],"historyY":[0.06,0.07,0.09,0.10,0.11,0.12],"threshold":0.40,"note":"占位轨迹，待算法服务按真实数据回填"}',
   '状态优秀，维持电极耗材定期更换制度', 'phm', NOW(), 'phm', NOW(), b'0', 0),
  -- 3006 jdA（良好 → 正常）
  (3406, 3006, DATE_SUB(NOW(), INTERVAL 1 HOUR), 596, 'DAY', 430, 792, 0.90, 86.7, 60, 'WIENER', 'wiener-lab-v1', 'v1', 1,
   '{"mu":0.00009,"sigma":0.016,"beta":1.00,"x0":0.07,"threshold":0.40}',
   NULL, '{"p05":430,"p50":596,"p95":792}',
   '{"historyX":[0,30,60,90,120,150],"historyY":[0.07,0.08,0.10,0.11,0.12,0.14],"threshold":0.40,"note":"占位轨迹，待算法服务按真实数据回填"}',
   '状态良好，注意采集盒电池循环次数', 'phm', NOW(), 'phm', NOW(), b'0', 0),
  -- 3007 QTDB（标定漂移 → 关注）
  (3407, 3007, DATE_SUB(NOW(), INTERVAL 1 HOUR), 180, 'DAY', 110, 262, 0.90, 71.2, 60, 'WIENER', 'wiener-lab-v1', 'v1', 2,
   '{"mu":0.00029,"sigma":0.030,"beta":1.00,"x0":0.16,"threshold":0.40}',
   NULL, '{"p05":110,"p50":180,"p95":262}',
   '{"historyX":[0,30,60,90,120,150],"historyY":[0.16,0.19,0.23,0.27,0.30,0.34],"threshold":0.40,"note":"占位轨迹，待算法服务按真实数据回填"}',
   '建议每季度全场标定一次，并加固相机支架', 'phm', NOW(), 'phm', NOW(), b'0', 0),
  -- 3008 CA2（测力台漂移 → 关注）
  (3408, 3008, DATE_SUB(NOW(), INTERVAL 1 HOUR), 142, 'DAY', 82, 216, 0.90, 66.4, 60, 'WIENER_NONLINEAR', 'wiener-nl-lab-v1', 'v1', 2,
   '{"mu":0.00036,"sigma":0.033,"beta":1.28,"x0":0.19,"threshold":0.40}',
   NULL, '{"p05":82,"p50":142,"p95":216}',
   '{"historyX":[0,30,60,90,120,150],"historyY":[0.19,0.23,0.28,0.33,0.37,0.42],"threshold":0.40,"note":"占位轨迹，待算法服务按真实数据回填"}',
   '测力台零点漂移偏大，建议 1 个月内复检标定并检查跑带张力', 'phm', NOW(), 'phm', NOW(), b'0', 0),
  -- 3009 3D打印机（喷嘴故障后恢复，关注）
  (3409, 3009, DATE_SUB(NOW(), INTERVAL 1 HOUR), 232, 'DAY', 150, 336, 0.90, 74.6, 60, 'WIENER', 'wiener-lab-v1', 'v1', 2,
   '{"mu":0.00021,"sigma":0.025,"beta":1.00,"x0":0.13,"threshold":0.40}',
   NULL, '{"p05":150,"p50":232,"p95":336}',
   '{"historyX":[0,30,60,90,120,150],"historyY":[0.13,0.16,0.19,0.22,0.25,0.28],"threshold":0.40,"note":"占位轨迹，待算法服务按真实数据回填"}',
   '更换喷嘴后状态恢复，建议使用前过滤耗材', 'phm', NOW(), 'phm', NOW(), b'0', 0);

-- ---------------------------------------------------------------------
-- 10. 健康告警（phm_alarm）
--     alarm_type 属于 AlarmTypeEnum；status 属于 AlarmStatusEnum（0未处理/1已处理/2已忽略）。
--     handle_by = 1（yudao 默认管理员用户编号）。
-- ---------------------------------------------------------------------
INSERT INTO `phm_alarm`
  (`id`, `device_id`, `alarm_type`, `level`, `message`, `trigger_time`, `metric_value`, `threshold`,
   `status`, `handle_by`, `handle_time`, `handle_remark`,
   `creator`, `create_time`, `updater`, `update_time`, `deleted`, `tenant_id`)
VALUES
  (3501, 3001, 'FAULT_PREDICTED', 4, '光固化3D打印机紫外光机功率衰减至阈值以下，预测 30 天内可能停机', DATE_SUB(NOW(), INTERVAL 6 DAY), 36.5, 45.0, 0, NULL, NULL, NULL, 'phm', NOW(), 'phm', NOW(), b'0', 0),
  (3502, 3001, 'HI_DROP',         3, '光固化3D打印机健康指数较上周期下降 12.6 分', DATE_SUB(NOW(), INTERVAL 5 DAY), 82.4, 95.0, 1, 1, DATE_SUB(NOW(), INTERVAL 4 DAY), '已更换紫外光源模组并复测', 'phm', NOW(), 'phm', NOW(), b'0', 0),
  (3503, 3002, 'TREND_ABNORMAL',  3, '振动实验台包络谱出现 BPFO 特征频率，退化趋势异常', DATE_SUB(NOW(), INTERVAL 4 DAY), 0.62, 0.30, 0, NULL, NULL, NULL, 'phm', NOW(), 'phm', NOW(), b'0', 0),
  (3504, 3002, 'RUL_SHORT',       2, '振动实验台剩余寿命预测低于 300 天', DATE_SUB(NOW(), INTERVAL 3 DAY), 268.0, 300.0, 2, 1, DATE_SUB(NOW(), INTERVAL 3 DAY), '误报，属早期退化正常范围，已忽略', 'phm', NOW(), 'phm', NOW(), b'0', 0),
  (3505, 3003, 'HI_LOW',          3, '温湿度与水域模拟调节模块健康指数 68.5 低于良好阈值 75', DATE_SUB(NOW(), INTERVAL 4 DAY), 68.5, 75.0, 1, 1, DATE_SUB(NOW(), INTERVAL 3 DAY), '更换加湿阀，湿度控制恢复正常', 'phm', NOW(), 'phm', NOW(), b'0', 0),
  (3506, 3003, 'DATA_MISSING',    1, '温湿度与水域模拟调节模块湿度测点连续 2 天无数据上报', DATE_SUB(NOW(), INTERVAL 9 DAY), 2.0, 1.0, 2, 1, DATE_SUB(NOW(), INTERVAL 8 DAY), '采集网关重启导致，已忽略', 'phm', NOW(), 'phm', NOW(), b'0', 0),
  (3507, 3007, 'TREND_ABNORMAL',  2, '光学动捕设备标定残差持续增大，退化趋势异常', DATE_SUB(NOW(), INTERVAL 2 DAY), 0.58, 0.30, 0, NULL, NULL, NULL, 'phm', NOW(), 'phm', NOW(), b'0', 0),
  (3508, 3008, 'FAULT_PREDICTED', 3, '三维测力跑台测力台零点漂移，预测 60 天内需标定', DATE_SUB(NOW(), INTERVAL 2 DAY), 66.4, 75.0, 0, NULL, NULL, NULL, 'phm', NOW(), 'phm', NOW(), b'0', 0),
  (3509, 3008, 'HI_DROP',         2, '三维测力跑台健康指数较上周期下降 8.9 分', DATE_SUB(NOW(), INTERVAL 1 DAY), 66.4, 75.3, 0, NULL, NULL, NULL, 'phm', NOW(), 'phm', NOW(), b'0', 0),
  (3510, 3009, 'HI_LOW',          2, '3D打印机健康指数 74.6 低于良好阈值 75', DATE_SUB(NOW(), INTERVAL 1 DAY), 74.6, 75.0, 0, NULL, NULL, NULL, 'phm', NOW(), 'phm', NOW(), b'0', 0);

-- ---------------------------------------------------------------------
-- 11. 数据集登记（phm_dataset）
--     source 取值域见 schema 注释：NASA|FEMTO|XJTU|FIELD|SYNTHETIC。
--     download_url 使用真实地址（任务书给定）。
-- ---------------------------------------------------------------------
INSERT INTO `phm_dataset`
  (`id`, `dataset_code`, `dataset_name`, `source`, `device_category`, `unit`, `channel_count`, `unit_count`,
   `storage_path`, `download_url`, `description`,
   `creator`, `create_time`, `updater`, `update_time`, `deleted`, `tenant_id`)
VALUES
  (3001, 'C-MAPSS-FD001', 'NASA C-MAPSS 涡扇发动机退化数据集 FD001', 'NASA', '旋转机械', 'CYCLE', 14, 100,
   '/data/phm/datasets/C-MAPSS-FD001', 'https://data.nasa.gov/docs/legacy/CMAPSSData.zip',
   '21 个传感器通道 + 3 个操作条件通道，FD001 为单一工况单一故障模式，训练集 100 台发动机、测试集 100 台，用于 RUL 回归基线。',
   'phm', NOW(), 'phm', NOW(), b'0', 0),
  (3002, 'N-CMAPSS', 'NASA N-CMAPSS 新一代涡扇发动机数据集', 'NASA', '旋转机械', 'CYCLE', 14, 9,
   '/data/phm/datasets/N-CMAPSS', 'https://doi.org/10.3390/data6010005',
   '在 C-MAPSS 仿真基础上引入真实飞行剖面与更复杂工况，适合验证域自适应与迁移学习类 RUL 方法。',
   'phm', NOW(), 'phm', NOW(), b'0', 0),
  (3003, 'XJTU-SY', '西安交通大学 XJTU-SY 滚动轴承加速寿命试验数据集', 'XJTU', '旋转机械', 'CYCLE', 2, 15,
   '/data/phm/datasets/XJTU-SY', 'https://github.com/WangBiaoXJTU/xjtu-sy-bearing-datasets',
   '15 套轴承全寿命加速退化试验，水平/垂直双向振动信号，采样率 25.6kHz，适合轴承 RUL 与退化特征提取验证。',
   'phm', NOW(), 'phm', NOW(), b'0', 0),
  (3004, 'PRONOSTIA', 'FEMTO-ST PRONOSTIA 轴承退化数据集', 'FEMTO', '旋转机械', 'HOUR', 2, 17,
   '/data/phm/datasets/PRONOSTIA', 'https://ti.arc.nasa.gov/tech/dash/groups/pcoe/prognostic-data-repository/',
   'IEEE PHM 2012 数据挑战赛数据集，17 套轴承在三种工况下的加速退化试验，含振动与温度信号，是 RUL 评测的标准基准之一。',
   'phm', NOW(), 'phm', NOW(), b'0', 0),
  (3005, 'LAB-LOWFREQ', '实验室低频设备运行/维保/故障数据集', 'FIELD', '环境模拟设备', 'DAY', NULL, 9,
   '/data/phm/datasets/LAB-LOWFREQ', NULL,
   '本实验室 9 台设备（SLA/VIB/HWHSX/CPET/Jellyfish/jdA/QTDB/CA2/3D）的日运行记录、维保记录与故障历史，'
   '按 phm_run_log / phm_maintenance_record / phm_fault_record 三表组织，用于低频设备健康度与可靠性（MTBF/MTTR/可用度）建模。',
   'phm', NOW(), 'phm', NOW(), b'0', 0);

-- ---------------------------------------------------------------------
-- 12. 模型注册（phm_model）
--     status = 4（已发布，ModelStatusEnum.PUBLISHED）。
--     ★ metrics_json 一律为 NULL 或 '{}'：**不编造任何精度数字**，
--       待算法服务用真实数据训练后回填（docs/05-API契约.md 第 4 节的示例数值仅供接口格式参考）。
--     algorithm_type 必须属于 AlgorithmTypeEnum / RulModelEnum（二者对 CNN_LSTM 写法一致）。
-- ---------------------------------------------------------------------
INSERT INTO `phm_model`
  (`id`, `model_code`, `model_name`, `algorithm_type`, `task_type`, `device_category`, `dataset_code`,
   `version`, `status`, `params_json`, `metrics_json`, `artifact_path`, `remark`,
   `train_start_time`, `train_end_time`, `published_time`,
   `creator`, `create_time`, `updater`, `update_time`, `deleted`, `tenant_id`)
VALUES
  (3001, 'wiener-nl-lab-v1', '非线性 Wiener 实验室设备 RUL 模型', 'WIENER_NONLINEAR', 'RUL', '环境模拟设备', 'LAB-LOWFREQ',
   'v1', 4,
   '{"process":"nonlinear","driftForm":"mu*t^beta","diffusion":"sigma*B(t)","thresholdSource":"phm_rule.rul_threshold","fht":"inverse-gaussian","confidence":0.9}',
   NULL, 'algo/artifacts/wiener-nl-lab-v1',
   'metrics 待真实数据训练后回填（不要编造精度数字）',
   DATE_SUB(NOW(), INTERVAL 12 DAY), DATE_SUB(NOW(), INTERVAL 12 DAY), DATE_SUB(NOW(), INTERVAL 11 DAY),
   'phm', NOW(), 'phm', NOW(), b'0', 0),
  (3002, 'wiener-lab-v1', '线性 Wiener 实验室设备 RUL 模型', 'WIENER', 'RUL', '医学检测仪器', 'LAB-LOWFREQ',
   'v1', 4,
   '{"process":"linear","drift":"mu","diffusion":"sigma","thresholdSource":"phm_rule.rul_threshold","fht":"inverse-gaussian","confidence":0.9}',
   NULL, 'algo/artifacts/wiener-lab-v1',
   'metrics 待真实数据训练后回填（不要编造精度数字）',
   DATE_SUB(NOW(), INTERVAL 12 DAY), DATE_SUB(NOW(), INTERVAL 12 DAY), DATE_SUB(NOW(), INTERVAL 11 DAY),
   'phm', NOW(), 'phm', NOW(), b'0', 0),
  (3003, 'cnn-lstm-fd001-v1', 'CNN-LSTM 涡扇发动机 RUL 模型', 'CNN_LSTM', 'RUL', '旋转机械', 'C-MAPSS-FD001',
   'v1', 4,
   '{"window":30,"channels":14,"hidden":64,"dropout":0.2,"lr":0.001,"epochs":80,"batchSize":64,"normalization":"z-score","targetPiecewiseRul":125}',
   NULL, 'algo/artifacts/cnn-lstm-fd001-v1',
   'metrics 待真实数据训练后回填（不要编造精度数字）',
   DATE_SUB(NOW(), INTERVAL 9 DAY), DATE_SUB(NOW(), INTERVAL 9 DAY), DATE_SUB(NOW(), INTERVAL 8 DAY),
   'phm', NOW(), 'phm', NOW(), b'0', 0),
  (3004, 'similarity-xjtu-bear-v1', 'XJTU-SY 轴承退化轨迹相似度匹配模型', 'SIMILARITY', 'RUL', '旋转机械', 'XJTU-SY',
   'v1', 4,
   '{"distance":"DTW","feature":"rms+kurtosis","librarySize":15,"knn":3,"normalization":"z-score"}',
   NULL, 'algo/artifacts/similarity-xjtu-bear-v1',
   'metrics 待真实数据训练后回填（不要编造精度数字）',
   DATE_SUB(NOW(), INTERVAL 6 DAY), DATE_SUB(NOW(), INTERVAL 6 DAY), DATE_SUB(NOW(), INTERVAL 5 DAY),
   'phm', NOW(), 'phm', NOW(), b'0', 0),
  (3005, 'weibull-lab-lowfreq-v1', '实验室低频设备 Weibull 可靠性模型', 'WEIBULL', 'BOTH', '环境模拟设备', 'LAB-LOWFREQ',
   'v1', 4,
   '{"estimation":"MLE","censoring":"right","distribution":"weibull-2p","outputs":["beta","eta","mtbf","b10","b50"],"availability":true}',
   '{}', 'algo/artifacts/weibull-lab-lowfreq-v1',
   'metrics 待真实数据训练后回填（不要编造精度数字）',
   DATE_SUB(NOW(), INTERVAL 4 DAY), DATE_SUB(NOW(), INTERVAL 4 DAY), DATE_SUB(NOW(), INTERVAL 3 DAY),
   'phm', NOW(), 'phm', NOW(), b'0', 0);

-- ---------------------------------------------------------------------
-- 13. 自增主键对齐
--     上述显式 ID 均落在 3001~4220 区间，这里把自增值抬到安全水位，
--     避免后续接口新增设备 / 新增运行记录时与演示数据撞号。
--     仅当现有自增值小于目标值时才实际抬高（GREATEST 语义）。
-- ---------------------------------------------------------------------
ALTER TABLE `phm_device`             AUTO_INCREMENT = 30000;
ALTER TABLE `phm_sensor`             AUTO_INCREMENT = 30000;
ALTER TABLE `phm_run_log`            AUTO_INCREMENT = 30000;
ALTER TABLE `phm_maintenance_record` AUTO_INCREMENT = 30000;
ALTER TABLE `phm_fault_record`       AUTO_INCREMENT = 30000;
ALTER TABLE `phm_rule`               AUTO_INCREMENT = 30000;
ALTER TABLE `phm_health_index`       AUTO_INCREMENT = 30000;
ALTER TABLE `phm_rul_prediction`     AUTO_INCREMENT = 30000;
ALTER TABLE `phm_alarm`              AUTO_INCREMENT = 30000;
ALTER TABLE `phm_dataset`            AUTO_INCREMENT = 30000;
ALTER TABLE `phm_model`              AUTO_INCREMENT = 30000;

-- =====================================================================
--  回滚脚本（按 ID 段删除，事务包裹）
--  执行方式：mysql -uroot -p yudao < phm_demo_data_rollback.sql
--  说明：按「先子表后主表」顺序删除；phm_* 表均为逻辑删除表，
--        这里做物理删除以便脚本可重复执行。
--        注意：本脚本只删演示数据，不删表结构（表结构回滚请重新执行 phm_schema.sql）。
-- =====================================================================
-- START TRANSACTION;
--   -- 1) 结果 / 明细类
--   DELETE FROM `phm_alarm`            WHERE `id` BETWEEN 3501 AND 3599;
--   DELETE FROM `phm_rul_prediction`   WHERE `id` BETWEEN 3401 AND 3499;
--   DELETE FROM `phm_health_index`     WHERE `id` BETWEEN 3301 AND 3399;
--   DELETE FROM `phm_run_log`          WHERE `id` BETWEEN 3901 AND 4899;
--   DELETE FROM `phm_maintenance_record` WHERE `id` BETWEEN 4101 AND 4399;
--   DELETE FROM `phm_fault_record`     WHERE `id` BETWEEN 4201 AND 4299;
--   DELETE FROM `phm_sensor`           WHERE `id` BETWEEN 3101 AND 3199;
--   -- 2) 配置类
--   DELETE FROM `phm_rule`             WHERE `id` BETWEEN 3001 AND 3099 AND `rule_code` = 'lab-default';
--   DELETE FROM `phm_model`            WHERE `id` BETWEEN 3001 AND 3099;
--   DELETE FROM `phm_dataset`          WHERE `id` BETWEEN 3001 AND 3099;
--   -- 3) 主表最后删（避免残留引用）
--   DELETE FROM `phm_device`           WHERE `id` BETWEEN 3001 AND 3099;
-- COMMIT;
--
-- -- 校验（应全部为 0）
-- SELECT 'phm_device' t, COUNT(*) c FROM `phm_device` WHERE `id` BETWEEN 3001 AND 3099
-- UNION ALL SELECT 'phm_run_log',          COUNT(*) FROM `phm_run_log`          WHERE `id` BETWEEN 3901 AND 4899
-- UNION ALL SELECT 'phm_maintenance_record', COUNT(*) FROM `phm_maintenance_record` WHERE `id` BETWEEN 4101 AND 4399
-- UNION ALL SELECT 'phm_fault_record',     COUNT(*) FROM `phm_fault_record`     WHERE `id` BETWEEN 4201 AND 4299
-- UNION ALL SELECT 'phm_health_index',     COUNT(*) FROM `phm_health_index`     WHERE `id` BETWEEN 3301 AND 3399
-- UNION ALL SELECT 'phm_rul_prediction',   COUNT(*) FROM `phm_rul_prediction`   WHERE `id` BETWEEN 3401 AND 3499
-- UNION ALL SELECT 'phm_alarm',            COUNT(*) FROM `phm_alarm`            WHERE `id` BETWEEN 3501 AND 3599
-- UNION ALL SELECT 'phm_model',            COUNT(*) FROM `phm_model`            WHERE `id` BETWEEN 3001 AND 3099
-- UNION ALL SELECT 'phm_dataset',          COUNT(*) FROM `phm_dataset`          WHERE `id` BETWEEN 3001 AND 3099;
-- =====================================================================
