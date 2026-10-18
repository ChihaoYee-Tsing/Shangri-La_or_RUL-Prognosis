package cn.iocoder.yudao.module.phm.service.health.calculator;

import cn.iocoder.yudao.module.phm.enums.HealthLevelEnum;
import cn.iocoder.yudao.module.phm.enums.HiMethodEnum;
import lombok.AllArgsConstructor;
import lombok.Data;
import lombok.NoArgsConstructor;
import org.springframework.stereotype.Component;

/**
 * 模糊综合评判计算器（梯形隶属度 + 最大隶属度定级）
 *
 * <h2>公式</h2>
 * <ol>
 *     <li>梯形隶属度函数（Zadeh 模糊集）：
 *     <pre>
 *                | 0                          , x ≤ a 或 x ≥ d
 *                | (x - a) / (b - a)          , a &lt; x &lt; b
 *     μ(x) =     | 1                          , b ≤ x ≤ c
 *                | (d - x) / (d - c)          , c &lt; x &lt; d
 *     </pre></li>
 *     <li>5 个健康等级（优 / 良 / 中 / 差 / 故障）的梯形参数与代表值：
 *     <pre>
 *     优   a=85, b=90 , c=100, d=101, 代表值 95
 *     良   a=70, b=76 , c=86 , d=93 , 代表值 82
 *     中   a=52, b=60 , c=70 , d=78 , 代表值 65
 *     差   a=30, b=40 , c=52 , d=62 , 代表值 47
 *     故障 a=-1, b=0  , c=30 , d=42 , 代表值 18
 *     </pre>
 *     参数经整定使最大隶属度定级结果与 {@link HealthLevelEnum#getByScore(Double)} 的分档一致
 *     （90/75/60/40 四个分界点处两种定级结果相同）。</li>
 *     <li>模糊综合评判（M(·,+) 算子）：因素权重向量 {@code A = (a_i)}，模糊关系矩阵
 *     {@code R = (r_ik)}（第 i 个维度对第 k 个等级的隶属度），
 *     综合评价向量 {@code B_k = Σ_i a_i · r_ik}，归一化后使用；</li>
 *     <li>定级：{@code level = argmax_k B_k}（最大隶属度原则）；</li>
 *     <li>清晰化（加权平均法）：{@code S* = Σ_k B_k · v_k / Σ_k B_k}，{@code v_k} 为等级代表值。</li>
 * </ol>
 *
 * <h2>论文依据</h2>
 * <p>Zadeh L. A. <i>Fuzzy sets</i>. Information and Control, 1965；梯形隶属度与最大隶属度原则，
 * 见 {@code docs/06-代码规范与包结构.md} 第 5 节。
 *
 * @author PHM
 */
@Component
public class FuzzyEvaluator implements HiCalculator {

    /**
     * 等级数量：优 / 良 / 中 / 差 / 故障
     */
    public static final int LEVEL_COUNT = 5;

    /**
     * 梯形隶属度参数 {@code {a, b, c, d}}，下标 = 等级（0 = 优 … 4 = 故障）
     */
    public static final double[][] TRAPEZOIDS = new double[][]{
            {85d, 90d, 100d, 101d},
            {70d, 76d, 86d, 93d},
            {52d, 60d, 70d, 78d},
            {30d, 40d, 52d, 62d},
            {-1d, 0d, 30d, 42d}
    };

    /**
     * 各等级代表值（用于清晰化加权平均）
     */
    public static final double[] LEVEL_CENTERS = new double[]{95d, 82d, 65d, 47d, 18d};

    private static final double EPS = 1e-12d;

    @Override
    public HiMethodEnum getMethod() {
        return HiMethodEnum.FUZZY;
    }

    @Override
    public HiResult calculate(HiInput input) {
        double[] scores = input.getDimensionScores();
        if (scores == null || scores.length == 0) {
            throw new IllegalArgumentException("模糊综合评判需要维度得分");
        }
        double[] weights = input.getAhpWeights() != null && input.getAhpWeights().length == scores.length
                ? input.getAhpWeights() : CombinedWeightCalculator.defaultWeights(scores.length);
        FuzzyResult result = evaluate(scores, weights);
        return HiResult.builder()
                .hiScore(result.getDefuzzifiedScore())
                .weights(weights)
                .alpha(input.getAhpCr() == null ? null : CombinedWeightCalculator.resolveAlpha(input.getAhpCr()))
                .cr(input.getAhpCr())
                .method(HiMethodEnum.FUZZY)
                .detail(String.format("模糊综合评判：最大隶属度等级=%d(%s), 清晰化得分=%.4f",
                        result.getLevel(), result.getLevelName(), result.getDefuzzifiedScore()))
                .build();
    }

