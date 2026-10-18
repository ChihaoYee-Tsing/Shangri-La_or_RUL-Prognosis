package cn.iocoder.yudao.module.phm.controller.admin.health.vo;

import cn.iocoder.yudao.framework.common.pojo.PageParam;
import io.swagger.v3.oas.annotations.media.Schema;
import lombok.Data;
import lombok.EqualsAndHashCode;
import lombok.ToString;
import org.springframework.format.annotation.DateTimeFormat;

import java.time.LocalDateTime;

/**
 * 管理后台 - PHM 健康评分分页 Request VO
 *
 * <p>对应契约 {@code GET /admin-api/phm/health-index/page}：
 * {@code pageNo,pageSize,deviceId,healthLevel,startTime,endTime}
 *
 * @author PHM
 */
@Schema(description = "管理后台 - PHM 健康评分分页 Request VO")
@Data
@EqualsAndHashCode(callSuper = true)
@ToString(callSuper = true)
public class HealthIndexPageReqVO extends PageParam {

    @Schema(description = "设备ID", example = "1")
    private Long deviceId;

    @Schema(description = "健康等级：1优 2良 3中 4差 5故障", example = "2")
    private Integer healthLevel;

    @Schema(description = "计算时间起", example = "2026-04-14 00:00:00")
    @DateTimeFormat(pattern = "yyyy-MM-dd HH:mm:ss")
    private LocalDateTime startTime;

    @Schema(description = "计算时间止", example = "2026-10-14 23:59:59")
    @DateTimeFormat(pattern = "yyyy-MM-dd HH:mm:ss")
    private LocalDateTime endTime;

}
