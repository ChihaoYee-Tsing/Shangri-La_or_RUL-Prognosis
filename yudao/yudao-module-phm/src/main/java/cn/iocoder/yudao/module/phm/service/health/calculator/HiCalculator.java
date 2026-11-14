package cn.iocoder.yudao.module.phm.service.health.calculator;

import cn.iocoder.yudao.module.phm.enums.HiMethodEnum;
import lombok.AllArgsConstructor;
import lombok.Builder;
import lombok.Data;
import lombok.NoArgsConstructor;

/**
 * 健康指数融合计算器统一抽象
 *
 * <p>不同 {@code method} 对应不同实现（{@link HiMethodEnum}）：
 * <ul>
 *     <li>{@link HiMethodEnum#COMBINED_WEIGHT} → {@link CombinedWeightCalculator}</li>
 *     <li>{@link HiMethodEnum#MAHALANOBIS} → {@link MahalanobisCalculator}</li>
 *     <li>{@link HiMethodEnum#FUZZY} → {@link FuzzyEvaluator}</li>
 *     <li>{@link HiMethodEnum#ENTROPY} / {@link HiMethodEnum#AHP} / {@link HiMethodEnum#PCA_FUSION}
 *     由 {@code HealthIndexServiceImpl} 用 {@link EntropyWeightCalculator}、{@link AhpCalculator}
 *     先求权重再做加权求和（PCA_FUSION 在 Java 侧降级为组合赋权，见 06 文档第 5 节）</li>
 * </ul>
 *
 * @author PHM
 */
public interface HiCalculator {

    /**
     * 支持的评估方法
     *
     * @return 评估方法枚举
     */
    HiMethodEnum getMethod();

    /**
     * 融合各维度得分得到健康指数
     *
     * @param input 融合输入
     * @return 融合结果
     */
    HiResult calculate(HiInput input);

    /**
     * 融合输入
     */
    @Data
    @Builder
    @NoArgsConstructor
    @AllArgsConstructor
    class HiInput {

        /**
         * 各维度得分（0-100），顺序固定为 run / maint / fault / env / perf
         */
        private double[] dimensionScores;
        /**
         * 原始指标矩阵，行 = 样本（评估窗口的子窗口），列 = 维度；
         * 用于熵权法（需要样本间离散度）与马氏距离（需要样本协方差）
         */
        private double[][] indicatorMatrix;
        /**
         * AHP 权重，为空时由实现自行退化处理
         */
        private double[] ahpWeights;
        /**
         * AHP 一致性比例 CR，为空表示未提供判断矩阵
         */
        private Double ahpCr;

    }

    /**
     * 融合结果
     */
    @Data
    @Builder
    @NoArgsConstructor
    @AllArgsConstructor
    class HiResult {

        /**
         * 健康指数 0-100
         */
        private double hiScore;
        /**
         * 实际使用的维度权重（合计为 1），用于回显 subScores
         */
        private double[] weights;
        /**
         * 组合赋权系数 α（仅组合赋权 / 马氏距离 / 模糊评判有意义）
         */
        private Double alpha;
        /**
         * AHP 一致性比例 CR
         */
        private Double cr;
        /**
         * 实际使用的评估方法
         */
        private HiMethodEnum method;
        /**
         * 方法说明，写入 featureSnapshot 便于追溯
         */
        private String detail;

    }

}
