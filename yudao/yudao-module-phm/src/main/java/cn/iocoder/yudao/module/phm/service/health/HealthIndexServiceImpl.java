package cn.iocoder.yudao.module.phm.service.health;

import cn.iocoder.yudao.framework.common.pojo.PageParam;
import cn.iocoder.yudao.framework.common.pojo.PageResult;
import cn.iocoder.yudao.framework.common.util.json.JsonUtils;
import cn.iocoder.yudao.framework.mybatis.core.query.LambdaQueryWrapperX;
import cn.iocoder.yudao.module.phm.controller.admin.device.vo.DevicePageReqVO;
import cn.iocoder.yudao.module.phm.controller.admin.health.vo.HealthCalcReqVO;
import cn.iocoder.yudao.module.phm.controller.admin.health.vo.HealthIndexPageReqVO;
import cn.iocoder.yudao.module.phm.controller.admin.health.vo.HealthIndexRespVO;
import cn.iocoder.yudao.module.phm.controller.admin.health.vo.HealthIndexTrendVO;
import cn.iocoder.yudao.module.phm.controller.admin.health.vo.HealthOverviewVO;
import cn.iocoder.yudao.module.phm.controller.admin.health.vo.SubScoreVO;
import cn.iocoder.yudao.module.phm.controller.admin.health.vo.TopFactorVO;
import cn.iocoder.yudao.module.phm.convert.HealthIndexConvert;
import cn.iocoder.yudao.module.phm.dal.dataobject.DeviceDO;
import cn.iocoder.yudao.module.phm.dal.dataobject.FaultRecordDO;
import cn.iocoder.yudao.module.phm.dal.dataobject.HealthIndexDO;
import cn.iocoder.yudao.module.phm.dal.dataobject.MaintenanceRecordDO;
import cn.iocoder.yudao.module.phm.dal.dataobject.MeasurementDailyDO;
import cn.iocoder.yudao.module.phm.dal.dataobject.MeasurementDO;
import cn.iocoder.yudao.module.phm.dal.dataobject.RuleDO;
import cn.iocoder.yudao.module.phm.dal.dataobject.RulPredictionDO;
import cn.iocoder.yudao.module.phm.dal.dataobject.RunLogDO;
import cn.iocoder.yudao.module.phm.dal.dataobject.SensorDO;
import cn.iocoder.yudao.module.phm.dal.mysql.FaultRecordMapper;
import cn.iocoder.yudao.module.phm.dal.mysql.HealthIndexMapper;
import cn.iocoder.yudao.module.phm.dal.mysql.MaintenanceRecordMapper;
import cn.iocoder.yudao.module.phm.dal.mysql.MeasurementDailyMapper;
import cn.iocoder.yudao.module.phm.dal.mysql.MeasurementMapper;
import cn.iocoder.yudao.module.phm.dal.mysql.RuleMapper;
import cn.iocoder.yudao.module.phm.dal.mysql.RulPredictionMapper;
import cn.iocoder.yudao.module.phm.dal.mysql.RunLogMapper;
import cn.iocoder.yudao.module.phm.dal.mysql.SensorMapper;
import cn.iocoder.yudao.module.phm.enums.DegradationStageEnum;
import cn.iocoder.yudao.module.phm.enums.DeviceStatusEnum;
import cn.iocoder.yudao.module.phm.enums.HealthLevelEnum;
import cn.iocoder.yudao.module.phm.enums.HiMethodEnum;
import cn.iocoder.yudao.module.phm.enums.LifecycleStageEnum;
import cn.iocoder.yudao.module.phm.framework.algorithm.PhmAlgorithmClient;
import cn.iocoder.yudao.module.phm.framework.algorithm.dto.AlgoHealthIndexReqDTO;
import cn.iocoder.yudao.module.phm.framework.algorithm.dto.AlgoHealthIndexRespDTO;
import cn.iocoder.yudao.module.phm.framework.algorithm.dto.AlgoSeriesDTO;
import cn.iocoder.yudao.module.phm.framework.algorithm.dto.AlgoSubScoreDTO;
import cn.iocoder.yudao.module.phm.framework.algorithm.dto.AlgoTopFactorDTO;
import cn.iocoder.yudao.module.phm.service.device.DeviceService;
import cn.iocoder.yudao.module.phm.service.health.calculator.AhpCalculator;
import cn.iocoder.yudao.module.phm.service.health.calculator.CombinedWeightCalculator;
import cn.iocoder.yudao.module.phm.service.health.calculator.EntropyWeightCalculator;
import cn.iocoder.yudao.module.phm.service.health.calculator.FuzzyEvaluator;
import cn.iocoder.yudao.module.phm.service.health.calculator.HiCalculator;
import cn.iocoder.yudao.module.phm.service.health.calculator.MahalanobisCalculator;
import cn.iocoder.yudao.module.phm.service.health.calculator.ScoreDimensionSupport;
import jakarta.annotation.Resource;
import lombok.extern.slf4j.Slf4j;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;
import org.springframework.validation.annotation.Validated;

import java.time.LocalDate;
import java.time.LocalDateTime;
import java.time.temporal.ChronoUnit;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.Collections;
import java.util.HashMap;
import java.util.HashSet;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.Set;

import static cn.iocoder.yudao.framework.common.exception.util.ServiceExceptionUtil.exception;
import static cn.iocoder.yudao.module.phm.enums.ErrorCodeConstants.HEALTH_INDEX_NO_DATA;

/**
 * PHM 健康评分 Service 实现（Java 内置算法，不依赖 Python 算法服务）
 *
 * <h2>实现要点</h2>
 * <ol>
 *     <li><b>规则</b>：按设备类别匹配 {@code phm_rule}（类别精确匹配 → 通用规则 → 最新启用规则）；
 *     规则缺失时使用 06 文档默认权重
 *     {@code run 0.30 / maint 0.25 / fault 0.25 / env 0.10 / perf 0.10}</li>
 *     <li><b>维度分</b>：run / maint / fault / env / perf 五维度真实取数打分，
 *     公式与论文依据见 {@link ScoreDimensionSupport}</li>
 *     <li><b>权重</b>：熵权由「评估窗口按 30 天切分的子窗口矩阵」计算（行为子窗口、列为维度），
 *     主观权重取规则 {@code ahp_matrix}（有则做一致性检验，{@code α = 0.5(1-min(CR,0.2)/0.2)}），
 *     无判断矩阵时取规则 {@code dim_weights}（α 固定 0.5）；
 *     {@code w_i = α·w_i^AHP + (1-α)·w_i^entropy}，各维度权重归一化</li>
 *     <li><b>融合</b>：默认 {@code HI = Σ w_i · s_i}；{@code method=MAHALANOBIS} 走
 *     {@link MahalanobisCalculator}，{@code method=FUZZY} 走 {@link FuzzyEvaluator}，
 *     {@code method=PCA_FUSION} 在 Java 侧降级为组合赋权（记录 warn 日志）</li>
 *     <li><b>等级 / 阶段</b>：等级按规则 {@code level_thresholds} 映射（缺失时用
 *     ≥90 优 / ≥75 良 / ≥60 中 / ≥40 差 / &lt;40 故障）；退化阶段按
 *     HI 与单调性判定（见 {@link DegradationStageEnum}）</li>
 *     <li><b>算法服务</b>：{@code PhmAlgorithmClient.isEnabled()} 为 true 时把特征交给算法服务，
 *     失败记录 warn 并保留内置计算结果，保证系统可用</li>
 * </ol>
 *
 * @author PHM
 */
