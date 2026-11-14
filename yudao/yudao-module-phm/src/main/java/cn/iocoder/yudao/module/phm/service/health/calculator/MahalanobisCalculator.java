package cn.iocoder.yudao.module.phm.service.health.calculator;

import cn.iocoder.yudao.module.phm.enums.HiMethodEnum;
import lombok.AllArgsConstructor;
import lombok.Data;
import lombok.NoArgsConstructor;
import org.springframework.stereotype.Component;

/**
 * 马氏距离健康度计算器（多指标异常检测）
 *
 * <h2>公式</h2>
 * <ol>
 *     <li>样本均值：{@code μ = (1/n) · Σ_i x_i}</li>
 *     <li>样本协方差（收缩估计，避免小样本奇异）：
 *     {@code Σ = (1/(n-1)) · Σ_i (x_i - μ)(x_i - μ)^T + λ·I}，{@code λ = 1e-6}</li>
 *     <li>马氏距离平方：{@code D² = (x - μ)^T · Σ^(-1) · (x - μ)}</li>
 *     <li>健康度：{@code HI = 100 · exp(-D² / (2 · χ²_0.95(p)))}</li>
 *     <li>卡方 95% 分位近似（避免引入统计库）：{@code χ²_0.95(p) ≈ p + 2·√(2p)}
 *     —— 该近似来自 Wilson–Hilferty 变换的一阶展开，p ≥ 2 时相对误差 &lt; 5%，p = 2 时精确等于 6</li>
 * </ol>
 *
 * <p>{@code D² = 0}（当前样本等于历史均值）→ HI = 100；{@code D² = 2·χ²_0.95} → HI ≈ 36.8。
 *
 * <h2>论文依据</h2>
 * <p>Mahalanobis P. C. <i>On the generalized distance in statistics</i>. Proc. National Institute of
 * Sciences of India, 1936；多指标异常检测与收缩估计（Ledoit–Wolf shrinkage），
 * 见 {@code docs/06-代码规范与包结构.md} 第 5 节。
 *
 * @author PHM
 */
@Component
public class MahalanobisCalculator implements HiCalculator {

    /**
     * 收缩系数 λ（样本协方差 + λI）
     */
    public static final double SHRINKAGE_LAMBDA = 1e-6d;

    private static final double EPS = 1e-12d;

    @Override
    public HiMethodEnum getMethod() {
        return HiMethodEnum.MAHALANOBIS;
    }

    @Override
    public HiResult calculate(HiInput input) {
        double[][] matrix = input.getIndicatorMatrix();
        if (matrix == null || matrix.length == 0) {
            throw new IllegalArgumentException("马氏距离需要至少一个样本");
        }
        // 以最后一个子窗口（当前状态）作为待评估样本，其余样本构成参考总体
        double[] sample = matrix[matrix.length - 1];
        MahalanobisResult result = evaluate(matrix, sample);
        double[] weights = input.getAhpWeights() != null
                ? input.getAhpWeights() : CombinedWeightCalculator.defaultWeights(sample.length);
        return HiResult.builder()
                .hiScore(result.getHiScore())
                .weights(weights)
                .alpha(input.getAhpCr() == null ? null : CombinedWeightCalculator.resolveAlpha(input.getAhpCr()))
                .cr(input.getAhpCr())
                .method(HiMethodEnum.MAHALANOBIS)
                .detail(String.format("马氏距离 D²=%.4f, 自由度 p=%d, χ²近似=%.4f",
                        result.getD2(), result.getP(), chi2Threshold95(result.getP())))
                .build();
    }

    /**
     * 评估一个样本相对参考总体的马氏距离与健康度
     *
     * @param matrix 参考样本矩阵（行 = 样本，列 = 指标）
     * @param sample 待评估样本
     * @return 马氏距离与健康度
     */
    public MahalanobisResult evaluate(double[][] matrix, double[] sample) {
        validate(matrix, sample);
        int p = matrix[0].length;
        double[] mean = mean(matrix);
        double[][] covariance = covariance(matrix, mean);
        double[][] inverse = inverse(covariance);
        double d2 = distanceSquare(sample, mean, inverse);
        double hiScore = healthIndex(d2, p);
        return new MahalanobisResult(d2, hiScore, p, matrix.length);
    }

    /**
     * 样本均值 {@code μ = (1/n) Σ x_i}
     *
     * @param matrix 样本矩阵
     * @return 均值向量
     */
    public double[] mean(double[][] matrix) {
        int n = matrix.length;
        int p = matrix[0].length;
        double[] mean = new double[p];
        for (double[] row : matrix) {
            for (int j = 0; j < p; j++) {
                mean[j] += row[j];
            }
        }
        for (int j = 0; j < p; j++) {
            mean[j] = mean[j] / n;
        }
        return mean;
    }

