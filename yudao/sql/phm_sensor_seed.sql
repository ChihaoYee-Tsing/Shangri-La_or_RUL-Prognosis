-- =====================================================================
--  PHM 模块 · 测点（phm_sensor）种子数据
-- ---------------------------------------------------------------------
--  【本文件由 tools/gen_param_artifacts.py 自动生成，请勿手工修改】
--  数据源：algo/phm/paramspec.py（设备参数库，单一事实源）
--  内容  ：4 台演示设备的最小可行参数集 + 扩展参数（仅可采集项；
--            「单次打印成功率」等人工统计指标不进测点表）
--  依赖  ：phm_schema.sql（phm_device / phm_sensor 已建）；
--            设备 ID 与 phm_demo_data.sql 中的 device_code 对应：
--            SLA=1  VIB=2  CA2=8  3D=9
--  执行  ：mysql -uroot -p yudao < phm_sensor_seed.sql
--  幂等  ：先按 sensor_code 删除本脚本写入的测点，再插入（可重复执行）
-- =====================================================================
SET NAMES utf8mb4;

-- ---------------------------------------------------------------------
-- 0. 幂等清理：只删本脚本会创建的编码前缀
-- ---------------------------------------------------------------------
DELETE FROM `phm_sensor` WHERE `sensor_code` LIKE 'SLA-%'
   OR `sensor_code` LIKE 'FRC-%' OR `sensor_code` LIKE 'EXO-%'
   OR `sensor_code` LIKE 'GEN-%';

-- ---------------------------------------------------------------------
-- 1. 光固化3D打印机（device_id=1, SLA）· 光固化 3D 打印机（SLA/DLP/LCD） · 10 个测点
-- ---------------------------------------------------------------------
INSERT INTO `phm_sensor` (`device_id`, `sensor_code`, `sensor_name`, `sensor_type`, `metric_key`, `unit`, `sample_rate`, `position`, `normal_range`, `enabled`, `creator`, `updater`, `deleted`, `tenant_id`) VALUES
  (1, 'SLA-UV_INTENSITY_MW-01', 'UV 光强', 'LIGHT', 'uv_intensity_mw', 'mW/cm²', NULL, '树脂槽上方', '[24.25,25.75]', 1, 'gen-param-artifacts', NULL, b'0', 0),
  (1, 'SLA-LAYER_HEIGHT_DEV_UM-02', '打印层高偏差', 'POSITION', 'layer_height_dev_um', 'μm', NULL, 'Z 轴光栅/编码器', '[1.64,2.36]', 1, 'gen-param-artifacts', NULL, b'0', 0),
  (1, 'SLA-Z_AXIS_CURRENT_A-03', 'Z 轴电机电流（峰值）', 'CURRENT', 'z_axis_current_a', 'A', 1000, 'Z 轴电机驱动器', '[1.145,1.355]', 1, 'gen-param-artifacts', NULL, b'0', 0),
  (1, 'SLA-LAYER_EXPOSURE_MS-04', '单层曝光时间', 'TIME', 'layer_exposure_ms', 'ms', NULL, NULL, '[2.44,2.56]', 1, 'gen-param-artifacts', NULL, b'0', 0),
  (1, 'SLA-PRINT_HOURS-05', '累计打印小时', 'TIME', 'print_hours', 'h', NULL, NULL, '[497,503]', 1, 'gen-param-artifacts', NULL, b'0', 0),
  (1, 'SLA-Z_AXIS_VIBRATION_G-06', 'Z 轴振动（加速度）', 'VIBRATION', 'z_axis_vibration_g', 'g', 2000, 'Z 轴滑块', '[0.062,0.098]', 1, 'gen-param-artifacts', NULL, b'0', 0),
  (1, 'SLA-RECOAT_TIME_S-07', '重涂（recoat）时间', 'TIME', 'recoat_time_s', 's', NULL, NULL, '[3.9,4.5]', 1, 'gen-param-artifacts', NULL, b'0', 0),
  (1, 'SLA-LCD_BLACK_RATIO-08', 'LCD 亮/暗像素比', 'LIGHT', 'lcd_black_ratio', '%', NULL, NULL, '[98.75,99.65]', 1, 'gen-param-artifacts', NULL, b'0', 0),
  (1, 'SLA-RESIN_TEMP_C-09', '树脂槽温度', 'TEMPERATURE', 'resin_temp_c', '℃', 1, NULL, '[23.3,28.7]', 1, 'gen-param-artifacts', NULL, b'0', 0),
  (1, 'SLA-RESIN_VISCOSITY_MPAS-10', '树脂黏度', 'VISCOSITY', 'resin_viscosity_mpas', 'mPa·s', NULL, NULL, '[168,192]', 1, 'gen-param-artifacts', NULL, b'0', 0);

