package cn.iocoder.yudao.module.phm.controller.admin.model.vo;

import io.swagger.v3.oas.annotations.media.Schema;
import jakarta.validation.constraints.NotEmpty;
import lombok.Data;

import java.util.Map;

/**
 * 模型新增/修改 Request VO
 *
 * @author PHM
 */
@Schema(description = "管理后台 - PHM 模型新增/修改 Request VO")
@Data
public class ModelSaveReqVO {

    @Schema(description = "主键（修改时必填）", example = "7")
    private Long id;

    @Schema(description = "模型编码", requiredMode = Schema.RequiredMode.REQUIRED, example = "cnn-lstm-fd001-v1")
    @NotEmpty(message = "模型编码不能为空")
    private String modelCode;

    @Schema(description = "模型名称", requiredMode = Schema.RequiredMode.REQUIRED, example = "CNN-LSTM 涡扇发动机RUL")
    @NotEmpty(message = "模型名称不能为空")
    private String modelName;

    @Schema(description = "算法类型", requiredMode = Schema.RequiredMode.REQUIRED, example = "CNN_LSTM")
    @NotEmpty(message = "算法类型不能为空")
    private String algorithmType;

    @Schema(description = "任务类型：HI|RUL|BOTH", example = "RUL")
    private String taskType;

    @Schema(description = "适用设备类别", example = "旋转机械")
    private String deviceCategory;

    @Schema(description = "训练数据集编码", example = "C-MAPSS-FD001")
    private String datasetCode;

    @Schema(description = "版本", example = "v1")
    private String version;

    @Schema(description = "状态：1待训练 2训练中 3已训练 4已发布 5已下线 6训练失败", example = "1")
    private Integer status;

    @Schema(description = "超参数", example = "{\"window\":30,\"hidden\":64}")
    private Map<String, Object> params;

    @Schema(description = "指标", example = "{\"rmse\":13.87}")
    private Map<String, Object> metrics;

    @Schema(description = "模型产物路径", example = "algo/artifacts/cnn-lstm-fd001-v1")
    private String artifactPath;

    @Schema(description = "备注")
    private String remark;

}
