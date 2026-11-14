package cn.iocoder.yudao.module.phm.service.health.calculator;

import org.junit.jupiter.api.Test;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertThrows;

/**
 * {@link MahalanobisCalculator} 单元测试（纯 JUnit 5）
 *
 * <p>公式：{@code Σ = Σ_sample + λI}（λ = 1e-6）、{@code D² = (x-μ)ᵀΣ⁻¹(x-μ)}、
 * {@code HI = 100·exp(-D²/(2·χ²₀.₉₅(p)))}、{@code χ²₀.₉₅(p) ≈ p + 2√(2p)}。
 *
 * @author PHM
 */
class MahalanobisCalculatorTest {

    private final MahalanobisCalculator calculator = new MahalanobisCalculator();

    /**
     * 单点样本：均值等于样本本身 → D² = 0 → HI = 100
     */
    @Test
    void testEvaluate_singlePoint() {
        MahalanobisCalculator.MahalanobisResult result =
                calculator.evaluate(new double[][]{{2d, 3d}}, new double[]{2d, 3d});

        assertEquals(2, result.getP());
        assertEquals(1, result.getSampleCount());
        assertEquals(0d, result.getD2(), 1e-9);
        assertEquals(100d, result.getHiScore(), 1e-9);
    }

    /**
     * 四样本两指标（方差为 4/3、协方差为 0）：
     * <pre>
     * X = [[0,0],[2,0],[0,2],[2,2]]  →  μ = [1,1]，Σ = [[4/3,0],[0,4/3]] + λI
     * 待评估样本 x = [3,3] → diff = [2,2]
     * D² = 2²/(4/3) + 2²/(4/3) = 3 + 3 = 6
     * χ²₀.₉₅(2) = 2 + 2√4 = 6
     * HI = 100·exp(-6/(2·6)) = 100·exp(-0.5) = 60.6531
     * </pre>
     */
    @Test
    void testEvaluate_twoDimensions() {
        MahalanobisCalculator.MahalanobisResult result = calculator.evaluate(
                new double[][]{{0d, 0d}, {2d, 0d}, {0d, 2d}, {2d, 2d}},
                new double[]{3d, 3d});

        assertEquals(6d, result.getD2(), 1e-3);
        assertEquals(6d, MahalanobisCalculator.chi2Threshold95(2), 1e-9);
        assertEquals(60.6531d, result.getHiScore(), 1e-2);
    }

    /**
     * 卡方 95% 分位近似 {@code p + 2√(2p)}
     */
    @Test
    void testChi2Threshold95() {
        assertEquals(6d, MahalanobisCalculator.chi2Threshold95(2), 1e-9);
        assertEquals(11.3246d, MahalanobisCalculator.chi2Threshold95(5), 1e-3);
    }

    /**
     * 健康度映射：D² = 0 → 100；D² = 2·χ² → e⁻¹
     */
    @Test
    void testHealthIndex() {
        assertEquals(100d, calculator.healthIndex(0d, 3), 1e-9);
        assertEquals(100d / Math.E, calculator.healthIndex(2 * MahalanobisCalculator.chi2Threshold95(3), 3), 1e-6);
        assertEquals(0d, calculator.healthIndex(1e9, 3), 1e-9);
    }

    /**
     * 矩阵求逆：{@code [[4,1],[1,3]]⁻¹ = [[3,-1],[-1,4]] / 11}
     */
    @Test
    void testInverse() {
        double[][] inverse = calculator.inverse(new double[][]{{4d, 1d}, {1d, 3d}});

        assertEquals(3d / 11, inverse[0][0], 1e-9);
        assertEquals(-1d / 11, inverse[0][1], 1e-9);
        assertEquals(-1d / 11, inverse[1][0], 1e-9);
        assertEquals(4d / 11, inverse[1][1], 1e-9);
    }

    /**
     * 均值与收缩协方差：对角元 = 样本方差 + λ
     */
    @Test
    void testMeanAndCovariance() {
        double[][] matrix = new double[][]{{0d, 0d}, {2d, 0d}, {0d, 2d}, {2d, 2d}};
        double[] mean = calculator.mean(matrix);
        assertEquals(1d, mean[0], 1e-9);
        assertEquals(1d, mean[1], 1e-9);

        double[][] covariance = calculator.covariance(matrix, mean);
        assertEquals(4d / 3 + MahalanobisCalculator.SHRINKAGE_LAMBDA, covariance[0][0], 1e-12);
        assertEquals(0d, covariance[0][1], 1e-12);
    }

    @Test
    void testEvaluate_invalidInput() {
        assertThrows(IllegalArgumentException.class, () -> calculator.evaluate(null, new double[]{1d}));
        assertThrows(IllegalArgumentException.class, () -> calculator.evaluate(new double[][]{{1d, 2d}}, new double[]{1d}));
    }

}