-- ---------------------------------------------------------------------
-- 2. 振动实验台（device_id=2, VIB）· 力测试台（材料/结构力学试验） · 8 个测点
-- ---------------------------------------------------------------------
INSERT INTO `phm_sensor` (`device_id`, `sensor_code`, `sensor_name`, `sensor_type`, `metric_key`, `unit`, `sample_rate`, `position`, `normal_range`, `enabled`, `creator`, `updater`, `deleted`, `tenant_id`) VALUES
  (2, 'FRC-LOAD_CELL_ZERO_DRIFT_N-01', '力传感器零点漂移', 'PRESSURE', 'load_cell_zero_drift_n', 'N', NULL, '力传感器', '[0.29,0.41]', 1, 'gen-param-artifacts', NULL, b'0', 0),
  (2, 'FRC-DISPLACEMENT_ERROR_UM-02', '位移误差', 'POSITION', 'displacement_error_um', 'μm', NULL, '作动器编码器', '[2.55,3.45]', 1, 'gen-param-artifacts', NULL, b'0', 0),
  (2, 'FRC-ACTUATOR_CURRENT_A-03', '作动器电流', 'CURRENT', 'actuator_current_a', 'A', 1000, '作动器驱动器', '[6.14,6.86]', 1, 'gen-param-artifacts', NULL, b'0', 0),
  (2, 'FRC-LOAD_CELL_SENSITIVITY_MV-04', '力传感器灵敏度', 'VOLTAGE', 'load_cell_sensitivity_mv_v', 'mV/V', NULL, '力传感器', '[1.97,2.03]', 1, 'gen-param-artifacts', NULL, b'0', 0),
  (2, 'FRC-CYCLE_COUNT-05', '累计循环次数', 'SWITCH', 'cycle_count', '次', NULL, NULL, '[79997,80003]', 1, 'gen-param-artifacts', NULL, b'0', 0),
  (2, 'FRC-FRAME_TEMP_C-06', '机架温度', 'TEMPERATURE', 'frame_temp_c', '℃', 1, NULL, '[24.4,31.6]', 1, 'gen-param-artifacts', NULL, b'0', 0),
  (2, 'FRC-HYDRAULIC_PRESSURE_MPA-07', '液压压力', 'PRESSURE', 'hydraulic_pressure_mpa', 'MPa', 100, NULL, '[11.55,12.45]', 1, 'gen-param-artifacts', NULL, b'0', 0),
  (2, 'FRC-NOISE_RMS_N-08', '噪声 RMS（力信号）', 'VIBRATION', 'noise_rms_n', 'N', 2000, NULL, '[0.75,1.05]', 1, 'gen-param-artifacts', NULL, b'0', 0);

-- ---------------------------------------------------------------------
-- 8. 三维测力跑台（device_id=8, CA2）· 力测试台（材料/结构力学试验） · 8 个测点
-- ---------------------------------------------------------------------
INSERT INTO `phm_sensor` (`device_id`, `sensor_code`, `sensor_name`, `sensor_type`, `metric_key`, `unit`, `sample_rate`, `position`, `normal_range`, `enabled`, `creator`, `updater`, `deleted`, `tenant_id`) VALUES
  (8, 'FRC-LOAD_CELL_ZERO_DRIFT_N-01', '力传感器零点漂移', 'PRESSURE', 'load_cell_zero_drift_n', 'N', NULL, '力传感器', '[0.29,0.41]', 1, 'gen-param-artifacts', NULL, b'0', 0),
  (8, 'FRC-DISPLACEMENT_ERROR_UM-02', '位移误差', 'POSITION', 'displacement_error_um', 'μm', NULL, '作动器编码器', '[2.55,3.45]', 1, 'gen-param-artifacts', NULL, b'0', 0),
  (8, 'FRC-ACTUATOR_CURRENT_A-03', '作动器电流', 'CURRENT', 'actuator_current_a', 'A', 1000, '作动器驱动器', '[6.14,6.86]', 1, 'gen-param-artifacts', NULL, b'0', 0),
  (8, 'FRC-LOAD_CELL_SENSITIVITY_MV-04', '力传感器灵敏度', 'VOLTAGE', 'load_cell_sensitivity_mv_v', 'mV/V', NULL, '力传感器', '[1.97,2.03]', 1, 'gen-param-artifacts', NULL, b'0', 0),
  (8, 'FRC-CYCLE_COUNT-05', '累计循环次数', 'SWITCH', 'cycle_count', '次', NULL, NULL, '[79997,80003]', 1, 'gen-param-artifacts', NULL, b'0', 0),
  (8, 'FRC-FRAME_TEMP_C-06', '机架温度', 'TEMPERATURE', 'frame_temp_c', '℃', 1, NULL, '[24.4,31.6]', 1, 'gen-param-artifacts', NULL, b'0', 0),
  (8, 'FRC-HYDRAULIC_PRESSURE_MPA-07', '液压压力', 'PRESSURE', 'hydraulic_pressure_mpa', 'MPa', 100, NULL, '[11.55,12.45]', 1, 'gen-param-artifacts', NULL, b'0', 0),
  (8, 'FRC-NOISE_RMS_N-08', '噪声 RMS（力信号）', 'VIBRATION', 'noise_rms_n', 'N', 2000, NULL, '[0.75,1.05]', 1, 'gen-param-artifacts', NULL, b'0', 0);

