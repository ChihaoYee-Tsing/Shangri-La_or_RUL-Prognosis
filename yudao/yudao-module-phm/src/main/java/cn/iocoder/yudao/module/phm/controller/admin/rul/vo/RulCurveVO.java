package cn.iocoder.yudao.module.phm.controller.admin.rul.vo;

import io.swagger.v3.oas.annotations.media.Schema;
import lombok.Data;

import java.util.List;
import java.util.Map;

/**
 * 退化轨迹 + 阈值 + 预测分布 VO
 *
 * <p>对应契约 §3 {@code GET /admin-api/phm/rul/curve?deviceId=&modelCode=}。
 *
 * @author PHM
 */
@Schema(description = "管理后台 - PHM 剩余寿命退化曲线 VO")
@Data
public class RulCurveVO {

    @Schema(description = "设备ID", example = "1")
    private Long deviceId;

    @Schema(description = "设备编码", example = "SLA")
    private String deviceCode;

    @Schema(description = "历史时间轴", example = "[0,1,2]")
    private List<Double> historyX;

    @Schema(description = "历史退化量", example = "[0.10,0.12,0.14]")
    private List<Double> historyY;

    @Schema(description = "预测时间轴", example = "[3,4,5]")
    private List<Double> predictX;

    @Schema(description = "预测均值轨迹", example = "[0.16,0.18,0.20]")
    private List<Double> predictY;

    @Schema(description = "预测下界轨迹", example = "[0.15,0.16,0.17]")
    private List<Double> lowerY;

    @Schema(description = "预测上界轨迹", example = "[0.17,0.20,0.23]")
    private List<Double> upperY;

    @Schema(description = "失效阈值线", example = "0.40")
    private Double threshold;

    @Schema(description = "RUL 分位数", example = "{\"p05\":120,\"p50\":186,\"p95\":268}")
    private Map<String, Double> percentiles;

    @Schema(description = "时间单位：DAY|HOUR|CYCLE", example = "DAY")
    private String unit;

    @Schema(description = "退化模型", example = "WIENER_NONLINEAR")
    private String degradationModel;

    @Schema(description = "模型编码", example = "wiener-nl-sla-v2")
    private String modelCode;

    @Schema(description = "模型参数快照")
    private Map<String, Object> params;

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

}
