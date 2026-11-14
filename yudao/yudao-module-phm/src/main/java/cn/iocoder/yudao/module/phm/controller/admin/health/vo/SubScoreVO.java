package cn.iocoder.yudao.module.phm.controller.admin.health.vo;

import io.swagger.v3.oas.annotations.media.Schema;
import lombok.Data;

/**
 * 管理后台 - 健康评分维度得分 VO（前端雷达图）
 *
 * @author PHM
 */
@Schema(description = "管理后台 - 健康评分维度得分 VO")
@Data
public class SubScoreVO {

    @Schema(description = "维度键：run | maint | fault | env | perf", example = "run")
    private String key;

    @Schema(description = "维度中文名", example = "运行状态")
    private String name;

    @Schema(description = "维度得分 0-100", example = "88.0")
    private Double score;

    @Schema(description = "维度权重，合计 1", example = "0.30")
    private Double weight;

    @Schema(description = "维度说明", example = "累计运行 4320h / 设计 20000h")
    private String detail;

}
