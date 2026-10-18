package cn.iocoder.yudao.module.phm.service.alarm;

import static cn.iocoder.yudao.framework.common.exception.util.ServiceExceptionUtil.exception;

import cn.iocoder.yudao.framework.common.pojo.PageResult;
import cn.iocoder.yudao.framework.security.core.util.SecurityFrameworkUtils;
import cn.iocoder.yudao.module.phm.controller.admin.alarm.vo.AlarmHandleReqVO;
import cn.iocoder.yudao.module.phm.controller.admin.alarm.vo.AlarmPageReqVO;
import cn.iocoder.yudao.module.phm.controller.admin.alarm.vo.AlarmRespVO;
import cn.iocoder.yudao.module.phm.convert.AlarmConvert;
import cn.iocoder.yudao.module.phm.dal.dataobject.AlarmDO;
import cn.iocoder.yudao.module.phm.dal.dataobject.DeviceDO;
import cn.iocoder.yudao.module.phm.dal.dataobject.HealthIndexDO;
import cn.iocoder.yudao.module.phm.dal.dataobject.RulPredictionDO;
import cn.iocoder.yudao.module.phm.dal.mysql.AlarmMapper;
import cn.iocoder.yudao.module.phm.dal.mysql.HealthIndexMapper;
import cn.iocoder.yudao.module.phm.dal.mysql.RulPredictionMapper;
import cn.iocoder.yudao.module.phm.enums.AlarmStatusEnum;
import cn.iocoder.yudao.module.phm.enums.AlarmTypeEnum;
import cn.iocoder.yudao.module.phm.enums.ErrorCodeConstants;
import cn.iocoder.yudao.module.phm.enums.WarningLevelEnum;
import cn.iocoder.yudao.module.phm.service.device.DeviceService;
import jakarta.annotation.Resource;
import lombok.extern.slf4j.Slf4j;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;
import org.springframework.validation.annotation.Validated;

import java.time.LocalDateTime;
import java.util.ArrayList;
import java.util.Collections;
import java.util.HashSet;
import java.util.List;
import java.util.Set;

/**
 * PHM 健康告警 Service 实现。
 *
 * <h2>告警规则（与任务规格一致，阈值全部为类常量，便于现场按运维口径调整）</h2>
 * <table border="1">
 *   <caption>规则清单</caption>
 *   <tr><th>告警类型</th><th>触发条件</th><th>级别</th></tr>
 *   <tr><td>{@code HI_LOW}</td><td>最新 hiScore &lt; {@value #HI_LOW_THRESHOLD}（默认失效阈值口径，来自规则表 rul_threshold）</td>
 *       <td>按 hiScore 分档 1~4</td></tr>
 *   <tr><td>{@code HI_DROP}</td><td>相邻两次评分下降 ≥ {@value #HI_DROP_DELTA} 分</td><td>3 严重</td></tr>
 *   <tr><td>{@code RUL_SHORT}</td><td>rulValue &lt; {@value #RUL_SHORT_THRESHOLD} 天</td><td>按 RUL/视界比 2~4</td></tr>
 *   <tr><td>{@code TREND_ABNORMAL}</td><td>连续 {@value #TREND_WINDOW} 次 HI 单调下降且最小二乘斜率 &lt;
 *       {@value #TREND_SLOPE_THRESHOLD}（分/天）</td><td>3 严重</td></tr>
 * </table>
 *
 * <h2>去重</h2>
 * 同一设备 + 同一告警类型在 {@value #DEDUP_HOURS} 小时内只保留一条，避免定时任务每 30 分钟重复刷屏；
 * 去重以数据库 COUNT 判断（{@code phm_alarm} 的 {@code idx_phm_alarm_device} 索引可覆盖）。
 *
 * @author PHM
 */
@Slf4j
@Service
@Validated
public class PhmAlarmServiceImpl implements PhmAlarmService {