    /**
     * 单指标模糊评判：给定得分，输出 5 级隶属度向量并定级
     *
     * @param score 得分（0-100）
     * @return 隶属度向量 + 定级 + 清晰化得分
     */
    public FuzzyResult evaluate(double score) {
        double[] memberships = memberships(score);
        return buildResult(memberships);
    }

    /**
     * 模糊综合评判：多维度得分 + 维度权重
     *
     * @param scores  各维度得分
     * @param weights 各维度权重（合计 1），为空时等权
     * @return 综合评价向量 + 定级 + 清晰化得分
     */
    public FuzzyResult evaluate(double[] scores, double[] weights) {
        if (scores == null || scores.length == 0) {
            throw new IllegalArgumentException("维度得分不能为空");
        }
        int m = scores.length;
        double[] factors = weights != null && weights.length == m ? weights : CombinedWeightCalculator.defaultWeights(m);
        // 模糊关系矩阵 R[i][k]：第 i 个维度对第 k 个等级的隶属度
        double[][] relation = new double[m][LEVEL_COUNT];
        for (int i = 0; i < m; i++) {
            relation[i] = memberships(scores[i]);
        }
        // M(·,+) 算子
        double[] memberships = new double[LEVEL_COUNT];
        for (int k = 0; k < LEVEL_COUNT; k++) {
            double sum = 0d;
            for (int i = 0; i < m; i++) {
                sum += factors[i] * relation[i][k];
            }
            memberships[k] = sum;
        }
        // 归一化，避免各等级隶属度之和不为 1 影响清晰化
        double total = 0d;
        for (double value : memberships) {
            total += value;
        }
        if (total > EPS) {
            for (int k = 0; k < LEVEL_COUNT; k++) {
                memberships[k] = memberships[k] / total;
            }
        }
        return buildResult(memberships);
    }

    /**
     * 5 级隶属度向量（顺序：优 / 良 / 中 / 差 / 故障）
     *
     * @param score 得分
     * @return 隶属度向量，长度 {@link #LEVEL_COUNT}
     */
    public double[] memberships(double score) {
        double[] memberships = new double[LEVEL_COUNT];
        for (int k = 0; k < LEVEL_COUNT; k++) {
            memberships[k] = trapezoid(score, TRAPEZOIDS[k][0], TRAPEZOIDS[k][1], TRAPEZOIDS[k][2], TRAPEZOIDS[k][3]);
        }
        return memberships;
    }

    /**
     * 梯形隶属度函数
     *
     * @param x 输入值
     * @param a 左零点
     * @param b 左顶点
     * @param c 右顶点
     * @param d 右零点
     * @return 隶属度 0-1
     */
    public static double trapezoid(double x, double a, double b, double c, double d) {
        if (x <= a || x >= d) {
            return 0d;
        }
        if (x < b) {
            return b - a <= EPS ? 1d : (x - a) / (b - a);
        }
        if (x <= c) {
            return 1d;
        }
        return d - c <= EPS ? 1d : (d - x) / (d - c);
    }

    /**
     * 最大隶属度定级 + 加权平均清晰化
     */
    private FuzzyResult buildResult(double[] memberships) {
        int maxIndex = 0;
        for (int k = 1; k < LEVEL_COUNT; k++) {
            if (memberships[k] > memberships[maxIndex]) {
                maxIndex = k;
            }
        }
        int level = maxIndex + 1;
        HealthLevelEnum levelEnum = HealthLevelEnum.getByLevel(level);
        double numerator = 0d;
        double denominator = 0d;
        for (int k = 0; k < LEVEL_COUNT; k++) {
            numerator += memberships[k] * LEVEL_CENTERS[k];
            denominator += memberships[k];
        }
        double defuzzified = denominator <= EPS ? LEVEL_CENTERS[maxIndex] : numerator / denominator;
        return new FuzzyResult(memberships.clone(), level, levelEnum == null ? null : levelEnum.getName(),
                Math.max(0d, Math.min(100d, defuzzified)));
    }

    /**
     * 模糊评判结果
     */
    @Data
    @NoArgsConstructor
    @AllArgsConstructor
    public static class FuzzyResult {

        /**
         * 隶属度向量（顺序：优 / 良 / 中 / 差 / 故障）
         */
        private double[] memberships;
        /**
         * 最大隶属度定级结果（1 优 … 5 故障）
         */
        private Integer level;
        /**
         * 等级名
         */
        private String levelName;
        /**
         * 清晰化得分（加权平均法）0-100
         */
        private double defuzzifiedScore;

    }

}
