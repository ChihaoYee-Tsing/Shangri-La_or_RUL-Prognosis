package cn.iocoder.yudao.module.phm.service.health.calculator;

import cn.iocoder.yudao.module.phm.enums.HiMethodEnum;
import jakarta.annotation.Resource;
import lombok.AllArgsConstructor;
import lombok.Data;
import lombok.NoArgsConstructor;
import org.springframework.stereotype.Component;

/**
 * AHP + 熵权 组合赋权计算器
 *
 * <h2>公式</h2>
 * <ol>
 *     <li>客观权重 {@code w^entropy} 由 {@link EntropyWeightCalculator} 给出；</li>
 *     <li>主观权重 {@code w^AHP} 由 {@link AhpCalculator} 给出（判断矩阵来自
 *     {@code phm_rule.ahp_matrix}；缺失时取规则/default 的 {@code dim_weights}）；</li>
 *     <li>组合权重：{@code w_i = α · w_i^AHP + (1 - α) · w_i^entropy}；</li>
 *     <li>自适应系数：{@code α = 0.5 · (1 - min(CR, 0.2) / 0.2)}，α 默认 0.5（未提供判断矩阵时）。
 *     CR 越大说明主观判断越不可靠，α 越小（CR ≥ 0.2 时退化为纯熵权）。</li>
 * </ol>
 *
 * <h2>论文依据</h2>
 * <p>博弈论组合赋权 / 乘法合成组合赋权（中文组合赋权文献）+ Saaty 1980（AHP），
 * 见 {@code docs/06-代码规范与包结构.md} 第 5 节。
 *
 * @author PHM
 */
@Component
public class CombinedWeightCalculator implements HiCalculator {

    /**
     * 默认组合系数 α
     */
    public static final double DEFAULT_ALPHA = 0.5d;

    /**
     * CR 参考上限：CR ≥ 该值时 α = 0（完全采用客观权重）
     */
    public static final double CR_REFERENCE = 0.2d;

    /**
     * 06 文档默认维度权重（run / maint / fault / env / perf），规则缺失时使用
     */
    public static final double[] DEFAULT_DIM_WEIGHTS = new double[]{0.30d, 0.25d, 0.25d, 0.10d, 0.10d};

    private static final double EPS = 1e-12;

    @Resource
    private EntropyWeightCalculator entropyWeightCalculator;

    @Override
    public HiMethodEnum getMethod() {
        return HiMethodEnum.COMBINED_WEIGHT;
    }

    @Override
    public HiResult calculate(HiInput input) {
        int m = input.getDimensionScores() == null ? 0 : input.getDimensionScores().length;
        if (m <= 0) {
            throw new IllegalArgumentException("维度得分不能为空");
        }
        double[] ahpWeights = input.getAhpWeights();
        if (ahpWeights == null || ahpWeights.length != m) {
            ahpWeights = defaultWeights(m);
        }
        WeightResult weightResult = combine(input.getIndicatorMatrix(), ahpWeights, input.getAhpCr());
        double hiScore = weightedSum(input.getDimensionScores(), weightResult.getWeights());
        return HiResult.builder()
                .hiScore(hiScore)
                .weights(weightResult.getWeights())
                .alpha(weightResult.getAlpha())
                .cr(weightResult.getCr())
                .method(HiMethodEnum.COMBINED_WEIGHT)
                .detail(String.format("组合赋权 α=%.4f, CR=%s", weightResult.getAlpha(),
                        weightResult.getCr() == null ? "无判断矩阵" : String.format("%.4f", weightResult.getCr())))
                .build();
    }

