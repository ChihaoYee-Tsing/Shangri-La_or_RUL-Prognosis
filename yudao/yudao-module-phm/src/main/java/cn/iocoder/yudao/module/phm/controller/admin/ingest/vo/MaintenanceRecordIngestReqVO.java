package cn.iocoder.yudao.module.phm.controller.admin.ingest.vo;

import io.swagger.v3.oas.annotations.media.Schema;
import jakarta.validation.constraints.NotEmpty;
import jakarta.validation.constraints.NotNull;
import lombok.Data;
import tools.jackson.databind.annotation.JsonDeserialize;

import java.math.BigDecimal;
import java.time.LocalDateTime;

/**
 * 维保记录接入 Request VO。
 *
 * <p>对应契约 §6 {@code POST /admin-api/phm/ingest/maintenance}（入参 {@code MaintenanceSaveReqVO}）。
 *
 * <p><b>类名说明</b>：契约把它记为 {@code MaintenanceSaveReqVO}，但 {@code docs/06} 第 2 节<b>未</b>
 * 把它列入任何 Controller 的 VO 清单（也没有维保/故障的页面与接口清单），为避免与设备台账侧
 * 可能出现的同名 VO 冲突，J2 侧将其归入 ingest 包并命名为
 * {@code MaintenanceRecordIngestReqVO}，只由 {@code PhmIngestService} 消费。
 * 如后续需要独立的维保 CRUD 接口，请按契约再补 {@code controller/admin/device/vo/MaintenanceSaveReqVO}
 * 并在映射时复用本类字段。
 *
 * @author PHM
 */
@Schema(description = "管理后台 - PHM 维保记录接入 Request VO")
@Data
public class MaintenanceRecordIngestReqVO {

    @Schema(description = "设备ID", requiredMode = Schema.RequiredMode.REQUIRED, example = "1")
    @NotNull(message = "设备ID不能为空")
    private Long deviceId;

    @Schema(description = "维保单号", example = "WB-2026-1014")
    private String maintNo;

    @Schema(description = "类型：INSPECT点检 MAINTAIN保养 REPAIR维修 REPLACE更换 CALIBRATE校准",
            requiredMode = Schema.RequiredMode.REQUIRED, example = "MAINTAIN")
    @NotEmpty(message = "维保类型不能为空")
    private String maintType;

    @Schema(description = "是否计划内：1是 0否", example = "1")
    private Integer planFlag;

    @Schema(description = "开始时间", requiredMode = Schema.RequiredMode.REQUIRED,
            example = "2026-10-14 09:00:00")
    @NotNull(message = "维保开始时间不能为空")
    @JsonDeserialize(using = IngestTimeDeserializer.class)
    private LocalDateTime startTime;

    @Schema(description = "结束时间", example = "2026-10-14 11:30:00")
    @JsonDeserialize(using = IngestTimeDeserializer.class)
    private LocalDateTime endTime;

    @Schema(description = "停机小时", example = "2.5")
    private Double downtimeHours;

    @Schema(description = "费用", example = "860.00")
    private BigDecimal cost;

    @Schema(description = "维保内容", example = "更换光源滤芯、清洁树脂槽、紧固导轨")
    private String content;

    @Schema(description = "更换备件", example = "滤芯 x1")
    private String partsReplaced;

    @Schema(description = "关联故障ID", example = "31")
    private Long faultId;

    @Schema(description = "执行人", example = "张三")
    private String executor;

    @Schema(description = "结果：OK合格 NG不合格", example = "OK")
    private String result;

    @Schema(description = "来源：MANUAL手工 WORK_ORDER工单 IOT自动", example = "MANUAL")
    private String source;

}
