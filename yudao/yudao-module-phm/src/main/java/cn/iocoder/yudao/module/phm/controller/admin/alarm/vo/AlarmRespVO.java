package cn.iocoder.yudao.module.phm.controller.admin.alarm.vo;

import io.swagger.v3.oas.annotations.media.Schema;
import lombok.Data;

import java.time.LocalDateTime;

/**
 * 健康告警 Response VO
 *
 * @author PHM
 */
@Schema(description = "管理后台 - PHM 健康告警 Response VO")
@Data
public class AlarmRespVO {

    @Schema(description = "主键", example = "11")
    private Long id;

    @Schema(description = "设备ID", example = "1")
    private Long deviceId;

    @Schema(description = "设备编码", example = "SLA")
    private String deviceCode;

    @Schema(description = "设备名称", example = "光固化3D打印机")
    private String deviceName;

    @Schema(description = "告警类型：HI_DROP|HI_LOW|RUL_SHORT|TREND_ABNORMAL|DATA_MISSING|FAULT_PREDICTED",
            example = "RUL_SHORT")
    private String alarmType;

    @Schema(description = "告警类型名", example = "剩余寿命不足")
    private String alarmTypeName;

    @Schema(description = "告警级别：1提示 2一般 3严重 4紧急", example = "3")
    private Integer level;

    @Schema(description = "告警级别名", example = "严重")
    private String levelName;

    @Schema(description = "告警内容", example = "剩余寿命 62 天，低于预警值 90 天")
    private String message;

    @Schema(description = "触发时间")
    private LocalDateTime triggerTime;

    @Schema(description = "触发值", example = "62.0")
    private Double metricValue;

    @Schema(description = "阈值", example = "90.0")
    private Double threshold;

    @Schema(description = "状态：0未处理 1已处理 2已忽略", example = "0")
    private Integer status;

    @Schema(description = "状态名", example = "未处理")
    private String statusName;

    @Schema(description = "处理人ID", example = "100")
    private Long handleBy;

    @Schema(description = "处理时间")
    private LocalDateTime handleTime;

    @Schema(description = "处理备注", example = "已安排 3 月 15 日预防性更换")
    private String handleRemark;

    @Schema(description = "创建时间")
    private LocalDateTime createTime;

}
