-- =====================================================================
--  PHM 模块 · 测点（phm_sensor）种子数据
-- ---------------------------------------------------------------------
--  【本文件由 tools/gen_param_artifacts.py 自动生成，请勿手工修改】
--  数据源：algo/phm/paramspec.py（设备参数库，单一事实源）
--  内容  ：4 台演示设备的最小可行参数集 + 扩展参数（仅可采集项；
--            「单次打印成功率」等人工统计指标不进测点表）
--  依赖  ：phm_schema.sql（phm_device / phm_sensor 已建）；phm_demo_data.sql 已插入设备
--  关联  ：按 `device_code` 关联 `phm_device`（tenant_id=0），脚本内**不硬编码设备自增 ID**
--  范围  ：仅处理 tenant_id = 0 的 4 台演示设备（SLA / VIB / CA2 / 3D）
--  执行  ：mysql -uroot -p yudao < phm_sensor_seed.sql
--  幂等  ：先删除本脚本在【同一租户 + 这 4 台设备】下的测点，再插入（可重复执行）
-- =====================================================================
SET NAMES utf8mb4;

-- ---------------------------------------------------------------------
-- 0. 前置校验：4 台演示设备必须已存在（期望 demo_devices_found = 4）
-- ---------------------------------------------------------------------
SELECT COUNT(*) AS demo_devices_found FROM `phm_device`
 WHERE `tenant_id` = 0 AND `deleted` = b'0'
   AND `device_code` IN ('SLA', 'VIB', 'CA2', '3D');

-- ---------------------------------------------------------------------
-- 1. 幂等清理：**限定 tenant_id + 本脚本负责的演示设备 + 编码前缀**
--    （不再对全库按前缀删除，避免误删其他租户或其他设备的测点）
-- ---------------------------------------------------------------------
DELETE FROM `phm_sensor`
 WHERE `tenant_id` = 0
   AND `device_id` IN (SELECT `id` FROM `phm_device`
        WHERE `tenant_id` = 0 AND `deleted` = b'0'
          AND `device_code` IN ('SLA', 'VIB', 'CA2', '3D'))
   AND (`sensor_code` LIKE 'SLA-%' OR `sensor_code` LIKE 'FRC-%'
        OR `sensor_code` LIKE 'EXO-%' OR `sensor_code` LIKE 'GEN-%');

-- ---------------------------------------------------------------------
-- 光固化3D打印机（device_code=SLA）· 光固化 3D 打印机（SLA/DLP/LCD） · 10 个测点
--   通过 device_code 关联 phm_device；设备不存在时本段不会插入任何行（不会产生孤儿测点）
-- ---------------------------------------------------------------------
INSERT INTO `phm_sensor` (`device_id`, `sensor_code`, `sensor_name`, `sensor_type`, `metric_key`, `unit`, `sample_rate`, `position`, `normal_range`, `enabled`, `creator`, `updater`, `deleted`, `tenant_id`)
SELECT d.id, v.sensor_code, v.sensor_name, v.sensor_type, v.metric_key,
       v.unit, v.sample_rate, v.position, v.normal_range, v.enabled,
       'gen-param-artifacts', NULL, b'0', 0
