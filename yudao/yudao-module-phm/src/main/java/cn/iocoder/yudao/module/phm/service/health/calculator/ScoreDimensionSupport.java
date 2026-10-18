package cn.iocoder.yudao.module.phm.service.health.calculator;

import cn.iocoder.yudao.module.phm.dal.dataobject.DeviceDO;
import cn.iocoder.yudao.module.phm.dal.dataobject.FaultRecordDO;
import cn.iocoder.yudao.module.phm.dal.dataobject.MaintenanceRecordDO;
import cn.iocoder.yudao.module.phm.dal.dataobject.RunLogDO;
import org.springframework.stereotype.Component;

import java.time.LocalDate;
import java.time.temporal.ChronoUnit;
import java.util.List;
import java.util.Map;

/**
 * 五维度得分计算支撑（run / maint / fault / env / perf）
 *
 * <p>本类只做「纯计算」，不做任何数据库访问，便于单元测试。
 * 全部中间量写入调用方传入的 {@code snapshot}，作为 {@code HealthIndexRespVO.featureSnapshot} 的来源。
 *
 * <h2>公式汇总与论文依据</h2>
 * <table border="1">
 *     <caption>维度得分公式（论文依据见 {@code docs/06-代码规范与包结构.md} 第 5 节）</caption>
 *     <tr><th>维度</th><th>公式</th><th>依据</th></tr>
 *     <tr><td>run 运行状态</td>
 *     <td>{@code R = 累计运行小时 / 设计寿命小时}；{@code s = 100(1-R) - min(20, 日均启停×2) - 负载惩罚}</td>
 *     <td>设备寿命消耗率 / TPM 点检</td></tr>
 *     <tr><td>maint 维保依从</td>
 *     <td>{@code 依从率 = min(1, 实际次数 / 计划次数)}；{@code s = 100×依从率 - min(30, 超期天数/周期×20)}</td>
 *     <td>TPM / 计划维修依从性</td></tr>
 *     <tr><td>fault 故障历史</td>
 *     <td>{@code s = 0.5·100e^(-0.15Σw) + 0.3·100·min(1, MTBF/2000) + 0.2·100·(1-停机率)}</td>
 *     <td>指数衰减可靠度 + MTBF（可靠性统计）</td></tr>
 *     <tr><td>env 环境工况</td>
 *     <td>{@code s = 100(1 - 温湿度越限记录数 / 有效记录数)}</td>
 *     <td>实验室环境条件控制（18-28℃ / 30-70%RH）</td></tr>
 *     <tr><td>perf 性能趋势</td>
 *     <td>单调性 {@code Mon = |Σsgn(x_(i+1)-x_i)|/(n-1)}；趋势性 {@code Tre = |Pearson(x,t)|}；
 *     鲁棒性 {@code Rob = 1 - RMSE_残差/mean(x)}；{@code s = 100(1 - min(1, |Δ相对|/1.0))}</td>
 *     <td>Coble &amp; Hines 退化特征评价（单调性 / 趋势性 / 鲁棒性）</td></tr>
 * </table>
 *
 * @author PHM
 */
@Component
public class ScoreDimensionSupport {

