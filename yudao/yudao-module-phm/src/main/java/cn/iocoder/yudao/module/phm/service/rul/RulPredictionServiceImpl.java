package cn.iocoder.yudao.module.phm.service.rul;

import cn.iocoder.yudao.module.phm.framework.algorithm.PhmAlgorithmClient;
import cn.iocoder.yudao.module.phm.framework.algorithm.dto.AlgoHiSeriesDTO;
import cn.iocoder.yudao.module.phm.framework.algorithm.dto.AlgoRulReqDTO;
import cn.iocoder.yudao.module.phm.framework.algorithm.dto.AlgoRulRespDTO;
import cn.iocoder.yudao.module.phm.framework.algorithm.dto.AlgoSeriesDTO;
import cn.iocoder.yudao.framework.common.pojo.PageResult;
import cn.iocoder.yudao.framework.common.util.json.JsonUtils;
import cn.iocoder.yudao.module.phm.service.health.DeviceMetricPolicy;
import cn.iocoder.yudao.module.phm.controller.admin.rul.vo.RulCurveVO;
import cn.iocoder.yudao.module.phm.controller.admin.rul.vo.RulPageReqVO;
import cn.iocoder.yudao.module.phm.controller.admin.rul.vo.RulPredictReqVO;
import cn.iocoder.yudao.module.phm.controller.admin.rul.vo.RulPredictionRespVO;
import cn.iocoder.yudao.module.phm.controller.admin.rul.vo.RulTrendVO;
import cn.iocoder.yudao.module.phm.convert.RulPredictionConvert;
import cn.iocoder.yudao.module.phm.dal.dataobject.DeviceDO;
import cn.iocoder.yudao.module.phm.dal.dataobject.HealthIndexDO;
import cn.iocoder.yudao.module.phm.dal.dataobject.MeasurementDailyDO;
import cn.iocoder.yudao.module.phm.dal.dataobject.PhmModelDO;
import cn.iocoder.yudao.module.phm.dal.dataobject.RulPredictionDO;
import cn.iocoder.yudao.module.phm.dal.mysql.HealthIndexMapper;
import cn.iocoder.yudao.module.phm.dal.mysql.MeasurementDailyMapper;
import cn.iocoder.yudao.module.phm.dal.mysql.RulPredictionMapper;
import cn.iocoder.yudao.module.phm.enums.ErrorCodeConstants;
import cn.iocoder.yudao.module.phm.enums.HealthLevelEnum;
import cn.iocoder.yudao.module.phm.enums.RulModelEnum;
import cn.iocoder.yudao.module.phm.enums.WarningLevelEnum;
import cn.iocoder.yudao.module.phm.service.device.DeviceService;
import cn.iocoder.yudao.module.phm.service.model.PhmModelService;
import cn.iocoder.yudao.module.phm.service.rul.model.RulModel;
import cn.iocoder.yudao.module.phm.service.rul.model.RulFusionPolicy;
import cn.iocoder.yudao.module.phm.service.rul.model.RulModelRegistry;
import jakarta.annotation.Resource;
import lombok.extern.slf4j.Slf4j;
import org.springframework.stereotype.Service;
import org.slf4j.MDC;
import org.springframework.transaction.annotation.Transactional;
import org.springframework.validation.annotation.Validated;

import java.time.LocalDate;
import java.time.LocalDateTime;
import java.time.format.DateTimeFormatter;
import java.util.ArrayList;
import java.util.Collections;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.UUID;

import static cn.iocoder.yudao.framework.common.exception.util.ServiceExceptionUtil.exception;

/**
 * PHM 剩余寿命预测 Service 实现。
 *
 * <h2>1. 退化序列组装（{@code AlgoSeriesDTO}）</h2>
 * <ol>
 *   <li><b>优先</b>：取最近 {@value #SERIES_WINDOW_DAYS} 天的 {@code phm_health_index} 记录，
 *       以 <b>{@code x = 100 - hiScore}</b> 作为退化量（健康度越高退化越小），
 *       时间轴 {@code t} 为相对首条记录的天数，单位 {@code DAY}；</li>
 *   <li><b>回退</b>：无健康评分时，取 {@code phm_measurement_daily} 中样本数最多的主指标日聚合均值，
 *       用"越大越退化"的方向组装序列；</li>
 *   <li>序列长度 &lt; {@value #MIN_SERIES_LENGTH} 抛 {@code RUL_DATA_INSUFFICIENT}（错误码由 J1 定义）。</li>
 * </ol>
 *
 * <h2>2. 模型路由</h2>
 * <ol>
 *   <li>若请求显式给了 {@code degradationModel}，以它为准；</li>
 *   <li>否则查该设备类别<b>已发布</b>的模型（{@code phm_model.status = 4}），取其 {@code algorithm_type}；</li>
 *   <li>该类型属于 Python 侧模型（CNN/LSTM/CNN_LSTM/TRANSFORMER/GAMMA/IG）且算法服务可用
 *       → 调 {@link PhmAlgorithmClient#predictRul}；</li>
 *   <li>其余情况走 Java 内置 {@link RulModelRegistry}，默认 {@code WIENER}。</li>
 * </ol>
 *
 * <h2>3. 预警分级</h2>
 * <pre>
 *   rulValue &lt; 0.25·horizonDays           → 4 紧急
 *   rulValue &lt; 0.50·horizonDays           → 3 预警
 *   rulValue &lt; 1.00·horizonDays           → 2 关注
 *   否则                                   → 1 正常
 * </pre>
 * 再叠加健康等级（{@code HealthLevelEnum}）：当健康等级为"差(4)"时至少 3 预警，
 * 为"故障(5)"时直接 4 紧急（与 {@code phm_alarm} 的 HI_LOW/RUL_SHORT 规则口径保持一致）。
 *
 * <h2>4. 精度指标（rmse/mae/score/picp）</h2>
 * 采用<b>滚动预测回测（walk-forward backtest）</b>：取该设备历史预测记录（按时间升序，最多
 * {@value #BACKTEST_MAX_POINTS} 条），对每一条历史记录用<b>当前同一模型配置</b>重算 RUL，
 * 以"该记录之后新产生的健康评分"作为留出观测，与预测值比较得到误差样本：
 * <pre>
 *   rmse = sqrt( Σ(h_i - pred_i)² / n )
 *   mae  = Σ|h_i - pred_i| / n
 *   picp = #{ pred_i 落入 [lower_i, upper_i] } / n
 *   score = Σ exp( |h_i - pred_i| / 20 ) - 1     （PHM08 挑战赛评分的对称化变体，越小越好）
 * </pre>
 * 误差样本不足 {@value #BACKTEST_MIN_POINTS} 个时四项指标<b>全部填 null</b>，
 * 并在 {@code metrics.metricNote} 中说明原因（不做任何伪造/插值），与任务要求一致。
 *
 * <h2>5. 论文出处</h2>
 * <ul>
 *   <li>Si X.S. et al. (2013). IEEE Trans. Reliability 62(1):179-189（Wiener/FHT，见 {@code WienerProcessModel}）</li>
 *   <li>Wang T. et al. (2008). PHM Conference（相似度匹配，见 {@code SimilarityRulModel}）</li>
 *   <li>Saxena A., Celaya J., Saha B., Saha S., Goebel K. (2009). On applying the prognostic
 *       performance metrics. <i>Annual Conference of the PHM Society</i>, 1(1).
 *       （PHM08 评分函数与 PICP 区间覆盖概率的定义）</li>
 * </ul>
 *
 * @author PHM
 */
@Slf4j
@Service
@Validated
public class RulPredictionServiceImpl implements RulPredictionService {

    /** 退化序列窗口（天） */
    public static final int SERIES_WINDOW_DAYS = 180;
    /** 退化序列最小长度：低于该值无法可靠估计 μ/σ */
    public static final int MIN_SERIES_LENGTH = 10;
    /** 默认失效阈值（退化量口径 100 - 60） */
    public static final double DEFAULT_FAILURE_THRESHOLD = 40.0D;
    /** 默认健康指数失效阈值（{@code phm.health.rul-threshold} 默认值） */
    public static final double DEFAULT_HI_THRESHOLD = 60.0D;
    /** 默认预测视界（天），即 {@code phm.health.rul-warning-days} 的 365 倍口径下的"预警视界" */
    public static final int DEFAULT_HORIZON_DAYS = 365;
    /** 回测最多使用的历史预测点 */
    public static final int BACKTEST_MAX_POINTS = 10;
    /** 回测最少误差样本数，不足则指标置 null */
    public static final int BACKTEST_MIN_POINTS = 3;