FROM (
  SELECT 'SLA-UV_INTENSITY_MW-01' AS sensor_code, 'UV 光强' AS sensor_name, 'LIGHT' AS sensor_type, 'uv_intensity_mw' AS metric_key, 'mW/cm²' AS unit, NULL AS sample_rate, '树脂槽上方' AS position, '[24.25,25.75]' AS normal_range, 1 AS enabled
  UNION ALL
  SELECT 'SLA-LAYER_HEIGHT_DEV_UM-02' AS sensor_code, '打印层高偏差' AS sensor_name, 'POSITION' AS sensor_type, 'layer_height_dev_um' AS metric_key, 'μm' AS unit, NULL AS sample_rate, 'Z 轴光栅/编码器' AS position, '[1.64,2.36]' AS normal_range, 1 AS enabled
  UNION ALL
  SELECT 'SLA-Z_AXIS_CURRENT_A-03' AS sensor_code, 'Z 轴电机电流（峰值）' AS sensor_name, 'CURRENT' AS sensor_type, 'z_axis_current_a' AS metric_key, 'A' AS unit, 1000 AS sample_rate, 'Z 轴电机驱动器' AS position, '[1.145,1.355]' AS normal_range, 1 AS enabled
  UNION ALL
  SELECT 'SLA-LAYER_EXPOSURE_MS-04' AS sensor_code, '单层曝光时间' AS sensor_name, 'TIME' AS sensor_type, 'layer_exposure_ms' AS metric_key, 'ms' AS unit, NULL AS sample_rate, NULL AS position, '[2.44,2.56]' AS normal_range, 1 AS enabled
  UNION ALL
  SELECT 'SLA-PRINT_HOURS-05' AS sensor_code, '累计打印小时' AS sensor_name, 'TIME' AS sensor_type, 'print_hours' AS metric_key, 'h' AS unit, NULL AS sample_rate, NULL AS position, '[497,503]' AS normal_range, 1 AS enabled
  UNION ALL
  SELECT 'SLA-Z_AXIS_VIBRATION_G-06' AS sensor_code, 'Z 轴振动（加速度）' AS sensor_name, 'VIBRATION' AS sensor_type, 'z_axis_vibration_g' AS metric_key, 'g' AS unit, 2000 AS sample_rate, 'Z 轴滑块' AS position, '[0.062,0.098]' AS normal_range, 1 AS enabled
  UNION ALL
  SELECT 'SLA-RECOAT_TIME_S-07' AS sensor_code, '重涂（recoat）时间' AS sensor_name, 'TIME' AS sensor_type, 'recoat_time_s' AS metric_key, 's' AS unit, NULL AS sample_rate, NULL AS position, '[3.9,4.5]' AS normal_range, 1 AS enabled
  UNION ALL
  SELECT 'SLA-LCD_BLACK_RATIO-08' AS sensor_code, 'LCD 亮/暗像素比' AS sensor_name, 'LIGHT' AS sensor_type, 'lcd_black_ratio' AS metric_key, '%' AS unit, NULL AS sample_rate, NULL AS position, '[98.75,99.65]' AS normal_range, 1 AS enabled
  UNION ALL
  SELECT 'SLA-RESIN_TEMP_C-09' AS sensor_code, '树脂槽温度' AS sensor_name, 'TEMPERATURE' AS sensor_type, 'resin_temp_c' AS metric_key, '℃' AS unit, 1 AS sample_rate, NULL AS position, '[23.3,28.7]' AS normal_range, 1 AS enabled
  UNION ALL
  SELECT 'SLA-RESIN_VISCOSITY_MPAS-10' AS sensor_code, '树脂黏度' AS sensor_name, 'VISCOSITY' AS sensor_type, 'resin_viscosity_mpas' AS metric_key, 'mPa·s' AS unit, NULL AS sample_rate, NULL AS position, '[168,192]' AS normal_range, 1 AS enabled
) v
JOIN `phm_device` d ON d.`device_code` = 'SLA'
 AND d.`tenant_id` = 0 AND d.`deleted` = b'0';

-- ---------------------------------------------------------------------
-- 振动实验台（device_code=VIB）· 力测试台（材料/结构力学试验） · 8 个测点
--   通过 device_code 关联 phm_device；设备不存在时本段不会插入任何行（不会产生孤儿测点）
-- ---------------------------------------------------------------------
INSERT INTO `phm_sensor` (`device_id`, `sensor_code`, `sensor_name`, `sensor_type`, `metric_key`, `unit`, `sample_rate`, `position`, `normal_range`, `enabled`, `creator`, `updater`, `deleted`, `tenant_id`)
SELECT d.id, v.sensor_code, v.sensor_name, v.sensor_type, v.metric_key,
       v.unit, v.sample_rate, v.position, v.normal_range, v.enabled,
       'gen-param-artifacts', NULL, b'0', 0