@Service
@Validated
@Slf4j
public class HealthIndexServiceImpl implements HealthIndexService {

    /**
     * 默认评估窗口（天）
     */
    private static final int DEFAULT_WINDOW_DAYS = 180;
    /**
     * 默认 RUL 失效阈值（HI 低于该值视为失效）
     */
    private static final double DEFAULT_RUL_THRESHOLD = 60d;
    /**
     * 维度数量
     */
    private static final int DIMENSION_COUNT = 5;
    /**
     * 熵权矩阵的最大子窗口数
     */
    private static final int MAX_SUB_WINDOWS = 6;
    /**
     * 子窗口最小天数
     */
    private static final int MIN_SUB_WINDOW_DAYS = 30;
    /**
     * 主要扣分项条数
     */
    private static final int TOP_FACTOR_COUNT = 3;
    /**
     * 维保统计窗口（月）
     */
    private static final int MAINT_WINDOW_MONTHS = 12;
    /**
     * NORMAL 阶段的单调性上限
     */
    private static final double NORMAL_MONOTONICITY_LIMIT = 0.3d;
    /**
     * NORMAL 阶段的 HI 下限
     */
    private static final double NORMAL_HI_LIMIT = 75d;
    /**
     * 扣分项最小有效扣分
     */
    private static final double MIN_EFFECTIVE_DEDUCTION = 0.01d;

    /**
     * R-28：算法服务与内置实现的 HI 最大允许偏差（分）。超过则认为入参/口径不一致，
     * 拒绝覆盖内置结果（典型：只传 series → 算法只算 perf 单维）。
     */
    private static final double ALGO_HI_MAX_DEVIATION = 20d;

    /**
     * 维度键（顺序固定：run / maint / fault / env / perf，与 {@code dim_weights} JSON 一致）
     */
    private static final String[] DIMENSION_KEYS = new String[]{"run", "maint", "fault", "env", "perf"};
    /**
     * 维度中文名（前端雷达图）
     */
    private static final String[] DIMENSION_NAMES = new String[]{"运行状态", "维保依从", "故障历史", "环境工况", "性能趋势"};
    /**
     * 扣分项名称
     */
    private static final String[] FACTOR_NAMES = new String[]{"寿命消耗", "维保依从", "故障频次", "环境越限", "性能退化趋势"};
    /**
     * 扣分项维护建议
     */
    private static final String[] FACTOR_SUGGESTIONS = new String[]{
            "寿命消耗偏高，建议评估大修或更换计划，并控制启停频次",
            "维保依从率偏低，建议缩短点检周期并严格执行计划保养",
            "缩短点检周期至 7 天，并针对高发故障模式开展 FMEA 分析",
            "环境温湿度越限，建议加装温湿度控制或调整设备安装位置",
            "性能指标呈退化趋势，建议加密监测并安排预测性维护"};
    /**
     * 主指标选择优先级：VIBRATION &gt; TEMPERATURE &gt; CURRENT
     */
    private static final List<String> SENSOR_TYPE_PRIORITY = Arrays.asList("VIBRATION", "TEMPERATURE", "CURRENT");

    @Resource
    private DeviceService deviceService;

    @Resource
    private HealthIndexMapper healthIndexMapper;

    @Resource
    private RunLogMapper runLogMapper;

    @Resource
    private MaintenanceRecordMapper maintenanceRecordMapper;

    @Resource
    private FaultRecordMapper faultRecordMapper;

    @Resource
    private MeasurementDailyMapper measurementDailyMapper;

    @Resource
    private MeasurementMapper measurementMapper;

    @Resource
    private SensorMapper sensorMapper;

    @Resource
    private RuleMapper ruleMapper;

    @Resource
    private RulPredictionMapper rulPredictionMapper;

    @Resource
    private ScoreDimensionSupport scoreDimensionSupport;

    @Resource
    private EntropyWeightCalculator entropyWeightCalculator;

    @Resource
    private AhpCalculator ahpCalculator;

    @Resource
    private CombinedWeightCalculator combinedWeightCalculator;

    @Resource
    private MahalanobisCalculator mahalanobisCalculator;

    @Resource
    private FuzzyEvaluator fuzzyEvaluator;

    @Resource
    private PhmAlgorithmClient phmAlgorithmClient;

    // ==================== 查询 ====================

    @Override
    public PageResult<HealthIndexRespVO> getHealthIndexPage(HealthIndexPageReqVO reqVO) {
        PageResult<HealthIndexDO> page = healthIndexMapper.selectPage(reqVO, new LambdaQueryWrapperX<HealthIndexDO>()
                .eqIfPresent(HealthIndexDO::getDeviceId, reqVO.getDeviceId())
                .eqIfPresent(HealthIndexDO::getHealthLevel, reqVO.getHealthLevel())
                .geIfPresent(HealthIndexDO::getCalcTime, reqVO.getStartTime())
                .leIfPresent(HealthIndexDO::getCalcTime, reqVO.getEndTime())
                .orderByDesc(HealthIndexDO::getId));
        List<HealthIndexRespVO> list = convertList(page.getList());
        return new PageResult<>(list, page.getTotal());
    }

    @Override
    public HealthIndexRespVO getLatestHealthIndex(Long deviceId) {
        HealthIndexDO record = getLatestHealthIndexDO(deviceId);
        if (record == null) {
            return null;
        }
        List<HealthIndexRespVO> list = convertList(Collections.singletonList(record));
        return list.get(0);
    }

    @Override
    public HealthIndexDO getLatestHealthIndexDO(Long deviceId) {
        if (deviceId == null) {
            return null;
        }
        return healthIndexMapper.selectOne(new LambdaQueryWrapperX<HealthIndexDO>()
                .eq(HealthIndexDO::getDeviceId, deviceId)
                .orderByDesc(HealthIndexDO::getCalcTime)
                .last("LIMIT 1"));
    }

    @Override
    public List<HealthIndexDO> getHealthIndexList(Long deviceId, LocalDateTime startTime, LocalDateTime endTime) {
        if (deviceId == null) {
            return Collections.emptyList();
        }
        return healthIndexMapper.selectList(new LambdaQueryWrapperX<HealthIndexDO>()
                .eq(HealthIndexDO::getDeviceId, deviceId)
                .geIfPresent(HealthIndexDO::getCalcTime, startTime)
                .leIfPresent(HealthIndexDO::getCalcTime, endTime)
                .orderByAsc(HealthIndexDO::getCalcTime));
    }

    @Override
    public List<HealthIndexTrendVO> getHealthIndexTrend(Long deviceId, LocalDateTime startTime, LocalDateTime endTime,
                                                        String granularity) {
        if (deviceId == null) {
            return Collections.emptyList();
        }
        // 当前仅支持按天（DAY）聚合：同一天多条记录取分数均值，等级/阶段取当天最后一条
        List<HealthIndexDO> records = getHealthIndexList(deviceId, startTime, endTime);
        Map<LocalDate, List<HealthIndexDO>> grouped = new LinkedHashMap<>();
        for (HealthIndexDO record : records) {
            if (record.getCalcTime() == null) {
                continue;
            }
            grouped.computeIfAbsent(record.getCalcTime().toLocalDate(), key -> new ArrayList<>()).add(record);
        }
        List<HealthIndexTrendVO> result = new ArrayList<>(grouped.size());
        for (Map.Entry<LocalDate, List<HealthIndexDO>> entry : grouped.entrySet()) {
            List<HealthIndexDO> sameDay = entry.getValue();
            HealthIndexDO last = sameDay.get(sameDay.size() - 1);
            double sum = 0d;
            int count = 0;
            for (HealthIndexDO record : sameDay) {
                if (record.getHiScore() != null) {
                    sum += record.getHiScore();
                    count++;
                }
            }
            HealthIndexTrendVO vo = new HealthIndexTrendVO();
            vo.setDeviceId(deviceId);
            vo.setStatDate(entry.getKey());
            vo.setHiScore(count == 0 ? null : round(sum / count, 2));
            vo.setHealthLevel(last.getHealthLevel());
            vo.setHealthLevelName(HealthLevelEnum.getNameByLevel(last.getHealthLevel()));
            vo.setDegradationStage(last.getDegradationStage());
            vo.setSampleCount(sameDay.size());
            result.add(vo);
        }
        result.sort((a, b) -> a.getStatDate().compareTo(b.getStatDate()));
        return result;
    }

