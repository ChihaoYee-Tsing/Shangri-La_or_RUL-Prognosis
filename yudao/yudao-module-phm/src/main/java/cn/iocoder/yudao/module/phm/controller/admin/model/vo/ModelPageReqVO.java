package cn.iocoder.yudao.module.phm.controller.admin.model.vo;

import cn.iocoder.yudao.framework.common.pojo.PageParam;
import io.swagger.v3.oas.annotations.media.Schema;
import lombok.Data;
import lombok.EqualsAndHashCode;
import lombok.ToString;

/**
 * 模型分页查询 Request VO
 *
 * <p>对应契约 §4 {@code GET /admin-api/phm/model/page}：{@code pageNo,pageSize,modelCode,algorithmType,status}
 *
 * @author PHM
 */
@Schema(description = "管理后台 - PHM 模型分页 Request VO")
@Data
@EqualsAndHashCode(callSuper = true)
@ToString(callSuper = true)
public class ModelPageReqVO extends PageParam {

    @Schema(description = "模型编码（模糊匹配）", example = "cnn-lstm-fd001")
    private String modelCode;

    @Schema(description = "算法类型：WIENER|WIENER_NONLINEAR|PF|CNN|LSTM|CNN_LSTM|TRANSFORMER|SIMILARITY|WEIBULL",
            example = "CNN_LSTM")
    private String algorithmType;

    @Schema(description = "状态：1待训练 2训练中 3已训练 4已发布 5已下线 6训练失败", example = "4")
    private Integer status;

    @Schema(description = "适用设备类别", example = "旋转机械")
    private String deviceCategory;

}
