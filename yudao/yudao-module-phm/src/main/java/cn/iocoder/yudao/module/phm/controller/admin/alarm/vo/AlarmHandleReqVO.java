package cn.iocoder.yudao.module.phm.controller.admin.alarm.vo;

import io.swagger.v3.oas.annotations.media.Schema;
import jakarta.validation.constraints.NotNull;
import lombok.Data;

/**
 * 健康告警处理 Request VO
 *
 * <p>对应契约 §5 {@code PUT /admin-api/phm/alarm/handle}：{@code {id, handleRemark}}
 *
 * @author PHM
 */
@Schema(description = "管理后台 - PHM 健康告警处理 Request VO")
@Data
public class AlarmHandleReqVO {

    @Schema(description = "告警主键", requiredMode = Schema.RequiredMode.REQUIRED, example = "11")
    @NotNull(message = "告警主键不能为空")
    private Long id;

    @Schema(description = "处理备注", example = "已安排 3 月 15 日预防性更换")
    private String handleRemark;

    @Schema(description = "处理结果状态：1已处理（默认）2已忽略", example = "1")
    private Integer status;

}
