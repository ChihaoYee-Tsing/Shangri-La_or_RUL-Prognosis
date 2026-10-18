package cn.iocoder.yudao.module.phm.controller.admin.health.vo;

import io.swagger.v3.oas.annotations.media.Schema;
import jakarta.validation.constraints.NotNull;
import lombok.Data;

/**
 * 管理后台 - 健康评分计算 Request VO
 *
 * <p>对应契约 {@code POST /admin-api/phm/health-index/calculate}：
 * {@code { "deviceId": 1, "method": "COMBINED_WEIGHT", "windowDays": 180, "save": true }}
 *
 * @author PHM
 */
@Schema(description = "管理后台 - 健康评分计算 Request VO")
@Data
public class HealthCalcReqVO {

    @Schema(description = "设备ID", requiredMode = Schema.RequiredMode.REQUIRED, example = "1")
    @NotNull(message = "设备ID不能为空")
    private Long deviceId;

    @Schema(description = "评估方法：ENTROPY | AHP | COMBINED_WEIGHT | MAHALANOBIS | PCA_FUSION | FUZZY；"
            + "为空时取规则配置，规则缺失时取 COMBINED_WEIGHT", example = "COMBINED_WEIGHT")
    private String method;

    @Schema(description = "评估窗口（天）；为空时取规则 window_days，规则缺失时取 180", example = "180")
    private Integer windowDays;

    @Schema(description = "是否保存计算结果", example = "true")
    private Boolean save;

}
