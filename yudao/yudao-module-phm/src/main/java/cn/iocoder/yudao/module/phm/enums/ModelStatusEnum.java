package cn.iocoder.yudao.module.phm.enums;

import cn.iocoder.yudao.framework.common.core.ArrayValuable;
import lombok.AllArgsConstructor;
import lombok.Getter;

import java.util.Arrays;
import java.util.Objects;

/**
 * PHM 模型状态枚举，对应 {@code phm_model.status}
 *
 * <p>1 待训练 / 2 训练中 / 3 已训练 / 4 已发布 / 5 已下线 / 6 训练失败。
 *
 * @author PHM
 */
@Getter
@AllArgsConstructor
public enum ModelStatusEnum implements ArrayValuable<Integer> {

    WAITING(1, "待训练"),
    TRAINING(2, "训练中"),
    TRAINED(3, "已训练"),
    PUBLISHED(4, "已发布"),
    OFFLINE(5, "已下线"),
    FAILED(6, "训练失败");

    public static final Integer[] ARRAYS = Arrays.stream(values())
            .map(ModelStatusEnum::getStatus).toArray(Integer[]::new);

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
    public static ModelStatusEnum getByStatus(Integer status) {
        return Arrays.stream(values()).filter(e -> Objects.equals(e.getStatus(), status)).findFirst().orElse(null);
    }

    /**
     * 按状态值查找状态名
     *
     * @param status 状态值
     * @return 状态名，找不到返回 {@code null}
     */
    public static String getNameByStatus(Integer status) {
        ModelStatusEnum item = getByStatus(status);
        return item == null ? null : item.getName();
    }

}