    /** HI_LOW 默认阈值（评分低于该值视为健康度不足；与 phm_rule.rul_threshold 默认 60 对齐） */
    public static final double HI_LOW_THRESHOLD = 60.0D;
    /** HI_DROP 相邻两次评分下降阈值（分） */
    public static final double HI_DROP_DELTA = 10.0D;
    /** RUL_SHORT 剩余寿命阈值（天） */
    public static final double RUL_SHORT_THRESHOLD = 90.0D;
    /** TREND_ABNORMAL 判定窗口：连续 N 次评分 */
    public static final int TREND_WINDOW = 5;
    /** TREND_ABNORMAL 斜率阈值（分/天），小于该值判定为异常下降 */
    public static final double TREND_SLOPE_THRESHOLD = -0.05D;
    /** 去重窗口（小时） */
    public static final int DEDUP_HOURS = 24;

    @Resource
    private AlarmMapper alarmMapper;

    @Resource
    private HealthIndexMapper healthIndexMapper;

    @Resource
    private RulPredictionMapper rulPredictionMapper;

    @Resource
    private DeviceService deviceService;

    // ==================================================================================
    // 查询 / 处理
    // ==================================================================================

    @Override
    public PageResult<AlarmRespVO> getAlarmPage(AlarmPageReqVO reqVO) {
        PageResult<AlarmDO> page = alarmMapper.selectPage(reqVO);
        return new PageResult<>(buildAlarmRespVOList(page.getList()), page.getTotal());
    }

    @Override
    @Transactional(rollbackFor = Exception.class)
    public Boolean handleAlarm(AlarmHandleReqVO reqVO) {
        AlarmDO alarm = alarmMapper.selectById(reqVO.getId());
        // 错误码由 J1 提供（enums/ErrorCodeConstants.ALARM_NOT_EXISTS），按规范统一抛出 ServiceException
        if (alarm == null) {
            throw exception(ErrorCodeConstants.ALARM_NOT_EXISTS);
        }
        AlarmDO update = new AlarmDO();
        update.setId(alarm.getId());
        int status = reqVO.getStatus() != null && reqVO.getStatus() == AlarmStatusEnum.IGNORED.getStatus()
                ? AlarmStatusEnum.IGNORED.getStatus() : AlarmStatusEnum.HANDLED.getStatus();
        update.setStatus(status);
        update.setHandleRemark(reqVO.getHandleRemark());
        update.setHandleTime(LocalDateTime.now());
        // 处理人取当前登录用户；无安全上下文（如内部调用）时返回 null，框架方法内部已做空判断
        update.setHandleBy(SecurityFrameworkUtils.getLoginUserId());
        alarmMapper.updateById(update);
        return Boolean.TRUE;
    }

    @Override
    public Long getUnhandledCount() {
        return alarmMapper.selectUnhandledCount(AlarmStatusEnum.UNHANDLED.getStatus());
    }

    @Override
    public List<AlarmRespVO> getRecentAlarmList(Long deviceId, Integer limit) {
        return buildAlarmRespVOList(alarmMapper.selectRecentListByDeviceId(deviceId, limit));
    }

    @Override
    public List<AlarmRespVO> buildAlarmRespVOList(List<AlarmDO> list) {
        if (list == null || list.isEmpty()) {
            return Collections.emptyList();
        }
        List<AlarmRespVO> result = AlarmConvert.INSTANCE.convertList(list);
        // 批量查询设备，避免 N+1
        Set<Long> deviceIds = new HashSet<>();
        for (AlarmDO item : list) {
            if (item.getDeviceId() != null) {
                deviceIds.add(item.getDeviceId());
            }
        }
        if (!deviceIds.isEmpty()) {
            List<DeviceDO> devices = deviceService.getDeviceList(deviceIds);
            java.util.Map<Long, DeviceDO> deviceMap = new java.util.HashMap<>();
            if (devices != null) {
                for (DeviceDO device : devices) {
                    deviceMap.put(device.getId(), device);
                }
            }
            for (AlarmRespVO item : result) {
                DeviceDO device = deviceMap.get(item.getDeviceId());
                if (device != null) {
                    item.setDeviceCode(device.getDeviceCode());
                    item.setDeviceName(device.getDeviceName());
                }
            }
        }
        return result;
    }

    // ==================================================================================
    // 规则扫描
    // ==================================================================================

