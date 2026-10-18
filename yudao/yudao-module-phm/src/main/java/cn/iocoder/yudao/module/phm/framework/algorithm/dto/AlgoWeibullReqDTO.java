package cn.iocoder.yudao.module.phm.framework.algorithm.dto;

import lombok.AllArgsConstructor;
import lombok.Builder;
import lombok.Data;
import lombok.NoArgsConstructor;

import java.util.List;

/**
 * 威布尔可靠性分析 —— 算法服务入参
 *
 * <p>对应 Python 侧 {@code POST /api/v1/reliability/weibull}，用于低频事件型设备
 * （故障间隔 / 截尾数据），估计 MTBF、B10、B50 寿命。
 *
 * @author PHM
 */
@Data
@Builder
@NoArgsConstructor
@AllArgsConstructor
public class AlgoWeibullReqDTO {

    /**
     * 失效间隔序列（单位与调用方约定，一般小时或天）
     */
    private List<Double> intervals;
    /**
     * 截尾（未失效）观测序列，参与似然但不计入失效数
     */
    private List<Double> suspended;

}
