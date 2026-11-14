package cn.iocoder.yudao.module.phm.service.health.calculator;

import org.springframework.stereotype.Component;

/**
 * 熵权法权重计算器（客观赋权）
 *
 * <h2>公式</h2>
 * <p>设决策矩阵 {@code X = (x_ij)_{n×m}}，n 为样本数（评估窗口的子窗口数），m 为指标（维度）数：
 * <ol>
 *     <li>极差标准化（消除量纲）：{@code x'_ij = (x_ij - min_i x_ij) / (max_i x_ij - min_i x_ij)}</li>
 *     <li>比重：{@code p_ij = x'_ij / Σ_i x'_ij}</li>
 *     <li>信息熵：{@code e_j = -k · Σ_i p_ij · ln(p_ij)}，其中 {@code k = 1 / ln(n)}；
 *     约定 {@code p_ij = 0} 时 {@code p_ij·ln(p_ij) = 0}</li>
 *     <li>差异系数：{@code d_j = 1 - e_j}</li>
 *     <li>熵权：{@code w_j = d_j / Σ_j d_j}</li>
 * </ol>
 *
 * <p>退化处理：{@code n < 2}（无法计算离散度）或某指标为常量（{@code Σ_i x'_ij = 0} → {@code e_j = 1} →
 * {@code d_j = 0}）时，该指标权重为 0；若全部指标差异系数为 0，则退化为等权 {@code w_j = 1/m}。
 *
 * <h2>论文依据</h2>
 * <p>Shannon C. E. <i>A Mathematical Theory of Communication</i>. Bell System Technical Journal, 1948；
 * 中文组合赋权文献（熵权法客观赋权），见 {@code docs/06-代码规范与包结构.md} 第 5 节。
 *
 * @author PHM
 */
@Component
public class EntropyWeightCalculator {

    /**
     * 数值下限，避免除零与 ln(0)
     */
    private static final double EPS = 1e-12;

    /**
     * 计算熵权
     *
     * @param matrix 决策矩阵，行 = 样本，列 = 指标；要求 n ≥ 1、m ≥ 1 且各行列数一致
     * @return 权重数组，长度 = 指标数，合计为 1
     */
    public double[] calculate(double[][] matrix) {
        validate(matrix);
        int n = matrix.length;
        int m = matrix[0].length;
        // n < 2 时无法度量离散度，退化为等权
        if (n < 2) {
            return equalWeights(m);
        }
        double[][] normalized = minMaxNormalize(matrix);
        double k = 1d / Math.log(n);
        double[] diff = new double[m];
        for (int j = 0; j < m; j++) {
            double sum = 0d;
            for (int i = 0; i < n; i++) {
                sum += normalized[i][j];
            }
            // 常量指标：极差标准化后全为 0 → 信息熵最大 → 差异系数 0 → 权重 0
            if (sum <= EPS) {
                diff[j] = 0d;
                continue;
            }
            double entropy = 0d;
            for (int i = 0; i < n; i++) {
                double p = normalized[i][j] / sum;
                if (p > EPS) {
                    entropy -= k * p * Math.log(p);
                }
            }
            diff[j] = 1d - entropy;
        }
        double total = 0d;
        for (double d : diff) {
            total += d;
        }
        if (total <= EPS) {
            return equalWeights(m);
        }
        double[] weights = new double[m];
        for (int j = 0; j < m; j++) {
            weights[j] = diff[j] / total;
        }
        return weights;
    }

    /**
     * 极差标准化：列方向缩放到 [0,1]；列最大值等于最小值时该列全为 0
     *
     * @param matrix 原始矩阵
     * @return 标准化矩阵
     */
    private static double[][] minMaxNormalize(double[][] matrix) {
        int n = matrix.length;
        int m = matrix[0].length;
        double[][] result = new double[n][m];
        for (int j = 0; j < m; j++) {
            double min = Double.MAX_VALUE;
            double max = -Double.MAX_VALUE;
            for (int i = 0; i < n; i++) {
                min = Math.min(min, matrix[i][j]);
                max = Math.max(max, matrix[i][j]);
            }
            double range = max - min;
            for (int i = 0; i < n; i++) {
                result[i][j] = range <= EPS ? 0d : (matrix[i][j] - min) / range;
            }
        }
        return result;
    }

    /**
     * 等权退化
     */
    private static double[] equalWeights(int m) {
        double[] weights = new double[m];
        for (int j = 0; j < m; j++) {
            weights[j] = 1d / m;
        }
        return weights;
    }

    /**
     * 校验矩阵形状
     */
    private static void validate(double[][] matrix) {
        if (matrix == null || matrix.length == 0 || matrix[0] == null || matrix[0].length == 0) {
            throw new IllegalArgumentException("决策矩阵不能为空");
        }
        int m = matrix[0].length;
        for (double[] row : matrix) {
            if (row == null || row.length != m) {
                throw new IllegalArgumentException("决策矩阵各行列数必须一致");
            }
        }
    }

}
