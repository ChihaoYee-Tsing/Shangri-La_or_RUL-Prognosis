package cn.iocoder.yudao.module.phm.enums;

import cn.iocoder.yudao.framework.common.core.ArrayValuable;
import lombok.AllArgsConstructor;
import lombok.Getter;

import java.util.Arrays;
import java.util.Objects;

/**
 * PHM 健康等级枚举，对应 {@code phm_health_index.health_level}
 *
 * <p>由 {@code hiScore} 映射（0-100 分）：≥90 优，≥75 良，≥60 中，≥40 差，&lt;40 故障。
 * 该映射同时是 {@code phm_rule.level_thresholds} 缺失时的兜底阈值。
 *
 * @author PHM
 */
@Getter
@AllArgsConstructor
public enum HealthLevelEnum implements ArrayValuable<Integer> {

    EXCELLENT(1, "优"),
    GOOD(2, "良"),
    FAIR(3, "中"),
    POOR(4, "差"),
    FAILURE(5, "故障");

    public static final Integer[] ARRAYS = Arrays.stream(values())
            .map(HealthLevelEnum::getLevel).toArray(Integer[]::new);

    /**
     * 等级值
     */
    private final Integer level;
    /**
     * 等级名
     */
    private final String name;

    @Override
    public Integer[] array() {
        return ARRAYS;
    }

    /**
     * 按等级值查找枚举
     *
     * @param level 等级值
     * @return 枚举，找不到返回 {@code null}
     */
    public static HealthLevelEnum getByLevel(Integer level) {
        return Arrays.stream(values()).filter(e -> Objects.equals(e.getLevel(), level)).findFirst().orElse(null);
    }

    /**
     * 按等级值查找等级名（用于 VO 的 {@code healthLevelName} 字段）
     *
     * @param level 等级值
     * @return 等级名，找不到返回 {@code null}
     */
    public static String getNameByLevel(Integer level) {
        HealthLevelEnum item = getByLevel(level);
        return item == null ? null : item.getName();
    }

    /**
     * 健康指数 → 健康等级
     *
     * <p>阈值：≥90 优，≥75 良，≥60 中，≥40 差，其余（含 &lt;40）故障。
     *
     * @param hiScore 健康指数 0-100，为 {@code null} 时按故障处理
     * @return 健康等级
     */
    public static HealthLevelEnum getByScore(Double hiScore) {
        if (hiScore == null) {
            return FAILURE;
        }
        if (hiScore >= 90d) {
            return EXCELLENT;
        }
        if (hiScore >= 75d) {
            return GOOD;
        }
        if (hiScore >= 60d) {
            return FAIR;
        }
        if (hiScore >= 40d) {
            return POOR;
        }
        return FAILURE;
    }

}
