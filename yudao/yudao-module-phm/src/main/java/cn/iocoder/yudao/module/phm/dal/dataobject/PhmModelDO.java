package cn.iocoder.yudao.module.phm.dal.dataobject;

import cn.iocoder.yudao.framework.tenant.core.db.TenantBaseDO;
import com.baomidou.mybatisplus.annotation.KeySequence;
import com.baomidou.mybatisplus.annotation.TableId;
import com.baomidou.mybatisplus.annotation.TableName;
import lombok.*;

import java.time.LocalDateTime;

/**
 * PHM 模型注册 DO
 *
 * 对应表 {@code phm_model}（见 {@code yudao/sql/phm_schema.sql} 第 10 节），
 * 字段与表列一一对应（下划线转驼峰）。
 *
 * @author PHM
 */
@TableName("phm_model")
@KeySequence("phm_model_seq")
@Data
@EqualsAndHashCode(callSuper = true)
@Builder
@NoArgsConstructor
@AllArgsConstructor
public class PhmModelDO extends TenantBaseDO {

    /**
     * 主键
     */
    @TableId
    private Long id;

    /**
     * 模型编码（{@code model_code}）
     */
    private String modelCode;

    /**
     * 模型名称（{@code model_name}）
     */
    private String modelName;

    /**
     * 算法类型：WIENER|WIENER_NONLINEAR|GAMMA|IG|PF|CNN|LSTM|CNN_LSTM|TRANSFORMER|SIMILARITY|WEIBULL（{@code algorithm_type}）
     *
     * 枚举 {@link cn.iocoder.yudao.module.phm.enums.AlgorithmTypeEnum}
     */
    private String algorithmType;

    /**
     * 任务类型：HI|RUL|BOTH（{@code task_type}）
     */
    private String taskType;

    /**
     * 适用设备类别（{@code device_category}）
     */
    private String deviceCategory;

    /**
     * 训练数据集编码（{@code dataset_code}）
     */
    private String datasetCode;

    /**
     * 版本（{@code version}）
     */
    private String version;

    /**
     * 状态：1待训练 2训练中 3已训练 4已发布 5已下线 6训练失败（{@code status}）
     *
     * 枚举 {@link cn.iocoder.yudao.module.phm.enums.ModelStatusEnum}
     */
    private Integer status;

    /**
     * 超参数 JSON（{@code params_json}）
     */
    private String paramsJson;

    /**
     * 指标 JSON：{@code {rmse,mae,score,picp}}（{@code metrics_json}）
     */
    private String metricsJson;

    /**
     * 模型产物路径（{@code artifact_path}）
     */
    private String artifactPath;

    /**
     * 备注（{@code remark}）
     */
    private String remark;

    /**
     * 训练开始时间（{@code train_start_time}）
     */
    private LocalDateTime trainStartTime;

    /**
     * 训练结束时间（{@code train_end_time}）
     */
    private LocalDateTime trainEndTime;

    /**
     * 发布时间（{@code published_time}）
     */
    private LocalDateTime publishedTime;

}