    /**
     * 默认设计寿命（小时）：设备未维护 {@code design_life_hours} 时使用
     */
    public static final int DEFAULT_DESIGN_LIFE_HOURS = 20000;
    /**
     * 默认 MTBF 基准（小时）：MTBF 达到该值即认为故障维度满分
     */
    public static final double DEFAULT_MTBF_BASE_HOURS = 2000d;
    /**
     * 故障次数指数衰减系数 k：{@code 100·e^(-k·Σ加权故障)}；k=0.15 时 2 次一般故障约 74 分，
     * 与契约示例（近 12 月故障 2 次 → 74.2）一致
     */
    public static final double FAULT_DECAY_K = 0.15d;
    /**
     * 默认保养周期（天），下标 = {@code importance_level - 1}；
     * 即：重要度 1 → 120 天，2 → 90 天，3 → 60 天，4 → 30 天，5 → 30 天
     */
    public static final int[] DEFAULT_MAINT_INTERVAL_DAYS = new int[]{120, 90, 60, 30, 30};
    /**
     * 默认环境温度正常区间下限 ℃
     */
    public static final double DEFAULT_ENV_TEMP_MIN = 18d;
    /**
     * 默认环境温度正常区间上限 ℃
     */
    public static final double DEFAULT_ENV_TEMP_MAX = 28d;
    /**
     * 默认环境湿度正常区间下限 %RH
     */
    public static final double DEFAULT_ENV_HUMIDITY_MIN = 30d;
    /**
     * 默认环境湿度正常区间上限 %RH
     */
    public static final double DEFAULT_ENV_HUMIDITY_MAX = 70d;
    /**
     * 退化容差：退化特征首尾窗口相对变化达到 100% 视为完全退化（perf 得 0 分）
     */
    public static final double DEGRADATION_TOLERANCE = 1.0d;
    /**
     * 日均启停每 1 次的扣分
     */
    public static final double START_PENALTY_PER_DAY = 2.0d;
    /**
     * 启停强度扣分上限
     */
    public static final double MAX_START_PENALTY = 20d;
    /**
     * 维保超期扣分上限
     */
    public static final double MAX_OVERDUE_PENALTY = 30d;
    /**
     * 保养计划统计窗口（天）：按「近 12 月」口径
     */
    public static final int MAINT_PLAN_WINDOW_DAYS = 365;

    private static final double EPS = 1e-12d;

    // ==================== run 维度 ====================

    /**
     * run 运行状态维度得分
     *
     * <p>寿命消耗率 {@code R = 累计运行小时 / 设计寿命小时}（累计小时取 {@code phm_device.accumulated_hours}，
     * 设计寿命缺失时取默认 {@value #DEFAULT_DESIGN_LIFE_HOURS} 小时）；
     * 寿命得分 {@code 100(1-R)}；再按启停强度与平均负载折减：
     * <ul>
     *     <li>启停惩罚 {@code = min(20, 窗口内 Σstart_count / 窗口天数 × 2)}</li>
     *     <li>负载惩罚 {@code = 平均负载率 > 0.85 时 min(10, (平均负载率-0.85)×50)}</li>
     * </ul>
     *
     * @param device    设备
     * @param runLogs   评估窗口内的运行记录
     * @param windowDays 评估窗口天数
     * @param snapshot  特征快照（输出中间量）
     * @return 维度得分 0-100
     */
    public double runScore(DeviceDO device, List<RunLogDO> runLogs, int windowDays, Map<String, Object> snapshot) {
        return runScore(device, null, runLogs, windowDays, snapshot);
    }

