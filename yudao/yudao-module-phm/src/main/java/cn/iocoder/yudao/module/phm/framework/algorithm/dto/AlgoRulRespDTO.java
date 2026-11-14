package cn.iocoder.yudao.module.phm.framework.algorithm.dto;

import lombok.AllArgsConstructor;
import lombok.Builder;
import lombok.Data;
import lombok.NoArgsConstructor;

import java.util.Map;

/**
 * 剩余寿命预测 —— 算法服务出参
 *
 * <p>字段名由跨切片契约锁定，禁止改名。
 *
 * @author PHM
 */
@Data
@Builder
@NoArgsConstructor
@AllArgsConstructor
public class AlgoRulRespDTO {

    /**
     * 剩余寿命点估计
     */
    private Double rulValue;
    /**
     * 剩余寿命单位：DAY | HOUR | CYCLE
     */
    private String rulUnit;
    /**
     * 置信下界
     */
    private Double rulLower;
    /**
     * 置信上界
     */
    private Double rulUpper;
    /**
     * 置信水平，如 0.9
     */
    private Double confidence;
    /**
     * 当前健康指数
     */
    private Double healthIndex;
    /**
     * 失效阈值
     */
    private Double failureThreshold;
    /**
     * 退化模型
     */
    private String degradationModel;
    /**
     * 模型编码
     */
    private String modelCode;
    /**
     * 模型版本
     */
    private String modelVersion;
    /**
     * 预警等级：1 正常 2 关注 3 预警 4 紧急
     */
    private Integer warningLevel;
    /**
     * 模型参数，如 {@code {"mu":0.00042,"sigma":0.031}}
     */
    private Map<String, Object> params;
    /**
     * 精度指标，如 {@code {"rmse":14.2,"mae":10.8,"score":412.5,"picp":0.91}}
     */
    private Map<String, Object> metrics;
    /**
     * RUL 分位数，如 {@code {"p05":120,"p50":186,"p95":268}}
     */
    private Map<String, Double> percentiles;
    /**
     * 维护建议
     */
    private String suggestion;
    /**
     * 退化轨迹与预测区间（供前端画图）
     */
    private Map<String, Object> curve;

    /**
     * HI 数据来源（双线架构：固定 {@code JAVA}，表示健康指数不是 Python 自算的）
     */
    private String hiSource;

    /**
     * HS 数据来源（{@code JAVA} 或 {@code DERIVED}，后者表示请求未带 HS 由服务端按阈值派生）
     */
    private String hsSource;

    /**
     * 是否为部分结果（例如 HI 序列长度不足、仅维度数据缺失）
     */
    private Boolean partial;

}
