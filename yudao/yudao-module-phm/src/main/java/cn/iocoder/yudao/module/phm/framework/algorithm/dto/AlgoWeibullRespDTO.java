package cn.iocoder.yudao.module.phm.framework.algorithm.dto;

import lombok.AllArgsConstructor;
import lombok.Builder;
import lombok.Data;
import lombok.NoArgsConstructor;

import java.util.List;

/**
 * 威布尔可靠性分析 —— 算法服务出参
 *
 * <p>{@code beta} 为形状参数（&gt;1 表示磨损失效期，&lt;1 表示早期失效期），
 * {@code eta} 为尺度参数（特征寿命）。B10 / B50 为可靠度 90% / 50% 对应的寿命。
 *
 * @author PHM
 */
@Data
@Builder
@NoArgsConstructor
@AllArgsConstructor
public class AlgoWeibullRespDTO {

    /**
     * 形状参数 β
     */
    private Double beta;
    /**
     * 尺度参数 η（特征寿命）
     */
    private Double eta;
    /**
     * 平均无故障工作时间 MTBF
     */
    private Double mtbf;
    /**
     * B10 寿命（可靠度 90%）
     */
    private Double b10;
    /**
     * B50 寿命（可靠度 50%，即中位寿命）
     */
    private Double b50;
    /**
     * 可靠度曲线 X 轴（时间）
     */
    private List<Double> curveX;
    /**
     * 可靠度曲线 Y 轴（可靠度 R(t)）
     */
    private List<Double> curveY;

}
