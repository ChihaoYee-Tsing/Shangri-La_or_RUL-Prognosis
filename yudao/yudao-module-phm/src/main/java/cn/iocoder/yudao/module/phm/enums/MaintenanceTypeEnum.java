package cn.iocoder.yudao.module.phm.enums;

import cn.iocoder.yudao.framework.common.core.ArrayValuable;
import lombok.AllArgsConstructor;
import lombok.Getter;

import java.util.Arrays;
import java.util.Objects;

/**
 * PHM 维保类型枚举，对应 {@code phm_maintenance_record.maint_type}
 *
 * <p>INSPECT 点检 / MAINTAIN 保养 / REPAIR 维修 / REPLACE 更换 / CALIBRATE 校准。
 *
 * @author PHM
 */
@Getter
@AllArgsConstructor
public enum MaintenanceTypeEnum implements ArrayValuable<String> {

    INSPECT("INSPECT", "点检"),
    MAINTAIN("MAINTAIN", "保养"),
    REPAIR("REPAIR", "维修"),
    REPLACE("REPLACE", "更换"),
    CALIBRATE("CALIBRATE", "校准");

    public static final String[] ARRAYS = Arrays.stream(values())
            .map(MaintenanceTypeEnum::getType).toArray(String[]::new);

    /**
     * 类型编码
     */
    private final String type;
    /**
     * 类型名
     */
    private final String name;

    @Override
    public String[] array() {
        return ARRAYS;
    }

    /**
     * 按编码查找枚举
     *
     * @param type 类型编码
     * @return 枚举，找不到返回 {@code null}
     */
    public static MaintenanceTypeEnum getByType(String type) {
        return Arrays.stream(values()).filter(e -> Objects.equals(e.getType(), type)).findFirst().orElse(null);
    }

    /**
     * 按编码查找类型名
     *
     * @param type 类型编码
     * @return 类型名，找不到返回 {@code null}
     */
    public static String getNameByType(String type) {
        MaintenanceTypeEnum item = getByType(type);
        return item == null ? null : item.getName();
    }

}
