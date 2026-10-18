package cn.iocoder.yudao.module.phm.framework.algorithm.dto;

import lombok.AllArgsConstructor;
import lombok.Builder;
import lombok.Data;
import lombok.NoArgsConstructor;

import java.util.List;
import java.util.Map;

/**
 * 健康指数计算 —— 算法服务出参
 *
 * <p>与 {@code HealthIndexRespVO} 结构对齐，由 Java 侧转换为 VO 后返回前端。
 * 字段名由跨切片契约锁定。
 *
 * @author PHM
 */
@Data
@Builder
@NoArgsConstructor
@AllArgsConstructor
public class AlgoHealthIndexRespDTO {

    /**
     * 健康指数 0-100
     */
    private Double hiScore;
    /**
     * 健康等级：1 优 2 良 3 中 4 差 5 故障
     */
    private Integer healthLevel;
    /**
     * 健康等级名
     */
    private String healthLevelName;
    /**
     * 退化阶段：NORMAL | DEGRADING | CRITICAL
     */
    private String degradationStage;
    /**
     * 评估方法
     */
    private String method;
    /**
     * 维度得分（前端雷达图）
     */
    private List<AlgoSubScoreDTO> subScores;
    /**
     * 主要扣分项
     */
    private List<AlgoTopFactorDTO> topFactors;
    /**
     * 特征快照
     */
    private Map<String, Object> featureSnapshot;
    /**
     * 退化特征单调性 0-1
     */
    private Double monotonicity;
    /**
     * 退化特征趋势性 0-1
     */
    private Double trendability;
    /**
     * 退化特征鲁棒性 0-1
     */
    private Double robustness;
    /**
     * 模型 / 规则版本
     */
    private String modelVersion;

}
