package cn.iocoder.yudao.module.phm.enums;

import cn.iocoder.yudao.framework.common.core.ArrayValuable;
import lombok.AllArgsConstructor;
import lombok.Getter;

import java.util.Arrays;
import java.util.Objects;

/**
 * PHM 设备状态枚举，对应 {@code phm_device.status}
 *
 * <p>1 正常 / 2 关注 / 3 预警 / 4 故障 / 5 停用，取值与 {@code docs/05-API契约.md} 第 1 节一致。
 *
 * @author PHM
 */
@Getter
@AllArgsConstructor
public enum DeviceStatusEnum implements ArrayValuable<Integer> {

    NORMAL(1, "正常"),
    ATTENTION(2, "关注"),
    WARNING(3, "预警"),
    FAULT(4, "故障"),
    DISABLED(5, "停用");

    public static final Integer[] ARRAYS = Arrays.stream(values())
            .map(DeviceStatusEnum::getStatus).toArray(Integer[]::new);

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
    public static DeviceStatusEnum getByStatus(Integer status) {
        return Arrays.stream(values()).filter(e -> Objects.equals(e.getStatus(), status)).findFirst().orElse(null);
    }

    /**
     * 按状态值查找状态名（用于 VO 的 {@code statusName} 字段）
     *
     * @param status 状态值
     * @return 状态名，找不到返回 {@code null}
     */
    public static String getNameByStatus(Integer status) {
        DeviceStatusEnum item = getByStatus(status);
        return item == null ? null : item.getName();
    }

}