    @Override
    public HealthOverviewVO getHealthOverview() {
        // 全量设备：分页 pageSize = -1 表示不分页
        DevicePageReqVO pageReqVO = new DevicePageReqVO();
        pageReqVO.setPageSize(PageParam.PAGE_SIZE_NONE);
        List<DeviceDO> devices = deviceService.getDevicePage(pageReqVO).getList();

        Map<String, Long> levelCounts = new LinkedHashMap<>();
        for (int level = HealthLevelEnum.EXCELLENT.getLevel(); level <= HealthLevelEnum.FAILURE.getLevel(); level++) {
            levelCounts.put(String.valueOf(level), 0L);
        }
        Map<String, Long> lifecycleCounts = new LinkedHashMap<>();
        long faultCount = 0L;
        long warningCount = 0L;
        double hiSum = 0d;
        long hiCount = 0L;
        double rulSum = 0d;
        long rulCount = 0L;
        for (DeviceDO device : devices) {
            if (device.getLifecycleStage() != null) {
                lifecycleCounts.merge(String.valueOf(device.getLifecycleStage()), 1L, Long::sum);
            }
            if (DeviceStatusEnum.FAULT.getStatus().equals(device.getStatus())) {
                faultCount++;
            }
            HealthIndexDO latest = getLatestHealthIndexDO(device.getId());
            if (latest != null && latest.getHiScore() != null) {
                hiSum += latest.getHiScore();
                hiCount++;
                int level = latest.getHealthLevel() != null ? latest.getHealthLevel()
                        : HealthLevelEnum.getByScore(latest.getHiScore()).getLevel();
                levelCounts.merge(String.valueOf(level), 1L, Long::sum);
                if (level >= HealthLevelEnum.FAIR.getLevel()) {
                    warningCount++;
                }
            }
            RulPredictionDO rul = selectLatestRulPrediction(device.getId());
            if (rul != null && rul.getRulValue() != null
                    && (rul.getRulUnit() == null || "DAY".equalsIgnoreCase(rul.getRulUnit()))) {
                rulSum += rul.getRulValue();
                rulCount++;
            }
        }
        HealthOverviewVO vo = new HealthOverviewVO();
        vo.setDeviceTotal((long) devices.size());
        vo.setLevelCounts(levelCounts);
        vo.setLifecycleCounts(lifecycleCounts);
        vo.setFaultCount(faultCount);
        vo.setWarningCount(warningCount);
        vo.setAvgHiScore(hiCount == 0 ? null : round(hiSum / hiCount, 2));
        vo.setAvgRulDays(rulCount == 0 ? null : round(rulSum / rulCount, 2));
        return vo;
    }

    // ==================== 计算 ====================