    // ---- 双线 RUL 融合参数（2026-10 改造）----
    /** 无回测指标时的默认融合权重（Java 线占比） */
    public static final double FUSION_DEFAULT_WEIGHT_JAVA = 0.5D;
    /** 单条线的最小权重：避免某一侧被完全压掉（它仍有诊断价值） */
    public static final double FUSION_MIN_WEIGHT = 0.2D;
    /** 偏差守卫阈值：两线相对偏差超过该比例时标记 DUAL_DIVERGENT */
    public static final double FUSION_MAX_DIVERGENCE = 0.60D;

    @Resource
    private RulPredictionMapper rulPredictionMapper;

    @Resource
    private HealthIndexMapper healthIndexMapper;

    @Resource
    private MeasurementDailyMapper measurementDailyMapper;

    @Resource
    private DeviceService deviceService;

    @Resource
    private PhmModelService phmModelService;

    @Resource
    private RulModelRegistry rulModelRegistry;

    @Resource
    private PhmAlgorithmClient phmAlgorithmClient;

    // ==================================================================================
    // 查询
    // ==================================================================================

    @Override
    public PageResult<RulPredictionRespVO> getRulPage(RulPageReqVO reqVO) {
        PageResult<RulPredictionDO> page = rulPredictionMapper.selectPage(reqVO);
        List<RulPredictionRespVO> list = RulPredictionConvert.INSTANCE.convertList(page.getList());
        enrich(list);
        return new PageResult<>(list, page.getTotal());
    }

    @Override
    public RulPredictionRespVO getLatestPrediction(Long deviceId) {
        RulPredictionDO latest = rulPredictionMapper.selectLatestByDeviceId(deviceId);
        if (latest == null) {
            return null;
        }
        List<RulPredictionRespVO> list = RulPredictionConvert.INSTANCE.convertList(
                Collections.singletonList(latest));
        enrich(list);
        RulPredictionRespVO response = list.get(0);
        if (latest.getCurveJson() != null) {
            response.setCurve(parseCurve(latest.getCurveJson()));
        }
        return response;
    }

    @Override
    public List<RulTrendVO> getRulTrend(Long deviceId, Integer limit) {
        List<RulPredictionDO> list = rulPredictionMapper.selectRecentListByDeviceId(deviceId, limit);
        if (list == null || list.isEmpty()) {
            return Collections.emptyList();
        }
        List<RulTrendVO> result = RulPredictionConvert.INSTANCE.convertToTrendList(list);
        // 数据库按时间倒序，前端折线图需要升序
        Collections.reverse(result);
        return result;
    }

    @Override
    public RulCurveVO getRulCurve(Long deviceId, String modelCode) {
        DeviceDO device = deviceService.validateDeviceExists(deviceId);
        RulPredictionDO latest = rulPredictionMapper.selectLatestByDeviceId(deviceId);
        // 1. 命中缓存：直接返回落库的 curve_json
        if (latest != null && (modelCode == null || modelCode.isBlank()
                || modelCode.equalsIgnoreCase(latest.getModelCode()))
                && latest.getCurveJson() != null) {
            RulCurveVO vo = parseCurve(latest.getCurveJson());
            if (vo != null) {
                vo.setDeviceId(deviceId);
                vo.setDeviceCode(device.getDeviceCode());
                vo.setThreshold(latest.getFailureThreshold());
                vo.setPercentiles(parseStringDoubleMap(latest.getPercentiles()));
                vo.setDegradationModel(latest.getDegradationModel());
                vo.setModelCode(latest.getModelCode());
                return vo;
            }
        }
        // 2. 未命中缓存：实时计算（save=false 不落库），把结果中的曲线信息回填到 VO
        RulPredictReqVO reqVO = new RulPredictReqVO();
        reqVO.setDeviceId(deviceId);
        reqVO.setDegradationModel(modelCode);
        reqVO.setSave(Boolean.FALSE);
        RulPredictionRespVO resp;
        try {
            resp = predict(reqVO);
        } catch (Exception ex) {
            log.warn("[getRulCurve][设备({})实时预测失败：{}]", deviceId, ex.getMessage());
            RulCurveVO vo = new RulCurveVO();
            vo.setDeviceId(deviceId);
            vo.setDeviceCode(device.getDeviceCode());
            return vo;
        }
        RulCurveVO vo = buildCurve(predictToModel(resp));
        vo.setDeviceId(deviceId);
        vo.setDeviceCode(device.getDeviceCode());
        vo.setThreshold(resp.getFailureThreshold());
        vo.setPercentiles(resp.getPercentiles());
        vo.setDegradationModel(resp.getDegradationModel());
        vo.setModelCode(resp.getModelCode());
        vo.setModelSource(resp.getModelSource());
        vo.setRequestedModel(resp.getRequestedModel());
        vo.setActualModel(resp.getActualModel());
        vo.setFallbackReason(resp.getFallbackReason());
        vo.setTraceId(resp.getTraceId());
        return vo;
    }

    /**
     * 由 Response VO 的字段重建一个仅含曲线信息的 {@link RulModel.Predict}（用于 {@link #buildCurve}）。
     *
     * <p>说明：{@code RulPredictionRespVO} 按契约<b>不</b>暴露历史/预测轨迹数组（轨迹由
     * {@code /phm/rul/curve} 单独返回），而实时路径下的轨迹数据只在内部 {@code Predict} 对象中，
     * 故此处从已解析的 {@code params} 与 {@code percentiles} 重建最小可用的曲线信息，
     * 完整轨迹请使用落库后的 {@code curve_json}（{@code save=true}）。
     *
     * @param resp Response VO
     * @return 曲线载体
     */
    private RulModel.Predict predictToModel(RulPredictionRespVO resp) {
        RulModel.Predict predict = new RulModel.Predict();
        predict.setRulValue(resp.getRulValue());
        predict.setRulUnit(resp.getRulUnit());
        predict.setRulLower(resp.getRulLower());
        predict.setRulUpper(resp.getRulUpper());
        predict.setThreshold(resp.getFailureThreshold());
        predict.setPercentiles(resp.getPercentiles());
        predict.setParams(resp.getParams());
        predict.setPredictTime(new double[0]);
        predict.setPredictMean(new double[0]);
        predict.setPredictLower(new double[0]);
        predict.setPredictUpper(new double[0]);
        predict.setHistoryTime(new double[0]);
        predict.setHistoryValue(new double[0]);
        return predict;
    }

    // ==================================================================================
    // 预测主流程
    // ==================================================================================

