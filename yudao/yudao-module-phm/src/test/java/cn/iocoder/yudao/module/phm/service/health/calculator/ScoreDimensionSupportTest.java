package cn.iocoder.yudao.module.phm.service.health.calculator;

import cn.iocoder.yudao.module.phm.dal.dataobject.DeviceDO;
import cn.iocoder.yudao.module.phm.dal.dataobject.FaultRecordDO;
import cn.iocoder.yudao.module.phm.dal.dataobject.MaintenanceRecordDO;
import cn.iocoder.yudao.module.phm.dal.dataobject.RunLogDO;
import org.junit.jupiter.api.Test;

import java.time.LocalDate;
import java.time.LocalDateTime;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.HashMap;
import java.util.List;
import java.util.Map;

import static org.junit.jupiter.api.Assertions.assertEquals;

/**
 * {@link ScoreDimensionSupport} 单元测试（纯 JUnit 5）
 *
 * <p>覆盖 run / maint / fault / env / perf 五维度公式与退化特征三指标
 * （单调性 / 趋势性 / 鲁棒性），全部算例均可手算验证。
 *
 * @author PHM
 */
class ScoreDimensionSupportTest {

    private final ScoreDimensionSupport support = new ScoreDimensionSupport();

    // ==================== run ====================

    /**
     * run：累计 4320h / 设计 20000h → 寿命得分 78.4；30 天每天启动 1 次 → 扣 2 分 → 76.4
     */
    @Test
    void testRunScore() {
        DeviceDO device = device(4320, 20000);
        List<RunLogDO> runLogs = runLogs(LocalDate.of(2026, 1, 1), 30, 10d, 1, 0.5d);
        Map<String, Object> snapshot = new HashMap<>();

        double score = support.runScore(device, runLogs, 30, snapshot);

        assertEquals(76.4d, score, 1e-9);
        assertEquals(0.216d, num(snapshot, "lifeConsumeRatio"), 1e-9);
        assertEquals(1d, num(snapshot, "startCountDaily"), 1e-9);
    }

    /**
     * run：设计寿命缺失时取默认 20000h；日均启停 10 次 → 扣满 20 分
     */
    @Test
    void testRunScore_defaultDesignLifeAndStartPenaltyCap() {
        DeviceDO device = device(0, null);
        List<RunLogDO> runLogs = runLogs(LocalDate.of(2026, 1, 1), 10, 8d, 10, null);

        double score = support.runScore(device, runLogs, 10, new HashMap<>());

        assertEquals(80d, score, 1e-9);
    }

    // ==================== maint ====================

    /**
     * maint：未到首个保养周期（投运 10 天 &lt; 周期 30 天）→ 满分 100
     */
    @Test
    void testMaintScore_notDueYet() {
        LocalDate today = LocalDate.of(2026, 10, 14);
        DeviceDO device = device(0, 20000);
        device.setImportanceLevel(4);
        device.setCommissionDate(today.minusDays(10));

        double score = support.maintScore(device, new ArrayList<>(), today, new HashMap<>());

        assertEquals(100d, score, 1e-9);
    }

    /**
     * maint：重要度 4 → 周期 30 天 → 计划 12 次；实际 12 次且最近一次为今天 → 满分 100
     */
    @Test
    void testMaintScore_fullCompliance() {
        LocalDate today = LocalDate.of(2026, 10, 14);
        DeviceDO device = device(0, 20000);
        device.setImportanceLevel(4);
        device.setCommissionDate(today.minusYears(2));
        List<MaintenanceRecordDO> records = new ArrayList<>();
        for (int i = 0; i < 12; i++) {
            MaintenanceRecordDO record = new MaintenanceRecordDO();
            record.setStartTime(today.minusDays(i * 30L).atTime(9, 0));
            record.setPlanFlag(1);
            records.add(record);
        }
        Map<String, Object> snapshot = new HashMap<>();

        double score = support.maintScore(device, records, today, snapshot);

        assertEquals(100d, score, 1e-9);
        assertEquals(12, intValue(snapshot, "maintPlanCount"));
        assertEquals(12, intValue(snapshot, "maintActualCount"));
        assertEquals(1d, num(snapshot, "maintCompliance"), 1e-9);
        assertEquals(1d, num(snapshot, "maintInPlanRatio"), 1e-9);
    }

