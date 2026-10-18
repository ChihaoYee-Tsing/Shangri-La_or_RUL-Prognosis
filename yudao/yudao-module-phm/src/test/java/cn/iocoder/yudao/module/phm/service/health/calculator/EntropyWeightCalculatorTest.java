package cn.iocoder.yudao.module.phm.service.health.calculator;

import org.junit.jupiter.api.Test;

import static org.junit.jupiter.api.Assertions.assertArrayEquals;
import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertThrows;

/**
 * {@link EntropyWeightCalculator} 单元测试（纯 JUnit 5，不依赖 Spring 上下文）
 *
 * <p>算例均为可手算验证的小样例，公式 {@code e_j = -k·Σ p_ij ln p_ij}、
 * {@code k = 1/ln n}、{@code w_j = (1-e_j)/Σ(1-e_j)}。
 *
 * @author PHM
 */
class EntropyWeightCalculatorTest {

    private final EntropyWeightCalculator calculator = new EntropyWeightCalculator();

    /**
     * 三样本两指标算例：
     * <pre>
     * X = [[1, 1],
     *      [2, 3],
     *      [4, 3]]
     * 指标 1 极差标准化 → [0, 1/3, 1]，Σ = 4/3，p = [0, 0.25, 0.75]
     *   e_1 = -1/ln3 × [0.25·ln0.25 + 0.75·ln0.75] = 0.5118595 → d_1 = 0.4881405
     * 指标 2 极差标准化 → [0, 1, 1]，Σ = 2，p = [0, 0.5, 0.5]
     *   e_2 = -1/ln3 × ln0.5 = 0.6309298            → d_2 = 0.3690702
     * w = [0.5694, 0.4306]
     * </pre>
     */
    @Test
    void testCalculate_twoIndicators() {
        double[] weights = calculator.calculate(new double[][]{
                {1d, 1d},
                {2d, 3d},
                {4d, 3d}});

        assertEquals(2, weights.length);
        assertEquals(0.5694d, weights[0], 1e-3);
        assertEquals(0.4306d, weights[1], 1e-3);
        assertEquals(1.0d, weights[0] + weights[1], 1e-9);
    }

    /**
     * 常量指标的信息熵最大（e_j = 1）→ 差异系数 0 → 权重 0
     */
    @Test
    void testCalculate_constantIndicator() {
        double[] weights = calculator.calculate(new double[][]{
                {1d, 5d},
                {2d, 5d},
                {3d, 5d}});

        assertEquals(1.0d, weights[0], 1e-9);
        assertEquals(0.0d, weights[1], 1e-9);
    }

    /**
     * 全部指标均为常量 → 差异系数之和为 0 → 退化为等权
     */
    @Test
    void testCalculate_allConstant_degeneratesToEqualWeights() {
        double[] weights = calculator.calculate(new double[][]{
                {1d, 2d, 3d},
                {1d, 2d, 3d}});

        assertArrayEquals(new double[]{1d / 3, 1d / 3, 1d / 3}, weights, 1e-9);
    }

    /**
     * 样本数 n &lt; 2 无法度量离散度 → 退化为等权
     */
    @Test
    void testCalculate_singleSample_degeneratesToEqualWeights() {
        double[] weights = calculator.calculate(new double[][]{{1d, 1d, 2d, 3d}});

        assertArrayEquals(new double[]{0.25d, 0.25d, 0.25d, 0.25d}, weights, 1e-9);
    }

    /**
     * 非法输入校验
     */
    @Test
    void testCalculate_invalidMatrix() {
        assertThrows(IllegalArgumentException.class, () -> calculator.calculate(null));
        assertThrows(IllegalArgumentException.class, () -> calculator.calculate(new double[][]{}));
        assertThrows(IllegalArgumentException.class, () -> calculator.calculate(new double[][]{{1d, 2d}, {3d}}));
    }

}