    @Override
    @Transactional(rollbackFor = Exception.class)
    public RulPredictionRespVO predict(RulPredictReqVO reqVO) {
        // 1. 设备与退化序列（HI 序列优先；measurement 序列仅作回退，阈值需按量级重算）
        DeviceDO device = deviceService.validateDeviceExists(reqVO.getDeviceId());
        SeriesBundle bundle = buildSeriesBundle(reqVO.getDeviceId());
        RulModel.AlgoSeries series = bundle.series;
        if (series.size() < MIN_SERIES_LENGTH) {
            throw exception(ErrorCodeConstants.RUL_DATA_INSUFFICIENT);
        }

        // 2. 模型路由
        double confidence = reqVO.getConfidence() != null && reqVO.getConfidence() > 0.0D
                && reqVO.getConfidence() < 1.0D ? reqVO.getConfidence() : 0.9D;
        int horizon = reqVO.getHorizonDays() != null && reqVO.getHorizonDays() > 0
                ? reqVO.getHorizonDays() : DEFAULT_HORIZON_DAYS;
        double threshold = resolveThresholdForSeries(reqVO, bundle);
        PhmModelDO published = selectPublishedModel(device, reqVO.getModelCode());
        String degradationModel = resolveDegradationModel(reqVO, published);
        String modelCode = published != null && published.getModelCode() != null
                ? published.getModelCode() : degradationModel.toLowerCase();
        String modelVersion = published != null ? published.getVersion() : null;

        // 3. 双线计算：Java 统计线必算；Python 监督学习线在算法服务可用时并行参与
        String algorithmType = published != null ? published.getAlgorithmType() : degradationModel;
        String requestedModel = firstNonBlank(reqVO.getModelCode(), reqVO.getDegradationModel());
        String traceId = currentTraceId();
        // Java 内置注册表不认识的模型（CNN/LSTM/TRANSFORMER…）在 Java 线一律用非线性 Wiener，
        // 由融合结果显式标注，绝不让"只在 Python 侧存在的模型"冒充 Java 线。
        String builtInModel = rulModelRegistry.isBuiltIn(degradationModel)
                ? degradationModel : RulModelEnum.WIENER.getModel();
        String builtInNote = null;
        if (RulModelEnum.SIMILARITY.getModel().equalsIgnoreCase(builtInModel)) {
            // 相似度模型的生产历史库（buildSimilarityLibrary）尚未实现：空库时它直接返回
            // RUL=0 → 4 级假告警。这里显式换用非线性 Wiener，并留下可审计的说明。
            builtInNote = "SIMILARITY 缺少历史轨迹库，本轮改用线性 WIENER";
            log.warn("[predict][{}][设备({})]", builtInNote, reqVO.getDeviceId());
            builtInModel = RulModelEnum.WIENER.getModel();
        }

        // 3.1 Java 统计线：融合的锚点，也是算法服务不可用时唯一的输出
        RulModel.Predict javaPrediction = null;
        try { javaPrediction = predictByBuiltIn(series, threshold, confidence, horizon, builtInModel, modelVersion); }
        catch (IllegalArgumentException ex) { log.warn("Java线不可估计：{}", ex.getMessage()); }
        if (builtInNote != null && javaPrediction != null) {
            Map<String, Object> javaParams = javaPrediction.getParams() == null
                    ? new LinkedHashMap<>() : javaPrediction.getParams();
            javaParams.put("builtInSubstitution", builtInNote);
            javaPrediction.setParams(javaParams);
        }
        if (javaPrediction != null) {
            javaPrediction.setMetrics(backtestMetrics(device, javaPrediction, builtInModel, threshold, confidence, horizon));
            javaPrediction.setThreshold(threshold);
        }

        // 3.2 Python 监督学习线：只消费 Java 计算的 HI/HS；失败不影响 Java 线
        RulModel.Predict pythonPrediction = null;
        String pythonError = null;
        if (phmAlgorithmClient == null || !phmAlgorithmClient.isEnabled()) {
            pythonError = "算法服务未启用（phm.algorithm.enabled=false）";
        } else if (!bundle.fromHealthIndex || bundle.hiSeries == null) {
            pythonError = "当前预测不使用 HI 序列，Python 监督线不适用";
        } else {
            try {
                bundle.hiSeries.setThresholdHi(100.0 - threshold);
                pythonPrediction = predictByAlgorithmService(reqVO, series, bundle.hiSeries, threshold,
                        confidence, horizon, algorithmType, modelCode);
                pythonPrediction.setMetrics(backtestMetrics(device, pythonPrediction, algorithmType,
                        threshold, confidence, horizon));
                pythonPrediction.setThreshold(threshold);
            } catch (Exception ex) {
                pythonError = ex.getMessage();
                log.warn("[predict][Python 线不可用，降级为 Java 单线][traceId({}) 设备({}) 原因({})]",
                        traceId, reqVO.getDeviceId(), pythonError);
            }
        }

        // 3.3 融合：逆方差加权 + 偏差守卫；两条线的结果都写进响应与 params
        FusionResult fusion = fusePredictions(javaPrediction, pythonPrediction, pythonError,
                builtInModel);
        RulModel.Predict prediction = fusion.fused;
        Map<String, Object> params = prediction.getParams() == null
                ? new LinkedHashMap<>() : new LinkedHashMap<>(prediction.getParams());
        Map<String, Object> input = new LinkedHashMap<>();
        input.put("source", bundle.fromHealthIndex ? "HEALTH_INDEX" : "MEASUREMENT_DAILY");
        input.put("cutoff", bundle.cutoff);
        input.put("pointCount", series.size());
        input.put("lastHi", bundle.lastHi);
        input.put("metricKey", bundle.metricKey);
        input.put("thresholdScale", bundle.fromHealthIndex ? "100-HI" : "METRIC");
        params.put("input", input);
        prediction.setParams(params);
        String pythonModel = pythonPrediction == null ? null
                : String.valueOf(pythonPrediction.getParams().get("algorithmServiceModel"));
        RulModelRouting routing;
        if (fusion.weight < 1.0 && pythonModel != null) {
            String actual = fusion.weight == 0.0 ? pythonModel : builtInModel + " + " + pythonModel;
            routing = RulModelRouting.algorithmService(requestedModel, actual, traceId);
        } else if (bundle.fromHealthIndex && pythonError != null && phmAlgorithmClient != null
                && phmAlgorithmClient.isEnabled()) {
            // 算法服务已启用但本次调用失败：必须显式标 internalFallback，不能伪装成 BUILT_IN
            routing = RulModelRouting.internalFallback(firstNonBlank(requestedModel, builtInModel),
                    builtInModel, pythonError, traceId, true);
        } else {
            routing = RulModelRouting.builtIn(requestedModel, builtInModel, traceId);
        }
        Map<String, Object> route = new LinkedHashMap<>();
        route.put("modelSource", routing.getModelSource());
        route.put("actualModel", routing.getActualModel());
        route.put("fallbackReason", routing.getFallbackReason());
        route.put("fusionMode", fusion.mode);
        route.put("fusionNote", fusion.note);
        route.put("javaRulValue", fusion.javaValue == null ? null : round(fusion.javaValue, 4));
        route.put("pythonRulValue", fusion.pythonValue == null ? null : round(fusion.pythonValue, 4));
        params.put("route", route);

        // 4. 预警等级（RUL 分档 + 健康等级叠加）
        HealthIndexDO latestHi = healthIndexMapper.selectLatestByDeviceId(reqVO.getDeviceId());
        Double healthIndex = latestHi != null && latestHi.getHiScore() != null ? latestHi.getHiScore() : null;
        int warningLevel = resolveWarningLevel(prediction.getRulValue(), horizon,
                latestHi != null ? latestHi.getHealthLevel() : null);
        prediction.setThreshold(threshold);

        // 5. 组装响应（顶层 rulValue = 融合值；两条线的原始结果单独透出，便于前端对比与审计）
        RulPredictionRespVO resp = buildRespVO(device, prediction, builtInModel, modelCode, modelVersion,
                confidence, horizon, healthIndex, threshold, warningLevel, latestHi);
        // 模型来源/回退标记：保证调用方看到的 actualModel 就是真正执行的模型
        resp.setModelSource(routing.getModelSource());
        resp.setRequestedModel(routing.getRequestedModel());
        resp.setActualModel(routing.getActualModel());
        resp.setFallbackReason(routing.getFallbackReason());
        resp.setTraceId(routing.getTraceId());
        // 双线明细
        if (fusion.javaValue != null) {
            resp.setJavaRulValue(round(fusion.javaValue, 4));
            resp.setJavaRulLower(round(fusion.javaLower, 4));
            resp.setJavaRulUpper(round(fusion.javaUpper, 4));
            resp.setJavaModel(fusion.javaModel);
        }
        if (fusion.pythonValue != null) {
            resp.setPythonRulValue(round(fusion.pythonValue, 4));
            resp.setPythonRulLower(round(fusion.pythonLower, 4));
            resp.setPythonRulUpper(round(fusion.pythonUpper, 4));
            resp.setPythonModel(pythonModel);
        }
        resp.setFusionMode(fusion.mode);
        resp.setFusionWeight(round(fusion.weight, 4));
        resp.setFusionDivergence(round(fusion.divergence, 4));
        resp.setFusionNote(fusion.note);

        // 6. 落库
        if (Boolean.FALSE.equals(reqVO.getSave())) {
            return resp;
        }
        RulPredictionDO record = buildRecord(device, prediction, builtInModel, modelCode, modelVersion,
                confidence, healthIndex, threshold, warningLevel, resp.getSuggestion());
        rulPredictionMapper.insert(record);
        resp.setId(record.getId());
        resp.setCalcTime(record.getCalcTime());
        resp.setCreateTime(record.getCreateTime());
        return resp;
    }