    @Override
    @Transactional(rollbackFor = Exception.class)
    public HealthIndexRespVO calculateHealthIndex(HealthCalcReqVO reqVO) {
        // 1. 设备与规则
        DeviceDO device = deviceService.validateDeviceExists(reqVO.getDeviceId());
        RuleDO rule = ruleMapper.selectEnabledByCategory(device.getCategory());
        int windowDays = resolveWindowDays(reqVO, rule);
        HiMethodEnum method = resolveMethod(reqVO, rule);
        LocalDateTime windowEnd = LocalDateTime.now();
        LocalDateTime windowStart = windowEnd.minusDays(windowDays);

        // 2. 取数（全部真实查询）
        List<RunLogDO> runLogs = runLogMapper.selectListByDeviceIdAndRunDateBetween(device.getId(),
                windowStart.toLocalDate(), windowEnd.toLocalDate());
        LocalDateTime maintStart = windowEnd.minusMonths(MAINT_WINDOW_MONTHS);
        List<MaintenanceRecordDO> maints = maintenanceRecordMapper.selectListByDeviceIdAndStartTimeBetween(
                device.getId(), maintStart, windowEnd);
        List<FaultRecordDO> faults = faultRecordMapper.selectListByDeviceIdAndOccurTimeBetween(
                device.getId(), windowStart, windowEnd);
        List<MeasurementDailyDO> dailyList = measurementDailyMapper.selectListByDeviceIdAndStatDateBetween(
                device.getId(), windowStart.toLocalDate(), windowEnd.toLocalDate());

        // 3. 无数据校验
        boolean hasRunData = !runLogs.isEmpty()
                || (device.getAccumulatedHours() != null && device.getAccumulatedHours() > 0);
        if (!hasRunData && maints.isEmpty() && faults.isEmpty() && dailyList.isEmpty()) {
            throw exception(HEALTH_INDEX_NO_DATA);
        }

        // 4. 主指标与退化序列
        List<SensorDO> sensors = sensorMapper.selectListByDeviceIdAndEnabled(device.getId());
        String metricKey = resolvePrimaryMetricKey(sensors, dailyList);
        List<MeasurementDailyDO> metricList = filterByMetricKey(dailyList, metricKey);
        List<Double> series = buildSeries(metricList);

        // 5. 五维度打分
        Map<String, Object> snapshot = new LinkedHashMap<>();
        snapshot.put("windowDays", windowDays);
        snapshot.put("metricKey", metricKey);
        snapshot.put("measurementDays", series.size());
        snapshot.put("runRecordDays", runLogs.size());
        snapshot.put("maintenanceRecords", maints.size());
        snapshot.put("faultRecords", faults.size());
        MeasurementDO latestMeasurement = measurementMapper.selectLatestValid(device.getId(), windowEnd);
        snapshot.put("lastValidMeasurement", latestMeasurement == null ? null : latestMeasurement.getTs().toString());
        snapshot.put("requestedMethod", method.getMethod());
        snapshot.put("ruleCode", rule == null ? null : rule.getRuleCode());
        double runScore = scoreDimensionSupport.runScore(device, runLogs, windowDays, snapshot);
        double maintScore = scoreDimensionSupport.maintScore(device, maints, windowEnd.toLocalDate(), snapshot);
        double faultScore = scoreDimensionSupport.faultScore(device, faults, runLogs, windowDays, snapshot);
        double envScore = scoreDimensionSupport.envScore(runLogs, snapshot);
        double perfScore = scoreDimensionSupport.perfScore(series, snapshot);
        double[] scores = new double[]{runScore, maintScore, faultScore, envScore, perfScore};

        // 6. 熵权矩阵（子窗口）+ AHP 权重
        double[][] indicatorMatrix = buildSubWindowMatrix(device, runLogs, maints, faults, metricList, metricKey,
                windowDays, windowStart, windowEnd);
        AhpWeights ahpWeights = resolveAhpWeights(rule, snapshot);
        double[] entropyWeights = entropyWeightCalculator.calculate(indicatorMatrix);
        snapshot.put("entropyWeights", roundArray(entropyWeights));
        snapshot.put("ahpWeights", roundArray(ahpWeights.weights));

        // 7. 融合
        CombinedWeightCalculator.WeightResult combined = combinedWeightCalculator.combine(
                indicatorMatrix, ahpWeights.weights, ahpWeights.cr);
        HiCalculator.HiInput input = HiCalculator.HiInput.builder()
                .dimensionScores(scores)
                .indicatorMatrix(indicatorMatrix)
                .ahpWeights(ahpWeights.weights)
                .ahpCr(ahpWeights.cr)
                .build();
        double hiScore;
        double[] displayWeights;
        if (method == HiMethodEnum.MAHALANOBIS) {
            HiCalculator.HiResult result = mahalanobisCalculator.calculate(input);
            hiScore = result.getHiScore();
            displayWeights = combined.getWeights();
            snapshot.put("hiDetail", result.getDetail());
        } else if (method == HiMethodEnum.FUZZY) {
            HiCalculator.HiResult result = fuzzyEvaluator.calculate(input);
            hiScore = result.getHiScore();
            displayWeights = combined.getWeights();
            snapshot.put("hiDetail", result.getDetail());
            snapshot.put("fuzzyMemberships", fuzzyEvaluator.evaluate(scores, combined.getWeights()).getMemberships());
        } else if (method == HiMethodEnum.ENTROPY) {
            displayWeights = entropyWeights;
            hiScore = CombinedWeightCalculator.weightedSum(scores, displayWeights);
        } else if (method == HiMethodEnum.AHP) {
            displayWeights = ahpWeights.weights;
            hiScore = CombinedWeightCalculator.weightedSum(scores, displayWeights);
        } else {
            // COMBINED_WEIGHT 以及 Java 侧未实现的 PCA_FUSION（降级为组合赋权）
            if (method == HiMethodEnum.PCA_FUSION) {
                log.warn("[calculateHealthIndex][PCA_FUSION 在 Java 侧未实现, 降级为组合赋权][deviceId({})]",
                        device.getId());
            }
            displayWeights = combined.getWeights();
            hiScore = CombinedWeightCalculator.weightedSum(scores, displayWeights);
        }
        hiScore = round(hiScore, 2);
        snapshot.put("alpha", combined.getAlpha());
        snapshot.put("ahpCr", ahpWeights.cr);
        snapshot.put("weights", roundArray(displayWeights));
        snapshot.put("hiScore", hiScore);

        // 8. 等级 / 退化阶段 / 扣分项
        double failureThreshold = rule != null && rule.getRulThreshold() != null
                ? rule.getRulThreshold() : DEFAULT_RUL_THRESHOLD;
        Integer healthLevel = resolveHealthLevel(hiScore, rule == null ? null : rule.getLevelThresholds());
        Double monotonicity = numberValue(snapshot.get("monotonicity"));
        Double trendability = numberValue(snapshot.get("trendability"));
        Double robustness = numberValue(snapshot.get("robustness"));

        HealthIndexRespVO respVO = new HealthIndexRespVO();
        respVO.setDeviceId(device.getId());
        respVO.setDeviceCode(device.getDeviceCode());
        respVO.setDeviceName(device.getDeviceName());
        respVO.setDeviceModel(device.getDeviceModel());
        respVO.setDeptName(device.getDeptName());
        respVO.setLifecycleStageName(LifecycleStageEnum.getNameByStage(device.getLifecycleStage()));
        respVO.setCalcTime(windowEnd);
        respVO.setHiScore(hiScore);
        respVO.setHealthLevel(healthLevel);
        respVO.setHealthLevelName(HealthLevelEnum.getNameByLevel(healthLevel));
        respVO.setDegradationStage(resolveDegradationStage(hiScore, monotonicity, failureThreshold));
        respVO.setMethod(method.getMethod());
        respVO.setModelVersion(buildModelVersion(method));
        respVO.setSubScores(buildSubScores(scores, displayWeights, snapshot));
        respVO.setTopFactors(buildTopFactors(scores, displayWeights));
        respVO.setFeatureSnapshot(snapshot);
        respVO.setMonotonicity(monotonicity);
        respVO.setTrendability(trendability);
        respVO.setRobustness(robustness);
        respVO.setWindowStart(windowStart);
        respVO.setWindowEnd(windowEnd);
        snapshot.put("failureThreshold", failureThreshold);

        // 9. 算法服务（启用时优先，失败降级为内置结果）
        applyAlgorithmResultIfEnabled(respVO, device, rule, metricList, faults, windowDays, method, failureThreshold);

        // 10. 落库（save 默认 true）
        if (!Boolean.FALSE.equals(reqVO.getSave())) {
            respVO.setId(saveHealthIndex(device, respVO));
        }
        return respVO;
    }

    // ==================== 私有：规则 / 方法 ====================

    /**
     * 解析评估窗口：请求 > 规则 > 默认 180 天
     */
    private int resolveWindowDays(HealthCalcReqVO reqVO, RuleDO rule) {
        if (reqVO.getWindowDays() != null && reqVO.getWindowDays() > 0) {
            return reqVO.getWindowDays();
        }
        if (rule != null && rule.getWindowDays() != null && rule.getWindowDays() > 0) {
            return rule.getWindowDays();
        }
        return DEFAULT_WINDOW_DAYS;
    }

    /**
     * 解析评估方法：请求 > 规则 > 默认 COMBINED_WEIGHT
     */
    private HiMethodEnum resolveMethod(HealthCalcReqVO reqVO, RuleDO rule) {
        if (reqVO.getMethod() != null && !reqVO.getMethod().isEmpty()) {
            HiMethodEnum method = HiMethodEnum.getByMethod(reqVO.getMethod());
            if (method != null) {
                return method;
            }
            log.warn("[resolveMethod][请求指定的评估方法({})非法, 回退规则/默认值]", reqVO.getMethod());
        }
        if (rule != null && rule.getMethod() != null) {
            HiMethodEnum method = HiMethodEnum.getByMethod(rule.getMethod());
            if (method != null) {
                return method;
            }
        }
        return HiMethodEnum.COMBINED_WEIGHT;
    }

    /**
     * 解析 AHP 权重：优先使用规则中的判断矩阵（并做一致性检验），否则使用规则维度权重
     */
    private AhpWeights resolveAhpWeights(RuleDO rule, Map<String, Object> snapshot) {
        double[] dimWeights = parseDimWeights(rule);
        double[][] matrix = parseAhpMatrix(rule);
        if (matrix != null && matrix.length == DIMENSION_COUNT && matrix[0].length == DIMENSION_COUNT) {
            try {
                AhpCalculator.AhpResult result = ahpCalculator.calculate(matrix);
                snapshot.put("ahpLambdaMax", round(result.getLambdaMax(), 4));
                snapshot.put("ahpCi", round(result.getCi(), 4));
                snapshot.put("ahpCr", round(result.getCr(), 4));
                snapshot.put("ahpConsistent", result.isConsistent());
                if (!result.isConsistent()) {
                    log.warn("[resolveAhpWeights][判断矩阵一致性不足 CR({}) >= 0.1, 将降低 AHP 权重占比]",
                            round(result.getCr(), 4));
                }
                return new AhpWeights(result.getWeights(), result.getCr());
            } catch (Exception ex) {
                log.warn("[resolveAhpWeights][AHP 计算失败, 退化为规则维度权重]", ex);
            }
        }
        return new AhpWeights(dimWeights, null);
    }

