package cn.iocoder.yudao.module.phm.controller.admin.rul.vo;

import cn.iocoder.yudao.framework.common.pojo.PageParam;
import io.swagger.v3.oas.annotations.media.Schema;
import lombok.Data;
import lombok.EqualsAndHashCode;
import lombok.ToString;
import org.springframework.format.annotation.DateTimeFormat;

import java.time.LocalDateTime;

import static cn.iocoder.yudao.framework.common.util.date.DateUtils.FORMAT_YEAR_MONTH_DAY_HOUR_MINUTE_SECOND;

/**
 * 剩余寿命预测分页查询 Request VO
 *
 * <p>对应契约 §3 {@code GET /admin-api/phm/rul/page}：
 * {@code pageNo,pageSize,deviceId,modelCode,warningLevel,startTime,endTime}
 *
 * @author PHM
 */
@Schema(description = "管理后台 - PHM 剩余寿命预测分页 Request VO")
@Data
@EqualsAndHashCode(callSuper = true)
@ToString(callSuper = true)
public class RulPageReqVO extends PageParam {

    @Schema(description = "设备ID", example = "1")
    private Long deviceId;

    @Schema(description = "模型编码", example = "wiener-nl-sla-v2")
    private String modelCode;

    @Schema(description = "预警等级：1正常 2关注 3预警 4紧急", example = "2")
    private Integer warningLevel;

    @Schema(description = "计算时间起", example = "2026-01-01 00:00:00")
    @DateTimeFormat(pattern = FORMAT_YEAR_MONTH_DAY_HOUR_MINUTE_SECOND)
    private LocalDateTime startTime;

    @Schema(description = "计算时间止", example = "2026-12-31 23:59:59")
    @DateTimeFormat(pattern = FORMAT_YEAR_MONTH_DAY_HOUR_MINUTE_SECOND)
    private LocalDateTime endTime;

}
