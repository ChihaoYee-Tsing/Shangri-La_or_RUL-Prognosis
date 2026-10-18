package cn.iocoder.yudao.module.phm.service.rul.model;

import jakarta.annotation.PostConstruct;
import jakarta.annotation.Resource;
import lombok.extern.slf4j.Slf4j;
import org.springframework.stereotype.Component;

import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

/**
 * RUL 内置模型注册表：按契约 {@code degradationModel} 取值路由到具体模型实现。
 *
 * <p>路由规则（与任务规格一致）：
 * <ol>
 *   <li>{@code WIENER_NONLINEAR} / 未知值 / {@code null} → {@link WienerProcessModel}（非线性，β 由数据估计）；</li>
 *   <li>{@code WIENER} → {@link WienerProcessModel}（线性，β ≡ 1）；</li>
 *   <li>{@code WEIBULL} → {@link WeibullReliabilityModel}；</li>
 *   <li>{@code SIMILARITY} → {@link SimilarityRulModel}；</li>
 *   <li>{@code PF} → {@link ParticleFilterModel}；</li>
 *   <li>{@code GAMMA} / {@code IG} / {@code CNN} / {@code LSTM} / {@code CNN_LSTM} / {@code TRANSFORMER}：
 *       Java 侧<b>不内置</b>对应实现，由 {@code PhmAlgorithmClient}（Python 算法服务）承担；
 *       若算法服务不可用而降级到 Java 侧，则回退到 {@code WIENER_NONLINEAR} 并在日志中告警。</li>
 * </ol>
 *
 * @author PHM
 */
@Slf4j
@Component
public class RulModelRegistry {

    /** 需要算法服务（Python）承担的模型标识 */
    private static final List<String> ALGORITHM_ONLY = List.of(
            "GAMMA", "IG", "CNN", "LSTM", "CNN_LSTM", "TRANSFORMER");

    @Resource
    private ParticleFilterModel particleFilterModel;

    @Resource
    private WeibullReliabilityModel weibullReliabilityModel;

    @Resource
    private SimilarityRulModel similarityRulModel;

    /** 线性 Wiener 实例（β = 1） */
    private final WienerProcessModel linearModel = WienerProcessModel.linear();

    /** 非线性 Wiener 实例（β 由数据估计），默认模型 */
    private final WienerProcessModel nonLinearModel = WienerProcessModel.nonLinear();

    /** 模型标识 → 实现 */
    private final Map<String, RulModel> registry = new LinkedHashMap<>();

    /**
     * 构建注册表。使用 {@code @PostConstruct} 而非构造器注入，避免与
     * {@link ParticleFilterModel} 等组件的循环依赖，同时便于单元测试直接 new 后断言。
     * 对未注入成功的模型做空值保护，避免 Spring 上下文裁剪（如未扫描到组件）时启动失败。
     */
    @PostConstruct
    public void initialize() {
        registry.clear();
        registry.put(WienerProcessModel.CODE_WIENER, linearModel);
        registry.put(WienerProcessModel.CODE_WIENER_NONLINEAR, nonLinearModel);
        putIfPresent(ParticleFilterModel.CODE_PF, particleFilterModel);
        putIfPresent(WeibullReliabilityModel.CODE_WEIBULL, weibullReliabilityModel);
        putIfPresent(SimilarityRulModel.CODE_SIMILARITY, similarityRulModel);
        log.info("[initialize][PHM RUL 内置模型注册完成，共 {} 个：{}]", registry.size(), registry.keySet());
    }

    /** 注册非空模型 */
    private void putIfPresent(String code, RulModel model) {
        if (model == null) {
            log.warn("[putIfPresent][模型 {} 未注入，跳过注册]", code);
            return;
        }
        registry.put(code, model);
    }

    /**
     * 按模型标识获取实现。
     *
     * @param degradationModel 契约 degradationModel 取值，可为 null
     * @return 模型实现；未知标识返回非线性 Wiener（默认模型）
     */
    public RulModel getModel(String degradationModel) {
        if (degradationModel == null || degradationModel.isBlank()) {
            log.warn("[getModel][模型标识为空，回退默认模型 {}]", WienerProcessModel.CODE_WIENER_NONLINEAR);
            return nonLinearModel;
        }
        String key = degradationModel.trim().toUpperCase();
        RulModel model = registry.get(key);
        if (model != null) {
            return model;
        }
        if (ALGORITHM_ONLY.contains(key)) {
            log.warn("[getModel][模型 {} 仅由算法服务（Python）提供，Java 侧降级为 {}]",
                    key, WienerProcessModel.CODE_WIENER_NONLINEAR);
            return nonLinearModel;
        }
        log.warn("[getModel][未知模型标识 {}，回退默认模型 {}]", key, WienerProcessModel.CODE_WIENER_NONLINEAR);
        return nonLinearModel;
    }

    /**
     * 判断是否为 Java 内置模型（false 表示只能走算法服务）。
     *
     * @param degradationModel 模型标识
     * @return true 表示 Java 侧可独立计算
     */
    public boolean isBuiltIn(String degradationModel) {
        return degradationModel != null && registry.containsKey(degradationModel.trim().toUpperCase());
    }

    /**
     * 判断是否必须由算法服务承担（Python 侧模型）。
     *
     * @param degradationModel 模型标识
     * @return true 表示需要 Python 算法服务
     */
    public boolean isAlgorithmOnly(String degradationModel) {
        return degradationModel != null && ALGORITHM_ONLY.contains(degradationModel.trim().toUpperCase());
    }

    /**
     * 列出全部内置模型标识。
     *
     * @return 模型标识列表
     */
    public List<String> listModelCodes() {
        return new ArrayList<>(registry.keySet());
    }

}