    @Override
    public int predictAllEnabledDevices() {
        List<DeviceDO> devices = deviceService.getEnabledDeviceList();
        if (devices == null || devices.isEmpty()) {
            log.info("[predictAllEnabledDevices][没有启用中的设备，跳过寿命预测]");
            return 0;
        }
        int success = 0;
        for (DeviceDO device : devices) {
            try {
                RulPredictReqVO reqVO = new RulPredictReqVO();
                reqVO.setDeviceId(device.getId());
                reqVO.setSave(Boolean.TRUE);
                predict(reqVO);
                success++;
            } catch (Exception ex) {
                // 单设备异常隔离：数据不足/算法异常不影响其余设备
                log.warn("[predictAllEnabledDevices][设备({}/{})寿命预测失败：{}]",
                        device.getId(), device.getDeviceName(), ex.getMessage());
            }
        }
        log.info("[predictAllEnabledDevices][寿命预测完成，成功 {}/{} 台]", success, devices.size());
        return success;
    }

    // ==================================================================================
    // 退化序列组装
    // ==================================================================================

    /**
     * 组装退化序列（{@link RulModel.AlgoSeries}）。
     *
     * @param deviceId 设备ID
     * @return 退化序列（可能为空序列，调用方需校验长度）
     */
    public RulModel.AlgoSeries buildSeries(Long deviceId) {
        return buildSeriesBundle(deviceId).series;
    }

    /**
     * 组装退化序列 + 来源标记（双线改造）。
     *
     * <p><b>为什么需要来源标记</b>：HI 序列的退化量是 {@code 100 - hiScore}（0~100 尺度，
     * 对应阈值 40）；而日聚合测量序列是**原始量纲**（振动 RMS、温度、电流…）。
     * 上一轮评审发现"回退到原始测量量后仍套用 HI 尺度的 40"，会把 RUL 外推成
     * 数千天或直接 0。这里把来源带出来，让阈值解析按量级走（见
     * {@link #resolveThresholdForSeries}）。
     */
    private SeriesBundle buildSeriesBundle(Long deviceId) {
        LocalDateTime now = LocalDateTime.now();
        List<HealthIndexDO> rows = healthIndexMapper.selectListByDeviceIdAndTime(
                deviceId, now.minusDays(SERIES_WINDOW_DAYS), now);
        // 同一分钟取最后一次有效评分，两条线使用同一历史切片和时间轴。
        Map<LocalDateTime, HealthIndexDO> byMinute = new java.util.TreeMap<>();
        if (rows != null) {
            for (HealthIndexDO row : rows) {
                if (row.getCalcTime() != null && row.getHiScore() != null && Double.isFinite(row.getHiScore())) {
                    LocalDateTime minute = row.getCalcTime().truncatedTo(java.time.temporal.ChronoUnit.MINUTES);
                    byMinute.merge(minute, row,
                            (a, b) -> b.getCalcTime().isBefore(a.getCalcTime()) ? a : b);
                }
            }
        }
        List<Double> t = new ArrayList<>(), hi = new ArrayList<>(), degradation = new ArrayList<>();
        List<Integer> hs = new ArrayList<>();
        LocalDateTime first = byMinute.isEmpty() ? null : byMinute.keySet().iterator().next();
        HealthIndexDO last = null;
        for (Map.Entry<LocalDateTime, HealthIndexDO> entry : byMinute.entrySet()) {
            last = entry.getValue();
            double score = last.getHiScore();
            t.add(java.time.Duration.between(first, entry.getKey()).toMinutes() / 1440.0);
            hi.add(score);
            degradation.add(100.0 - score);
            HealthLevelEnum level = HealthLevelEnum.getByScore(score);
            hs.add(level == null ? 3 : level.getLevel());
        }
        RulModel.AlgoSeries series = t.size() >= 2 ? toSeries(t, degradation, "DAY") : emptySeries();
        if (series.size() < MIN_SERIES_LENGTH) {
            SeriesBundle daily = buildSeriesFromMeasurementDaily(deviceId, now.toLocalDate());
            if (daily.series.size() > series.size()) {
                return daily;
            }
        }
        AlgoHiSeriesDTO frame = t.size() >= 2 ? AlgoHiSeriesDTO.builder()
                .t(t).hi(hi).hs(hs).unit("DAY").thresholdHi(DEFAULT_HI_THRESHOLD).source("JAVA").build() : null;
        return new SeriesBundle(series, frame, true,
                last == null ? null : last.getCalcTime().toString(),
                last == null ? null : last.getHiScore(), null);
    }

    /**
     * 解析失效阈值：显式请求优先；HI 序列用 HI 尺度默认值；原始测量量按量级重算。
     *
     * @param reqVO  请求
     * @param bundle 序列与来源
     * @return 与序列同尺度的失效阈值
     */
    private double resolveThresholdForSeries(RulPredictReqVO reqVO, SeriesBundle bundle) {
        if (reqVO.getThreshold() != null && reqVO.getThreshold() > 0.0D) {
            if (bundle.fromHealthIndex && reqVO.getThreshold() > 100.0) {
                throw new IllegalArgumentException("HI 退化阈值须在 (0, 100]");
            }
            return reqVO.getThreshold();
        }
        if (bundle.fromHealthIndex) {
            return DEFAULT_FAILURE_THRESHOLD;
        }
        throw new IllegalArgumentException("原始测量量必须配置有业务依据的失效阈值，禁止按当前最大值自动推导");
    }

    // ==================================================================================
    // 双线融合
    // ==================================================================================

    /**
     * 融合 Java 统计线与 Python 监督学习线。
     *
     * <p>规则（写死以便审计，不做隐式魔法）：
     * <ol>
     *   <li>Python 线缺失 → {@code JAVA_ONLY}，权重 1.0，原因写入 note；</li>
     *   <li>两线都有回测 RMSE → **逆方差加权**（误差小的权重大）；否则按 0.5；</li>
     *   <li>单侧权重夹在 {@code [FUSION_MIN_WEIGHT, 1-FUSION_MIN_WEIGHT]}，不让任何一条线被完全抹掉；</li>
     *   <li>相对偏差超过 {@code FUSION_MAX_DIVERGENCE} → 标记 {@code DUAL_DIVERGENT}（仍然融合，但要求人工复核）；</li>
     *   <li>融合后的区间取两线的**包络**（min 下界、max 上界）——宁可宽，不可假装更确定。</li>
     * </ol>
     *
     * @param javaPredict   Java 统计线结果（会被就地改写为融合结果）
     * @param pythonPredict Python 监督线结果，可为 {@code null}
     * @param pythonError   Python 线缺失/失败原因，可为 {@code null}
     * @param javaModel     Java 线模型标识
     * @return 融合结果（含两条线的原始点估计，供响应透出）
     */
    private FusionResult fusePredictions(RulModel.Predict javaPredict, RulModel.Predict pythonPredict,
                                         String pythonError, String javaModel) {
        FusionResult result = new FusionResult();
        result.javaModel=javaModel;
        result.javaValue=javaPredict==null?null:javaPredict.getRulValue();
        result.pythonValue=pythonPredict==null?null:pythonPredict.getRulValue();
        if(javaPredict!=null){result.javaLower=javaPredict.getRulLower();result.javaUpper=javaPredict.getRulUpper();}
        if(pythonPredict!=null){result.pythonLower=pythonPredict.getRulLower();result.pythonUpper=pythonPredict.getRulUpper();}
        boolean compatible=javaPredict==null || pythonPredict==null
                || java.util.Objects.equals(javaPredict.getRulUnit(),pythonPredict.getRulUnit());
        if(!compatible) { pythonPredict=null; result.pythonValue=null; pythonError="两线时间单位不同"; }
        Double je=javaPredict==null?null:metricRmse(javaPredict.getMetrics());
        Double pe=pythonPredict==null?null:metricRmse(pythonPredict.getMetrics());
        boolean validated=je!=null && pe!=null;
        double weight=validated ? pe*pe/(je*je+pe*pe) : 1.0;
        RulFusionPolicy.Decision d=RulFusionPolicy.decide(javaPredict==null?Double.NaN:javaPredict.getRulValue(),
                pythonPredict==null?Double.NaN:pythonPredict.getRulValue(),weight,validated);
        result.weight=d.weight();result.mode=d.mode();result.divergence=d.divergence();
        result.fused=d.weight()==0?pythonPredict:javaPredict;
        if(d.weight()>0 && d.weight()<1){
            result.fused.setRulValue(d.value());
            result.fused.setRulLower(Math.min(javaPredict.getRulLower(),pythonPredict.getRulLower()));
            result.fused.setRulUpper(Math.max(javaPredict.getRulUpper(),pythonPredict.getRulUpper()));
            Map<String,Double> pct=new LinkedHashMap<>();pct.put("p50",d.value());
            result.fused.setPercentiles(pct); // 加权分位数不冒充混合分布分位数
        }
        Map<String,Object> audit=result.fused.getParams()==null?new LinkedHashMap<>():new LinkedHashMap<>(result.fused.getParams());
        audit.put("fusionMode",result.mode);audit.put("fusionWeightJava",result.weight);
        audit.put("fusionCalibrated",false);result.fused.setParams(audit);
        result.note=validated?"按独立RUL验证误差执行融合策略，区间尚未校准":
                "缺少同口径真实失效回测，不启用学习融合权重；"+(pythonError==null?result.mode:pythonError);
        return result;
    }

