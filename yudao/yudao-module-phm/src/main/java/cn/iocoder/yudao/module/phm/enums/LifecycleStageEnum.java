package cn.iocoder.yudao.module.phm.enums;

import cn.iocoder.yudao.framework.common.core.ArrayValuable;
import lombok.AllArgsConstructor;
import lombok.Getter;

import java.util.Arrays;
import java.util.Objects;

/**
 * PHM 设备生命周期阶段枚举，对应 {@code phm_device.lifecycle_stage}
 *
 * <p>1 采购 / 2 入库 / 3 使用 / 4 维修 / 5 停用 / 6 报废。
 *
 * <p>注意：本枚举的取值方法名为 {@code getStage()}，与 {@link DeviceStatusEnum#getStatus()} 区分。
 *
 * @author PHM
 */
@Getter
@AllArgsConstructor
public enum LifecycleStageEnum implements ArrayValuable<Integer> {

    PURCHASE(1, "采购"),
    IN_STOCK(2, "入库"),
    IN_USE(3, "使用"),
    REPAIRING(4, "维修"),
    SUSPENDED(5, "停用"),
    SCRAPPED(6, "报废");

    public static final Integer[] ARRAYS = Arrays.stream(values())
            .map(LifecycleStageEnum::getStage).toArray(Integer[]::new);

    /**
     * 阶段值
     */
    private final Integer stage;
    /**
     * 阶段名
     */
    private final String name;

    @Override
    public Integer[] array() {
        return ARRAYS;
    }

    /**
     * 按阶段值查找枚举
     *
     * @param stage 阶段值
     * @return 枚举，找不到返回 {@code null}
     */
    public static LifecycleStageEnum getByStage(Integer stage) {
        return Arrays.stream(values()).filter(e -> Objects.equals(e.getStage(), stage)).findFirst().orElse(null);
    }

    /**
     * 按阶段值查找阶段名（用于 VO 的 {@code lifecycleStageName} 字段）
     *
     * @param stage 阶段值
     * @return 阶段名，找不到返回 {@code null}
     */
    public static String getNameByStage(Integer stage) {
        LifecycleStageEnum item = getByStage(stage);
        return item == null ? null : item.getName();
    }

}
