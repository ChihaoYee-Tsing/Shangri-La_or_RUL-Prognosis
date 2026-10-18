package cn.iocoder.yudao.module.phm.controller.admin.alarm.vo;

import cn.iocoder.yudao.framework.common.pojo.PageParam;
import io.swagger.v3.oas.annotations.media.Schema;
import lombok.Data;
import lombok.EqualsAndHashCode;
import lombok.ToString;
import org.springframework.format.annotation.DateTimeFormat;

import java.time.LocalDateTime;

import static cn.iocoder.yudao.framework.common.util.date.DateUtils.FORMAT_YEAR_MONTH_DAY_HOUR_MINUTE_SECOND;

/**
 * 健康告警分页查询 Request VO
 *
 * <p>对应契约 §5 {@code GET /admin-api/phm/alarm/page}：
 * {@code pageNo,pageSize,deviceId,alarmType,level,status,startTime,endTime}
 *
 * @author PHM
 */
@Schema(description = "管理后台 - PHM 健康告警分页 Request VO")
@Data
@EqualsAndHashCode(callSuper = true)
@ToString(callSuper = true)
public class AlarmPageReqVO extends PageParam {

    @Schema(description = "设备ID", example = "1")
    private Long deviceId;

    @Schema(description = "告警类型：HI_DROP|HI_LOW|RUL_SHORT|TREND_ABNORMAL|DATA_MISSING|FAULT_PREDICTED",
            example = "RUL_SHORT")
    private String alarmType;

    @Schema(description = "告警级别：1提示 2一般 3严重 4紧急", example = "3")
    private Integer level;

    @Schema(description = "状态：0未处理 1已处理 2已忽略", example = "0")
    private Integer status;

    @Schema(description = "触发时间起", example = "2026-01-01 00:00:00")
    @DateTimeFormat(pattern = FORMAT_YEAR_MONTH_DAY_HOUR_MINUTE_SECOND)
    private LocalDateTime startTime;

    @Schema(description = "触发时间止", example = "2026-12-31 23:59:59")
    @DateTimeFormat(pattern = FORMAT_YEAR_MONTH_DAY_HOUR_MINUTE_SECOND)
    private LocalDateTime endTime;

}
