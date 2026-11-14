package cn.iocoder.yudao.module.phm.enums;

import cn.iocoder.yudao.framework.common.core.ArrayValuable;
import lombok.AllArgsConstructor;
import lombok.Getter;

import java.util.Arrays;
import java.util.Objects;

/**
 * PHM 告警处理状态枚举，对应 {@code phm_alarm.status}
 *
 * <p>0 未处理 / 1 已处理 / 2 已忽略。
 *
 * @author PHM
 */
@Getter
@AllArgsConstructor
public enum AlarmStatusEnum implements ArrayValuable<Integer> {

    UNHANDLED(0, "未处理"),
    HANDLED(1, "已处理"),
    IGNORED(2, "已忽略");

    public static final Integer[] ARRAYS = Arrays.stream(values())
            .map(AlarmStatusEnum::getStatus).toArray(Integer[]::new);

    /**
     * 状态值
     */
    private final Integer status;
    /**
     * 状态名
     */
    private final String name;

    @Override
    public Integer[] array() {
        return ARRAYS;
    }

    /**
     * 按状态值查找枚举
     *
     * @param status 状态值
     * @return 枚举，找不到返回 {@code null}
     */
    public static AlarmStatusEnum getByStatus(Integer status) {
        return Arrays.stream(values()).filter(e -> Objects.equals(e.getStatus(), status)).findFirst().orElse(null);
    }

    /**
     * 按状态值查找状态名
     *
     * @param status 状态值
     * @return 状态名，找不到返回 {@code null}
     */
    public static String getNameByStatus(Integer status) {
        AlarmStatusEnum item = getByStatus(status);
        return item == null ? null : item.getName();
    }

}
