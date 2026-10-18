package cn.iocoder.yudao.module.phm.framework.algorithm.dto;

import lombok.AllArgsConstructor;
import lombok.Builder;
import lombok.Data;
import lombok.NoArgsConstructor;

/**
 * 剩余寿命预测 —— 算法服务入参
 *
 * <p>字段名由跨切片契约锁定，禁止改名。
 *
 * @author PHM
 */
@Data
@Builder
@NoArgsConstructor
@AllArgsConstructor
public class AlgoRulReqDTO {

    /**
     * 设备编号
     */
    private Long deviceId;
    /**
     * 退化序列
     */
    private AlgoSeriesDTO series;
    /**
     * 失效阈值（退化指标达到该值视为失效）
     */
    private Double threshold;
    /**
     * 退化模型：WIENER | WIENER_NONLINEAR | GAMMA | IG | PF | CNN_LSTM | SIMILARITY | WEIBULL
     */
    private String degradationModel;
    /**
     * 模型编码
     */
    private String modelCode;
    /**
     * 置信水平，如 0.9
     */
    private Double confidence;
    /**
     * 预测视界（天）
     */
    private Integer horizonDays;

}
