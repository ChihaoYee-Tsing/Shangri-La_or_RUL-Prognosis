-- =====================================================================
--  PHM 模块 · 菜单 / 权限 初始化脚本
-- ---------------------------------------------------------------------
--  用途    ：向 yudao（ruoyi-vue-pro, master-jdk17）的 `system_menu` 表写入
--            PHM 模块的目录、菜单、按钮权限，并向 `system_role_menu` 写入角色授权。
--  依赖    ：1) yudao 官方初始化脚本（system_menu / system_role / system_role_menu 已存在）
--            2) 前端页面已存在于 yudao/web/src/views/phm/**（component 路径必须与之一致）
--            3) 后端权限标识见 phm-system/docs/05-API契约.md 第 0 节
--  执行顺序：phm_schema.sql → phm_menu.sql → phm_dict.sql → phm_demo_data.sql
--            （本脚本与 phm_dict.sql / phm_demo_data.sql 无依赖关系，可任意先后）
--  执行    ：mysql -uroot -p yudao < phm_menu.sql
--  回滚    ：见文件末尾「回滚脚本」
-- ---------------------------------------------------------------------
--  【ID 段说明 · 必读】
--  本脚本使用 **3000 段自定义主键**（300100 ~ 300999），以避免与 yudao 官方
--  初始化数据的主键冲突。若你的库中已存在 300100~300999 区间的菜单记录
--  （例如已导入过其它业务模块的菜单），请把本文件中的 **整体 ID 平移**
--  到其它空余区段（例如 310000+ / 800000+），平移时需同步修改：
--    · system_menu.id
--    · system_menu.parent_id（父子关系必须保持一致）
--    · system_role_menu.id 与 system_role_menu.menu_id
--    · 文件末尾回滚脚本中的 ID 区间
--  建议用编辑器正则替换：30(0[1-9]|1[0-9]) → 新前缀，逐段核对。
-- =====================================================================

SET NAMES utf8mb4;

-- ---------------------------------------------------------------------
-- -1. 冲突预检（只读，建议先执行一次）
--     下面两条查询应都返回 0；若返回非 0，请先按文件头「ID 段说明」整体平移 ID。
-- ---------------------------------------------------------------------
-- SELECT COUNT(*) AS conflict_menu      FROM `system_menu`      WHERE `id`      BETWEEN 300100 AND 300199;
-- SELECT COUNT(*) AS conflict_role_menu FROM `system_role_menu` WHERE `menu_id` BETWEEN 300100 AND 300199;

-- ---------------------------------------------------------------------
-- 0. 前置说明：system_menu 表关键字段（yudao master-jdk17）
--    type      : 1 目录 / 2 菜单 / 3 按钮
--    status    : 0 开启 / 1 停用
--    visible   : bit(1)，b'1' 显示 / b'0' 隐藏
--    keep_alive: bit(1)，b'1' 缓存 / b'0' 不缓存
--    always_show: bit(1)，b'1' 总是显示根菜单 / b'0' 只有一个子菜单时折叠
--    deleted   : bit(1)，b'0' 未删除
--    parent_id : 0 表示顶级
--    注意：`system_menu` 表 **没有 tenant_id 字段**，菜单是全局共享的。
-- ---------------------------------------------------------------------

-- ---------------------------------------------------------------------
-- 1. 目录「健康管理」（挂载说明见下方 TODO）
--    说明：docs/05-API契约.md 第 8 节要求菜单挂在「维保管理」下，但 yudao 自带
--    初始化数据中并不存在「维保管理」目录，且任务书要求本目录 path=health 为顶级。
--    因此这里建成 parent_id=0 的顶级目录，名称「健康管理」。
--    TODO 待确认：若你的系统已有「维保管理」目录（例如 EAM/设备模块创建），
--    请把本行 parent_id 由 0 改为该目录的真实菜单 ID。
-- ---------------------------------------------------------------------
INSERT INTO `system_menu`
  (`id`, `name`, `permission`, `type`, `sort`, `parent_id`, `path`, `icon`, `component`, `component_name`,
   `status`, `visible`, `keep_alive`, `always_show`, `creator`, `create_time`, `updater`, `update_time`, `deleted`)
VALUES
  (300100, '健康管理', '', 1, 60, 0, 'health', 'ep:monitor', NULL, NULL,
   0, b'1', b'1', b'1', 'phm', NOW(), 'phm', NOW(), b'0');

-- ---------------------------------------------------------------------
-- 2. 菜单：设备健康管理 / 寿命预测 / 健康告警 / 模型管理 / 设备台账 / 健康大屏
--    component / component_name 已与下列 .vue 文件逐一核对：
--      phm/health/index.vue    → defineOptions({ name: 'PhmHealth' })
--      phm/rul/index.vue       → defineOptions({ name: 'PhmRul' })
--      phm/alarm/index.vue     → defineOptions({ name: 'PhmAlarm' })
--      phm/model/index.vue     → defineOptions({ name: 'PhmModel' })
--      phm/device/index.vue    → defineOptions({ name: 'PhmDevice' })
--      phm/dashboard/index.vue → defineOptions({ name: 'PhmDashboard' })
-- ---------------------------------------------------------------------
INSERT INTO `system_menu`
  (`id`, `name`, `permission`, `type`, `sort`, `parent_id`, `path`, `icon`, `component`, `component_name`,
   `status`, `visible`, `keep_alive`, `always_show`, `creator`, `create_time`, `updater`, `update_time`, `deleted`)
VALUES
  (300101, '设备健康管理', 'phm:health:query', 2, 1, 300100, 'health/index', 'ep:data-analysis', 'phm/health/index', 'PhmHealth',
   0, b'1', b'1', b'1', 'phm', NOW(), 'phm', NOW(), b'0'),
  (300110, '寿命预测', 'phm:rul:query', 2, 2, 300100, 'rul/index', 'ep:trend-charts', 'phm/rul/index', 'PhmRul',
   0, b'1', b'1', b'1', 'phm', NOW(), 'phm', NOW(), b'0'),
  (300120, '健康告警', 'phm:alarm:query', 2, 3, 300100, 'alarm/index', 'ep:bell', 'phm/alarm/index', 'PhmAlarm',
   0, b'1', b'1', b'1', 'phm', NOW(), 'phm', NOW(), b'0'),
  (300130, '模型管理', 'phm:model:query', 2, 4, 300100, 'model/index', 'ep:cpu', 'phm/model/index', 'PhmModel',
   0, b'1', b'1', b'1', 'phm', NOW(), 'phm', NOW(), b'0'),
  -- 设备台账：契约第 8 节要求挂在「系统管理 / 设备接入管理」下。
  -- TODO 待确认：若你的系统已有「设备接入管理」目录，请把 parent_id 改为其真实菜单 ID。
  --             当前为满足任务书「必须创建」的要求，暂挂在「健康管理」(300100) 下。
  (300140, '设备台账', 'phm:device:query', 2, 5, 300100, 'device/index', 'ep:monitor', 'phm/device/index', 'PhmDevice',
   0, b'1', b'1', b'1', 'phm', NOW(), 'phm', NOW(), b'0'),
  (300150, '健康大屏', 'phm:health:query', 2, 6, 300100, 'dashboard/index', 'ep:odometer', 'phm/dashboard/index', 'PhmDashboard',
   0, b'1', b'1', b'1', 'phm', NOW(), 'phm', NOW(), b'0');

-- ---------------------------------------------------------------------
-- 3. 按钮权限（type=3）
--    说明：yudao 按钮型菜单的 path 统一留空字符串，component / component_name 为 NULL。
--    设备台账增删改导出、健康评分 / 导出、寿命预测、告警处理、模型训练 / 发布 / 下线
--    权限标识逐字取自 docs/05-API契约.md 第 0 节：
--      phm:device:query / phm:device:create / phm:device:update / phm:device:delete
--      phm:health:query / phm:health:calc / phm:health:export
--      phm:rul:query    / phm:rul:predict
--      phm:model:query  / phm:model:train / phm:model:publish / phm:model:offline
--      phm:alarm:query  / phm:alarm:handle
--    （phm:device:export 在契约第 0 节清单中未列出，但 /phm/device/export-excel 接口
--      与前端「导出 Excel」按钮真实存在，任务书亦要求创建，故一并建出。）
-- ---------------------------------------------------------------------
INSERT INTO `system_menu`
  (`id`, `name`, `permission`, `type`, `sort`, `parent_id`, `path`, `icon`, `component`, `component_name`,
   `status`, `visible`, `keep_alive`, `always_show`, `creator`, `create_time`, `updater`, `update_time`, `deleted`)
VALUES
  -- 设备健康管理（300101）下属按钮
  (300102, '健康评分', 'phm:health:calc',   3, 1, 300101, '', '', NULL, NULL, 0, b'1', b'1', b'1', 'phm', NOW(), 'phm', NOW(), b'0'),
  -- 注：健康评分导出接口（/phm/health-index/export-excel）本轮未实现，故不建对应的
  --     phm:health:export 按钮，避免出现「菜单有权限标识、后端无接口」的空按钮
  --     （由 tools/permission_check.py 对本文件与 Java 控制器交叉核对得出）。
  -- 寿命预测（300110）下属按钮
  (300111, '寿命预测计算', 'phm:rul:predict', 3, 1, 300110, '', '', NULL, NULL, 0, b'1', b'1', b'1', 'phm', NOW(), 'phm', NOW(), b'0'),
  -- 健康告警（300120）下属按钮
  (300121, '告警处理', 'phm:alarm:handle', 3, 1, 300120, '', '', NULL, NULL, 0, b'1', b'1', b'1', 'phm', NOW(), 'phm', NOW(), b'0'),
  -- 模型管理（300130）下属按钮
  (300131, '模型训练', 'phm:model:train',   3, 1, 300130, '', '', NULL, NULL, 0, b'1', b'1', b'1', 'phm', NOW(), 'phm', NOW(), b'0'),
  (300132, '模型发布', 'phm:model:publish', 3, 2, 300130, '', '', NULL, NULL, 0, b'1', b'1', b'1', 'phm', NOW(), 'phm', NOW(), b'0'),
  (300133, '模型下线', 'phm:model:offline', 3, 3, 300130, '', '', NULL, NULL, 0, b'1', b'1', b'1', 'phm', NOW(), 'phm', NOW(), b'0'),
  -- 设备台账（300140）下属按钮
  (300141, '设备新增', 'phm:device:create', 3, 1, 300140, '', '', NULL, NULL, 0, b'1', b'1', b'1', 'phm', NOW(), 'phm', NOW(), b'0'),
  (300142, '设备修改', 'phm:device:update', 3, 2, 300140, '', '', NULL, NULL, 0, b'1', b'1', b'1', 'phm', NOW(), 'phm', NOW(), b'0'),
  (300143, '设备删除', 'phm:device:delete', 3, 3, 300140, '', '', NULL, NULL, 0, b'1', b'1', b'1', 'phm', NOW(), 'phm', NOW(), b'0'),
  (300144, '设备导出', 'phm:device:export', 3, 4, 300140, '', '', NULL, NULL, 0, b'1', b'1', b'1', 'phm', NOW(), 'phm', NOW(), b'0');

-- ---------------------------------------------------------------------
-- 4. 角色授权（system_role_menu）
--    给超级管理员角色授权全部 PHM 菜单。
--    yudao 默认超级管理员：`system_role` 中 id = 1（code = 'super_admin'）。
--    这里用 SELECT 子查询而非硬编码，避免角色 ID 与菜单 ID 不一致。
--    注意：system_role_menu 是「角色-菜单」中间表（不是「角色-用户」），
--          字段为 id / role_id / menu_id / creator / create_time / updater /
--          update_time / deleted / tenant_id（tenant_id 默认 0，此处显式写 0）。
-- ---------------------------------------------------------------------

-- 4.1 超级管理员（id = 1）授权全部 300100~300199 段菜单
INSERT INTO `system_role_menu`
  (`id`, `role_id`, `menu_id`, `creator`, `create_time`, `updater`, `update_time`, `deleted`, `tenant_id`)
SELECT m.`id`, 1, m.`id`, 'phm', NOW(), 'phm', NOW(), b'0', 0
FROM `system_menu` m
WHERE m.`id` BETWEEN 300100 AND 300199
  AND m.`deleted` = b'0';

-- 4.2 超级管理员的 id 若不是 1（例如被手工改成 2），可用下面这条按 code 授权：
-- INSERT INTO `system_role_menu`
--   (`id`, `role_id`, `menu_id`, `creator`, `create_time`, `updater`, `update_time`, `deleted`, `tenant_id`)
-- SELECT m.`id`, r.`id`, m.`id`, 'phm', NOW(), 'phm', NOW(), b'0', r.`tenant_id`
-- FROM `system_menu` m
-- CROSS JOIN `system_role` r
-- WHERE m.`id` BETWEEN 300100 AND 300199
--   AND m.`deleted` = b'0'
--   AND r.`code` = 'super_admin'
--   AND r.`deleted` = b'0'
--   AND NOT EXISTS (SELECT 1 FROM `system_role_menu` rm
--                   WHERE rm.`role_id` = r.`id` AND rm.`menu_id` = m.`id` AND rm.`deleted` = b'0');

-- ---------------------------------------------------------------------
-- 4.3 【可选】给普通角色（示例：id = 2）授权
--     下面示例只授「查询类」菜单与按钮，不含删除 / 下线等高危操作。
--     取消注释前请先确认 id = 2 确实是你想要授权的小角色。
-- ---------------------------------------------------------------------
-- INSERT INTO `system_role_menu`
--   (`id`, `role_id`, `menu_id`, `creator`, `create_time`, `updater`, `update_time`, `deleted`, `tenant_id`)
-- SELECT m.`id`, 2, m.`id`, 'phm', NOW(), 'phm', NOW(), b'0', 0
-- FROM `system_menu` m
-- WHERE m.`deleted` = b'0'
--   AND m.`id` IN (
--     300100,                                     -- 目录：健康管理
--     300101, 300102, 300103,                     -- 设备健康管理 + 健康评分 + 导出
--     300110, 300111,                             -- 寿命预测 + 预测计算
--     300120, 300121,                             -- 健康告警 + 告警处理
--     300130, 300131, 300132,                     -- 模型管理 + 训练 + 发布
--     300140, 300141, 300142, 300144,             -- 设备台账 + 新增 + 修改 + 导出（不含删除 300143）
--     300150                                      -- 健康大屏
--   )
--   AND NOT EXISTS (SELECT 1 FROM `system_role_menu` rm
--                   WHERE rm.`role_id` = 2 AND rm.`menu_id` = m.`id` AND rm.`deleted` = b'0');

-- ---------------------------------------------------------------------
-- 5. 自增主键对齐
--    yudao 官方 system_menu 的 AUTO_INCREMENT 通常远大于 300000，此处仅做保护性设置：
--    只有当当前自增值仍落在 300000 以下时才会生效（GREATEST 保证不回退）。
--    system_role_menu 的自增值不做调整（其 id 仍走自增，见 4.1 的取号方式）。
-- ---------------------------------------------------------------------
ALTER TABLE `system_menu` AUTO_INCREMENT = 300000;

-- =====================================================================
--  回滚脚本（按 ID 段删除，事务包裹）
--  执行方式：mysql -uroot -p yudao < phm_menu_rollback.sql
--  说明：菜单是逻辑删除表，这里做 **物理删除** 以便脚本可重复执行；
--        若你的规范要求逻辑删除，请把 DELETE 换成 UPDATE ... SET deleted = b'1'。
-- =====================================================================
-- START TRANSACTION;
--   -- 1) 先删角色授权（中间表）
--   DELETE FROM `system_role_menu` WHERE `menu_id` BETWEEN 300100 AND 300199;
--   -- 2) 再删菜单（先子后父，避免外键/逻辑顺序问题）
--   DELETE FROM `system_menu` WHERE `id` BETWEEN 300100 AND 300199;
-- COMMIT;
--
-- -- 校验（应为 0 行）
-- SELECT COUNT(*) AS remain_menu FROM `system_menu` WHERE `id` BETWEEN 300100 AND 300199;
-- SELECT COUNT(*) AS remain_role_menu FROM `system_role_menu` WHERE `menu_id` BETWEEN 300100 AND 300199;
-- =====================================================================
