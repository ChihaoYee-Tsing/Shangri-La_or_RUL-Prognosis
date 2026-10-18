package cn.iocoder.yudao.module.phm.enums;

import cn.iocoder.yudao.framework.common.core.ArrayValuable;
import lombok.AllArgsConstructor;
import lombok.Getter;

import java.util.Arrays;
import java.util.Objects;

/**
 * PHM 模型训练任务状态枚举，对应 {@code phm_train_task.status}
 *
 * <p>1 排队中 / 2 训练中 / 3 训练成功 / 4 训练失败。
 *
 * @author PHM
 */
@Getter
@AllArgsConstructor
public enum TrainStatusEnum implements ArrayValuable<Integer> {

    QUEUED(1, "排队中"),
    RUNNING(2, "训练中"),
    SUCCESS(3, "训练成功"),
    FAILED(4, "训练失败");

    public static final Integer[] ARRAYS = Arrays.stream(values())
            .map(TrainStatusEnum::getStatus).toArray(Integer[]::new);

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
    public static TrainStatusEnum getByStatus(Integer status) {
        return Arrays.stream(values()).filter(e -> Objects.equals(e.getStatus(), status)).findFirst().orElse(null);
    }

    /**
     * 按状态值查找状态名
     *
     * @param status 状态值
     * @return 状态名，找不到返回 {@code null}
     */
    public static String getNameByStatus(Integer status) {
        TrainStatusEnum item = getByStatus(status);
        return item == null ? null : item.getName();
    }

}