-- ---------------------------------------------------------------------
-- 9. 3D打印机（device_id=9, 3D）· 光固化 3D 打印机（SLA/DLP/LCD） · 10 个测点
-- ---------------------------------------------------------------------
INSERT INTO `phm_sensor` (`device_id`, `sensor_code`, `sensor_name`, `sensor_type`, `metric_key`, `unit`, `sample_rate`, `position`, `normal_range`, `enabled`, `creator`, `updater`, `deleted`, `tenant_id`) VALUES
  (9, 'SLA-UV_INTENSITY_MW-01', 'UV 光强', 'LIGHT', 'uv_intensity_mw', 'mW/cm²', NULL, '树脂槽上方', '[24.25,25.75]', 1, 'gen-param-artifacts', NULL, b'0', 0),
  (9, 'SLA-LAYER_HEIGHT_DEV_UM-02', '打印层高偏差', 'POSITION', 'layer_height_dev_um', 'μm', NULL, 'Z 轴光栅/编码器', '[1.64,2.36]', 1, 'gen-param-artifacts', NULL, b'0', 0),
  (9, 'SLA-Z_AXIS_CURRENT_A-03', 'Z 轴电机电流（峰值）', 'CURRENT', 'z_axis_current_a', 'A', 1000, 'Z 轴电机驱动器', '[1.145,1.355]', 1, 'gen-param-artifacts', NULL, b'0', 0),
  (9, 'SLA-LAYER_EXPOSURE_MS-04', '单层曝光时间', 'TIME', 'layer_exposure_ms', 'ms', NULL, NULL, '[2.44,2.56]', 1, 'gen-param-artifacts', NULL, b'0', 0),
  (9, 'SLA-PRINT_HOURS-05', '累计打印小时', 'TIME', 'print_hours', 'h', NULL, NULL, '[497,503]', 1, 'gen-param-artifacts', NULL, b'0', 0),
  (9, 'SLA-Z_AXIS_VIBRATION_G-06', 'Z 轴振动（加速度）', 'VIBRATION', 'z_axis_vibration_g', 'g', 2000, 'Z 轴滑块', '[0.062,0.098]', 1, 'gen-param-artifacts', NULL, b'0', 0),
  (9, 'SLA-RECOAT_TIME_S-07', '重涂（recoat）时间', 'TIME', 'recoat_time_s', 's', NULL, NULL, '[3.9,4.5]', 1, 'gen-param-artifacts', NULL, b'0', 0),
  (9, 'SLA-LCD_BLACK_RATIO-08', 'LCD 亮/暗像素比', 'LIGHT', 'lcd_black_ratio', '%', NULL, NULL, '[98.75,99.65]', 1, 'gen-param-artifacts', NULL, b'0', 0),
  (9, 'SLA-RESIN_TEMP_C-09', '树脂槽温度', 'TEMPERATURE', 'resin_temp_c', '℃', 1, NULL, '[23.3,28.7]', 1, 'gen-param-artifacts', NULL, b'0', 0),
  (9, 'SLA-RESIN_VISCOSITY_MPAS-10', '树脂黏度', 'VISCOSITY', 'resin_viscosity_mpas', 'mPa·s', NULL, NULL, '[168,192]', 1, 'gen-param-artifacts', NULL, b'0', 0);

-- ---------------------------------------------------------------------
-- 合计 36 个测点；全部来自 algo/phm/paramspec.py
-- 校验：SELECT COUNT(*) FROM phm_sensor WHERE sensor_code LIKE 'SLA-%';
-- ---------------------------------------------------------------------
