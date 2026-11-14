package cn.iocoder.yudao.module.phm.controller.admin.ingest.vo;

import io.swagger.v3.oas.annotations.media.Schema;
import jakarta.validation.constraints.DecimalMax;
import jakarta.validation.constraints.DecimalMin;
import jakarta.validation.constraints.NotNull;
import lombok.Data;

import java.time.LocalDate;

/**
 * 运行记录接入 Request VO
 *
 * <p>对应契约 §6 {@code POST /admin-api/phm/ingest/run-log}：
 * {@code {deviceId, runDate, runHours, startCount, loadRatio, envTemp, envHumidity}}
 *
 * @author PHM
 */
@Schema(description = "管理后台 - PHM 运行记录接入 Request VO")
@Data
public class RunLogIngestReqVO {

    @Schema(description = "设备ID", requiredMode = Schema.RequiredMode.REQUIRED, example = "1")
    @NotNull(message = "设备ID不能为空")
    private Long deviceId;

    @Schema(description = "运行日期", requiredMode = Schema.RequiredMode.REQUIRED, example = "2026-10-14")
    @NotNull(message = "运行日期不能为空")
    private LocalDate runDate;

    @Schema(description = "当日运行小时", example = "8.5")
    @DecimalMin("0")
    @DecimalMax("24")
    private Double runHours;

    @Schema(description = "当日启停次数", example = "3")
    private Integer startCount;

    @Schema(description = "平均负载率 0-1", example = "0.62")
    private Double loadRatio;

    @Schema(description = "环境温度℃", example = "26.4")
    private Double envTemp;

    @Schema(description = "环境湿度%", example = "48.2")
    private Double envHumidity;

    @Schema(description = "当日耗电 kWh", example = "12.6")
    private Double powerKwh;

    @Schema(description = "当日产出（打印件数/测试次数等）", example = "5")
    private Integer outputCount;

    @Schema(description = "是否异常日：1是 0否", example = "0")
    private Integer abnormalFlag;

    @Schema(description = "备注")
    private String remark;

}