    /**
     * 解析规则维度权重 JSON：{@code {"run":0.3,"maint":0.25,"fault":0.25,"env":0.1,"perf":0.1}}
     */
    @SuppressWarnings("unchecked")
    private double[] parseDimWeights(RuleDO rule) {
        if (rule == null || rule.getDimWeights() == null || rule.getDimWeights().isEmpty()) {
            return CombinedWeightCalculator.DEFAULT_DIM_WEIGHTS.clone();
        }
        try {
            Map<String, Object> map = (Map<String, Object>) JsonUtils.parseObject(rule.getDimWeights(), Map.class);
            if (map == null) {
                return CombinedWeightCalculator.DEFAULT_DIM_WEIGHTS.clone();
            }
            double[] weights = new double[DIMENSION_COUNT];
            double total = 0d;
            for (int i = 0; i < DIMENSION_COUNT; i++) {
                Double value = numberValue(map.get(DIMENSION_KEYS[i]));
                weights[i] = value == null ? 0d : Math.max(0d, value);
                total += weights[i];
            }
            if (total <= 0d) {
                return CombinedWeightCalculator.DEFAULT_DIM_WEIGHTS.clone();
            }
            for (int i = 0; i < DIMENSION_COUNT; i++) {
                weights[i] = weights[i] / total;
            }
            return weights;
        } catch (Exception ex) {
            log.warn("[parseDimWeights][dim_weights 解析失败({}), 使用 06 文档默认权重]", rule.getDimWeights(), ex);
            return CombinedWeightCalculator.DEFAULT_DIM_WEIGHTS.clone();
        }
    }

    /**
     * 解析规则 AHP 判断矩阵 JSON（二维数组），解析失败或未配置返回 {@code null}
     */
    @SuppressWarnings("unchecked")
    private double[][] parseAhpMatrix(RuleDO rule) {
        if (rule == null || rule.getAhpMatrix() == null || rule.getAhpMatrix().isEmpty()) {
            return null;
        }
        try {
            List<Object> rows = (List<Object>) JsonUtils.parseObject(rule.getAhpMatrix(), List.class);
            if (rows == null || rows.isEmpty()) {
                return null;
            }
            double[][] matrix = new double[rows.size()][];
            for (int i = 0; i < rows.size(); i++) {
                Object row = rows.get(i);
                if (!(row instanceof List)) {
                    return null;
                }
                List<Object> cells = (List<Object>) row;
                matrix[i] = new double[cells.size()];
                for (int j = 0; j < cells.size(); j++) {
                    Double value = numberValue(cells.get(j));
                    matrix[i][j] = value == null ? 0d : value;
                }
            }
            return matrix;
        } catch (Exception ex) {
            log.warn("[parseAhpMatrix][ahp_matrix 解析失败({})]", rule.getAhpMatrix(), ex);
            return null;
        }
    }

    // ==================== 私有：维度与矩阵 ====================

    /**
     * 构造熵权决策矩阵：把评估窗口按 {@value #MIN_SUB_WINDOW_DAYS} 天切分为 2-{@value #MAX_SUB_WINDOWS} 个子窗口，
     * 每个子窗口计算 5 个维度得分作为一行样本。
     *
     * <p>说明：
     * <ul>
     *     <li>run 维度使用「截止该子窗口的累计运行小时」= 当前累计值 - 该子窗口之后的运行小时，
     *     使寿命消耗率随时间递增，从而体现时序离散度；</li>
     *     <li>maint 维度保持 12 个月的统计口径不变（计划/实际次数不随子窗口变化），
     *     仅超期惩罚随子窗口推进而变化，避免稀疏维保记录导致的 0/100 抖动；</li>
     *     <li>该矩阵仅用于计算熵权（客观权重），不参与最终 HI 的加权求和。</li>
     * </ul>
     */
    private double[][] buildSubWindowMatrix(DeviceDO device, List<RunLogDO> runLogs,
                                            List<MaintenanceRecordDO> maints, List<FaultRecordDO> faults,
                                            List<MeasurementDailyDO> metricList, String metricKey,
                                            int windowDays, LocalDateTime windowStart, LocalDateTime windowEnd) {
        int subWindowCount = Math.max(2, Math.min(MAX_SUB_WINDOWS, windowDays / MIN_SUB_WINDOW_DAYS));
        double[][] matrix = new double[subWindowCount][DIMENSION_COUNT];
        LocalDate windowStartDate = windowStart.toLocalDate();
        for (int i = 0; i < subWindowCount; i++) {
            LocalDate subStartDate = windowStartDate.plusDays((long) windowDays * i / subWindowCount);
            LocalDate subEndDate = windowStartDate.plusDays((long) windowDays * (i + 1) / subWindowCount);
            LocalDateTime subStart = subStartDate.atStartOfDay();
            LocalDateTime subEnd = i == subWindowCount - 1 ? windowEnd : subEndDate.atStartOfDay();
            int subDays = (int) Math.max(1, ChronoUnit.DAYS.between(subStartDate, subEndDate));

            List<RunLogDO> subRunLogs = new ArrayList<>();
            double runHoursAfter = 0d;
            for (RunLogDO log : runLogs) {
                if (log.getRunDate() == null) {
                    continue;
                }
                if (!log.getRunDate().isBefore(subStartDate) && log.getRunDate().isBefore(subEndDate)) {
                    subRunLogs.add(log);
                }
                if (!log.getRunDate().isBefore(subEndDate)) {
                    runHoursAfter += log.getRunHours() == null ? 0d : log.getRunHours();
                }
            }
            List<FaultRecordDO> subFaults = new ArrayList<>();
            for (FaultRecordDO fault : faults) {
                if (fault.getOccurTime() != null && !fault.getOccurTime().isBefore(subStart)
                        && fault.getOccurTime().isBefore(subEnd)) {
                    subFaults.add(fault);
                }
            }
            List<MeasurementDailyDO> subMetricList = new ArrayList<>();
            for (MeasurementDailyDO daily : metricList) {
                if (daily.getStatDate() != null && !daily.getStatDate().isBefore(subStartDate)
                        && daily.getStatDate().isBefore(subEndDate)) {
                    subMetricList.add(daily);
                }
            }
            int accumulated = device.getAccumulatedHours() == null ? 0 : device.getAccumulatedHours();
            int asOfAccumulated = (int) Math.max(0d, accumulated - runHoursAfter);

            Map<String, Object> subSnapshot = new HashMap<>();
            matrix[i][0] = scoreDimensionSupport.runScore(device, asOfAccumulated, subRunLogs, subDays, subSnapshot);
            // 维保：保持 12 月口径，仅超期惩罚随时间推进变化
            matrix[i][1] = scoreDimensionSupport.maintScore(device, maints, subEndDate, subSnapshot);
            matrix[i][2] = scoreDimensionSupport.faultScore(device, subFaults, subRunLogs, subDays, subSnapshot);
            matrix[i][3] = scoreDimensionSupport.envScore(subRunLogs, subSnapshot);
            matrix[i][4] = scoreDimensionSupport.perfScore(buildSeries(subMetricList), subSnapshot);
        }
        return matrix;
    }