    /**
     * run 运行状态维度得分（指定「截止某时点的累计运行小时」，用于子窗口熵权矩阵）
     *
     * @param device               设备
     * @param asOfAccumulatedHours 截止该子窗口的累计运行小时；为 {@code null} 时取设备当前累计值
     * @param runLogs              子窗口内的运行记录
     * @param windowDays           子窗口天数
     * @param snapshot             特征快照（输出中间量）
     * @return 维度得分 0-100
     */
    public double runScore(DeviceDO device, Integer asOfAccumulatedHours, List<RunLogDO> runLogs, int windowDays,
                           Map<String, Object> snapshot) {
        double windowRunHours = 0d;
        long windowStartCount = 0L;
        double loadSum = 0d;
        int loadCount = 0;
        for (RunLogDO log : runLogs) {
            windowRunHours += log.getRunHours() == null ? 0d : log.getRunHours();
            windowStartCount += log.getStartCount() == null ? 0 : log.getStartCount();
            if (log.getLoadRatio() != null) {
                loadSum += log.getLoadRatio();
                loadCount++;
            }
        }
        int accumulatedHours = asOfAccumulatedHours != null ? Math.max(0, asOfAccumulatedHours)
                : (device.getAccumulatedHours() == null ? 0 : device.getAccumulatedHours());
        Integer design = device.getDesignLifeHours();
        int designLifeHours = design == null || design <= 0 ? DEFAULT_DESIGN_LIFE_HOURS : design;
        double consumeRatio = Math.min(1d, accumulatedHours * 1d / designLifeHours);
        double lifeScore = 100d * (1d - consumeRatio);
        double startCountDaily = windowDays > 0 ? windowStartCount * 1d / windowDays : 0d;
        double startPenalty = Math.min(MAX_START_PENALTY, startCountDaily * START_PENALTY_PER_DAY);
        double avgLoad = loadCount > 0 ? loadSum / loadCount : 0d;
        double loadPenalty = avgLoad > 0.85d ? Math.min(10d, (avgLoad - 0.85d) * 50d) : 0d;
        double score = clamp(lifeScore - startPenalty - loadPenalty, 0d, 100d);
        if (snapshot != null) {
            snapshot.put("windowRunHours", round(windowRunHours, 2));
            snapshot.put("accumulatedHours", accumulatedHours);
            snapshot.put("designLifeHours", designLifeHours);
            snapshot.put("lifeConsumeRatio", round(consumeRatio, 4));
            snapshot.put("startCountDaily", round(startCountDaily, 4));
            snapshot.put("avgLoadRatio", round(avgLoad, 4));
            snapshot.put("runScore", round(score, 2));
        }
        return score;
    }

    // ==================== maint 维度 ====================

    /**
     * maint 维保依从维度得分
     *
     * <p>统计口径为「近 12 个月」（{@value #MAINT_PLAN_WINDOW_DAYS} 天），与评估窗口无关：
     * <ul>
     *     <li>计划次数 {@code = max(1, round(365 / 保养周期))}，
     *     保养周期由重要度决定（见 {@link #maintIntervalDays(DeviceDO)}），并按类别微调</li>
     *     <li>依从率 {@code = min(1, 实际维保次数 / 计划次数)}</li>
     *     <li>超期天数 {@code = max(0, 距今最近一次维保的天数 - 保养周期)}；无任何记录时取
     *     {@code 365 - 保养周期}</li>
     *     <li>{@code 得分 = 100×依从率 - min(30, 超期天数/保养周期×20)}</li>
     * </ul>
     *
     * <p>特例：从未维保但设备投运（或采购）时间不足一个保养周期时，视为「未到首个保养周期」，
     * 得满分（避免新设备被误判为 0 分）。
     *
     * @param device  设备
     * @param records 近 12 个月的维保记录
     * @param today   统计基准日
     * @param snapshot 特征快照（输出中间量）
     * @return 维度得分 0-100
     */
    public double maintScore(DeviceDO device, List<MaintenanceRecordDO> records, LocalDate today,
                             Map<String, Object> snapshot) {
        int intervalDays = maintIntervalDays(device);
        int planCount = Math.max(1, (int) Math.round(MAINT_PLAN_WINDOW_DAYS * 1d / intervalDays));
        int actualCount = records.size();
        LocalDate baseDate = device.getCommissionDate() != null ? device.getCommissionDate() : device.getPurchaseDate();
        boolean notDueYet = actualCount == 0 && baseDate != null
                && ChronoUnit.DAYS.between(baseDate, today) < intervalDays;
        if (notDueYet) {
            if (snapshot != null) {
                snapshot.put("maintIntervalDays", intervalDays);
                snapshot.put("maintPlanCount", planCount);
                snapshot.put("maintActualCount", 0);
                snapshot.put("maintCompliance", 1d);
                snapshot.put("maintOverdueDays", 0d);
                snapshot.put("maintScore", 100d);
                snapshot.put("maintRemark", "未到首个保养周期");
            }
            return 100d;
        }
        double compliance = Math.min(1d, actualCount * 1d / planCount);
        long inPlanCount = records.stream()
                .filter(record -> Integer.valueOf(1).equals(record.getPlanFlag())).count();
        double inPlanRatio = actualCount == 0 ? 0d : inPlanCount * 1d / actualCount;
        LocalDate lastDate = null;
        for (MaintenanceRecordDO record : records) {
            if (record.getStartTime() == null) {
                continue;
            }
            LocalDate date = record.getStartTime().toLocalDate();
            if (lastDate == null || date.isAfter(lastDate)) {
                lastDate = date;
            }
        }
        double overdueDays = lastDate == null
                ? MAINT_PLAN_WINDOW_DAYS - intervalDays
                : Math.max(0d, ChronoUnit.DAYS.between(lastDate, today) - intervalDays);
        double overduePenalty = Math.min(MAX_OVERDUE_PENALTY, overdueDays / intervalDays * 20d);
        double score = clamp(compliance * 100d - overduePenalty, 0d, 100d);
        if (snapshot != null) {
            snapshot.put("maintIntervalDays", intervalDays);
            snapshot.put("maintPlanCount", planCount);
            snapshot.put("maintActualCount", actualCount);
            snapshot.put("maintCompliance", round(compliance, 4));
            snapshot.put("maintInPlanRatio", round(inPlanRatio, 4));
            snapshot.put("maintOverdueDays", round(overdueDays, 1));
            snapshot.put("maintScore", round(score, 2));
        }
        return score;
    }

