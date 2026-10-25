package cn.iocoder.yudao.module.phm.framework.algorithm.dto;

import lombok.AllArgsConstructor;
import lombok.Builder;
import lombok.Data;
import lombok.NoArgsConstructor;

import java.util.List;
import java.util.Map;

/**
 * 健康指数计算 —— 算法服务入参
 *
 * <p>对应 Python 侧 {@code POST /api/v1/health-index/calculate}，
 * 字段与 {@code docs/05-API契约.md} 第 7 节 {@code {deviceId, features|series, method, windowDays, rule}} 对齐。
 *
 * @author PHM
 */
@Data
@Builder
@NoArgsConstructor
@AllArgsConstructor
public class AlgoHealthIndexReqDTO {

    /**
     * 设备编号
     */
    private Long deviceId;
    /**
     * 设备编码，如 SLA
     */
    private String deviceCode;
    /**
     * 设备类别，用于算法侧匹配规则
     */
    private String category;
    /**
     * 关键特征快照，如 {@code {"rms":0.412,"mtbfHours":1560}}
     */
    private Map<String, Object> features;
    /**
     * 五维得分（run/maint/fault/env/perf）：Java 已算好的维度分。
     * <p>R-28：必须传这个；只传 series 时算法侧只能推出 perf 单维，
     * 综合 HI 会被单维分数覆盖（实测 81.7 → 30.0）。
     */
    private Map<String, Double> dimScores;
    /**
     * 退化序列（低频设备与 C-MAPSS 共用格式）
     */
    private AlgoSeriesDTO series;
    /**
     * 评估方法：ENTROPY | AHP | COMBINED_WEIGHT | MAHALANOBIS | PCA_FUSION | FUZZY
     */
    private String method;
    /**
     * 评估窗口（天）
     */
    private Integer windowDays;
    /**
     * 评分规则快照：维度权重 / 等级阈值 / 失效阈值 / AHP 判断矩阵
     */
    private Map<String, Object> rule;

}