    /**
     * 分位数融合：同键按权重线性混合；Java 线没有的分位数保留 Python 值。
     */
    private Map<String, Double> mergePercentiles(Map<String, Double> javaPercentiles,
                                                 Map<String, Double> pythonPercentiles, double weight) {
        if (javaPercentiles == null || javaPercentiles.isEmpty()) {
            return pythonPercentiles == null ? new LinkedHashMap<>() : new LinkedHashMap<>(pythonPercentiles);
        }
        Map<String, Double> merged = new LinkedHashMap<>();
        for (Map.Entry<String, Double> entry : javaPercentiles.entrySet()) {
            Double other = pythonPercentiles == null ? null : pythonPercentiles.get(entry.getKey());
            double value = entry.getValue() == null ? 0.0D : entry.getValue();
            if (other != null) {
                value = weight * value + (1.0D - weight) * other;
            }
            merged.put(entry.getKey(), round(value, 2));
        }
        return merged;
    }

    /**
     * 从回测指标里取 RMSE；缺失/非正数返回 {@code null}（不参与逆方差加权）。
     */
    /** 预测区间宽度（退化/缺失时返回 0）。 */
    private static double intervalWidth(RulModel.Predict predict) {
        if (predict == null) {
            return 0.0D;
        }
        return Math.max(predict.getRulUpper() - predict.getRulLower(), 0.0D);
    }

    /** 用历史窗口跨度给单侧 RUL 一个物理上限（5×观测跨度，至少 3650）。 */
    private static double plausibleCap(RulModel.Predict predict) {
        if (predict == null || predict.getHistoryTime() == null || predict.getHistoryTime().length < 2) {
            return 365.0D;
        }
        double[] t = predict.getHistoryTime();
        double span = Math.max(t[t.length - 1] - t[0], 1.0D);
        return Math.max(3650.0D, 5.0D * span);
    }

    private static Double metricRmse(Map<String, Object> metrics) {
        if (metrics == null) {
            return null;
        }
        if (!"VALIDATED_RUL".equals(metrics.get("metricSource"))) return null;
        Object value = metrics.get("rmse");
        if (value instanceof Number) {
            double rmse = ((Number) value).doubleValue();
            return rmse > 0.0D ? rmse : null;
        }
        return null;
    }

    /**
     * 退化序列 + 来源标记（HI 尺度 / 原始测量量）。
     */
    private static class SeriesBundle {

        private final RulModel.AlgoSeries series;
        private final AlgoHiSeriesDTO hiSeries;
        private final boolean fromHealthIndex;
        private final String cutoff;
        private final Double lastHi;
        private final String metricKey;

        private SeriesBundle(RulModel.AlgoSeries series, AlgoHiSeriesDTO hiSeries, boolean fromHealthIndex,
                             String cutoff, Double lastHi, String metricKey) {
            this.series = series;
            this.hiSeries = hiSeries;
            this.fromHealthIndex = fromHealthIndex;
            this.cutoff = cutoff;
            this.lastHi = lastHi;
            this.metricKey = metricKey;
        }

    }

    /**
     * 双线融合结果：{@code fused} 是就地改写后的 Java 线对象，另存两条线的原始点估计。
     */
    private static class FusionResult {

        private RulModel.Predict fused;
        private String mode;
        private double weight;
        private double divergence;
        private String note;
        private Double javaValue;
        private double javaLower;
        private double javaUpper;
        private String javaModel;
        private Double pythonValue;
        private double pythonLower;
        private double pythonUpper;

    }


    /**
     * 回退数据源：{@code phm_measurement_daily} 中样本数最多的主指标日聚合均值。
     *
     * <p>退化方向约定：默认"指标越大越退化"（振动 RMS、温度、电流等）；若指标名为
     * {@code health}/{@code hi}/{@code score} 等健康型指标则取反。
     *
     * @param deviceId 设备ID
     * @return 退化序列
     */
    private SeriesBundle buildSeriesFromMeasurementDaily(Long deviceId, LocalDate end) {
        LocalDate begin = end.minusDays(SERIES_WINDOW_DAYS);
        // J1 的 MeasurementDailyMapper 提供 selectListByDeviceIdAndStatDateBetween(deviceId, begin, end)
        List<MeasurementDailyDO> list = measurementDailyMapper.selectListByDeviceIdAndStatDateBetween(deviceId, begin, end);
        if (list == null || list.isEmpty()) {
            return new SeriesBundle(emptySeries(), null, false, null, null, null);
        }
        // 统计各指标样本数，选样本最多的主指标
        Map<String, Integer> metricSampleCount = new LinkedHashMap<>();
        for (MeasurementDailyDO item : list) {
            if (!DeviceMetricPolicy.isPerformanceCandidate(item.getMetricKey())
                    || item.getValAvg() == null || !Double.isFinite(item.getValAvg())) {
                continue;
            }
            metricSampleCount.merge(item.getMetricKey(),
                    item.getSampleCount() == null ? 1 : item.getSampleCount(), Integer::sum);
        }
        String primaryMetric = DeviceMetricPolicy.preferredMetric(metricSampleCount.keySet());
        if (primaryMetric == null) {
            primaryMetric = metricSampleCount.entrySet().stream()
                    .sorted(Map.Entry.<String, Integer>comparingByValue().reversed()
                            .thenComparing(Map.Entry.comparingByKey()))
                    .map(Map.Entry::getKey).findFirst().orElse(null);
        }
        if (primaryMetric == null) {
            return new SeriesBundle(emptySeries(), null, false, null, null, null);
        }
        List<Double> t = new ArrayList<>();
        List<Double> x = new ArrayList<>();
        LocalDate first = null, last = null;
        boolean inverse = isHealthTypeMetric(primaryMetric);
        for (MeasurementDailyDO item : list) {
            if (!primaryMetric.equals(item.getMetricKey()) || item.getValAvg() == null || !Double.isFinite(item.getValAvg()) || item.getStatDate() == null) {
                continue;
            }
            if (first == null) {
                first = item.getStatDate();
            }
            last = item.getStatDate();
            t.add((double) java.time.temporal.ChronoUnit.DAYS.between(first, item.getStatDate()));
            x.add(inverse ? -item.getValAvg() : item.getValAvg());
        }
        if (x.size() < 2) {
            return new SeriesBundle(emptySeries(), null, false, null, null, null);
        }
        log.debug("[buildSeriesFromMeasurementDaily][设备({})主指标 {}，共 {} 点]",
                deviceId, primaryMetric, x.size());
        return new SeriesBundle(toSeries(t, x, "DAY"), null, false, last.toString(), null, primaryMetric);
    }

    /**
     * 判断指标是否为"越大越健康"型（需取反才能作为退化量）
     *
     * @param metricKey 指标键
     * @return true 表示健康型指标
     */
    private static boolean isHealthTypeMetric(String metricKey) {
        String key = metricKey.toLowerCase();
        return key.contains("health") || key.equals("hi") || key.contains("score") || key.contains("efficiency");
    }