    /**
     * 保养周期（天）
     *
     * <p>默认逻辑：先按重要度取基础周期
     * （1 → 120 天，2 → 90 天，3 → 60 天，4 → 30 天，5 → 30 天），
     * 再按设备类别微调：
     * <ul>
     *     <li>类别包含「旋转」→ 周期 × 0.5（旋转机械劣化快，点检更密）</li>
     *     <li>类别包含「环境」或「辅助」→ 周期 × 1.5（辅助设备可放宽）</li>
     *     <li>其他 → 不变</li>
     * </ul>
     * 重要度缺失时按 3 处理。
     *
     * @param device 设备
     * @return 保养周期（天），最小 1
     */
    public int maintIntervalDays(DeviceDO device) {
        int level = device.getImportanceLevel() == null ? 3 : Math.max(1, Math.min(5, device.getImportanceLevel()));
        int interval = DEFAULT_MAINT_INTERVAL_DAYS[level - 1];
        String category = device.getCategory() == null ? "" : device.getCategory();
        if (category.contains("旋转")) {
            interval = (int) Math.round(interval * 0.5d);
        } else if (category.contains("环境") || category.contains("辅助")) {
            interval = (int) Math.round(interval * 1.5d);
        }
        return Math.max(1, interval);
    }

    // ==================== fault 维度 ====================

