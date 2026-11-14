package cn.iocoder.yudao.module.phm.controller.admin.model.vo;

import io.swagger.v3.oas.annotations.media.Schema;
import lombok.Data;

import java.util.Map;

/**
 * 模型训练进度 Response VO
 *
 * <p>对应契约 §4 {@code GET /admin-api/phm/model/train-status?taskId=}：{@code {status,progress,metrics,log}}
 *
 * @author PHM
 */
@Schema(description = "管理后台 - PHM 模型训练进度 Response VO")
@Data
public class ModelTrainStatusRespVO {

    @Schema(description = "训练任务ID", example = "task-20261014-0001")
    private String taskId;

    @Schema(description = "状态：1排队 2训练中 3成功 4失败", example = "2")
    private Integer status;

    @Schema(description = "状态名", example = "训练中")
    private String statusName;

    @Schema(description = "进度 0-100", example = "68")
    private Integer progress;

    @Schema(description = "指标", example = "{\"rmse\":13.87,\"mae\":10.42}")
    private Map<String, Object> metrics;

    @Schema(description = "训练日志")
    private String log;

}