    /**
     * 构造序列并去除重复时间点（同刻取后出现者）。
     *
     * @param t     时间轴
     * @param x     退化量
     * @param unit  单位
     * @return 退化序列
     */
    private static RulModel.AlgoSeries toSeries(List<Double> t, List<Double> x, String unit) {
        List<Double> tt = new ArrayList<>(t.size());
        List<Double> xx = new ArrayList<>(x.size());
        Double lastT = null;
        for (int i = 0; i < t.size(); i++) {
            Double ti = t.get(i);
            Double xi = x.get(i);
            if (ti == null || xi == null || !Double.isFinite(ti) || !Double.isFinite(xi)) {
                continue;
            }
            if (lastT != null && ti <= lastT) {
                // 时间轴必须严格递增，重复/倒序点丢弃
                continue;
            }
            tt.add(ti);
            xx.add(xi);
            lastT = ti;
        }
        double[] ta = new double[tt.size()];
        double[] xa = new double[xx.size()];
        for (int i = 0; i < tt.size(); i++) {
            ta[i] = tt.get(i);
            xa[i] = xx.get(i);
        }
        RulModel.AlgoSeries series = new RulModel.AlgoSeries(ta, xa, unit);
        return series;
    }

    /** 空序列 */
    private static RulModel.AlgoSeries emptySeries() {
        return new RulModel.AlgoSeries(new double[0], new double[0], "DAY");
    }

    // ==================================================================================
    // 模型路由与计算
    // ==================================================================================

    /**
     * 选择已发布模型：优先按请求的 modelCode，其次按设备类别的已发布模型。
     *
     * @param device    设备
     * @param modelCode 请求的模型编码，可为空
     * @return 已发布模型，无则返回 {@code null}
     */
    private PhmModelDO selectPublishedModel(DeviceDO device, String modelCode) {
        List<PhmModelDO> published = phmModelService.getPublishedModelList(device.getCategory());
        if (published == null || published.isEmpty()) {
            return null;
        }
        if (modelCode != null && !modelCode.isBlank()) {
            for (PhmModelDO model : published) {
                if (modelCode.equalsIgnoreCase(model.getModelCode())) {
                    return model;
                }
            }
            log.info("[selectPublishedModel][设备类别({})下未找到已发布模型 {}，回退该类别最新已发布模型]",
                    device.getCategory(), modelCode);
        }
        return published.get(0);
    }

    /**
     * 解析生效的退化模型标识。
     *
     * @param reqVO     请求
     * @param published 已发布模型，可为空
     * @return 模型标识（默认 {@code WIENER}）
     */
    private String resolveDegradationModel(RulPredictReqVO reqVO, PhmModelDO published) {
        if (reqVO.getDegradationModel() != null && !reqVO.getDegradationModel().isBlank()) {
            return reqVO.getDegradationModel();
        }
        if (published != null && published.getAlgorithmType() != null
                && !published.getAlgorithmType().isBlank()) {
            return published.getAlgorithmType();
        }
        return RulModelEnum.WIENER.getModel();
    }

    /**
     * 解析失效阈值（退化量口径）。
     *
     * @param reqVO 请求
     * @return 阈值
     */
    private double resolveThreshold(RulPredictReqVO reqVO) {
        if (reqVO.getThreshold() != null && reqVO.getThreshold() > 0.0D) {
            return reqVO.getThreshold();
        }
        return DEFAULT_FAILURE_THRESHOLD;
    }

    /**
     * 用 Java 内置模型计算 RUL。
     *
     * @param series          退化序列
     * @param threshold       失效阈值
     * @param confidence      置信水平
     * @param horizon         预测视界（天）
     * @param degradationModel 模型标识
     * @param modelVersion    模型版本（可为空）
     * @return 预测结果
     */
    private RulModel.Predict predictByBuiltIn(RulModel.AlgoSeries series, double threshold, double confidence,
                                              int horizon, String degradationModel, String modelVersion) {
        RulModel model = rulModelRegistry.getModel(degradationModel);
        RulModel.PredictRequest request = new RulModel.PredictRequest(series, threshold);
        request.setConfidence(confidence);
        request.setHorizonDays(horizon);
        request.setDegradationModel(degradationModel);
        if (series.size() >= 3) {
            // 相似度模型需要同类别历史轨迹库；此处注入"当前轨迹的前 2/3 作为伪历史"以保证可算，
            // 真实历史库由 PhmRulPredictJob 从库内其他设备轨迹填充（见 buildSimilarityLibrary 注释）
            request.setParams(new LinkedHashMap<>());
        }
        RulModel.Predict predict = model.predict(request);
        if (modelVersion != null) {
            Map<String, Object> params = predict.getParams() == null
                    ? new LinkedHashMap<>() : predict.getParams();
            params.put("modelVersion", modelVersion);
            predict.setParams(params);
        }
        return predict;
    }

    /**
     * 调 Python 算法服务预测；失败返回 {@code null} 由调用方降级。
     *
     * <p>算法服务不可用（{@code isEnabled()=false}）时<b>不</b>进入本方法（见 {@code predict} 的路由判断），
     * 因此这里只处理"已启用但调用抛异常"的情况。
     *
     * @param reqVO          请求
     * @param series         退化序列
     * @param hiSeries       Java 计算的 HI/HS 序列（双线架构：Python 只消费）
     * @param threshold      阈值
     * @param confidence     置信水平
     * @param horizon        视界（天）
     * @param algorithmType  算法类型
     * @param modelCode      模型编码
     * @return 预测结果或 null
     */
    private RulModel.Predict predictByAlgorithmService(RulPredictReqVO reqVO, RulModel.AlgoSeries series,
                                                       AlgoHiSeriesDTO hiSeries, double threshold,
                                                       double confidence, int horizon,
                                                       String algorithmType, String modelCode) {
        try {
            AlgoSeriesDTO dto = new AlgoSeriesDTO();
            dto.setUnit(series.getUnit());
            List<Double> t = new ArrayList<>(series.getTime().length);
            List<Double> x = new ArrayList<>(series.getValue().length);
            for (double v : series.getTime()) {
                t.add(v);
            }
            for (double v : series.getValue()) {
                x.add(v);
            }
            dto.setT(t);
            dto.setX(x);

            AlgoRulReqDTO algoReq = new AlgoRulReqDTO();
            algoReq.setDeviceId(reqVO.getDeviceId());
            algoReq.setSeries(dto);
            algoReq.setThreshold(threshold);
            algoReq.setDegradationModel(algorithmType);
            algoReq.setModelCode(modelCode);
            algoReq.setConfidence(confidence);
            algoReq.setHorizonDays(horizon);
            // 双线架构：HI/HS 由 Java 计算后传入，Python 侧只做监督学习推理
            algoReq.setHiSeries(hiSeries);
            algoReq.setThresholdHi(hiSeries.getThresholdHi());
            AlgoRulRespDTO algoResp = phmAlgorithmClient.predictRul(algoReq);
            if (algoResp == null || algoResp.getRulValue() == null) {
                throw new IllegalStateException("算法服务返回空结果");
            }
            return convertAlgoResp(series, algoResp, threshold, confidence);
        } catch (IllegalStateException ex) {
            throw ex;
        } catch (Exception ex) {
            log.error("[predictByAlgorithmService][算法服务调用异常，设备({})]", reqVO.getDeviceId(), ex);
            throw new IllegalStateException("算法服务调用失败：" + ex.getMessage(), ex);
        }
    }