    /**
     * fault 故障历史维度得分
     *
     * <p>三项加权：
     * <ol>
     *     <li>故障加权次数指数衰减：{@code s1 = 100·e^(-0.15·Σw)}，
     *     {@code w} 按等级取 0.5（轻微）/ 1（一般）/ 2（严重）/ 4（致命）</li>
     *     <li>MTBF 相对基准：{@code s2 = 100·min(1, MTBF / 2000h)}，
     *     {@code MTBF = 窗口内累计运行小时 / 故障次数}（窗口内无运行记录时退化为设备累计运行小时；
     *     故障次数为 0 时 MTBF 取累计运行小时，即不扣分）</li>
     *     <li>可用度：{@code s3 = 100·(1 - min(0.5, 停机小时 / (窗口天数×24)))}</li>
     * </ol>
     * 最终 {@code 得分 = 0.5·s1 + 0.3·s2 + 0.2·s3}。
     *
     * @param device    设备
     * @param faults    评估窗口内的故障记录
     * @param runLogs   评估窗口内的运行记录
     * @param windowDays 评估窗口天数
     * @param snapshot  特征快照（输出中间量）
     * @return 维度得分 0-100
     */
    public double faultScore(DeviceDO device, List<FaultRecordDO> faults, List<RunLogDO> runLogs, int windowDays,
                             Map<String, Object> snapshot) {
        double weightedFaults = 0d;
        double downtimeHours = 0d;
        for (FaultRecordDO fault : faults) {
            weightedFaults += faultWeight(fault.getFaultLevel());
            downtimeHours += fault.getDowntimeHours() == null ? 0d : fault.getDowntimeHours();
        }
        double windowRunHours = 0d;
        for (RunLogDO log : runLogs) {
            windowRunHours += log.getRunHours() == null ? 0d : log.getRunHours();
        }
        double accumulatedHours = device.getAccumulatedHours() == null ? 0d : device.getAccumulatedHours();
        double totalRunHours = windowRunHours > 0 ? windowRunHours : accumulatedHours;
        int faultCount = faults.size();
        double mtbf = faultCount > 0 ? totalRunHours / faultCount : totalRunHours;
        double decayScore = 100d * Math.exp(-FAULT_DECAY_K * weightedFaults);
        double mtbfScore = 100d * Math.min(1d, mtbf / DEFAULT_MTBF_BASE_HOURS);
        double downtimeRatio = windowDays > 0 ? downtimeHours / (windowDays * 24d) : 0d;
        double availabilityScore = 100d * (1d - Math.min(0.5d, downtimeRatio));
        double score = clamp(0.5d * decayScore + 0.3d * mtbfScore + 0.2d * availabilityScore, 0d, 100d);
        if (snapshot != null) {
            snapshot.put("faultCount", faultCount);
            snapshot.put("weightedFaults", round(weightedFaults, 4));
            snapshot.put("faultDowntimeHours", round(downtimeHours, 2));
            snapshot.put("mtbfHours", round(mtbf, 2));
            snapshot.put("windowRunHours", round(windowRunHours, 2));
            snapshot.put("faultDecayScore", round(decayScore, 2));
            snapshot.put("faultMtbfScore", round(mtbfScore, 2));
            snapshot.put("faultScore", round(score, 2));
        }
        return score;
    }

    /**
     * 故障等级加权系数：1 轻微 → 0.5，2 一般 → 1，3 严重 → 2，4 致命 → 4；其他 → 1
     *
     * @param faultLevel 故障等级
     * @return 加权系数
     */
    public static double faultWeight(Integer faultLevel) {
        if (faultLevel == null) {
            return 1d;
        }
        switch (faultLevel) {
            case 1:
                return 0.5d;
            case 3:
                return 2d;
            case 4:
                return 4d;
            default:
                return 1d;
        }
    }

    // ==================== env 维度 ====================

    /**
     * env 环境工况维度得分
     *
     * <p>统计窗口内运行记录的 {@code env_temp} / {@code env_humidity} 越限比例
     * （默认温度 18-28℃、湿度 30-70%RH）：
     * {@code 得分 = 100 × (1 - 越限记录数 / 有效记录数)}。
     *
     * <p>无温湿度数据时按不扣分处理（返回 100），并在快照中标记
     * {@code envSampleCount = 0}，便于前端与算法侧识别。
     *
     * @param runLogs  评估窗口内的运行记录
     * @param snapshot 特征快照（输出中间量）
     * @return 维度得分 0-100
     */
    public double envScore(List<RunLogDO> runLogs, Map<String, Object> snapshot) {
        int tempSamples = 0;
        int tempViolations = 0;
        int humiditySamples = 0;
        int humidityViolations = 0;
        int abnormalDays = 0;
        for (RunLogDO log : runLogs) {
            if (log.getEnvTemp() != null) {
                tempSamples++;
                if (log.getEnvTemp() < DEFAULT_ENV_TEMP_MIN || log.getEnvTemp() > DEFAULT_ENV_TEMP_MAX) {
                    tempViolations++;
                }
            }
            if (log.getEnvHumidity() != null) {
                humiditySamples++;
                if (log.getEnvHumidity() < DEFAULT_ENV_HUMIDITY_MIN
                        || log.getEnvHumidity() > DEFAULT_ENV_HUMIDITY_MAX) {
                    humidityViolations++;
                }
            }
            if (Integer.valueOf(1).equals(log.getAbnormalFlag())) {
                abnormalDays++;
            }
        }
        int samples = tempSamples + humiditySamples;
        int violations = tempViolations + humidityViolations;
        double violationRatio = samples == 0 ? 0d : violations * 1d / samples;
        double score = clamp(100d * (1d - violationRatio), 0d, 100d);
        if (snapshot != null) {
            snapshot.put("envSampleCount", samples);
            snapshot.put("envViolationCount", violations);
            snapshot.put("envViolationRatio", round(violationRatio, 4));
            snapshot.put("envTempRange", DEFAULT_ENV_TEMP_MIN + "-" + DEFAULT_ENV_TEMP_MAX + "℃");
            snapshot.put("envHumidityRange", DEFAULT_ENV_HUMIDITY_MIN + "-" + DEFAULT_ENV_HUMIDITY_MAX + "%RH");
            snapshot.put("abnormalDayCount", abnormalDays);
            snapshot.put("envScore", round(score, 2));
        }
        return score;
    }

