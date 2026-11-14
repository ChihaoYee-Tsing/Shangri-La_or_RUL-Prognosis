package cn.iocoder.yudao.module.phm.framework.algorithm.dto;

import lombok.AllArgsConstructor;
import lombok.Builder;
import lombok.Data;
import lombok.NoArgsConstructor;

import java.util.List;

/**
 * HI 标准化序列 —— Java → Python 的**权威输入**
 *
 * <p>双线 RUL 架构（见 {@code docs/21-双线RUL架构.md}）规定：
 * <b>HI 标准化与 HS（健康阶段）划分由 Java 唯一计算</b>，Python 侧只消费、不重算。
 * 本 DTO 就是这条边界的载体。
 *
 * <p>字段含义：
 * <ul>
 *   <li>{@code t}：观测时刻（相对首点，单位天，与 {@code phm_health_index.calc_time} 对应）</li>
 *   <li>{@code hi}：标准化健康指数（0~100），即 {@code phm_health_index.hi_score}</li>
 *   <li>{@code hs}：健康阶段 1~5（1 优 / 2 良 / 3 中 / 4 差 / 5 故障），
 *       由 {@code HealthLevelEnum.getByScore(hi)} 现算，**不使用库里可能过期的等级**</li>
 *   <li>{@code thresholdHi}：失效阈值（HI 尺度，默认 {@code DEFAULT_HI_THRESHOLD}=60）</li>
 *   <li>{@code source}：固定 {@code JAVA}，供 Python 侧审计"HI 不是自己算的"</li>
 * </ul>
 *
 * @author PHM
 */
@Data
@Builder
@NoArgsConstructor
@AllArgsConstructor
public class AlgoHiSeriesDTO {

    /**
     * 观测时刻（天，相对首点）
     */
    private List<Double> t;

    /**
     * 标准化健康指数（0~100）
     */
    private List<Double> hi;

    /**
     * 健康阶段（1~5）
     */
    private List<Integer> hs;

    /**
     * 时间单位，固定 {@code DAY}
     */
    private String unit;

    /**
     * 失效阈值（HI 尺度）
     */
    private Double thresholdHi;

    /**
     * 数据来源标记，固定 {@code JAVA}
     */
    private String source;

}