    /**
     * 样本协方差 + λI 收缩
     *
     * <p>分母取 {@code n-1}；{@code n < 2} 时协方差为零矩阵，仅保留 λI 收缩项。
     *
     * @param matrix 样本矩阵
     * @param mean   均值向量
     * @return 协方差矩阵
     */
    public double[][] covariance(double[][] matrix, double[] mean) {
        int n = matrix.length;
        int p = matrix[0].length;
        double[][] covariance = new double[p][p];
        if (n > 1) {
            for (double[] row : matrix) {
                for (int i = 0; i < p; i++) {
                    for (int j = 0; j < p; j++) {
                        covariance[i][j] += (row[i] - mean[i]) * (row[j] - mean[j]);
                    }
                }
            }
            for (int i = 0; i < p; i++) {
                for (int j = 0; j < p; j++) {
                    covariance[i][j] = covariance[i][j] / (n - 1d);
                }
            }
        }
        for (int i = 0; i < p; i++) {
            covariance[i][i] += SHRINKAGE_LAMBDA;
        }
        return covariance;
    }

    /**
     * 高斯-约当消元求逆（带部分主元选取）
     *
     * @param matrix 方阵
     * @return 逆矩阵
     */
    public double[][] inverse(double[][] matrix) {
        int p = matrix.length;
        double[][] aug = new double[p][2 * p];
        for (int i = 0; i < p; i++) {
            for (int j = 0; j < p; j++) {
                aug[i][j] = matrix[i][j];
            }
            aug[i][p + i] = 1d;
        }
        for (int col = 0; col < p; col++) {
            // 部分主元
            int pivot = col;
            for (int row = col + 1; row < p; row++) {
                if (Math.abs(aug[row][col]) > Math.abs(aug[pivot][col])) {
                    pivot = row;
                }
            }
            if (Math.abs(aug[pivot][col]) <= EPS) {
                throw new IllegalArgumentException("协方差矩阵不可逆（存在完全共线的指标）");
            }
            double[] tmp = aug[col];
            aug[col] = aug[pivot];
            aug[pivot] = tmp;
            double divisor = aug[col][col];
            for (int j = 0; j < 2 * p; j++) {
                aug[col][j] = aug[col][j] / divisor;
            }
            for (int row = 0; row < p; row++) {
                if (row == col) {
                    continue;
                }
                double factor = aug[row][col];
                if (Math.abs(factor) <= EPS) {
                    continue;
                }
                for (int j = 0; j < 2 * p; j++) {
                    aug[row][j] = aug[row][j] - factor * aug[col][j];
                }
            }
        }
        double[][] inverse = new double[p][p];
        for (int i = 0; i < p; i++) {
            System.arraycopy(aug[i], p, inverse[i], 0, p);
        }
        return inverse;
    }

    /**
     * 马氏距离平方 {@code D² = (x-μ)^T Σ^(-1) (x-μ)}
     *
     * @param sample 待评估样本
     * @param mean   均值向量
     * @param inverse 协方差逆矩阵
     * @return 马氏距离平方，恒 ≥ 0
     */
    public double distanceSquare(double[] sample, double[] mean, double[][] inverse) {
        int p = sample.length;
        double[] diff = new double[p];
        for (int i = 0; i < p; i++) {
            diff[i] = sample[i] - mean[i];
        }
        double result = 0d;
        for (int i = 0; i < p; i++) {
            double temp = 0d;
            for (int j = 0; j < p; j++) {
                temp += inverse[i][j] * diff[j];
            }
            result += temp * diff[i];
        }
        return Math.max(0d, result);
    }

    /**
     * 卡方 95% 分位近似 {@code p + 2·√(2p)}
     *
     * @param p 自由度（指标数）
     * @return 近似卡方分位
     */
    public static double chi2Threshold95(int p) {
        return p + 2d * Math.sqrt(2d * p);
    }

    /**
     * 健康度 {@code HI = 100 · exp(-D² / (2 · χ²_0.95(p)))}
     *
     * @param d2 马氏距离平方
     * @param p  自由度
     * @return 健康度 0-100
     */
    public double healthIndex(double d2, int p) {
        double chi2 = chi2Threshold95(p);
        if (chi2 <= EPS) {
            return 100d;
        }
        return Math.max(0d, Math.min(100d, 100d * Math.exp(-d2 / (2d * chi2))));
    }

    private static void validate(double[][] matrix, double[] sample) {
        if (matrix == null || matrix.length == 0 || matrix[0] == null || matrix[0].length == 0) {
            throw new IllegalArgumentException("样本矩阵不能为空");
        }
        int p = matrix[0].length;
        for (double[] row : matrix) {
            if (row == null || row.length != p) {
                throw new IllegalArgumentException("样本矩阵各行列数必须一致");
            }
        }
        if (sample == null || sample.length != p) {
            throw new IllegalArgumentException("待评估样本维度与样本矩阵不一致");
        }
    }

    /**
     * 马氏距离评估结果
     */
    @Data
    @NoArgsConstructor
    @AllArgsConstructor
    public static class MahalanobisResult {

        /**
         * 马氏距离平方 D²
         */
        private double d2;
        /**
         * 健康度 0-100
         */
        private double hiScore;
        /**
         * 自由度（指标数）
         */
        private int p;
        /**
         * 参考样本数
         */
        private int sampleCount;

    }

}
