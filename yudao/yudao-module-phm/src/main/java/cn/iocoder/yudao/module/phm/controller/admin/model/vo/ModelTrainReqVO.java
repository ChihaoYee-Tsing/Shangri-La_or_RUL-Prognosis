package cn.iocoder.yudao.module.phm.controller.admin.model.vo;

import io.swagger.v3.oas.annotations.media.Schema;
import jakarta.validation.constraints.NotEmpty;
import lombok.Data;

import java.util.Map;

/**
 * 模型训练 Request VO
 *
 * <p>字段与契约 §4 的 {@code ModelTrainReqVO} 逐字一致：
 * {@code {modelCode, modelName, algorithmType, datasetCode, params, deviceCategory}}
 *
 * @author PHM
 */
@Schema(description = "管理后台 - PHM 模型训练 Request VO")
@Data
public class ModelTrainReqVO {

    @Schema(description = "模型编码", requiredMode = Schema.RequiredMode.REQUIRED, example = "cnn-lstm-fd001-v1")
    @NotEmpty(message = "模型编码不能为空")
    private String modelCode;

    @Schema(description = "模型名称", example = "CNN-LSTM 涡扇发动机RUL")
    private String modelName;

    @Schema(description = "算法类型", requiredMode = Schema.RequiredMode.REQUIRED, example = "CNN_LSTM")
    @NotEmpty(message = "算法类型不能为空")
    private String algorithmType;

    @Schema(description = "训练数据集编码", example = "C-MAPSS-FD001")
    private String datasetCode;

    @Schema(description = "超参数",
            example = "{\"window\":30,\"epochs\":80,\"lr\":0.001,\"batchSize\":64,\"hidden\":64,\"dropout\":0.2}")
    private Map<String, Object> params;

    @Schema(description = "适用设备类别", example = "旋转机械")
    private String deviceCategory;

    @Schema(description = "模型版本（留空默认 v1）", example = "v1")
    private String version;

    @Schema(description = "任务类型：HI|RUL|BOTH", example = "RUL")
    private String taskType;

}