    /**
     * 从有有效数据的指标中选择；优先用已映射的性能特征，排除已知工况指标。
     */
    private String resolvePrimaryMetricKey(List<SensorDO> sensors, List<MeasurementDailyDO> dailyList) {
        Set<String> available = new HashSet<>();
        for (MeasurementDailyDO daily : dailyList) {
            if (DeviceMetricPolicy.isPerformanceCandidate(daily.getMetricKey()) && daily.getValAvg() != null
                    && Double.isFinite(daily.getValAvg())) {
                available.add(daily.getMetricKey());
            }
        }
        String preferred = DeviceMetricPolicy.preferredMetric(available);
        if (preferred != null) {
            return preferred;
        }
        for (String sensorType : SENSOR_TYPE_PRIORITY) {
            String best = null;
            for (SensorDO sensor : sensors) {
                if (sensorType.equalsIgnoreCase(sensor.getSensorType()) && available.contains(sensor.getMetricKey())) {
                    if (best == null || sensor.getMetricKey().compareTo(best) > 0) {
                        best = sensor.getMetricKey();
                    }
                }
            }
            if (best != null) {
                return best;
            }
        }
        return available.stream().sorted().findFirst().orElse(null);
    }

    /**
     * 没有符合条件的主指标时，性能数据保持缺失。
     */
    private List<MeasurementDailyDO> filterByMetricKey(List<MeasurementDailyDO> dailyList, String metricKey) {
        if (metricKey == null || metricKey.isEmpty()) {
            return Collections.emptyList();
        }
        List<MeasurementDailyDO> result = new ArrayList<>();
        for (MeasurementDailyDO daily : dailyList) {
            if (metricKey.equals(daily.getMetricKey())) {
                result.add(daily);
            }
        }
        return result;
    }

    /**
     * 日聚合 → 退化序列（按日期升序，取 val_avg）
     */
    private List<Double> buildSeries(List<MeasurementDailyDO> metricList) {
        List<Double> series = new ArrayList<>(metricList.size());
        for (MeasurementDailyDO daily : metricList) {
            if (daily.getValAvg() != null) {
                series.add(daily.getValAvg());
            }
        }
        return series;
    }

    // ==================== 私有：等级 / 阶段 / 输出 ====================

    /**
     * 按规则 {@code level_thresholds} 映射健康等级；解析失败时用 {@link HealthLevelEnum#getByScore(Double)}
     */
    @SuppressWarnings("unchecked")
    private Integer resolveHealthLevel(Double hiScore, String levelThresholdsJson) {
        if (hiScore != null && levelThresholdsJson != null && !levelThresholdsJson.isEmpty()) {
            try {
                Map<String, Object> map = (Map<String, Object>) JsonUtils.parseObject(levelThresholdsJson, Map.class);
                if (map != null) {
                    for (Map.Entry<String, Object> entry : map.entrySet()) {
                        Object value = entry.getValue();
                        if (!(value instanceof List)) {
                            continue;
                        }
                        List<Object> range = (List<Object>) value;
                        if (range.size() < 2) {
                            continue;
                        }
                        Double min = numberValue(range.get(0));
                        Double max = numberValue(range.get(1));
                        if (min == null || max == null) {
                            continue;
                        }
                        if (hiScore >= min && (hiScore < max || (max >= 100d && hiScore <= max))) {
                            try {
                                return Integer.valueOf(entry.getKey());
                            } catch (NumberFormatException ignore) {
                                return HealthLevelEnum.getByScore(hiScore).getLevel();
                            }
                        }
                    }
                }
            } catch (Exception ex) {
                log.warn("[resolveHealthLevel][level_thresholds 解析失败({}), 使用默认阈值]",
                        levelThresholdsJson, ex);
            }
        }
        return HealthLevelEnum.getByScore(hiScore).getLevel();
    }

    /**
     * 退化阶段判定：
     * <ul>
     *     <li>{@code HI < 失效阈值} → CRITICAL</li>
     *     <li>{@code HI >= 75 且 单调性 < 0.3} → NORMAL</li>
     *     <li>其余 → DEGRADING</li>
     * </ul>
     */
    private String resolveDegradationStage(double hiScore, Double monotonicity, double failureThreshold) {
        if (hiScore < failureThreshold) {
            return DegradationStageEnum.CRITICAL.getStage();
        }
        double mono = monotonicity == null ? 0d : monotonicity;
        if (hiScore >= NORMAL_HI_LIMIT && mono < NORMAL_MONOTONICITY_LIMIT) {
            return DegradationStageEnum.NORMAL.getStage();
        }
        return DegradationStageEnum.DEGRADING.getStage();
    }

    /**
     * 模型/规则版本，形如 {@code hi-combined-v1}
     */
    private String buildModelVersion(HiMethodEnum method) {
        return "hi-" + method.getMethod().toLowerCase(Locale.ROOT) + "-v1";
    }

    /**
     * 构造维度得分（前端雷达图）
     */
    private List<SubScoreVO> buildSubScores(double[] scores, double[] weights, Map<String, Object> snapshot) {
        List<SubScoreVO> list = new ArrayList<>(DIMENSION_COUNT);
        for (int i = 0; i < DIMENSION_COUNT; i++) {
            SubScoreVO vo = new SubScoreVO();
            vo.setKey(DIMENSION_KEYS[i]);
            vo.setName(DIMENSION_NAMES[i]);
            vo.setScore(round(scores[i], 2));
            vo.setWeight(round(weights != null && i < weights.length ? weights[i] : 0d, 4));
            vo.setDetail(buildDimensionDetail(DIMENSION_KEYS[i], snapshot));
            list.add(vo);
        }
        return list;
    }

    /**
     * 维度说明文案（对齐契约示例，如「累计运行 4320h / 设计 20000h」）
     */
    private String buildDimensionDetail(String key, Map<String, Object> snapshot) {
        switch (key) {
            case "run":
                return String.format("累计运行 %sh / 设计 %sh", snapshot.get("accumulatedHours"),
                        snapshot.get("designLifeHours"));
            case "maint":
                return String.format("近 12 月保养 %s/%s 次", snapshot.get("maintActualCount"),
                        snapshot.get("maintPlanCount"));
            case "fault":
                return String.format("近 12 月故障 %s 次, MTBF %sh", snapshot.get("faultCount"),
                        snapshot.get("mtbfHours"));
            case "env":
                return String.format("温湿度越限 %s 次", snapshot.get("envViolationCount"));
            case "perf":
                return String.format("%s 单调性 %s", snapshot.get("metricKey"), snapshot.get("monotonicity"));
            default:
                return null;
        }
    }

    /**
     * 主要扣分项：取「加权扣分 = w_i · (100 - s_i)」最大的 {@value #TOP_FACTOR_COUNT} 项
     */
    private List<TopFactorVO> buildTopFactors(double[] scores, double[] weights) {
        double[] deductions = new double[DIMENSION_COUNT];
        List<Integer> indexes = new ArrayList<>(DIMENSION_COUNT);
        for (int i = 0; i < DIMENSION_COUNT; i++) {
            double weight = weights != null && i < weights.length ? weights[i] : 1d / DIMENSION_COUNT;
            deductions[i] = weight * (100d - scores[i]);
            indexes.add(i);
        }
        indexes.sort((a, b) -> Double.compare(deductions[b], deductions[a]));
        List<TopFactorVO> result = new ArrayList<>(TOP_FACTOR_COUNT);
        for (Integer index : indexes) {
            if (result.size() >= TOP_FACTOR_COUNT) {
                break;
            }
            if (deductions[index] <= MIN_EFFECTIVE_DEDUCTION) {
                continue;
            }
            TopFactorVO vo = new TopFactorVO();
            vo.setName(FACTOR_NAMES[index]);
            vo.setContribution(-round(deductions[index], 2));
            vo.setSuggestion(FACTOR_SUGGESTIONS[index]);
            result.add(vo);
        }
        return result;
    }