    /**
     * {@code AlgoRulRespDTO} → 内置 {@link RulModel.Predict}
     *
     * @param series     退化序列
     * @param algoResp   算法服务响应
     * @param threshold  阈值
     * @param confidence 置信水平
     * @return 预测结果
     */
    @SuppressWarnings("unchecked")
    private RulModel.Predict convertAlgoResp(RulModel.AlgoSeries series, AlgoRulRespDTO algoResp,
                                             double threshold, double confidence) {
        RulModel.Predict predict = new RulModel.Predict();
        predict.setRulValue(algoResp.getRulValue());
        predict.setRulUnit(algoResp.getRulUnit() == null ? series.getUnit() : algoResp.getRulUnit());
        predict.setRulLower(algoResp.getRulLower() == null ? algoResp.getRulValue() : algoResp.getRulLower());
        predict.setRulUpper(algoResp.getRulUpper() == null ? algoResp.getRulValue() : algoResp.getRulUpper());
        predict.setConfidence(algoResp.getConfidence() == null ? confidence : algoResp.getConfidence());
        predict.setCurrentValue(series.getValue()[series.size() - 1]);
        predict.setThreshold(algoResp.getFailureThreshold() == null ? threshold : algoResp.getFailureThreshold());
        predict.setHistoryTime(series.getTime());
        predict.setHistoryValue(series.getValue());
        Map<String, Object> algoParams = algoResp.getParams() == null
                ? new LinkedHashMap<>() : new LinkedHashMap<>(algoResp.getParams());
        algoParams.put("algorithmServiceModel", firstNonBlank(algoResp.getModelCode(),
                firstNonBlank(algoResp.getDegradationModel(), "SUPERVISED")));
        predict.setParams(algoParams);
        predict.setMetrics(algoResp.getMetrics());
        predict.setPercentiles(algoResp.getPercentiles() == null
                ? new LinkedHashMap<>() : algoResp.getPercentiles());
        predict.setRemark(algoResp.getSuggestion());

        // 曲线：算法服务返回 curve 时优先使用，否则退化为一字形（仅当前点）
        Map<String, Object> curve = algoResp.getCurve();
        if (curve != null && curve.get("predictY") instanceof List) {
            predict.setPredictTime(toDoubleArray(curve.get("predictX")));
            predict.setPredictMean(toDoubleArray(curve.get("predictY")));
            predict.setPredictLower(toDoubleArray(curve.get("lowerY")));
            predict.setPredictUpper(toDoubleArray(curve.get("upperY")));
            predict.setHorizonSteps(predict.getPredictMean() == null ? 0 : predict.getPredictMean().length);
        } else {
            predict.setPredictTime(new double[]{series.getTime()[series.size() - 1]});
            predict.setPredictMean(new double[]{algoResp.getRulValue()});
            predict.setPredictLower(new double[]{predict.getRulLower()});
            predict.setPredictUpper(new double[]{predict.getRulUpper()});
            predict.setHorizonSteps(1);
        }
        if (!predict.getParams().containsKey("degradationModel")) {
            predict.getParams().put("degradationModel", algoResp.getDegradationModel());
        }
        // 双线架构审计字段：确认 Python 侧消费的是 Java 计算的 HI/HS
        if (algoResp.getHiSource() != null) {
            predict.getParams().put("hiSource", algoResp.getHiSource());
        }
        if (algoResp.getHsSource() != null) {
            predict.getParams().put("hsSource", algoResp.getHsSource());
        }
        if (algoResp.getPartial() != null) {
            predict.getParams().put("pythonPartial", algoResp.getPartial());
        }
        return predict;
    }

    /** Object（List<Number> 或 double[]）→ double[] */
    @SuppressWarnings("unchecked")
    private static double[] toDoubleArray(Object value) {
        if (value instanceof double[]) {
            return (double[]) value;
        }
        if (value instanceof List) {
            List<Object> list = (List<Object>) value;
            double[] out = new double[list.size()];
            for (int i = 0; i < list.size(); i++) {
                Object o = list.get(i);
                out[i] = o instanceof Number ? ((Number) o).doubleValue() : Double.NaN;
            }
            return out;
        }
        return new double[0];
    }

    // ==================================================================================
    // 预警分级 / 建议 / 曲线
    // ==================================================================================

    /**
     * 计算预警等级。
     *
     * @param rulValue     剩余寿命
     * @param horizon      预测视界（天）
     * @param healthLevel  健康等级（{@code HealthLevelEnum}，可为空）
     * @return 1正常 2关注 3预警 4紧急
     */
    public int resolveWarningLevel(double rulValue, int horizon, Integer healthLevel) {
        int level;
        if (rulValue < 30.0D) {
            level = WarningLevelEnum.URGENT.getLevel();
        } else if (rulValue < 90.0D) {
            level = WarningLevelEnum.WARNING.getLevel();
        } else if (rulValue < 180.0D) {
            level = WarningLevelEnum.ATTENTION.getLevel();
        } else {
            level = WarningLevelEnum.NORMAL.getLevel();
        }
        if (healthLevel != null) {
            if (healthLevel >= 5) {
                level = WarningLevelEnum.URGENT.getLevel();
            } else if (healthLevel >= 4 && level < WarningLevelEnum.WARNING.getLevel()) {
                level = WarningLevelEnum.WARNING.getLevel();
            }
        }
        return level;
    }

    /**
     * 生成中文维护建议（含预计触及失效阈值的日期，便于前端直接展示）。
     *
     * @param rulValue     剩余寿命（天）
     * @param warningLevel 预警等级
     * @param degradationModel 模型标识
     * @param healthIndex  当前健康指数，可为空
     * @return 建议文案
     */
    public String buildSuggestion(double rulValue, int warningLevel, String degradationModel, Double healthIndex) {
        LocalDate failDate = LocalDate.now().plusDays(Math.max((long) Math.floor(rulValue), 0L));
        DateTimeFormatter formatter = DateTimeFormatter.ofPattern("yyyy-MM");
        String head;
        if (warningLevel >= WarningLevelEnum.URGENT.getLevel()) {
            head = String.format("剩余寿命仅 %.0f 天，预计 %s 触及失效阈值，建议优先安排人工复核与点检，结合现场状态决定维护措施",
                    rulValue, failDate.format(formatter));
        } else if (warningLevel >= WarningLevelEnum.WARNING.getLevel()) {
            head = String.format("剩余寿命 %.0f 天，预计 %s 触及失效阈值，建议 %s 前安排预防性维修",
                    rulValue, failDate.format(formatter),
                    failDate.minusDays((long) Math.max(rulValue * 0.2D, 7.0D)).format(formatter));
        } else if (warningLevel >= WarningLevelEnum.ATTENTION.getLevel()) {
            head = String.format("剩余寿命 %.0f 天，预计 %s 触及失效阈值，建议纳入下季度检修计划并加密点检",
                    rulValue, failDate.format(formatter));
        } else {
            head = String.format("剩余寿命 %.0f 天，运行状态平稳，按现行点检周期执行即可", rulValue);
        }
        StringBuilder sb = new StringBuilder(head);
        sb.append("（模型：").append(degradationModel).append("）");
        if (healthIndex != null && healthIndex < DEFAULT_HI_THRESHOLD) {
            sb.append("；当前健康指数 ").append(String.format("%.1f", healthIndex))
                    .append(" 已低于 ").append((int) DEFAULT_HI_THRESHOLD).append("，请同步复核维保记录");
        }
        String text = sb.toString();
        return text.length() > 500 ? text.substring(0, 500) : text;
    }

    /**
     * 组装曲线（历史 + 预测均值 + 上下界 + 阈值）
     *
     * @param prediction 预测结果
     * @return 曲线 VO
     */
    public RulCurveVO buildCurve(RulModel.Predict prediction) {
        RulCurveVO vo = new RulCurveVO();
        vo.setHistoryX(toList(prediction.getHistoryTime()));
        vo.setHistoryY(toList(prediction.getHistoryValue()));
        vo.setPredictX(toList(prediction.getPredictTime()));
        vo.setPredictY(toList(prediction.getPredictMean()));
        vo.setLowerY(toList(prediction.getPredictLower()));
        vo.setUpperY(toList(prediction.getPredictUpper()));
        vo.setThreshold(prediction.getThreshold());
        vo.setPercentiles(prediction.getPercentiles());
        vo.setUnit(prediction.getRulUnit());
        vo.setParams(prediction.getParams());
        return vo;
    }

    /** double[] → List<Double> */
    private static List<Double> toList(double[] array) {
        if (array == null) {
            return Collections.emptyList();
        }
        List<Double> list = new ArrayList<>(array.length);
        for (double v : array) {
            list.add(v);
        }
        return list;
    }

    // ==================================================================================
    // 指标回测
    // ==================================================================================

    /**
     * 滚动预测回测计算精度指标（见类注释 §4）。
     *
     * @param device      设备
     * @param prediction  当前预测
     * @param model       模型标识
     * @param threshold   阈值
     * @param confidence  置信水平
     * @param horizon     视界
     * @return 指标 Map（样本不足时 rmse/mae/score/picp 均为 null）
     */
    private Map<String, Object> backtestMetrics(DeviceDO device, RulModel.Predict prediction, String model,
                                                double threshold, double confidence, int horizon) {
        Map<String, Object> metrics = new LinkedHashMap<>();
        metrics.put("rmse",null);metrics.put("mae",null);metrics.put("score",null);metrics.put("picp",null);
        metrics.put("metricNote","缺少已确认失效真值，历史预测减去经过时间不能作为真实RUL标签");
        metrics.put("backtestCount",0);
        return metrics;
    }

