package cn.iocoder.yudao.module.phm.controller.admin.rul.vo;

import io.swagger.v3.oas.annotations.media.Schema;
import lombok.Data;

import java.time.LocalDateTime;
import java.util.Map;

/**
 * 剩余寿命预测 Response VO
 *
 * <p>字段与契约 §3 的 {@code RulPredictionRespVO} 逐字一致。
 *
 * @author PHM
 */
@Schema(description = "管理后台 - PHM 剩余寿命预测 Response VO")
@Data
public class RulPredictionRespVO {

    @Schema(description = "主键", example = "501")
    private Long id;

    @Schema(description = "设备ID", example = "1")
    private Long deviceId;

    @Schema(description = "设备编码", example = "SLA")
    private String deviceCode;

    @Schema(description = "设备名称", example = "光固化3D打印机")
    private String deviceName;

    @Schema(description = "设备型号", example = "AsterRay")
    private String deviceModel;

    @Schema(description = "设备类别", example = "增材制造设备")
    private String category;

    @Schema(description = "计算时间")
    private LocalDateTime calcTime;

    @Schema(description = "剩余寿命点估计", example = "186.0")
    private Double rulValue;

    @Schema(description = "剩余寿命单位：DAY|HOUR|CYCLE", example = "DAY")
    private String rulUnit;

    @Schema(description = "置信下界", example = "121.0")
    private Double rulLower;

    @Schema(description = "置信上界", example = "268.0")
    private Double rulUpper;

    @Schema(description = "置信水平", example = "0.90")
    private Double confidence;

    @Schema(description = "当前健康指数", example = "82.4")
    private Double healthIndex;

    @Schema(description = "失效阈值", example = "60.0")
    private Double failureThreshold;

    @Schema(description = "退化模型：WIENER|WIENER_NONLINEAR|GAMMA|IG|PF|CNN_LSTM|SIMILARITY|WEIBULL",
            example = "WIENER_NONLINEAR")
    private String degradationModel;

    @Schema(description = "模型编码", example = "wiener-nl-sla-v2")
    private String modelCode;

    @Schema(description = "模型版本", example = "v2")
    private String modelVersion;

    @Schema(description = "预警等级：1正常 2关注 3预警 4紧急", example = "2")
    private Integer warningLevel;

    @Schema(description = "预警等级名", example = "关注")
    private String warningLevelName;

    @Schema(description = "模型参数快照",
            example = "{\"mu\":0.00042,\"sigma\":0.031,\"beta\":1.35,\"x0\":0.18,\"threshold\":0.40}")
    private Map<String, Object> params;

    @Schema(description = "精度指标", example = "{\"rmse\":14.2,\"mae\":10.8,\"score\":412.5,\"picp\":0.91}")
    private Map<String, Object> metrics;

    @Schema(description = "RUL 分位数", example = "{\"p05\":120,\"p50\":186,\"p95\":268}")
    private Map<String, Double> percentiles;

    @Schema(description = "同一次预测的历史与预测曲线")
    private RulCurveVO curve;

    @Schema(description = "维护建议", example = "预计 2027-04 触及失效阈值，建议 2027-02 前安排预防性更换")
    private String suggestion;

    @Schema(description = "创建时间")
    private LocalDateTime createTime;

    // ===== 模型来源与回退标记（2026-10 评审 #4）=====
    @Schema(description = "模型来源", example = "INTERNAL_FALLBACK",
            allowableValues = {"ALGORITHM_SERVICE", "BUILT_IN", "INTERNAL_FALLBACK"})
    private String modelSource;

    @Schema(description = "调用方请求的模型", example = "CNN")
    private String requestedModel;

    @Schema(description = "实际执行的模型", example = "WIENER_NONLINEAR")
    private String actualModel;

    @Schema(description = "回退原因（仅 INTERNAL_FALLBACK 非空）")
    private String fallbackReason;

    @Schema(description = "请求追踪 ID（与 WARN 日志对应）", example = "6b1f2c9e")
    private String traceId;

    // ===== 双线 RUL（2026-10 改造）：Java 统计线 + Python 监督学习线 + 融合结果 =====
    @Schema(description = "Java 统计模型给出的剩余寿命（WIENER/PF/SIMILARITY/WEIBULL）")
    private Double javaRulValue;

    @Schema(description = "Java 统计线置信下界")
    private Double javaRulLower;

    @Schema(description = "Java 统计线置信上界")
    private Double javaRulUpper;

    @Schema(description = "Java 线实际执行的模型", example = "WIENER_NONLINEAR")
    private String javaModel;

    @Schema(description = "Python 监督学习线给出的剩余寿命（算法服务不可用时为空）")
    private Double pythonRulValue;

    @Schema(description = "Python 监督线置信下界")
    private Double pythonRulLower;

    @Schema(description = "Python 监督线置信上界")
    private Double pythonRulUpper;

    @Schema(description = "Python 线实际执行的模型", example = "SUPERVISED_MLP")
    private String pythonModel;

    @Schema(description = "融合模式", allowableValues = {"DUAL", "DUAL_DIVERGENT", "JAVA_ONLY"},
            example = "DUAL")
    private String fusionMode;

    @Schema(description = "融合权重中 Java 线的占比（0~1）", example = "0.55")
    private Double fusionWeight;

    @Schema(description = "两线相对偏差（|java-python| / max）", example = "0.12")
    private Double fusionDivergence;

    @Schema(description = "融合说明（降级原因 / 偏差告警）")
    private String fusionNote;

}
