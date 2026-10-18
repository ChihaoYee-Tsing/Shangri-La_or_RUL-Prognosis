package cn.iocoder.yudao.module.phm.framework.algorithm.dto;

import lombok.AllArgsConstructor;
import lombok.Builder;
import lombok.Data;
import lombok.NoArgsConstructor;

import java.util.Map;

/**
 * 模型训练状态 —— 算法服务出参
 *
 * <p>字段名由跨切片契约锁定，禁止改名。
 *
 * @author PHM
 */
@Data
@Builder
@NoArgsConstructor
@AllArgsConstructor
public class AlgoTrainStatusDTO {

    /**
     * 任务编号
     */
    private String taskId;
    /**
     * 训练状态：1 排队中 2 训练中 3 训练成功 4 训练失败（对应 TrainStatusEnum）
     */
    private Integer status;
    /**
     * 进度 0-100
     */
    private Integer progress;
    /**
     * 精度指标，如 {@code {"rmse":13.87,"mae":10.42}}
     */
    private Map<String, Object> metrics;
    /**
     * 训练日志
     */
    private String log;

}
