package cn.iocoder.yudao.module.phm.controller.admin.rul.vo;

import io.swagger.v3.oas.annotations.media.Schema;
import lombok.Data;

import java.time.LocalDateTime;

/**
 * 剩余寿命趋势 VO（{@code GET /admin-api/phm/rul/trend}）
 *
 * @author PHM
 */
@Schema(description = "管理后台 - PHM 剩余寿命趋势 VO")
@Data
public class RulTrendVO {

    @Schema(description = "计算时间")
    private LocalDateTime calcTime;

    @Schema(description = "剩余寿命点估计", example = "186.0")
    private Double rulValue;

    @Schema(description = "置信下界", example = "121.0")
    private Double rulLower;

    @Schema(description = "置信上界", example = "268.0")
    private Double rulUpper;

    @Schema(description = "预警等级：1正常 2关注 3预警 4紧急", example = "2")
    private Integer warningLevel;

    @Schema(description = "退化模型", example = "WIENER_NONLINEAR")
    private String degradationModel;

    @Schema(description = "模型编码", example = "wiener-nl-sla-v2")
    private String modelCode;

}
