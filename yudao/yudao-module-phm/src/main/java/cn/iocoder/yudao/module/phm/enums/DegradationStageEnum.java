package cn.iocoder.yudao.module.phm.enums;

import cn.iocoder.yudao.framework.common.core.ArrayValuable;
import lombok.AllArgsConstructor;
import lombok.Getter;

import java.util.Arrays;
import java.util.Objects;

/**
 * PHM 退化阶段枚举，对应 {@code phm_health_index.degradation_stage}
 *
 * <p>判定规则（见 {@code HealthIndexServiceImpl}）：
 * <ul>
 *     <li>HI &lt; 失效阈值（默认 60）→ CRITICAL 临界</li>
 *     <li>HI ≥ 75 且单调性 &lt; 0.3 → NORMAL 平稳</li>
 *     <li>其余（HI ∈ [阈值, 75) 或单调性 ≥ 0.3）→ DEGRADING 退化</li>
 * </ul>
 *
 * @author PHM
 */
@Getter
@AllArgsConstructor
public enum DegradationStageEnum implements ArrayValuable<String> {

    NORMAL("NORMAL", "平稳"),
    DEGRADING("DEGRADING", "退化"),
    CRITICAL("CRITICAL", "临界");

    public static final String[] ARRAYS = Arrays.stream(values())
            .map(DegradationStageEnum::getStage).toArray(String[]::new);

    /**
     * 阶段编码
     */
    private final String stage;
    /**
     * 阶段名
     */
    private final String name;

    @Override
    public String[] array() {
        return ARRAYS;
    }

    /**
     * 按编码查找枚举
     *
     * @param stage 编码
     * @return 枚举，找不到返回 {@code null}
     */
    public static DegradationStageEnum getByStage(String stage) {
        return Arrays.stream(values()).filter(e -> Objects.equals(e.getStage(), stage)).findFirst().orElse(null);
    }

    /**
     * 按编码查找名称
     *
     * @param stage 编码
     * @return 名称，找不到返回 {@code null}
     */
    public static String getNameByStage(String stage) {
        DegradationStageEnum item = getByStage(stage);
        return item == null ? null : item.getName();
    }

}
