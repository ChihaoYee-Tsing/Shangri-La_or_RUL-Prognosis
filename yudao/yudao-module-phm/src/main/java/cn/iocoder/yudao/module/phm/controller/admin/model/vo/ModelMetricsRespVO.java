package cn.iocoder.yudao.module.phm.controller.admin.model.vo;

import io.swagger.v3.oas.annotations.media.Schema;
import lombok.Data;

import java.util.Map;

/**
 * 模型指标 Response VO
 *
 * <p>对应契约 §4 {@code GET /admin-api/phm/model/metrics?id=}：{@code {rmse,mae,score,picp,curves:{...}}}
 *
 * @author PHM
 */
@Schema(description = "管理后台 - PHM 模型指标 Response VO")
@Data
public class ModelMetricsRespVO {

    @Schema(description = "模型主键", example = "7")
    private Long id;

    @Schema(description = "模型编码", example = "cnn-lstm-fd001-v1")
    private String modelCode;

    @Schema(description = "均方根误差", example = "13.87")
    private Double rmse;

    @Schema(description = "平均绝对误差", example = "10.42")
    private Double mae;

    @Schema(description = "PHM 评分（越小越好）", example = "388.1")
    private Double score;

    @Schema(description = "区间覆盖概率", example = "0.90")
    private Double picp;

    @Schema(description = "原始指标 JSON（含额外字段，如 coverageAlpha）",
            example = "{\"rmse\":13.87,\"mae\":10.42,\"score\":388.1,\"picp\":0.90}")
    private Map<String, Object> metrics;

    @Schema(description = "训练/验证曲线，如 {\"loss\":[...],\"valLoss\":[...],\"pred\":[...],\"true\":[...]}")
    private Map<String, Object> curves;

}