FROM (
  SELECT 'FRC-LOAD_CELL_ZERO_DRIFT_N-01' AS sensor_code, '力传感器零点漂移' AS sensor_name, 'PRESSURE' AS sensor_type, 'load_cell_zero_drift_n' AS metric_key, 'N' AS unit, NULL AS sample_rate, '力传感器' AS position, '[0.29,0.41]' AS normal_range, 1 AS enabled
  UNION ALL
  SELECT 'FRC-DISPLACEMENT_ERROR_UM-02' AS sensor_code, '位移误差' AS sensor_name, 'POSITION' AS sensor_type, 'displacement_error_um' AS metric_key, 'μm' AS unit, NULL AS sample_rate, '作动器编码器' AS position, '[2.55,3.45]' AS normal_range, 1 AS enabled
  UNION ALL
  SELECT 'FRC-ACTUATOR_CURRENT_A-03' AS sensor_code, '作动器电流' AS sensor_name, 'CURRENT' AS sensor_type, 'actuator_current_a' AS metric_key, 'A' AS unit, 1000 AS sample_rate, '作动器驱动器' AS position, '[6.14,6.86]' AS normal_range, 1 AS enabled
  UNION ALL
  SELECT 'FRC-LOAD_CELL_SENSITIVITY_MV-04' AS sensor_code, '力传感器灵敏度' AS sensor_name, 'VOLTAGE' AS sensor_type, 'load_cell_sensitivity_mv_v' AS metric_key, 'mV/V' AS unit, NULL AS sample_rate, '力传感器' AS position, '[1.97,2.03]' AS normal_range, 1 AS enabled
  UNION ALL
  SELECT 'FRC-CYCLE_COUNT-05' AS sensor_code, '累计循环次数' AS sensor_name, 'SWITCH' AS sensor_type, 'cycle_count' AS metric_key, '次' AS unit, NULL AS sample_rate, NULL AS position, '[79997,80003]' AS normal_range, 1 AS enabled
  UNION ALL
  SELECT 'FRC-FRAME_TEMP_C-06' AS sensor_code, '机架温度' AS sensor_name, 'TEMPERATURE' AS sensor_type, 'frame_temp_c' AS metric_key, '℃' AS unit, 1 AS sample_rate, NULL AS position, '[24.4,31.6]' AS normal_range, 1 AS enabled
  UNION ALL
  SELECT 'FRC-HYDRAULIC_PRESSURE_MPA-07' AS sensor_code, '液压压力' AS sensor_name, 'PRESSURE' AS sensor_type, 'hydraulic_pressure_mpa' AS metric_key, 'MPa' AS unit, 100 AS sample_rate, NULL AS position, '[11.55,12.45]' AS normal_range, 1 AS enabled
  UNION ALL
  SELECT 'FRC-NOISE_RMS_N-08' AS sensor_code, '噪声 RMS（力信号）' AS sensor_name, 'VIBRATION' AS sensor_type, 'noise_rms_n' AS metric_key, 'N' AS unit, 2000 AS sample_rate, NULL AS position, '[0.75,1.05]' AS normal_range, 1 AS enabled
) v
JOIN `phm_device` d ON d.`device_code` = 'VIB'
 AND d.`tenant_id` = 0 AND d.`deleted` = b'0';

-- ---------------------------------------------------------------------
-- 三维测力跑台（device_code=CA2）· 力测试台（材料/结构力学试验） · 8 个测点
--   通过 device_code 关联 phm_device；设备不存在时本段不会插入任何行（不会产生孤儿测点）
-- ---------------------------------------------------------------------
INSERT INTO `phm_sensor` (`device_id`, `sensor_code`, `sensor_name`, `sensor_type`, `metric_key`, `unit`, `sample_rate`, `position`, `normal_range`, `enabled`, `creator`, `updater`, `deleted`, `tenant_id`)
SELECT d.id, v.sensor_code, v.sensor_name, v.sensor_type, v.metric_key,
       v.unit, v.sample_rate, v.position, v.normal_range, v.enabled,
       'gen-param-artifacts', NULL, b'0', 0