    // ==================== 私有：算法服务 ====================

    /**
     * 是否允许算法服务覆盖 Java 内置健康评分。
     *
     * <p><b>双线架构（2026-10 改造）</b>：HI 标准化与 HS 健康阶段划分以 Java 为唯一权威，
     * 因此默认 {@code false}——Python 侧的 HI 计算不再参与业务结果，只保留用于对照与演示。
     * 需要按 Python 口径做差异分析时，显式配置 {@code phm.algorithm.hi-enabled=true}。
     */
    @Value("${phm.algorithm.hi-enabled:false}")
    private boolean algorithmHiEnabled;

    /**
     * 若算法服务启用则调用，成功时覆盖内置结果，失败时保留内置结果并记录 warn
     */
    private void applyAlgorithmResultIfEnabled(HealthIndexRespVO respVO, DeviceDO device, RuleDO rule,
                                               List<MeasurementDailyDO> metricList, List<FaultRecordDO> faults,
                                               int windowDays, HiMethodEnum method, double failureThreshold) {
        if (!phmAlgorithmClient.isEnabled() || !algorithmHiEnabled) {
            return;
        }
        try {
            AlgoHealthIndexReqDTO req = buildAlgoRequest(respVO, device, rule, metricList, faults, windowDays, method,
                    failureThreshold);
            AlgoHealthIndexRespDTO algo = phmAlgorithmClient.calculateHealthIndex(req);
            if (algo == null) {
                log.warn("[applyAlgorithmResultIfEnabled][算法服务返回空, 使用 Java 内置结果][deviceId({})]",
                        device.getId());
                return;
            }
            mergeAlgoResult(respVO, algo);
        } catch (Exception ex) {
            log.warn("[applyAlgorithmResultIfEnabled][算法服务调用失败, 降级为 Java 内置算法][deviceId({})]",
                    device.getId(), ex);
        }
    }

    /**
     * 组装算法服务入参（特征 + 退化序列 + 规则快照）
     */
    private AlgoHealthIndexReqDTO buildAlgoRequest(HealthIndexRespVO respVO, DeviceDO device, RuleDO rule,
                                                   List<MeasurementDailyDO> metricList, List<FaultRecordDO> faults,
                                                   int windowDays, HiMethodEnum method, double failureThreshold) {
        String metricKey = String.valueOf(respVO.getFeatureSnapshot().get("metricKey"));
        LocalDate windowStartDate = respVO.getWindowStart().toLocalDate();
        List<Double> t = new ArrayList<>(metricList.size());
        List<Double> x = new ArrayList<>(metricList.size());
        List<Integer> eventFlags = new ArrayList<>(metricList.size());
        Set<LocalDate> faultDates = new HashSet<>();
        for (FaultRecordDO fault : faults) {
            if (fault.getOccurTime() != null) {
                faultDates.add(fault.getOccurTime().toLocalDate());
            }
        }
        for (MeasurementDailyDO daily : metricList) {
            if (daily.getValAvg() == null || daily.getStatDate() == null) {
                continue;
            }
            t.add((double) ChronoUnit.DAYS.between(windowStartDate, daily.getStatDate()));
            x.add(daily.getValAvg());
            eventFlags.add(faultDates.contains(daily.getStatDate()) ? 1 : 0);
        }
        Map<String, List<Double>> features = new LinkedHashMap<>();
        if (!"null".equals(metricKey) && !x.isEmpty()) {
            features.put(metricKey, x);
        }
        AlgoSeriesDTO series = AlgoSeriesDTO.builder()
                .unit("DAY")
                .t(t)
                .x(x)
                .features(features)
                .eventFlags(eventFlags)
                .build();
        Map<String, Object> ruleSnapshot = new LinkedHashMap<>();
        ruleSnapshot.put("ruleCode", rule == null ? null : rule.getRuleCode());
        ruleSnapshot.put("dimWeights", rule == null ? null : rule.getDimWeights());
        ruleSnapshot.put("levelThresholds", rule == null ? null : rule.getLevelThresholds());
        ruleSnapshot.put("ahpMatrix", rule == null ? null : rule.getAhpMatrix());
        ruleSnapshot.put("rulThreshold", failureThreshold);
        ruleSnapshot.put("weights", respVO.getFeatureSnapshot().get("weights"));
        // R-28：把 Java 已算好的五维分与权重传给算法服务，避免算法只能从 series 推 perf 单维。
        Map<String, Double> dimScores = new LinkedHashMap<>();
        Map<String, Double> dimWeights = new LinkedHashMap<>();
        if (respVO.getSubScores() != null) {
            for (SubScoreVO sub : respVO.getSubScores()) {
                if (sub.getKey() == null) {
                    continue;
                }
                if (sub.getScore() != null) {
                    dimScores.put(sub.getKey(), sub.getScore());
                }
                if (sub.getWeight() != null) {
                    dimWeights.put(sub.getKey(), sub.getWeight());
                }
            }
        }
        if (!dimWeights.isEmpty()) {
            ruleSnapshot.put("weights", dimWeights);
        }
        return AlgoHealthIndexReqDTO.builder()
                .deviceId(device.getId())
                .deviceCode(device.getDeviceCode())
                .category(device.getCategory())
                .features(respVO.getFeatureSnapshot())
                .dimScores(dimScores)
                .series(series)
                .method(method.getMethod())
                .windowDays(windowDays)
                .rule(ruleSnapshot)
                .build();
    }

    /**
     * 用算法服务结果覆盖内置结果（仅覆盖非空字段）
     */
    private void mergeAlgoResult(HealthIndexRespVO respVO, AlgoHealthIndexRespDTO algo) {
        // R-28：偏差守卫——算法与内置 HI 差距过大时拒绝覆盖，保留内置综合分并记录原因
        Double builtinHi = respVO.getHiScore();
        if (builtinHi != null && algo.getHiScore() != null
                && Math.abs(algo.getHiScore() - builtinHi) > ALGO_HI_MAX_DEVIATION) {
            log.warn("[mergeAlgoResult][算法 HI({}) 与内置 HI({}) 偏差超过 {}，保留内置结果；"
                            + "请检查是否漏传 dimScores/weights]",
                    algo.getHiScore(), builtinHi, ALGO_HI_MAX_DEVIATION);
            Map<String, Object> snap = respVO.getFeatureSnapshot() == null
                    ? new LinkedHashMap<>() : respVO.getFeatureSnapshot();
            snap.put("algorithmMismatch", Boolean.TRUE);
            snap.put("algorithmHiScore", algo.getHiScore());
            snap.put("builtinHiScore", builtinHi);
            respVO.setFeatureSnapshot(snap);
            return;
        }
        if (algo.getHiScore() != null) {
            respVO.setHiScore(round(algo.getHiScore(), 2));
        }
        if (algo.getHealthLevel() != null) {
            respVO.setHealthLevel(algo.getHealthLevel());
            respVO.setHealthLevelName(algo.getHealthLevelName() != null ? algo.getHealthLevelName()
                    : HealthLevelEnum.getNameByLevel(algo.getHealthLevel()));
        } else if (algo.getHealthLevelName() != null) {
            respVO.setHealthLevelName(algo.getHealthLevelName());
        }
        if (algo.getDegradationStage() != null) {
            respVO.setDegradationStage(algo.getDegradationStage());
        }
        if (algo.getMethod() != null) {
            respVO.setMethod(algo.getMethod());
        }
        if (algo.getModelVersion() != null) {
            respVO.setModelVersion(algo.getModelVersion());
        }
        if (algo.getMonotonicity() != null) {
            respVO.setMonotonicity(algo.getMonotonicity());
        }
        if (algo.getTrendability() != null) {
            respVO.setTrendability(algo.getTrendability());
        }
        if (algo.getRobustness() != null) {
            respVO.setRobustness(algo.getRobustness());
        }
        if (algo.getSubScores() != null && !algo.getSubScores().isEmpty()) {
            List<SubScoreVO> subScores = new ArrayList<>(algo.getSubScores().size());
            for (AlgoSubScoreDTO sub : algo.getSubScores()) {
                SubScoreVO vo = new SubScoreVO();
                vo.setKey(sub.getKey());
                vo.setName(sub.getName());
                vo.setScore(sub.getScore());
                vo.setWeight(sub.getWeight());
                vo.setDetail(sub.getDetail());
                subScores.add(vo);
            }
            respVO.setSubScores(subScores);
        }
        if (algo.getTopFactors() != null && !algo.getTopFactors().isEmpty()) {
            List<TopFactorVO> topFactors = new ArrayList<>(algo.getTopFactors().size());
            for (AlgoTopFactorDTO factor : algo.getTopFactors()) {
                TopFactorVO vo = new TopFactorVO();
                vo.setName(factor.getName());
                vo.setContribution(factor.getContribution());
                vo.setSuggestion(factor.getSuggestion());
                topFactors.add(vo);
            }
            respVO.setTopFactors(topFactors);
        }
        Map<String, Object> snapshot = respVO.getFeatureSnapshot() == null
                ? new LinkedHashMap<>() : respVO.getFeatureSnapshot();
        if (algo.getFeatureSnapshot() != null) {
            snapshot.putAll(algo.getFeatureSnapshot());
        }
        snapshot.put("algorithmService", Boolean.TRUE);
        respVO.setFeatureSnapshot(snapshot);
    }

