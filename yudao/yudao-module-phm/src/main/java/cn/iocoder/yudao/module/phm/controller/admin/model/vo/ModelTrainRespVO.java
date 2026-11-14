package cn.iocoder.yudao.module.phm.controller.admin.model.vo;

import io.swagger.v3.oas.annotations.media.Schema;
import lombok.Data;

/**
 * 模型训练 Response VO（异步：返回算法服务生成的 {@code taskId}）
 *
 * @author PHM
 */
@Schema(description = "管理后台 - PHM 模型训练 Response VO")
@Data
public class ModelTrainRespVO {

    @Schema(description = "训练任务ID（算法服务生成）", example = "task-20261014-0001")
    private String taskId;

    @Schema(description = "训练任务主键（phm_train_task.id）", example = "31")
    private Long trainTaskId;

    @Schema(description = "模型主键（phm_model.id）", example = "7")
    private Long modelId;

    @Schema(description = "模型编码", example = "cnn-lstm-fd001-v1")
    private String modelCode;

    @Schema(description = "任务状态：1排队 2训练中 3成功 4失败", example = "1")
    private Integer status;

    @Schema(description = "进度 0-100", example = "0")
    private Integer progress;

}
