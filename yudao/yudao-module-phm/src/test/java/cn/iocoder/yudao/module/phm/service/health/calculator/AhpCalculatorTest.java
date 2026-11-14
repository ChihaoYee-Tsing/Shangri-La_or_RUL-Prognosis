package cn.iocoder.yudao.module.phm.service.health.calculator;

import org.junit.jupiter.api.Test;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.junit.jupiter.api.Assertions.assertTrue;

/**
 * {@link AhpCalculator} 单元测试（纯 JUnit 5）
 *
 * <p>算例取自 Saaty 1980 的经典 3 阶判断矩阵，特征向量与 CR 均可手算验证。
 *
 * @author PHM
 */
class AhpCalculatorTest {

    private final AhpCalculator calculator = new AhpCalculator();

    /**
     * Saaty 经典 3 阶正互反矩阵：
     * <pre>
     * A = [[1, 1/2, 1/5],
     *      [2, 1,   1/3],
     *      [5, 3,   1  ]]
     * 几何平均法权重 ≈ [0.12202, 0.22965, 0.64833]
     * λmax ≈ 3.00369 → CI = (3.00369-3)/2 = 0.001845 → CR = 0.001845/0.58 = 0.00318 &lt; 0.1
     * </pre>
     */
    @Test
    void testCalculate_saatyConsistentMatrix() {
        AhpCalculator.AhpResult result = calculator.calculate(new double[][]{
                {1d, 1d / 2, 1d / 5},
                {2d, 1d, 1d / 3},
                {5d, 3d, 1d}});

        assertEquals(3, result.getWeights().length);
        assertEquals(0.1220d, result.getWeights()[0], 1e-3);
        assertEquals(0.2297d, result.getWeights()[1], 1e-3);
        assertEquals(0.6483d, result.getWeights()[2], 1e-3);
        assertEquals(1.0d, result.getWeights()[0] + result.getWeights()[1] + result.getWeights()[2], 1e-9);
        assertEquals(3.0037d, result.getLambdaMax(), 1e-3);
        assertEquals(0.001845d, result.getCi(), 1e-4);
        assertTrue(result.getCr() < 0.1d);
        assertTrue(result.isConsistent());
    }

    /**
     * 严重不一致的循环矩阵（a12 = 1/9，a23 = 1/9，a31 = 1/9 形成 1/9 vs 9 的矛盾）：
     * <pre>
     * A = [[1, 1/9, 9],
     *      [9, 1, 1/9],
     *      [1/9, 9, 1]]
     * 三行行和均为 10.1111，故 (1/3,1/3,1/3) 为特征向量，λmax = 10.1111
     * CI = (10.1111-3)/2 = 3.5556 → CR = 3.5556/0.58 = 6.13 ≫ 0.1
     * </pre>
     */
    @Test
    void testCalculate_inconsistentMatrix() {
        AhpCalculator.AhpResult result = calculator.calculate(new double[][]{
                {1d, 1d / 9, 9d},
                {9d, 1d, 1d / 9},
                {1d / 9, 9d, 1d}});

        assertEquals(1d / 3, result.getWeights()[0], 1e-6);
        assertEquals(1d / 3, result.getWeights()[1], 1e-6);
        assertEquals(1d / 3, result.getWeights()[2], 1e-6);
        assertEquals(10.1111d, result.getLambdaMax(), 1e-3);
        assertTrue(result.getCr() > 0.1d);
        assertFalse(result.isConsistent());
    }

    /**
     * RI 表（1-10 阶）
     */
    @Test
    void testRiTable() {
        assertEquals(0.58d, AhpCalculator.RI[3], 1e-9);
        assertEquals(0.90d, AhpCalculator.RI[4], 1e-9);
        assertEquals(1.12d, AhpCalculator.RI[5], 1e-9);
        assertEquals(1.24d, AhpCalculator.RI[6], 1e-9);
        assertEquals(1.32d, AhpCalculator.RI[7], 1e-9);
        assertEquals(1.41d, AhpCalculator.RI[8], 1e-9);
        assertEquals(1.45d, AhpCalculator.RI[9], 1e-9);
        assertEquals(1.49d, AhpCalculator.RI[10], 1e-9);
    }

    /**
     * 非法判断矩阵
     */
    @Test
    void testCalculate_invalidMatrix() {
        assertThrows(IllegalArgumentException.class, () -> calculator.calculate(null));
        assertThrows(IllegalArgumentException.class, () -> calculator.calculate(new double[][]{}));
        // 非方阵（锯齿数组）
        assertThrows(IllegalArgumentException.class, () -> calculator.calculate(new double[][]{{1d, 2d}, {3d}}));
        // 含非正元素
        assertThrows(IllegalArgumentException.class, () -> calculator.calculate(new double[][]{{1d, -1d}, {1d, 1d}}));
    }

}