    @Override
    public int scanAndAlarm() {
        List<DeviceDO> devices = deviceService.getEnabledDeviceList();
        if (devices == null || devices.isEmpty()) {
            log.info("[scanAndAlarm][没有启用中的设备，跳过告警扫描]");
            return 0;
        }
        int total = 0;
        int failed = 0;
        for (DeviceDO device : devices) {
            try {
                total += scanDevice(device.getId());
            } catch (Exception ex) {
                // 单设备异常隔离：一台设备数据异常不影响其余设备
                failed++;
                log.error("[scanAndAlarm][设备({}/{})告警扫描失败]", device.getId(), device.getDeviceName(), ex);
            }
        }
        log.info("[scanAndAlarm][告警扫描完成，设备数 {}，新增告警 {} 条，失败 {} 台]", devices.size(), total, failed);
        return total;
    }

    @Override
    public int scanDevice(Long deviceId) {
        int count = 0;
        HealthIndexDO latest = healthIndexMapper.selectLatestByDeviceId(deviceId);
        RulPredictionDO rul = rulPredictionMapper.selectLatestByDeviceId(deviceId);

        // 规则 1：HI_LOW —— 健康度低于阈值
        if (latest != null && latest.getHiScore() != null && latest.getHiScore() < HI_LOW_THRESHOLD) {
            double score = latest.getHiScore();
            int level = score < 30.0D ? 4 : score < 40.0D ? 3 : score < 50.0D ? 2 : 1;
            count += triggerAlarm(deviceId, AlarmTypeEnum.HI_LOW, level,
                    String.format("健康指数 %.1f 低于阈值 %.1f，设备进入衰退期，请安排检查", score, HI_LOW_THRESHOLD),
                    score, HI_LOW_THRESHOLD);
        }

        // 规则 2：HI_DROP —— 相邻两次评分下降 ≥ 10 分
        if (latest != null && latest.getHiScore() != null) {
            List<HealthIndexDO> recent = healthIndexMapper.selectRecentListByDeviceId(deviceId, 2);
            if (recent.size() >= 2) {
                Double current = recent.get(0).getHiScore();
                Double previous = recent.get(1).getHiScore();
                if (current != null && previous != null && previous - current >= HI_DROP_DELTA) {
                    count += triggerAlarm(deviceId, AlarmTypeEnum.HI_DROP, 3,
                            String.format("健康指数由 %.1f 骤降至 %.1f（下降 %.1f 分），可能存在突发故障",
                                    previous, current, previous - current),
                            current, previous - HI_DROP_DELTA);
                }
            }
        }

        // 规则 3：RUL_SHORT —— 剩余寿命低于阈值
        if (rul != null && rul.getRulValue() != null && rul.getRulValue() < RUL_SHORT_THRESHOLD) {
            double rulValue = rul.getRulValue();
            int level = rulValue < 30.0D ? 4 : rulValue < 60.0D ? 3 : 2;
            count += triggerAlarm(deviceId, AlarmTypeEnum.RUL_SHORT, level,
                    String.format("预测剩余寿命 %.0f 天，低于预警值 %.0f 天，建议提前安排预防性维修",
                            rulValue, RUL_SHORT_THRESHOLD),
                    rulValue, RUL_SHORT_THRESHOLD);
        }

        // 规则 4：TREND_ABNORMAL —— 连续 5 次 HI 单调下降且斜率 < -0.05/天
        List<HealthIndexDO> window = healthIndexMapper.selectRecentListByDeviceId(deviceId, TREND_WINDOW);
        if (window.size() >= TREND_WINDOW) {
            // 查询结果为倒序，反转为时间升序
            List<HealthIndexDO> asc = new ArrayList<>(window);
            Collections.reverse(asc);
            Double slope = calculateSlopePerDay(asc);
            if (slope != null && slope < TREND_SLOPE_THRESHOLD && isMonotonicDecreasing(asc)) {
                Double lastScore = asc.get(asc.size() - 1).getHiScore();
                count += triggerAlarm(deviceId, AlarmTypeEnum.TREND_ABNORMAL, 3,
                        String.format("连续 %d 次健康评分单调下降，退化斜率 %.4f 分/天（阈值 %.2f），退化过程已加速",
                                TREND_WINDOW, slope, TREND_SLOPE_THRESHOLD),
                        slope, TREND_SLOPE_THRESHOLD);
            }
        }
        return count;
    }