FROM (
  SELECT 'FRC-LOAD_CELL_ZERO_DRIFT_N-01' AS sensor_code, '力传感器零点漂移' AS sensor_name, 'PRESSURE' AS sensor_type, 'load_cell_zero_drift_n' AS metric_key, 'N' AS unit, NULL AS sample_rate, '力传感器' AS position, '[0.29,0.41]' AS normal_range, 1 AS enabled
  UNION ALL
  SELECT 'FRC-DISPLACEMENT_ERROR_UM-02' AS sensor_code, '位移误差' AS sensor_name, 'POSITION' AS sensor_type, 'displacement_error_um' AS metric_key, 'μm' AS unit, NULL AS sample_rate, '作动器编码器' AS position, '[2.55,3.45]' AS normal_range, 1 AS enabled
  UNION ALL
  SELECT 'FRC-ACTUATOR_CURRENT_A-03' AS sensor_code, '作动器电流' AS sensor_name, 'CURRENT' AS sensor_type, 'actuator_current_a' AS metric_key, 'A' AS unit, 1000 AS sample_rate, '作动器驱动器' AS position, '[6.14,6.86]' AS normal_range, 1 AS enabled
  UNION ALL
  SELECT 'FRC-LOAD_CELL_SENSITIVITY_MV-04' AS sensor_code, '力传感器灵敏度' AS sensor_name, 'VOLTAGE' AS sensor_type, 'load_cell_sensitivity_mv_v' AS metric_key, 'mV/V' AS unit, NULL AS sample_rate, '力传感器' AS position, '[1.97,2.03]' AS normal_range, 1 AS enabled
  UNION ALL
  SELECT 'FRC-CYCLE_COUNT-05' AS sensor_code, '累计循环次数' AS sensor_name, 'SWITCH' AS sensor_type, 'cycle_count' AS metric_key, '次' AS unit, NULL AS sample_rate, NULL AS position, '[79997,80003]' AS normal_range, 1 AS enabled
  UNION ALL
  SELECT 'FRC-FRAME_TEMP_C-06' AS sensor_code, '机架温度' AS sensor_name, 'TEMPERATURE' AS sensor_type, 'frame_temp_c' AS metric_key, '℃' AS unit, 1 AS sample_rate, NULL AS position, '[24.4,31.6]' AS normal_range, 1 AS enabled
  UNION ALL
  SELECT 'FRC-HYDRAULIC_PRESSURE_MPA-07' AS sensor_code, '液压压力' AS sensor_name, 'PRESSURE' AS sensor_type, 'hydraulic_pressure_mpa' AS metric_key, 'MPa' AS unit, 100 AS sample_rate, NULL AS position, '[11.55,12.45]' AS normal_range, 1 AS enabled
  UNION ALL
  SELECT 'FRC-NOISE_RMS_N-08' AS sensor_code, '噪声 RMS（力信号）' AS sensor_name, 'VIBRATION' AS sensor_type, 'noise_rms_n' AS metric_key, 'N' AS unit, 2000 AS sample_rate, NULL AS position, '[0.75,1.05]' AS normal_range, 1 AS enabled
) v
JOIN `phm_device` d ON d.`device_code` = 'CA2'
 AND d.`tenant_id` = 0 AND d.`deleted` = b'0';

-- ---------------------------------------------------------------------
-- 3D打印机（device_code=3D）· 光固化 3D 打印机（SLA/DLP/LCD） · 10 个测点
--   通过 device_code 关联 phm_device；设备不存在时本段不会插入任何行（不会产生孤儿测点）
-- ---------------------------------------------------------------------
INSERT INTO `phm_sensor` (`device_id`, `sensor_code`, `sensor_name`, `sensor_type`, `metric_key`, `unit`, `sample_rate`, `position`, `normal_range`, `enabled`, `creator`, `updater`, `deleted`, `tenant_id`)
SELECT d.id, v.sensor_code, v.sensor_name, v.sensor_type, v.metric_key,
       v.unit, v.sample_rate, v.position, v.normal_range, v.enabled,
       'gen-param-artifacts', NULL, b'0', 0
