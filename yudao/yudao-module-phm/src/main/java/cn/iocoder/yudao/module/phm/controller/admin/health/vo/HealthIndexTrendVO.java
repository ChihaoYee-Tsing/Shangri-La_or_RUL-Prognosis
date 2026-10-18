package cn.iocoder.yudao.module.phm.controller.admin.health.vo;

import io.swagger.v3.oas.annotations.media.Schema;
import lombok.Data;

import java.time.LocalDate;

/**
 * 管理后台 - PHM 健康评分趋势 VO
 *
 * <p>对应契约 {@code GET /admin-api/phm/health-index/trend?deviceId=&startTime=&endTime=&granularity=DAY}。
 * 按 {@code granularity} 聚合（当前支持 DAY：同一天多条记录取平均分，等级取当天最后一条）。
 *
 * @author PHM
 */
@Schema(description = "管理后台 - PHM 健康评分趋势 VO")
@Data
public class HealthIndexTrendVO {

    @Schema(description = "设备ID", example = "1")
    private Long deviceId;

    @Schema(description = "统计日期", example = "2026-10-14")
    private LocalDate statDate;

    @Schema(description = "健康指数（当日均值）", example = "82.4")
    private Double hiScore;

    @Schema(description = "健康等级（当日最后一条记录）", example = "2")
    private Integer healthLevel;

    @Schema(description = "健康等级名", example = "良")
    private String healthLevelName;

    @Schema(description = "退化阶段", example = "NORMAL")
    private String degradationStage;

    @Schema(description = "当日样本数", example = "1")
    private Integer sampleCount;

}