    /**
     * maint：完全无维保记录且已过首个周期 → 依从率 0、超期 335 天 → 惩罚封顶 30 → 0 分
     */
    @Test
    void testMaintScore_noRecord() {
        LocalDate today = LocalDate.of(2026, 10, 14);
        DeviceDO device = device(0, 20000);
        device.setImportanceLevel(4);
        device.setCommissionDate(today.minusYears(2));

        double score = support.maintScore(device, new ArrayList<>(), today, new HashMap<>());

        assertEquals(0d, score, 1e-9);
    }

    /**
     * maint：保养周期默认逻辑（重要度 + 类别微调）
     */
    @Test
    void testMaintIntervalDays() {
        DeviceDO device = device(0, 20000);

        device.setImportanceLevel(1);
        assertEquals(120, support.maintIntervalDays(device));
        device.setImportanceLevel(3);
        assertEquals(60, support.maintIntervalDays(device));
        device.setImportanceLevel(5);
        assertEquals(30, support.maintIntervalDays(device));
        // 旋转机械 → 周期 × 0.5
        device.setImportanceLevel(4);
        device.setCategory("旋转机械");
        assertEquals(15, support.maintIntervalDays(device));
        // 环境 / 辅助设备 → 周期 × 1.5
        device.setImportanceLevel(3);
        device.setCategory("环境设备");
        assertEquals(90, support.maintIntervalDays(device));
    }

    // ==================== fault ====================

    /**
     * fault：无故障 → 衰减项 100、MTBF 300h → 15 分、可用度 100 →
     * 0.5×100 + 0.3×15 + 0.2×100 = 74.5
     */
    @Test
    void testFaultScore_noFault() {
        DeviceDO device = device(4320, 20000);
        List<RunLogDO> runLogs = runLogs(LocalDate.of(2026, 1, 1), 30, 10d, 1, 0.5d);

        double score = support.faultScore(device, new ArrayList<>(), runLogs, 30, new HashMap<>());

        assertEquals(74.5d, score, 1e-9);
    }

    /**
     * fault：1 次一般故障（权重 1）→ 衰减项 100·e^-0.15 = 86.0708、MTBF 300h → 15 分、可用度 100 →
     * 0.5×86.0708 + 0.3×15 + 0.2×100 = 67.5354
     */
    @Test
    void testFaultScore_oneGeneralFault() {
        DeviceDO device = device(4320, 20000);
        List<RunLogDO> runLogs = runLogs(LocalDate.of(2026, 1, 1), 30, 10d, 1, 0.5d);
        List<FaultRecordDO> faults = new ArrayList<>();
        FaultRecordDO fault = new FaultRecordDO();
        fault.setFaultLevel(2);
        fault.setOccurTime(LocalDateTime.of(2026, 1, 15, 10, 0));
        fault.setDowntimeHours(0d);
        faults.add(fault);
        Map<String, Object> snapshot = new HashMap<>();

        double score = support.faultScore(device, faults, runLogs, 30, snapshot);

        assertEquals(86.07d, num(snapshot, "faultDecayScore"), 1e-2);
        assertEquals(300d, num(snapshot, "mtbfHours"), 1e-9);
        assertEquals(67.5354d, score, 1e-3);
    }

    /**
     * fault：加权系数 1/2/3/4 → 0.5/1/2/4
     */
    @Test
    void testFaultWeight() {
        assertEquals(0.5d, ScoreDimensionSupport.faultWeight(1), 1e-9);
        assertEquals(1d, ScoreDimensionSupport.faultWeight(2), 1e-9);
        assertEquals(2d, ScoreDimensionSupport.faultWeight(3), 1e-9);
        assertEquals(4d, ScoreDimensionSupport.faultWeight(4), 1e-9);
        assertEquals(1d, ScoreDimensionSupport.faultWeight(null), 1e-9);
    }

    // ==================== env ====================

