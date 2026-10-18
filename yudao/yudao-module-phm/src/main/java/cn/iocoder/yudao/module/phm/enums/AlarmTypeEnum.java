package cn.iocoder.yudao.module.phm.enums;

import cn.iocoder.yudao.framework.common.core.ArrayValuable;
import lombok.AllArgsConstructor;
import lombok.Getter;

import java.util.Arrays;
import java.util.Objects;

/**
 * PHM 告警类型枚举，对应 {@code phm_alarm.alarm_type}
 *
 * <p>HI_DROP 健康度骤降 / HI_LOW 健康度低于阈值 / RUL_SHORT 剩余寿命不足 /
 * TREND_ABNORMAL 退化趋势异常 / DATA_MISSING 数据缺失 / FAULT_PREDICTED 故障预测。
 *
 * @author PHM
 */
@Getter
@AllArgsConstructor
public enum AlarmTypeEnum implements ArrayValuable<String> {

    HI_DROP("HI_DROP", "健康度骤降"),
    HI_LOW("HI_LOW", "健康度低于阈值"),
    RUL_SHORT("RUL_SHORT", "剩余寿命不足"),
    TREND_ABNORMAL("TREND_ABNORMAL", "退化趋势异常"),
    DATA_MISSING("DATA_MISSING", "数据缺失"),
    FAULT_PREDICTED("FAULT_PREDICTED", "故障预测");

    public static final String[] ARRAYS = Arrays.stream(values())
            .map(AlarmTypeEnum::getType).toArray(String[]::new);

    /**
     * 告警类型编码
     */
    private final String type;
    /**
     * 告警类型名
     */
    private final String name;

    @Override
    public String[] array() {
        return ARRAYS;
    }

    /**
     * 按编码查找枚举
     *
     * @param type 告警类型编码
     * @return 枚举，找不到返回 {@code null}
     */
    public static AlarmTypeEnum getByType(String type) {
        return Arrays.stream(values()).filter(e -> Objects.equals(e.getType(), type)).findFirst().orElse(null);
    }

    /**
     * 按编码查找类型名
     *
     * @param type 告警类型编码
     * @return 类型名，找不到返回 {@code null}
     */
    public static String getNameByType(String type) {
        AlarmTypeEnum item = getByType(type);
        return item == null ? null : item.getName();
    }

}
