package cn.iocoder.yudao.module.phm.controller.admin.model.vo;

import io.swagger.v3.oas.annotations.media.Schema;
import lombok.Data;

import java.time.LocalDateTime;
import java.util.Map;

/**
 * 模型 Response VO
 *
 * <p>字段与契约 §4 的 {@code ModelRespVO} 逐字一致。
 *
 * @author PHM
 */
@Schema(description = "管理后台 - PHM 模型 Response VO")
@Data
public class ModelRespVO {

    @Schema(description = "主键", example = "7")
    private Long id;

    @Schema(description = "模型编码", example = "cnn-lstm-fd001-v1")
    private String modelCode;

    @Schema(description = "模型名称", example = "CNN-LSTM 涡扇发动机RUL")
    private String modelName;

    @Schema(description = "算法类型", example = "CNN_LSTM")
    private String algorithmType;

    @Schema(description = "任务类型：HI|RUL|BOTH", example = "RUL")
    private String taskType;

    @Schema(description = "适用设备类别", example = "旋转机械")
    private String deviceCategory;

    @Schema(description = "训练数据集编码", example = "C-MAPSS-FD001")
    private String datasetCode;

    @Schema(description = "版本", example = "v1")
    private String version;

    @Schema(description = "状态：1待训练 2训练中 3已训练 4已发布 5已下线 6训练失败", example = "2")
    private Integer status;

    @Schema(description = "状态名", example = "训练中")
    private String statusName;

    @Schema(description = "算法类型名", example = "CNN-LSTM混合网络")
    private String algorithmTypeName;

    @Schema(description = "超参数",
            example = "{\"window\":30,\"channels\":14,\"hidden\":64,\"dropout\":0.2,\"lr\":0.001,\"epochs\":80}")
    private Map<String, Object> params;

    @Schema(description = "指标", example = "{\"rmse\":13.87,\"mae\":10.42,\"score\":388.1,\"picp\":0.90}")
    private Map<String, Object> metrics;

    @Schema(description = "模型产物路径", example = "algo/artifacts/cnn-lstm-fd001-v1")
    private String artifactPath;

    @Schema(description = "备注")
    private String remark;

    @Schema(description = "发布时间")
    private LocalDateTime publishedTime;

    @Schema(description = "训练开始时间")
    private LocalDateTime trainStartTime;

    @Schema(description = "训练结束时间")
    private LocalDateTime trainEndTime;

    @Schema(description = "创建时间")
    private LocalDateTime createTime;

}