    /**
     * env：8 个有效样本（4 温度 + 4 湿度）中 4 个越限 → 比例 0.5 → 50 分
     */
    @Test
    void testEnvScore() {
        List<RunLogDO> runLogs = new ArrayList<>();
        double[] temps = {20d, 25d, 30d, 15d};
        double[] humidities = {50d, 40d, 80d, 20d};
        for (int i = 0; i < temps.length; i++) {
            RunLogDO log = new RunLogDO();
            log.setRunDate(LocalDate.of(2026, 1, 1).plusDays(i));
            log.setEnvTemp(temps[i]);
            log.setEnvHumidity(humidities[i]);
            log.setAbnormalFlag(i == 2 ? 1 : 0);
            runLogs.add(log);
        }
        Map<String, Object> snapshot = new HashMap<>();

        double score = support.envScore(runLogs, snapshot);

        assertEquals(50d, score, 1e-9);
        assertEquals(8, intValue(snapshot, "envSampleCount"));
        assertEquals(4, intValue(snapshot, "envViolationCount"));
    }

    /**
     * env：无温湿度数据 → 不扣分（100）
     */
    @Test
    void testEnvScore_noData() {
        Map<String, Object> snapshot = new HashMap<>();

        assertEquals(100d, support.envScore(new ArrayList<>(), snapshot), 1e-9);
        assertEquals(0, intValue(snapshot, "envSampleCount"));
    }

    // ==================== perf ====================

    /**
     * perf：1 → 10 的完全线性退化，首尾窗口均值 1.5 / 9.5 →
     * 相对变化 5.333 → 归一化封顶 1 → 0 分
     */
    @Test
    void testPerfScore_linearDegradation() {
        List<Double> series = Arrays.asList(1d, 2d, 3d, 4d, 5d, 6d, 7d, 8d, 9d, 10d);
        Map<String, Object> snapshot = new HashMap<>();

        double score = support.perfScore(series, snapshot);

        assertEquals(0d, score, 1e-9);
        assertEquals(1d, num(snapshot, "monotonicity"), 1e-9);
        assertEquals(1d, num(snapshot, "trendability"), 1e-9);
        assertEquals(1d, num(snapshot, "robustness"), 1e-9);
        assertEquals(10, intValue(snapshot, "perfSampleCount"));
    }

    /**
     * perf：首尾均值相同 → 相对变化 0 → 满分
     */
    @Test
    void testPerfScore_stable() {
        List<Double> series = Arrays.asList(10d, 10.1d, 10d, 10.1d, 10d);

        assertEquals(100d, support.perfScore(series, new HashMap<>()), 1e-9);
    }

    /**
     * perf：两点序列 10 → 11，相对变化 0.1 → 90 分
     */
    @Test
    void testPerfScore_twoPoints() {
        Map<String, Object> snapshot = new HashMap<>();

        double score = support.perfScore(Arrays.asList(10d, 11d), snapshot);

        assertEquals(90d, score, 1e-9);
        assertEquals(0.1d, num(snapshot, "degradationIncrement"), 1e-9);
    }

    /**
     * perf：无数据 → 满分并标记样本数 0
     */
    @Test
    void testPerfScore_noData() {
        Map<String, Object> snapshot = new HashMap<>();

        assertEquals(100d, support.perfScore(new ArrayList<>(), snapshot), 1e-9);
        assertEquals(0, intValue(snapshot, "perfSampleCount"));
    }

    // ==================== 退化特征三指标 ====================

    /**
     * 单调性 {@code Mon = |Σ sgn(Δx)| / (n-1)}
     */
    @Test
    void testMonotonicity() {
        assertEquals(1d, ScoreDimensionSupport.monotonicity(new double[]{1d, 2d, 3d, 4d, 5d}), 1e-9);
        assertEquals(1d, ScoreDimensionSupport.monotonicity(new double[]{5d, 4d, 3d, 2d, 1d}), 1e-9);
        assertEquals(0d, ScoreDimensionSupport.monotonicity(new double[]{1d, 2d, 1d, 2d, 1d}), 1e-9);
        // {1,2,3,3}：符号和 = 1 + 1 + 0 = 2，n - 1 = 3 → 2/3
        assertEquals(2d / 3, ScoreDimensionSupport.monotonicity(new double[]{1d, 2d, 3d, 3d}), 1e-9);
        assertEquals(0d, ScoreDimensionSupport.monotonicity(new double[]{1d}), 1e-9);
        assertEquals(0d, ScoreDimensionSupport.monotonicity(null), 1e-9);
    }