    // ==================== 私有：持久化与转换 ====================

    /**
     * 保存健康评分记录
     */
    private Long saveHealthIndex(DeviceDO device, HealthIndexRespVO respVO) {
        HealthIndexDO record = new HealthIndexDO();
        record.setDeviceId(device.getId());
        record.setCalcTime(respVO.getCalcTime());
        record.setWindowStart(respVO.getWindowStart());
        record.setWindowEnd(respVO.getWindowEnd());
        record.setHiScore(respVO.getHiScore());
        record.setHealthLevel(respVO.getHealthLevel());
        record.setDegradationStage(respVO.getDegradationStage());
        record.setMethod(respVO.getMethod());
        record.setModelVersion(respVO.getModelVersion());
        record.setMonotonicity(respVO.getMonotonicity());
        record.setTrendability(respVO.getTrendability());
        record.setRobustness(respVO.getRobustness());
        record.setSubScores(JsonUtils.toJsonString(respVO.getSubScores()));
        record.setTopFactors(JsonUtils.toJsonString(respVO.getTopFactors()));
        record.setFeatureSnapshot(JsonUtils.toJsonString(respVO.getFeatureSnapshot()));
        healthIndexMapper.insert(record);
        return record.getId();
    }

    /**
     * DO 列表 → VO 列表（补齐等级名、JSON 字段、设备冗余字段）
     */
    private List<HealthIndexRespVO> convertList(List<HealthIndexDO> records) {
        List<HealthIndexRespVO> list = new ArrayList<>(records.size());
        for (HealthIndexDO record : records) {
            HealthIndexRespVO vo = HealthIndexConvert.INSTANCE.convert(record);
            vo.setHealthLevelName(HealthLevelEnum.getNameByLevel(record.getHealthLevel()));
            vo.setSubScores(parseArray(record.getSubScores(), SubScoreVO.class));
            vo.setTopFactors(parseArray(record.getTopFactors(), TopFactorVO.class));
            vo.setFeatureSnapshot(parseMap(record.getFeatureSnapshot()));
            list.add(vo);
        }
        fillDeviceInfo(list);
        return list;
    }

    /**
     * 补齐设备冗余字段：deviceCode / deviceName / deviceModel / deptName / lifecycleStageName
     */
    private void fillDeviceInfo(List<HealthIndexRespVO> list) {
        if (list.isEmpty()) {
            return;
        }
        Set<Long> deviceIds = new HashSet<>();
        for (HealthIndexRespVO vo : list) {
            if (vo.getDeviceId() != null) {
                deviceIds.add(vo.getDeviceId());
            }
        }
        if (deviceIds.isEmpty()) {
            return;
        }
        Map<Long, DeviceDO> deviceMap = new HashMap<>();
        for (DeviceDO device : deviceService.getDeviceList(deviceIds)) {
            deviceMap.put(device.getId(), device);
        }
        for (HealthIndexRespVO vo : list) {
            DeviceDO device = deviceMap.get(vo.getDeviceId());
            if (device == null) {
                continue;
            }
            vo.setDeviceCode(device.getDeviceCode());
            vo.setDeviceName(device.getDeviceName());
            vo.setDeviceModel(device.getDeviceModel());
            vo.setDeptName(device.getDeptName());
            vo.setLifecycleStageName(LifecycleStageEnum.getNameByStage(device.getLifecycleStage()));
        }
    }

    /**
     * 查询设备最新一条 RUL 预测（供总览统计平均剩余寿命）
     */
    private RulPredictionDO selectLatestRulPrediction(Long deviceId) {
        return rulPredictionMapper.selectOne(new LambdaQueryWrapperX<RulPredictionDO>()
                .eq(RulPredictionDO::getDeviceId, deviceId)
                .orderByDesc(RulPredictionDO::getCalcTime)
                .last("LIMIT 1"));
    }

    // ==================== 私有：JSON / 数值工具 ====================

    /**
     * JSON → List
     */
    private static <T> List<T> parseArray(String json, Class<T> clazz) {
        if (json == null || json.isEmpty()) {
            return null;
        }
        try {
            return JsonUtils.parseArray(json, clazz);
        } catch (Exception ex) {
            log.warn("[parseArray][JSON 解析失败({})]", json, ex);
            return null;
        }
    }

    /**
     * JSON → Map
     */
    @SuppressWarnings("unchecked")
    private static Map<String, Object> parseMap(String json) {
        if (json == null || json.isEmpty()) {
            return null;
        }
        try {
            return (Map<String, Object>) JsonUtils.parseObject(json, Map.class);
        } catch (Exception ex) {
            log.warn("[parseMap][JSON 解析失败({})]", json, ex);
            return null;
        }
    }

    /**
     * 任意 Number → Double
     */
    private static Double numberValue(Object value) {
        return value instanceof Number ? ((Number) value).doubleValue() : null;
    }

    /**
     * 权重数组四舍五入，避免 JSON 出现浮点噪声
     */
    private static double[] roundArray(double[] values) {
        double[] result = new double[values.length];
        for (int i = 0; i < values.length; i++) {
            result[i] = round(values[i], 4);
        }
        return result;
    }

    /**
     * 四舍五入
     */
    private static double round(double value, int scale) {
        double factor = Math.pow(10, scale);
        return Math.round(value * factor) / factor;
    }

    /**
     * AHP 权重及其一致性比例
     */
    private static class AhpWeights {

        /**
         * 主观权重
         */
        private final double[] weights;
        /**
         * 一致性比例 CR，未提供判断矩阵时为 {@code null}
         */
        private final Double cr;

        AhpWeights(double[] weights, Double cr) {
            this.weights = weights;
            this.cr = cr;
        }

    }

}
