package cn.iocoder.yudao.module.phm.enums;

import cn.iocoder.yudao.framework.common.core.ArrayValuable;
import lombok.AllArgsConstructor;
import lombok.Getter;

import java.util.Arrays;
import java.util.Objects;

/**
 * PHM 健康指数评估方法枚举，对应 {@code phm_rule.method} / {@code phm_health_index.method}
 *
 * <p>ENTROPY 熵权法 / AHP 层次分析法 / COMBINED_WEIGHT AHP+熵权组合赋权 /
 * MAHALANOBIS 马氏距离 / PCA_FUSION PCA 融合 / FUZZY 模糊综合评判。
 *
 * @author PHM
 */
@Getter
@AllArgsConstructor
public enum HiMethodEnum implements ArrayValuable<String> {

    ENTROPY("ENTROPY", "熵权法"),
    AHP("AHP", "层次分析法"),
    COMBINED_WEIGHT("COMBINED_WEIGHT", "AHP+熵权组合赋权"),
    MAHALANOBIS("MAHALANOBIS", "马氏距离"),
    PCA_FUSION("PCA_FUSION", "PCA融合"),
    FUZZY("FUZZY", "模糊综合评判");

    public static final String[] ARRAYS = Arrays.stream(values())
            .map(HiMethodEnum::getMethod).toArray(String[]::new);

    /**
     * 方法编码
     */
    private final String method;
    /**
     * 方法名
     */
    private final String name;

    @Override
    public String[] array() {
        return ARRAYS;
    }

    /**
     * 按编码查找枚举
     *
     * @param method 方法编码
     * @return 枚举，找不到返回 {@code null}
     */
    public static HiMethodEnum getByMethod(String method) {
        return Arrays.stream(values()).filter(e -> Objects.equals(e.getMethod(), method)).findFirst().orElse(null);
    }

    /**
     * 按编码查找方法名
     *
     * @param method 方法编码
     * @return 方法名，找不到返回 {@code null}
     */
    public static String getNameByMethod(String method) {
        HiMethodEnum item = getByMethod(method);
        return item == null ? null : item.getName();
    }

}
