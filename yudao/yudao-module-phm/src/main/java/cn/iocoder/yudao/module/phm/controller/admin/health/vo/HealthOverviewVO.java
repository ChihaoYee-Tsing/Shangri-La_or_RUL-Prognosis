package cn.iocoder.yudao.module.phm.controller.admin.health.vo;

import io.swagger.v3.oas.annotations.media.Schema;
import lombok.Data;

import java.util.Map;

/**
 * 管理后台 - PHM 设备健康总览 VO（数据大屏 / 首页卡片）
 *
 * <p>对应契约 {@code GET /admin-api/phm/health-index/overview}：
 * <pre>
 * { "deviceTotal": 9, "levelCounts": {"1": 2, "2": 4, "3": 2, "4": 1, "5": 0},
 *   "avgHiScore": 81.6, "warningCount": 3, "faultCount": 0,
 *   "lifecycleCounts": {"3": 8, "4": 1}, "avgRulDays": 213.5 }
 * </pre>
 *
 * @author PHM
 */
@Schema(description = "管理后台 - PHM 设备健康总览 VO")
@Data
public class HealthOverviewVO {

    @Schema(description = "设备总数", example = "9")
    private Long deviceTotal;

    @Schema(description = "各健康等级设备数，key 为等级值（1-5）", example = "{\"1\":2,\"2\":4}")
    private Map<String, Long> levelCounts;

    @Schema(description = "平均健康指数（仅统计有健康评分记录的设备）", example = "81.6")
    private Double avgHiScore;

    @Schema(description = "预警设备数（最新健康等级 ≥ 3，即中/差/故障）", example = "3")
    private Long warningCount;

    @Schema(description = "故障设备数（设备状态为故障）", example = "0")
    private Long faultCount;

    @Schema(description = "各生命周期阶段设备数，key 为阶段值（1-6）", example = "{\"3\":8,\"4\":1}")
    private Map<String, Long> lifecycleCounts;

    @Schema(description = "平均剩余寿命（天，仅统计单位 DAY 的最新预测）", example = "213.5")
    private Double avgRulDays;

}