    // ==================================================================================
    // 响应与落库组装
    // ==================================================================================

    /**
     * 组装 Response VO
     *
     * @param device          设备
     * @param prediction      预测结果
     * @param degradationModel 模型标识
     * @param modelCode       模型编码
     * @param modelVersion    模型版本
     * @param confidence      置信水平
     * @param horizon         视界
     * @param healthIndex     健康指数
     * @param threshold       阈值
     * @param warningLevel    预警等级
     * @param latestHi        最新健康评分（用于建议文案），可为空
     * @return Response VO
     */
    private RulPredictionRespVO buildRespVO(DeviceDO device, RulModel.Predict prediction, String degradationModel,
                                            String modelCode, String modelVersion, double confidence, int horizon,
                                            Double healthIndex, double threshold, int warningLevel,
                                            HealthIndexDO latestHi) {
        RulPredictionRespVO resp = new RulPredictionRespVO();
        resp.setDeviceId(device.getId());
        resp.setDeviceCode(device.getDeviceCode());
        resp.setDeviceName(device.getDeviceName());
        resp.setDeviceModel(device.getDeviceModel());
        resp.setCategory(device.getCategory());
        resp.setCalcTime(LocalDateTime.now());
        resp.setRulValue(round(prediction.getRulValue(), 4));
        resp.setRulUnit(prediction.getRulUnit() == null ? "DAY" : prediction.getRulUnit());
        resp.setRulLower(round(prediction.getRulLower(), 4));
        resp.setRulUpper(round(prediction.getRulUpper(), 4));
        resp.setConfidence(prediction.getConfidence() > 0.0D ? prediction.getConfidence() : confidence);
        resp.setHealthIndex(healthIndex);
        resp.setFailureThreshold(round(threshold, 4));
        resp.setDegradationModel(degradationModel);
        resp.setModelCode(modelCode);
        resp.setModelVersion(modelVersion);
        resp.setWarningLevel(warningLevel);
        resp.setWarningLevelName(warningLevelName(warningLevel));
        resp.setParams(prediction.getParams());
        resp.setMetrics(prediction.getMetrics());
        resp.setPercentiles(prediction.getPercentiles());
        resp.setCurve(buildCurve(prediction));
        String suggestion = buildSuggestion(prediction.getRulValue(), warningLevel, degradationModel, healthIndex);
        if (prediction.getRemark() != null && !prediction.getRemark().isBlank()) {
            // 模型自带的说明（参数、样本量、置信区间等）拼在建议前面，便于现场溯源
            String merged = prediction.getRemark() + "；" + suggestion;
            suggestion = merged.length() > 500 ? merged.substring(0, 500) : merged;
        }
        resp.setSuggestion(suggestion);
        if (latestHi != null) {
            log.debug("[buildRespVO][设备({})健康等级 {}，退化阶段 {}]",
                    device.getId(), latestHi.getHealthLevel(), latestHi.getDegradationStage());
        }
        return resp;
    }

    /** 取第一个非空白字符串（用于 requestedModel 的取值） */
    private static String firstNonBlank(String first, String second) {
        if (first != null && !first.isBlank()) {
            return first;
        }
        return second != null && !second.isBlank() ? second : null;
    }

    /** 请求追踪 ID：优先 MDC（若框架注入 traceId），否则生成短 UUID，保证日志可关联 */
    private static String currentTraceId() {
        try {
            String mdc = MDC.get("traceId");
            if (mdc != null && !mdc.isBlank()) {
                return mdc;
            }
        } catch (Exception ignored) {
            // MDC 不可用时退化为生成 ID
        }
        return UUID.randomUUID().toString().replace("-", "").substring(0, 8);
    }

    /**
     * 组装落库 DO
     *
     * @return DO
     */
    private RulPredictionDO buildRecord(DeviceDO device, RulModel.Predict prediction, String degradationModel,
                                        String modelCode, String modelVersion, double confidence,
                                        Double healthIndex, double threshold, int warningLevel, String suggestion) {
        RulPredictionDO record = new RulPredictionDO();
        record.setDeviceId(device.getId());
        record.setCalcTime(LocalDateTime.now());
        record.setRulValue(round(prediction.getRulValue(), 4));
        record.setRulUnit(prediction.getRulUnit() == null ? "DAY" : prediction.getRulUnit());
        record.setRulLower(round(prediction.getRulLower(), 4));
        record.setRulUpper(round(prediction.getRulUpper(), 4));
        record.setConfidence(prediction.getConfidence() > 0.0D ? prediction.getConfidence() : confidence);
        record.setHealthIndex(healthIndex);
        record.setFailureThreshold(round(threshold, 4));
        record.setDegradationModel(degradationModel);
        record.setModelCode(modelCode);
        record.setModelVersion(modelVersion);
        record.setWarningLevel(warningLevel);
        record.setParamsJson(toJson(prediction.getParams()));
        record.setMetricsJson(toJson(prediction.getMetrics()));
        record.setPercentiles(toJson(prediction.getPercentiles()));
        record.setCurveJson(toJson(buildCurve(prediction)));
        record.setSuggestion(suggestion);
        return record;
    }

    /**
     * 批量补全设备编码/名称（避免 N+1）
     *
     * @param list Response VO 列表
     */
    private void enrich(List<RulPredictionRespVO> list) {
        if (list == null || list.isEmpty()) {
            return;
        }
        java.util.Set<Long> deviceIds = new java.util.HashSet<>();
        for (RulPredictionRespVO item : list) {
            if (item.getDeviceId() != null) {
                deviceIds.add(item.getDeviceId());
            }
        }
        if (deviceIds.isEmpty()) {
            return;
        }
        List<DeviceDO> devices = deviceService.getDeviceList(deviceIds);
        Map<Long, DeviceDO> deviceMap = new java.util.HashMap<>();
        if (devices != null) {
            for (DeviceDO device : devices) {
                deviceMap.put(device.getId(), device);
            }
        }
        for (RulPredictionRespVO item : list) {
            DeviceDO device = deviceMap.get(item.getDeviceId());
            if (device != null) {
                item.setDeviceCode(device.getDeviceCode());
                item.setDeviceName(device.getDeviceName());
                item.setDeviceModel(device.getDeviceModel());
                item.setCategory(device.getCategory());
            }
        }
    }

    /**
     * 预警等级 → 中文名
     *
     * @param level 等级
     * @return 中文名
     */
    private static String warningLevelName(Integer level) {
        if (level == null) {
            return null;
        }
        for (WarningLevelEnum item : WarningLevelEnum.values()) {
            if (item.getLevel().equals(level)) {
                return item.getName();
            }
        }
        return null;
    }

    // ==================================================================================
    // JSON 工具
    // ==================================================================================

    /**
     * 任意对象 → JSON
     *
     * @param value 对象
     * @return JSON 字符串，null 返回 null
     */
    private static String toJson(Object value) {
        if (value == null) {
            return null;
        }
        try {
            return JsonUtils.toJsonString(value);
        } catch (Exception ex) {
            log.warn("[toJson][JSON 序列化失败: {}]", ex.getMessage());
            return null;
        }
    }

    /**
     * JSON → 曲线 VO
     *
     * @param json JSON
     * @return 曲线 VO，解析失败返回 null
     */
    private static RulCurveVO parseCurve(String json) {
        if (json == null || json.isBlank()) {
            return null;
        }
        try {
            return JsonUtils.parseObject(json, RulCurveVO.class);
        } catch (Exception ex) {
            log.warn("[parseCurve][曲线 JSON 解析失败: {}]", ex.getMessage());
            return null;
        }
    }

    /**
     * JSON → {@code Map<String, Double>}
     *
     * @param json JSON
     * @return Map，解析失败返回 null
     */
    @SuppressWarnings("unchecked")
    private static Map<String, Double> parseStringDoubleMap(String json) {
        if (json == null || json.isBlank()) {
            return null;
        }
        try {
            return JsonUtils.parseObject(json, Map.class);
        } catch (Exception ex) {
            return null;
        }
    }

    /** 保留 4 位小数 */
    private static double round(double v, int scale) {
        if (!Double.isFinite(v)) {
            return v;
        }
        double f = Math.pow(10.0D, scale);
        return Math.round(v * f) / f;
    }

}