    // ==================== perf 维度 ====================

    /**
     * perf 性能趋势维度得分
     *
     * <p>输入为主指标（{@code phm_measurement_daily.val_avg}）按日期升序的退化序列：
     * <ol>
     *     <li>退化增量：首尾各取 {@code k = max(1, n/5)} 个点的均值，
     *     {@code |Δ| = |mean(尾) - mean(首)| / |mean(首)|}；</li>
     *     <li>归一化退化增量 {@code = min(1, |Δ| / 1.0)}（相对变化 100% 视为完全退化）；</li>
     *     <li>{@code 得分 = 100 × (1 - 归一化退化增量)}。</li>
     * </ol>
     *
     * <p>同时输出退化特征评价三指标（Coble &amp; Hines）：
     * 单调性 {@link #monotonicity(double[])}、趋势性 {@link #trendability(double[])}、
     * 鲁棒性 {@link #robustness(double[])}。
     *
     * @param series   退化序列（按时间升序），可为空
     * @param snapshot 特征快照（输出中间量）
     * @return 维度得分 0-100
     */
    public double perfScore(List<Double> series, Map<String, Object> snapshot) {
        if (series == null || series.isEmpty()) {
            if (snapshot != null) {
                snapshot.put("perfSampleCount", 0);
                snapshot.put("monotonicity", 0d);
                snapshot.put("trendability", 0d);
                snapshot.put("robustness", 1d);
                snapshot.put("perfScore", 100d);
                snapshot.put("perfRemark", "无性能趋势数据，按不扣分处理");
            }
            return 100d;
        }
        double[] x = new double[series.size()];
        for (int i = 0; i < series.size(); i++) {
            x[i] = series.get(i);
        }
        int n = x.length;
        double monotonicity = monotonicity(x);
        double trendability = trendability(x);
        double robustness = robustness(x);
        double degradationIncrement = 0d;
        double score = 100d;
        if (n >= 2) {
            int k = Math.max(1, n / 5);
            double head = mean(x, 0, k);
            double tail = mean(x, n - k, n);
            degradationIncrement = Math.abs(head) < EPS ? 0d : Math.abs(tail - head) / Math.abs(head);
            double normalized = Math.min(1d, degradationIncrement / DEGRADATION_TOLERANCE);
            score = clamp(100d * (1d - normalized), 0d, 100d);
        }
        if (snapshot != null) {
            snapshot.put("perfSampleCount", n);
            snapshot.put("perfLatestValue", round(x[n - 1], 6));
            snapshot.put("monotonicity", round(monotonicity, 4));
            snapshot.put("trendability", round(trendability, 4));
            snapshot.put("robustness", round(robustness, 4));
            snapshot.put("degradationIncrement", round(degradationIncrement, 4));
            snapshot.put("perfScore", round(score, 2));
        }
        return score;
    }

