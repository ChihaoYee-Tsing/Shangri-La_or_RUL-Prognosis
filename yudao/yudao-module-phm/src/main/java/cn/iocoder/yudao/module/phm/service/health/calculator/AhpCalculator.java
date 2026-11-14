package cn.iocoder.yudao.module.phm.service.health.calculator;

import lombok.AllArgsConstructor;
import lombok.Data;
import lombok.NoArgsConstructor;
import org.springframework.stereotype.Component;

import java.util.Arrays;

/**
 * 层次分析法（AHP）权重计算器
 *
 * <h2>公式</h2>
 * <p>输入 n 阶正互反判断矩阵 {@code A = (a_ij)_{n×n}}（{@code a_ij > 1} 表示 i 比 j 重要，
 * {@code a_ji = 1/a_ij}）：
 * <ol>
 *     <li>特征向量（幂法迭代）：{@code v_(k+1) = A·v_k / ||A·v_k||_1}，初值 {@code v_0 = (1/n, …, 1/n)}，
 *     收敛阈值 {@code max_i|v_(k+1,i) - v_(k,i)| < 1e-8}，最大迭代 1000 次；
 *     收敛后 {@code v} 即为主特征向量（权重），满足 {@code Σ w_i = 1}</li>
 *     <li>最大特征根：{@code λ_max = (1/n) · Σ_i (A·w)_i / w_i}</li>
 *     <li>一致性指标：{@code CI = (λ_max - n) / (n - 1)}</li>
 *     <li>一致性比例：{@code CR = CI / RI}，RI 为平均随机一致性指标
 *     （n = 1…10：0, 0, 0.58, 0.90, 1.12, 1.24, 1.32, 1.41, 1.45, 1.49）</li>
 * </ol>
 *
 * <p>约定 {@code CR < 0.1} 时判断矩阵具有满意一致性（{@link AhpResult#isConsistent()}）。
 * <b>本类不抛业务异常</b>，CR 由调用方处理（见 {@link CombinedWeightCalculator}：
 * {@code α = 0.5 · (1 - min(CR, 0.2) / 0.2)}，CR 越大 AHP 权重占比越小）。
 *
 * <h2>论文依据</h2>
 * <p>Saaty T. L. <i>The Analytic Hierarchy Process</i>. McGraw-Hill, 1980；
 * 一致性检验 RI 表见 {@code docs/06-代码规范与包结构.md} 第 5 节。
 *
 * @author PHM
 */
@Component
public class AhpCalculator {

    /**
     * 平均随机一致性指标 RI，下标 = 阶数 n（n = 1…10），n &gt; 10 时取 RI_10
     */
    public static final double[] RI = new double[]{0d, 0d, 0d, 0.58d, 0.90d, 1.12d, 1.24d, 1.32d, 1.41d, 1.45d, 1.49d};

    /**
     * 幂法收敛阈值
     */
    public static final double CONVERGENCE_THRESHOLD = 1e-8;

    /**
     * 幂法最大迭代次数
     */
    public static final int MAX_ITERATIONS = 1000;

    /**
     * 一致性比例合格阈值
     */
    public static final double CR_LIMIT = 0.1d;

    private static final double EPS = 1e-12;

    /**
     * 计算 AHP 权重与一致性指标
     *
     * @param matrix 正互反判断矩阵（n×n，元素 &gt; 0）
     * @return 权重与一致性指标
     */
    public AhpResult calculate(double[][] matrix) {
        validate(matrix);
        int n = matrix.length;
        // 幂法求主特征向量
        double[] v = new double[n];
        Arrays.fill(v, 1d / n);
        for (int iteration = 0; iteration < MAX_ITERATIONS; iteration++) {
            double[] next = multiply(matrix, v);
            double norm = 0d;
            for (double value : next) {
                norm += Math.abs(value);
            }
            if (norm <= EPS) {
                throw new IllegalArgumentException("判断矩阵退化：A·v 的 1-范数为 0");
            }
            for (int i = 0; i < n; i++) {
                next[i] = next[i] / norm;
            }
            double diff = 0d;
            for (int i = 0; i < n; i++) {
                diff = Math.max(diff, Math.abs(next[i] - v[i]));
            }
            v = next;
            if (diff < CONVERGENCE_THRESHOLD) {
                break;
            }
        }
        // 最大特征根 λ_max = (1/n)·Σ (A·w)_i / w_i
        double[] aw = multiply(matrix, v);
        double lambdaMax = 0d;
        for (int i = 0; i < n; i++) {
            lambdaMax += Math.abs(v[i]) <= EPS ? 0d : aw[i] / v[i];
        }
        lambdaMax = lambdaMax / n;
        // CI / CR
        double ci = n > 1 ? (lambdaMax - n) / (n - 1d) : 0d;
        double ri = n <= 10 ? RI[n] : RI[10];
        double cr = ri > EPS ? ci / ri : 0d;
        return new AhpResult(v, lambdaMax, ci, cr, cr < CR_LIMIT);
    }

    /**
     * 矩阵乘向量
     */
    private static double[] multiply(double[][] matrix, double[] vector) {
        int n = matrix.length;
        double[] result = new double[n];
        for (int i = 0; i < n; i++) {
            double sum = 0d;
            for (int j = 0; j < n; j++) {
                sum += matrix[i][j] * vector[j];
            }
            result[i] = sum;
        }
        return result;
    }

    /**
     * 校验判断矩阵：非空、方阵、全正
     */
    private static void validate(double[][] matrix) {
        if (matrix == null || matrix.length == 0) {
            throw new IllegalArgumentException("判断矩阵不能为空");
        }
        int n = matrix.length;
        for (double[] row : matrix) {
            if (row == null || row.length != n) {
                throw new IllegalArgumentException("判断矩阵必须为方阵");
            }
            for (double value : row) {
                if (value <= 0d) {
                    throw new IllegalArgumentException("判断矩阵元素必须为正数");
                }
            }
        }
    }

    /**
     * AHP 计算结果
     */
    @Data
    @NoArgsConstructor
    @AllArgsConstructor
    public static class AhpResult {

        /**
         * 权重向量（主特征向量归一化），长度 = 阶数，合计为 1
         */
        private double[] weights;
        /**
         * 最大特征根 λ_max
         */
        private double lambdaMax;
        /**
         * 一致性指标 CI
         */
        private double ci;
        /**
         * 一致性比例 CR
         */
        private double cr;
        /**
         * 是否满足满意一致性（CR &lt; 0.1）
         */
        private boolean consistent;

    }

}
