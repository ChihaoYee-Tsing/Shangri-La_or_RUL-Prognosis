package cn.iocoder.yudao.module.phm.enums;

import cn.iocoder.yudao.framework.common.core.ArrayValuable;
import lombok.AllArgsConstructor;
import lombok.Getter;

import java.util.Arrays;
import java.util.Objects;

/**
 * PHM 设备监测方式枚举，对应 {@code phm_device.monitor_mode}
 *
 * <p>HIGH_FREQ 高频振动 / LOW_FREQ 低频运行 / EVENT 仅事件型。
 *
 * @author PHM
 */
@Getter
@AllArgsConstructor
public enum MonitorModeEnum implements ArrayValuable<String> {

    HIGH_FREQ("HIGH_FREQ", "高频振动"),
    LOW_FREQ("LOW_FREQ", "低频运行"),
    EVENT("EVENT", "仅事件型");

    public static final String[] ARRAYS = Arrays.stream(values())
            .map(MonitorModeEnum::getMode).toArray(String[]::new);

    /**
     * 监测方式编码
     */
    private final String mode;
    /**
     * 监测方式名
     */
    private final String name;

    @Override
    public String[] array() {
        return ARRAYS;
    }

    /**
     * 按编码查找枚举
     *
     * @param mode 编码
     * @return 枚举，找不到返回 {@code null}
     */
    public static MonitorModeEnum getByMode(String mode) {
        return Arrays.stream(values()).filter(e -> Objects.equals(e.getMode(), mode)).findFirst().orElse(null);
    }

    /**
     * 按编码查找名称
     *
     * @param mode 编码
     * @return 名称，找不到返回 {@code null}
     */
    public static String getNameByMode(String mode) {
        MonitorModeEnum item = getByMode(mode);
        return item == null ? null : item.getName();
    }

}