    /**
     * 最小二乘斜率（分/天）：以计算时间为自变量，健康评分为因变量。
     *
     * <p>slope = Σ(t_i - t̄)(y_i - ȳ) / Σ(t_i - t̄)²，时间以天为单位；
     * 时间轴退化（全部同刻）时返回 null。
     *
     * @param list 按时间升序的健康评分
     * @return 斜率或 null
     */
    public Double calculateSlopePerDay(List<HealthIndexDO> list) {
        int n = list.size();
        if (n < 2) {
            return null;
        }
        LocalDateTime base = list.get(0).getCalcTime();
        if (base == null) {
            return null;
        }
        double[] t = new double[n];
        double[] y = new double[n];
        for (int i = 0; i < n; i++) {
            LocalDateTime ct = list.get(i).getCalcTime();
            t[i] = ct == null ? 0.0D
                    : java.time.Duration.between(base, ct).toMinutes() / (60.0D * 24.0D);
            y[i] = list.get(i).getHiScore() == null ? Double.NaN : list.get(i).getHiScore();
            if (Double.isNaN(y[i])) {
                return null;
            }
        }
        double tMean = 0.0D;
        double yMean = 0.0D;
        for (int i = 0; i < n; i++) {
            tMean += t[i];
            yMean += y[i];
        }
        tMean /= n;
        yMean /= n;
        double num = 0.0D;
        double den = 0.0D;
        for (int i = 0; i < n; i++) {
            num += (t[i] - tMean) * (y[i] - yMean);
            den += (t[i] - tMean) * (t[i] - tMean);
        }
        if (den <= 1.0e-12D) {
            return null;
        }
        return num / den;
    }

    /**
     * 判断序列是否严格/非严格单调下降（允许相等）。
     *
     * @param list 按时间升序的健康评分
     * @return true 表示单调不增
     */
    public boolean isMonotonicDecreasing(List<HealthIndexDO> list) {
        for (int i = 1; i < list.size(); i++) {
            Double prev = list.get(i - 1).getHiScore();
            Double cur = list.get(i).getHiScore();
            if (prev == null || cur == null || cur > prev) {
                return false;
            }
        }
        return true;
    }

    /**
     * 触发告警：先做 {@value #DEDUP_HOURS} 小时去重，再落库。
     *
     * @param deviceId  设备ID
     * @param type      告警类型
     * @param level     级别 1提示 2一般 3严重 4紧急
     * @param message   告警内容（中文）
     * @param value     触发值
     * @param threshold 阈值
     * @return 新增条数（0 表示被去重）
     */
    @Transactional(rollbackFor = Exception.class)
    public int triggerAlarm(Long deviceId, AlarmTypeEnum type, int level, String message,
                            Double value, Double threshold) {
        LocalDateTime begin = LocalDateTime.now().minusHours(DEDUP_HOURS);
        Long exists = alarmMapper.selectCountByDeviceIdAndTypeAfter(deviceId, type.getType(), begin);
        if (exists != null && exists > 0) {
            log.debug("[triggerAlarm][设备({})告警类型({})在 {} 小时内已存在 {} 条，去重跳过]",
                    deviceId, type.getType(), DEDUP_HOURS, exists);
            return 0;
        }
        AlarmDO alarm = AlarmDO.builder()
                .deviceId(deviceId)
                .alarmType(type.getType())
                .level(level)
                .message(message)
                .triggerTime(LocalDateTime.now())
                .metricValue(value)
                .threshold(threshold)
                .status(AlarmStatusEnum.UNHANDLED.getStatus())
                .build();
        alarmMapper.insert(alarm);
        log.info("[triggerAlarm][设备({})触发告警 {}/级别{}：{}]", deviceId, type.getType(), level, message);
        return 1;
    }

    /**
     * 便于其他服务复用的级别换算：预警等级 → 告警级别（1提示 2一般 3严重 4紧急）。
     *
     * @param warningLevel 预警等级（WarningLevelEnum）
     * @return 告警级别
     */
    public static int toAlarmLevel(Integer warningLevel) {
        if (warningLevel == null) {
            return 1;
        }
        if (warningLevel >= WarningLevelEnum.URGENT.getLevel()) {
            return 4;
        }
        if (warningLevel >= WarningLevelEnum.WARNING.getLevel()) {
            return 3;
        }
        if (warningLevel >= WarningLevelEnum.ATTENTION.getLevel()) {
            return 2;
        }
        return 1;
    }

}
