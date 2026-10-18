package cn.iocoder.yudao.module.phm.enums;

import cn.iocoder.yudao.framework.common.core.ArrayValuable;
import lombok.AllArgsConstructor;
import lombok.Getter;

import java.util.Arrays;
import java.util.Objects;

/**
 * PHM 故障等级枚举，对应 {@code phm_fault_record.fault_level}
 *
 * <p>1 轻微 / 2 一般 / 3 严重 / 4 致命。
 * 健康评分中的加权系数（{@code 0.5 / 1 / 2 / 4}）见
 * {@code ScoreDimensionSupport#faultWeight(Integer)}。
 *
 * @author PHM
 */
@Getter
@AllArgsConstructor
public enum FaultLevelEnum implements ArrayValuable<Integer> {

    MINOR(1, "轻微"),
    GENERAL(2, "一般"),
    SEVERE(3, "严重"),
    FATAL(4, "致命");

    public static final Integer[] ARRAYS = Arrays.stream(values())
            .map(FaultLevelEnum::getLevel).toArray(Integer[]::new);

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
    public static FaultLevelEnum getByLevel(Integer level) {
        return Arrays.stream(values()).filter(e -> Objects.equals(e.getLevel(), level)).findFirst().orElse(null);
    }

    /**
     * 按等级值查找等级名
     *
     * @param level 等级值
     * @return 等级名，找不到返回 {@code null}
     */
    public static String getNameByLevel(Integer level) {
        FaultLevelEnum item = getByLevel(level);
        return item == null ? null : item.getName();
    }

}
