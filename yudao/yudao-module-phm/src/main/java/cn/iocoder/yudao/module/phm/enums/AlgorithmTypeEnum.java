package cn.iocoder.yudao.module.phm.enums;

import cn.iocoder.yudao.framework.common.core.ArrayValuable;
import lombok.AllArgsConstructor;
import lombok.Getter;

import java.util.Arrays;
import java.util.Objects;

/**
 * PHM 算法类型枚举，对应 {@code phm_model.algorithm_type}
 *
 * <p>类名与常量由 {@code docs/06-代码规范与包结构.md} 第 3 节锁定；
 * 本枚举只有 {@code type} 一个字段（无中文名），展示名请用 {@link RulModelEnum#getNameByModel(String)}。
 *
 * @author PHM
 */
@Getter
@AllArgsConstructor
public enum AlgorithmTypeEnum implements ArrayValuable<String> {

    WIENER("WIENER"),
    WIENER_NONLINEAR("WIENER_NONLINEAR"),
    PF("PF"),
    CNN("CNN"),
    LSTM("LSTM"),
    CNN_LSTM("CNN_LSTM"),
    TRANSFORMER("TRANSFORMER"),
    SIMILARITY("SIMILARITY"),
    WEIBULL("WEIBULL");

    public static final String[] ARRAYS = Arrays.stream(values())
            .map(AlgorithmTypeEnum::getType).toArray(String[]::new);

    /**
     * 算法类型编码
     */
    private final String type;

    @Override
    public String[] array() {
        return ARRAYS;
    }

    /**
     * 按编码查找枚举
     *
     * @param type 算法类型编码
     * @return 枚举，找不到返回 {@code null}
     */
    public static AlgorithmTypeEnum getByType(String type) {
        return Arrays.stream(values()).filter(e -> Objects.equals(e.getType(), type)).findFirst().orElse(null);
    }

}