    /**
     * 趋势性 {@code Tre = |Pearson(x, t)|}
     */
    @Test
    void testTrendability() {
        assertEquals(1d, ScoreDimensionSupport.trendability(new double[]{1d, 2d, 3d, 4d, 5d}), 1e-9);
        assertEquals(1d, ScoreDimensionSupport.trendability(new double[]{5d, 4d, 3d, 2d, 1d}), 1e-9);
        assertEquals(0d, ScoreDimensionSupport.trendability(new double[]{5d, 5d, 5d, 5d}), 1e-9);
        // x = {1,3,1,3,1} 与 t 无线性相关（协方差为 0）
        assertEquals(0d, ScoreDimensionSupport.trendability(new double[]{1d, 3d, 1d, 3d, 1d}), 1e-9);
    }

    /**
     * 鲁棒性 {@code Rob = 1 - RMSE_残差 / mean(x)}：
     * <pre>
     * x = {1,3,1,3,1} → 斜率 0、均值 1.8、残差 ±0.8/±1.2 →
     * RMSE = sqrt(4.8/5) = 0.979796 → Rob = 1 - 0.979796/1.8 = 0.455669
     * </pre>
     */
    @Test
    void testRobustness() {
        assertEquals(1d, ScoreDimensionSupport.robustness(new double[]{1d, 2d, 3d, 4d, 5d}), 1e-9);
        assertEquals(0.455669d, ScoreDimensionSupport.robustness(new double[]{1d, 3d, 1d, 3d, 1d}), 1e-6);
        // 样本不足 3 个 → 视为完全鲁棒
        assertEquals(1d, ScoreDimensionSupport.robustness(new double[]{1d, 2d}), 1e-9);
    }

    /**
     * 区间裁剪与区间均值
     */
    @Test
    void testClampAndMean() {
        assertEquals(0d, ScoreDimensionSupport.clamp(-5d, 0d, 100d), 1e-9);
        assertEquals(100d, ScoreDimensionSupport.clamp(105d, 0d, 100d), 1e-9);
        assertEquals(50d, ScoreDimensionSupport.clamp(50d, 0d, 100d), 1e-9);
        assertEquals(2.5d, ScoreDimensionSupport.mean(new double[]{1d, 2d, 3d, 4d}, 0, 4), 1e-9);
        assertEquals(3.5d, ScoreDimensionSupport.mean(new double[]{1d, 2d, 3d, 4d}, 2, 4), 1e-9);
        assertEquals(0d, ScoreDimensionSupport.mean(new double[]{1d, 2d}, 2, 2), 1e-9);
    }

    // ==================== 工具方法 ====================

    /**
     * 快照取值（断言统一使用基本类型，避免装箱值参与重载解析）
     */
    private static double num(Map<String, Object> snapshot, String key) {
        return ((Number) snapshot.get(key)).doubleValue();
    }

    /**
     * 快照取整数值
     */
    private static int intValue(Map<String, Object> snapshot, String key) {
        return ((Number) snapshot.get(key)).intValue();
    }

    private static DeviceDO device(Integer accumulatedHours, Integer designLifeHours) {
        DeviceDO device = new DeviceDO();
        device.setId(1L);
        device.setDeviceCode("SLA");
        device.setDeviceName("光固化3D打印机");
        device.setCategory("增材制造设备");
        // 默认重要度 3（保养周期 60 天）；需要其它重要度的用例单独覆盖
        device.setImportanceLevel(3);
        device.setAccumulatedHours(accumulatedHours);
        device.setDesignLifeHours(designLifeHours);
        return device;
    }

    private static List<RunLogDO> runLogs(LocalDate startDate, int days, double runHours, int startCount,
                                          Double loadRatio) {
        List<RunLogDO> runLogs = new ArrayList<>(days);
        for (int i = 0; i < days; i++) {
            RunLogDO log = new RunLogDO();
            log.setDeviceId(1L);
            log.setRunDate(startDate.plusDays(i));
            log.setRunHours(runHours);
            log.setStartCount(startCount);
            log.setLoadRatio(loadRatio);
            runLogs.add(log);
        }
        return runLogs;
    }

}