    /**
     * 单调性（Coble &amp; Hines）：{@code Mon = |Σ_i sgn(x_(i+1) - x_i)| / (n - 1)}
     *
     * <p>取值 0-1，1 表示序列完全单调（递增或递减）。
     *
     * @param x 序列
     * @return 单调性 0-1；样本不足 2 个时返回 0
     */
    public static double monotonicity(double[] x) {
        if (x == null || x.length < 2) {
            return 0d;
        }
        double sum = 0d;
        for (int i = 0; i < x.length - 1; i++) {
            sum += Math.signum(x[i + 1] - x[i]);
        }
        return Math.abs(sum) / (x.length - 1d);
    }

    /**
     * 趋势性：{@code Tre = |Pearson(x, t)|}，t 为等间隔时间轴 0,1,2,…
     *
     * <p>取值 0-1，1 表示与时间完全线性相关（等价于 |Spearman| 在单调无并列时）。
     *
     * @param x 序列
     * @return 趋势性 0-1；样本不足 2 个或序列为常量时返回 0
     */
    public static double trendability(double[] x) {
        if (x == null || x.length < 2) {
            return 0d;
        }
        int n = x.length;
        double meanT = (n - 1) / 2d;
        double meanX = mean(x, 0, n);
        double cov = 0d;
        double varT = 0d;
        double varX = 0d;
        for (int i = 0; i < n; i++) {
            double dt = i - meanT;
            double dx = x[i] - meanX;
            cov += dt * dx;
            varT += dt * dt;
            varX += dx * dx;
        }
        if (varT <= EPS || varX <= EPS) {
            return 0d;
        }
        return Math.min(1d, Math.abs(cov / Math.sqrt(varT * varX)));
    }

    /**
     * 鲁棒性：{@code Rob = 1 - RMSE_残差 / mean(x)}，残差来自最小二乘线性拟合 {@code x̂ = a + b·t}
     *
     * <p>取值 0-1，1 表示退化趋势平滑无噪声。
     *
     * @param x 序列
     * @return 鲁棒性 0-1；样本不足 3 个或均值为 0 时返回 1
     */
    public static double robustness(double[] x) {
        if (x == null || x.length < 3) {
            return 1d;
        }
        int n = x.length;
        double meanT = (n - 1) / 2d;
        double meanX = mean(x, 0, n);
        double cov = 0d;
        double varT = 0d;
        for (int i = 0; i < n; i++) {
            cov += (i - meanT) * (x[i] - meanX);
            varT += (i - meanT) * (i - meanT);
        }
        double slope = varT <= EPS ? 0d : cov / varT;
        double intercept = meanX - slope * meanT;
        double sse = 0d;
        for (int i = 0; i < n; i++) {
            double residual = x[i] - (intercept + slope * i);
            sse += residual * residual;
        }
        double rmse = Math.sqrt(sse / n);
        double scale = Math.abs(meanX);
        if (scale < EPS) {
            return 1d;
        }
        return clamp(1d - rmse / scale, 0d, 1d);
    }

    // ==================== 通用工具 ====================

    /**
     * 区间裁剪
     *
     * @param value 输入
     * @param min   下限
     * @param max   上限
     * @return 裁剪后的值
     */
    public static double clamp(double value, double min, double max) {
        return Math.max(min, Math.min(max, value));
    }

    /**
     * 区间均值
     *
     * @param values 数组
     * @param from   起始下标（含）
     * @param to     结束下标（不含）
     * @return 均值；区间为空时返回 0
     */
    public static double mean(double[] values, int from, int to) {
        if (values == null || from >= to || to > values.length) {
            return 0d;
        }
        double sum = 0d;
        for (int i = from; i < to; i++) {
            sum += values[i];
        }
        return sum / (to - from);
    }

    /**
     * 四舍五入，避免 JSON 快照出现浮点噪声
     */
    private static double round(double value, int scale) {
        double factor = Math.pow(10, scale);
        return Math.round(value * factor) / factor;
    }

}