    /**
     * 组合赋权
     *
     * @param indicatorMatrix 决策矩阵（行 = 样本，列 = 维度），为空时熵权退化为等权
     * @param ahpWeights      AHP 权重，长度须与指标数一致
     * @param ahpCr           AHP 一致性比例 CR，为空表示未做一致性检验（α 取默认 0.5）
     * @return 组合权重结果
     */
    public WeightResult combine(double[][] indicatorMatrix, double[] ahpWeights, Double ahpCr) {
        if (ahpWeights == null || ahpWeights.length == 0) {
            throw new IllegalArgumentException("AHP 权重不能为空");
        }
        int m = ahpWeights.length;
        if (indicatorMatrix == null || indicatorMatrix.length == 0 || indicatorMatrix[0].length != m) {
            // 无可用样本：熵权退化为等权
            double[] entropy = new double[m];
            for (int j = 0; j < m; j++) {
                entropy[j] = 1d / m;
            }
            return buildResult(ahpWeights, entropy, ahpCr);
        }
        double[] entropy = entropyWeightCalculator.calculate(indicatorMatrix);
        return buildResult(ahpWeights, entropy, ahpCr);
    }

    /**
     * 自适应组合系数：{@code α = 0.5 · (1 - min(CR, 0.2) / 0.2)}
     *
     * @param ahpCr 一致性比例 CR，为空时返回 {@link #DEFAULT_ALPHA}
     * @return α ∈ [0, 0.5]
     */
    public static double resolveAlpha(Double ahpCr) {
        if (ahpCr == null) {
            return DEFAULT_ALPHA;
        }
        double cr = Math.max(0d, ahpCr);
        return DEFAULT_ALPHA * (1d - Math.min(cr, CR_REFERENCE) / CR_REFERENCE);
    }

    /**
     * 加权求和 {@code Σ w_i · s_i}，结果裁剪到 [0, 100]
     *
     * @param scores  维度得分
     * @param weights 维度权重
     * @return 加权得分
     */
    public static double weightedSum(double[] scores, double[] weights) {
        if (scores == null || scores.length == 0) {
            throw new IllegalArgumentException("维度得分不能为空");
        }
        double sum = 0d;
        for (int i = 0; i < scores.length; i++) {
            double weight = (weights == null || i >= weights.length) ? 1d / scores.length : weights[i];
            sum += weight * scores[i];
        }
        return Math.max(0d, Math.min(100d, sum));
    }

    /**
     * 默认维度权重：5 个维度时取 06 文档默认值（0.30/0.25/0.25/0.10/0.10），否则等权
     *
     * @param m 维度数量
     * @return 权重数组
     */
    public static double[] defaultWeights(int m) {
        if (m == DEFAULT_DIM_WEIGHTS.length) {
            return DEFAULT_DIM_WEIGHTS.clone();
        }
        double[] weights = new double[m];
        for (int j = 0; j < m; j++) {
            weights[j] = 1d / m;
        }
        return weights;
    }

    private WeightResult buildResult(double[] ahpWeights, double[] entropyWeights, Double ahpCr) {
        int m = ahpWeights.length;
        double alpha = resolveAlpha(ahpCr);
        double[] weights = new double[m];
        double total = 0d;
        for (int j = 0; j < m; j++) {
            weights[j] = alpha * ahpWeights[j] + (1d - alpha) * entropyWeights[j];
            total += weights[j];
        }
        if (total <= EPS) {
            weights = defaultWeights(m);
        } else {
            for (int j = 0; j < m; j++) {
                weights[j] = weights[j] / total;
            }
        }
        return new WeightResult(weights, alpha, ahpCr, ahpWeights.clone(), entropyWeights.clone());
    }

    /**
     * 组合赋权结果
     */
    @Data
    @NoArgsConstructor
    @AllArgsConstructor
    public static class WeightResult {

        /**
         * 组合权重（合计为 1）
         */
        private double[] weights;
        /**
         * 组合系数 α
         */
        private double alpha;
        /**
         * AHP 一致性比例 CR，可为 {@code null}
         */
        private Double cr;
        /**
         * AHP 权重
         */
        private double[] ahpWeights;
        /**
         * 熵权
         */
        private double[] entropyWeights;

    }

}
