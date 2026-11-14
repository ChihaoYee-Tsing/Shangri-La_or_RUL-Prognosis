package cn.iocoder.yudao.module.phm.controller.admin.ingest.vo;

import io.swagger.v3.oas.annotations.media.Schema;
import jakarta.validation.constraints.NotEmpty;
import jakarta.validation.constraints.NotNull;
import lombok.Data;
import tools.jackson.databind.annotation.JsonDeserialize;

import java.time.LocalDateTime;

/**
 * 故障记录接入 Request VO。
 *
 * <p>对应契约 §6 {@code POST /admin-api/phm/ingest/fault}（入参 {@code FaultSaveReqVO}）。
 *
 * <p><b>类名说明</b>：同 {@link MaintenanceRecordIngestReqVO}，契约记为 {@code FaultSaveReqVO}，
 * 但 {@code docs/06} 第 2 节未把它列入任何 Controller 的 VO 清单，为避免同名冲突，
 * J2 侧归入 ingest 包并命名为 {@code FaultRecordIngestReqVO}。
 *
 * @author PHM
 */
@Schema(description = "管理后台 - PHM 故障记录接入 Request VO")
@Data
public class FaultRecordIngestReqVO {

    @Schema(description = "设备ID", requiredMode = Schema.RequiredMode.REQUIRED, example = "1")
    @NotNull(message = "设备ID不能为空")
    private Long deviceId;

    @Schema(description = "故障码", example = "E-0213")
    private String faultCode;

    @Schema(description = "故障名称", requiredMode = Schema.RequiredMode.REQUIRED, example = "光源功率衰减")
    @NotEmpty(message = "故障名称不能为空")
    private String faultName;

    @Schema(description = "故障等级：1轻微 2一般 3严重 4致命", example = "3")
    private Integer faultLevel;

    @Schema(description = "故障模式（FMEA：磨损/松动/过热/堵塞…）", example = "过热")
    private String faultMode;

    @Schema(description = "发生时间", requiredMode = Schema.RequiredMode.REQUIRED,
            example = "2026-10-14 09:52:00")
    @NotNull(message = "故障发生时间不能为空")
    @JsonDeserialize(using = IngestTimeDeserializer.class)
    private LocalDateTime occurTime;

    @Schema(description = "恢复时间", example = "2026-10-14 14:20:00")
    @JsonDeserialize(using = IngestTimeDeserializer.class)
    private LocalDateTime recoverTime;

    @Schema(description = "停机小时", example = "4.5")
    private Double downtimeHours;

    @Schema(description = "原因", example = "散热风扇积尘导致光机过热保护")
    private String cause;

    @Schema(description = "处理措施", example = "清理风道并更换风扇")
    private String solution;

}
