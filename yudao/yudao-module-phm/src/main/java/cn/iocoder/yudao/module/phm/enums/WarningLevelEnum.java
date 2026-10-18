package cn.iocoder.yudao.module.phm.enums;

import cn.iocoder.yudao.framework.common.core.ArrayValuable;
import lombok.AllArgsConstructor;
import lombok.Getter;

import java.util.Arrays;
import java.util.Objects;

/**
 * PHM 预警等级枚举，对应 {@code phm_rul_prediction.warning_level}
 *
 * <p>1 正常 / 2 关注 / 3 预警 / 4 紧急。
 *
 * @author PHM
 */
@Getter
@AllArgsConstructor
public enum WarningLevelEnum implements ArrayValuable<Integer> {

    NORMAL(1, "正常"),
    ATTENTION(2, "关注"),
    WARNING(3, "预警"),
    URGENT(4, "紧急");

    public static final Integer[] ARRAYS = Arrays.stream(values())
            .map(WarningLevelEnum::getLevel).toArray(Integer[]::new);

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
    public static WarningLevelEnum getByLevel(Integer level) {
        return Arrays.stream(values()).filter(e -> Objects.equals(e.getLevel(), level)).findFirst().orElse(null);
    }

    /**
     * 按等级值查找等级名（用于 VO 的 {@code warningLevelName} 字段）
     *
     * @param level 等级值
     * @return 等级名，找不到返回 {@code null}
     */
    public static String getNameByLevel(Integer level) {
        WarningLevelEnum item = getByLevel(level);
        return item == null ? null : item.getName();
    }

}
