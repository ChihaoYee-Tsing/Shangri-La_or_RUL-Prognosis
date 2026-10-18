package cn.iocoder.yudao.module.phm.service.health.calculator;

import cn.iocoder.yudao.module.phm.enums.HiMethodEnum;
import org.junit.jupiter.api.Test;

import java.lang.reflect.Field;

import static org.junit.jupiter.api.Assertions.assertArrayEquals;
import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertNull;
import static org.junit.jupiter.api.Assertions.assertThrows;

/**
 * {@link CombinedWeightCalculator} 单元测试（纯 JUnit 5，用反射注入熵权计算器，不启动 Spring 容器）
 *
 * <p>组合公式 {@code w_i = α·w_i^AHP + (1-α)·w_i^entropy}，
 * {@code α = 0.5·(1 - min(CR, 0.2)/0.2)}（未提供判断矩阵时 α = 0.5）。
 *
 * @author PHM
 */
class CombinedWeightCalculatorTest {

    /**
     * 决策矩阵，熵权 = [0.5694, 0.4306]
     */
    private static final double[][] MATRIX = new double[][]{
            {1d, 1d},
            {2d, 3d},
            {4d, 3d}};

    /**
     * 主观（AHP）权重
     */
    private static final double[] AHP_WEIGHTS = new double[]{0.5d, 0.5d};

    /**
     * 无判断矩阵（CR 为空）→ α = 0.5：
     * w = 0.5×[0.5, 0.5] + 0.5×[0.5694, 0.4306] = [0.5347, 0.4653]
     */
    @Test
    void testCombine_defaultAlpha() {
        CombinedWeightCalculator.WeightResult result = newCalculator().combine(MATRIX, AHP_WEIGHTS, null);

        assertNull(result.getCr());
        assertEquals(CombinedWeightCalculator.DEFAULT_ALPHA, result.getAlpha().doubleValue(), 1e-9);
        assertEquals(0.5347d, result.getWeights()[0], 1e-3);
        assertEquals(0.4653d, result.getWeights()[1], 1e-3);
        assertEquals(0.5694d, result.getEntropyWeights()[0], 1e-3);
        assertEquals(0.5d, result.getAhpWeights()[0], 1e-9);
    }

    /**
     * CR = 0.1 → α = 0.25：w = 0.25×AHP + 0.75×熵权 → [0.5521, 0.4479]
     */
    @Test
    void testCombine_alphaByCr() {
        CombinedWeightCalculator.WeightResult result = newCalculator().combine(MATRIX, AHP_WEIGHTS, 0.1d);

        assertEquals(0.25d, result.getAlpha().doubleValue(), 1e-9);
        assertEquals(0.1d, result.getCr().doubleValue(), 1e-9);
        assertEquals(0.5521d, result.getWeights()[0], 1e-3);
        assertEquals(0.4479d, result.getWeights()[1], 1e-3);
    }

    /**
     * CR ≥ 0.2 → α = 0，完全采用客观熵权
     */
    @Test
    void testCombine_crOverLimit_pureEntropy() {
        CombinedWeightCalculator.WeightResult result = newCalculator().combine(MATRIX, AHP_WEIGHTS, 0.5d);

        assertEquals(0d, result.getAlpha().doubleValue(), 1e-9);
        assertEquals(0.5694d, result.getWeights()[0], 1e-3);
        assertEquals(0.4306d, result.getWeights()[1], 1e-3);
    }

    /**
     * 无样本矩阵 → 熵权退化为等权 → w = [0.5, 0.5]
     */
    @Test
    void testCombine_noSamples_degeneratesToEqualWeights() {
        CombinedWeightCalculator.WeightResult result = newCalculator().combine(null, AHP_WEIGHTS, null);

        assertArrayEquals(new double[]{0.5d, 0.5d}, result.getWeights(), 1e-9);
    }

    /**
     * 自适应系数 {@code α = 0.5·(1 - min(CR, 0.2)/0.2)}
     */
    @Test
    void testResolveAlpha() {
        assertEquals(0.5d, CombinedWeightCalculator.resolveAlpha(null), 1e-9);
        assertEquals(0.5d, CombinedWeightCalculator.resolveAlpha(0d), 1e-9);
        assertEquals(0.5d, CombinedWeightCalculator.resolveAlpha(-1d), 1e-9);
        assertEquals(0.25d, CombinedWeightCalculator.resolveAlpha(0.1d), 1e-9);
        assertEquals(0.125d, CombinedWeightCalculator.resolveAlpha(0.15d), 1e-9);
        assertEquals(0d, CombinedWeightCalculator.resolveAlpha(0.2d), 1e-9);
        assertEquals(0d, CombinedWeightCalculator.resolveAlpha(1d), 1e-9);
    }

    /**
     * 加权求和 {@code HI = Σ w_i·s_i}
     */
    @Test
    void testWeightedSum() {
        assertEquals(50d, CombinedWeightCalculator.weightedSum(new double[]{100d, 0d}, new double[]{0.5d, 0.5d}), 1e-9);
        assertEquals(100d, CombinedWeightCalculator.weightedSum(new double[]{100d, 100d}, new double[]{0.3d, 0.7d}), 1e-9);
        // 权重为空 → 等权
        assertEquals(0d, CombinedWeightCalculator.weightedSum(new double[]{0d, 0d}, null), 1e-9);
        assertThrows(IllegalArgumentException.class,
                () -> CombinedWeightCalculator.weightedSum(null, new double[]{1d}));
    }

    /**
     * 默认权重：5 个维度取 06 文档默认值，其它维度数等权
     */
    @Test
    void testDefaultWeights() {
        assertArrayEquals(new double[]{0.30d, 0.25d, 0.25d, 0.10d, 0.10d},
                CombinedWeightCalculator.defaultWeights(5), 1e-9);
        assertArrayEquals(new double[]{1d / 3, 1d / 3, 1d / 3}, CombinedWeightCalculator.defaultWeights(3), 1e-9);
    }

    /**
     * {@link HiCalculator} 契约：方法标识与融合结果
     * <pre>
     * hiScore = 0.5347×90 + 0.4653×80 = 85.3472
     * </pre>
     */
    @Test
    void testCalculate_hiInput() {
        CombinedWeightCalculator calculator = newCalculator();
        assertEquals(HiMethodEnum.COMBINED_WEIGHT, calculator.getMethod());

        HiCalculator.HiResult result = calculator.calculate(HiCalculator.HiInput.builder()
                .dimensionScores(new double[]{90d, 80d})
                .indicatorMatrix(MATRIX)
                .ahpWeights(AHP_WEIGHTS)
                .build());

        assertEquals(HiMethodEnum.COMBINED_WEIGHT, result.getMethod());
        assertEquals(85.3472d, result.getHiScore(), 1e-2);
        assertEquals(0.5347d, result.getWeights()[0], 1e-3);
        assertEquals(0.5d, result.getAlpha().doubleValue(), 1e-9);
    }

    /**
     * 反射注入熵权计算器（本类为纯计算器，单测不启动 Spring 容器）
     */
    private static CombinedWeightCalculator newCalculator() {
        CombinedWeightCalculator calculator = new CombinedWeightCalculator();
        try {
            Field field = CombinedWeightCalculator.class.getDeclaredField("entropyWeightCalculator");
            field.setAccessible(true);
            field.set(calculator, new EntropyWeightCalculator());
        } catch (ReflectiveOperationException ex) {
            throw new IllegalStateException("注入 EntropyWeightCalculator 失败", ex);
        }
        return calculator;
    }

}
