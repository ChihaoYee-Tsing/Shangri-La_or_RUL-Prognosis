package cn.iocoder.yudao.module.phm.controller.admin.health.vo;

import io.swagger.v3.oas.annotations.media.Schema;
import lombok.Data;

/**
 * 管理后台 - 健康评分主要扣分项 VO（前端高亮）
 *
 * @author PHM
 */
@Schema(description = "管理后台 - 健康评分主要扣分项 VO")
@Data
public class TopFactorVO {

    @Schema(description = "扣分项名称", example = "故障频次")
    private String name;

    @Schema(description = "加权扣分贡献（负值）", example = "-12.5")
    private Double contribution;

    @Schema(description = "中文维护建议", example = "缩短点检周期至 7 天")
    private String suggestion;

}
