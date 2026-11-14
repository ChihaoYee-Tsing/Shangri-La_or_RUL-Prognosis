package cn.iocoder.yudao.module.phm.controller.admin.rul.vo;

import io.swagger.v3.oas.annotations.media.Schema;
import jakarta.validation.constraints.NotNull;
import lombok.Data;

/**
 * 剩余寿命预测 Request VO
 *
 * <p>对应契约 §3 {@code POST /admin-api/phm/rul/predict}。
 *
 * @author PHM
 */
@Schema(description = "管理后台 - PHM 剩余寿命预测 Request VO")
@Data
public class RulPredictReqVO {

    @Schema(description = "设备ID", requiredMode = Schema.RequiredMode.REQUIRED, example = "1")
    @NotNull(message = "设备ID不能为空")
    private Long deviceId;

    @Schema(description = "预测视界（天），用于预警分级与曲线长度", example = "365")
    private Integer horizonDays;

    @Schema(description = "退化模型：WIENER|WIENER_NONLINEAR|PF|SIMILARITY|WEIBULL|CNN_LSTM|TRANSFORMER",
            example = "WIENER_NONLINEAR")
    private String degradationModel;

    @Schema(description = "模型编码（对应 phm_model.model_code，指定则优先使用已发布模型）",
            example = "wiener-nl-sla-v2")
    private String modelCode;

    @Schema(description = "置信水平，如 0.9", example = "0.9")
    private Double confidence;

    @Schema(description = "失效阈值（100 - HI 退化量口径，留空则取规则中的 rul_threshold）", example = "40.0")
    private Double threshold;

    @Schema(description = "是否保存预测结果", example = "true")
    private Boolean save = Boolean.TRUE;

}
