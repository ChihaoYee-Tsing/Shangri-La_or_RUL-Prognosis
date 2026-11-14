package cn.iocoder.yudao.module.phm.dal.dataobject;

import cn.iocoder.yudao.framework.tenant.core.db.TenantBaseDO;
import com.baomidou.mybatisplus.annotation.KeySequence;
import com.baomidou.mybatisplus.annotation.TableId;
import com.baomidou.mybatisplus.annotation.TableName;
import lombok.*;

import java.time.LocalDateTime;

/**
 * PHM 模型训练任务 DO
 *
 * 对应表 {@code phm_train_task}（见 {@code yudao/sql/phm_schema.sql} 第 11 节），
 * 字段与表列一一对应（下划线转驼峰）。
 *
 * @author PHM
 */
@TableName("phm_train_task")
@KeySequence("phm_train_task_seq")
@Data
@EqualsAndHashCode(callSuper = true)
@Builder
@NoArgsConstructor
@AllArgsConstructor
public class TrainTaskDO extends TenantBaseDO {

    /**
     * 主键
     */
    @TableId
    private Long id;

    /**
     * 任务ID（算法服务生成）（{@code task_id}）
     */
    private String taskId;

    /**
     * 模型编码（{@code model_code}）
     */
    private String modelCode;

    /**
     * 数据集编码（{@code dataset_code}）
     */
    private String datasetCode;

    /**
     * 算法类型（{@code algorithm_type}）
     */
    private String algorithmType;

    /**
     * 超参数 JSON（{@code params_json}）
     */
    private String paramsJson;

    /**
     * 状态：1排队 2运行中 3成功 4失败（{@code status}）
     *
     * 枚举 {@link cn.iocoder.yudao.module.phm.enums.TrainStatusEnum}
     */
    private Integer status;

    /**
     * 进度 0-100（{@code progress}）
     */
    private Integer progress;

    /**
     * 指标 JSON（{@code metrics_json}）
     */
    private String metricsJson;

    /**
     * 训练日志（{@code log_text}）
     */
    private String logText;

    /**
     * 开始时间（{@code start_time}）
     */
    private LocalDateTime startTime;

    /**
     * 结束时间（{@code end_time}）
     */
    private LocalDateTime endTime;

}