FROM (
  SELECT 'SLA-UV_INTENSITY_MW-01' AS sensor_code, 'UV 光强' AS sensor_name, 'LIGHT' AS sensor_type, 'uv_intensity_mw' AS metric_key, 'mW/cm²' AS unit, NULL AS sample_rate, '树脂槽上方' AS position, '[24.25,25.75]' AS normal_range, 1 AS enabled
  UNION ALL
  SELECT 'SLA-LAYER_HEIGHT_DEV_UM-02' AS sensor_code, '打印层高偏差' AS sensor_name, 'POSITION' AS sensor_type, 'layer_height_dev_um' AS metric_key, 'μm' AS unit, NULL AS sample_rate, 'Z 轴光栅/编码器' AS position, '[1.64,2.36]' AS normal_range, 1 AS enabled
  UNION ALL
  SELECT 'SLA-Z_AXIS_CURRENT_A-03' AS sensor_code, 'Z 轴电机电流（峰值）' AS sensor_name, 'CURRENT' AS sensor_type, 'z_axis_current_a' AS metric_key, 'A' AS unit, 1000 AS sample_rate, 'Z 轴电机驱动器' AS position, '[1.145,1.355]' AS normal_range, 1 AS enabled
  UNION ALL
  SELECT 'SLA-LAYER_EXPOSURE_MS-04' AS sensor_code, '单层曝光时间' AS sensor_name, 'TIME' AS sensor_type, 'layer_exposure_ms' AS metric_key, 'ms' AS unit, NULL AS sample_rate, NULL AS position, '[2.44,2.56]' AS normal_range, 1 AS enabled
  UNION ALL
  SELECT 'SLA-PRINT_HOURS-05' AS sensor_code, '累计打印小时' AS sensor_name, 'TIME' AS sensor_type, 'print_hours' AS metric_key, 'h' AS unit, NULL AS sample_rate, NULL AS position, '[497,503]' AS normal_range, 1 AS enabled
  UNION ALL
  SELECT 'SLA-Z_AXIS_VIBRATION_G-06' AS sensor_code, 'Z 轴振动（加速度）' AS sensor_name, 'VIBRATION' AS sensor_type, 'z_axis_vibration_g' AS metric_key, 'g' AS unit, 2000 AS sample_rate, 'Z 轴滑块' AS position, '[0.062,0.098]' AS normal_range, 1 AS enabled
  UNION ALL
  SELECT 'SLA-RECOAT_TIME_S-07' AS sensor_code, '重涂（recoat）时间' AS sensor_name, 'TIME' AS sensor_type, 'recoat_time_s' AS metric_key, 's' AS unit, NULL AS sample_rate, NULL AS position, '[3.9,4.5]' AS normal_range, 1 AS enabled
  UNION ALL
  SELECT 'SLA-LCD_BLACK_RATIO-08' AS sensor_code, 'LCD 亮/暗像素比' AS sensor_name, 'LIGHT' AS sensor_type, 'lcd_black_ratio' AS metric_key, '%' AS unit, NULL AS sample_rate, NULL AS position, '[98.75,99.65]' AS normal_range, 1 AS enabled
  UNION ALL
  SELECT 'SLA-RESIN_TEMP_C-09' AS sensor_code, '树脂槽温度' AS sensor_name, 'TEMPERATURE' AS sensor_type, 'resin_temp_c' AS metric_key, '℃' AS unit, 1 AS sample_rate, NULL AS position, '[23.3,28.7]' AS normal_range, 1 AS enabled
  UNION ALL
  SELECT 'SLA-RESIN_VISCOSITY_MPAS-10' AS sensor_code, '树脂黏度' AS sensor_name, 'VISCOSITY' AS sensor_type, 'resin_viscosity_mpas' AS metric_key, 'mPa·s' AS unit, NULL AS sample_rate, NULL AS position, '[168,192]' AS normal_range, 1 AS enabled
) v
JOIN `phm_device` d ON d.`device_code` = '3D'
 AND d.`tenant_id` = 0 AND d.`deleted` = b'0';

-- ---------------------------------------------------------------------
-- 合计 36 个测点；全部来自 algo/phm/paramspec.py
-- 校验（期望 sensor_count = 36）：
SELECT COUNT(*) AS sensor_count FROM `phm_sensor`
 WHERE `tenant_id` = 0 AND `creator` = 'gen-param-artifacts';
-- 关联完整性校验（期望 orphan_count = 0）：
SELECT COUNT(*) AS orphan_count FROM `phm_sensor` s
 LEFT JOIN `phm_device` d ON d.`id` = s.`device_id` AND d.`deleted` = b'0'
 WHERE s.`deleted` = b'0' AND d.`id` IS NULL;
-- ---------------------------------------------------------------------
