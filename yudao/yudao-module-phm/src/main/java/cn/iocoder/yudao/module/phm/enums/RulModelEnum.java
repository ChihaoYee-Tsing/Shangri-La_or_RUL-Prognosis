package cn.iocoder.yudao.module.phm.enums;

import cn.iocoder.yudao.framework.common.core.ArrayValuable;
import lombok.AllArgsConstructor;
import lombok.Getter;

import java.util.Arrays;
import java.util.Objects;

/**
 * PHM 剩余寿命退化模型枚举，对应 {@code phm_rul_prediction.degradation_model} / {@code phm_model.algorithm_type}
 *
 * @author PHM
 */
@Getter
@AllArgsConstructor
public enum RulModelEnum implements ArrayValuable<String> {

    WIENER("WIENER", "Wiener过程"),
    WIENER_NONLINEAR("WIENER_NONLINEAR", "非线性Wiener过程"),
    GAMMA("GAMMA", "Gamma过程"),
    IG("IG", "逆高斯过程"),
    PF("PF", "粒子滤波"),
    CNN("CNN", "一维卷积网络"),
    LSTM("LSTM", "长短期记忆网络"),
    CNN_LSTM("CNN_LSTM", "CNN-LSTM混合网络"),
    TRANSFORMER("TRANSFORMER", "注意力网络"),
    SIMILARITY("SIMILARITY", "相似度匹配"),
    WEIBULL("WEIBULL", "Weibull可靠性模型");

    public static final String[] ARRAYS = Arrays.stream(values())
            .map(RulModelEnum::getModel).toArray(String[]::new);

    /**
     * 模型编码
     */
    private final String model;
    /**
     * 模型名
     */
    private final String name;

    @Override
    public String[] array() {
        return ARRAYS;
    }

    /**
     * 按编码查找枚举
     *
     * @param model 模型编码
     * @return 枚举，找不到返回 {@code null}
     */
    public static RulModelEnum getByModel(String model) {
        return Arrays.stream(values()).filter(e -> Objects.equals(e.getModel(), model)).findFirst().orElse(null);
    }

    /**
     * 按编码查找模型名
     *
     * @param model 模型编码
     * @return 模型名，找不到返回 {@code null}
     */
    public static String getNameByModel(String model) {
        RulModelEnum item = getByModel(model);
        return item == null ? null : item.getName();
    }

}
