package cn.iocoder.yudao.module.phm.service.health.calculator;

import org.junit.jupiter.api.Test;

import static org.junit.jupiter.api.Assertions.assertEquals;

/**
 * {@link FuzzyEvaluator} 单元测试（纯 JUnit 5）
 *
 * <p>梯形隶属度参数（等级顺序：优 / 良 / 中 / 差 / 故障）：
 * <pre>
 * 优   (85, 90 , 100, 101)
 * 良   (70, 76 , 86 , 93)
 * 中   (52, 60 , 70 , 78)
 * 差   (30, 40 , 52 , 62)
 * 故障 (-1, 0  , 30 , 42)
 * </pre>
 *
 * @author PHM
 */
class FuzzyEvaluatorTest {

    private final FuzzyEvaluator evaluator = new FuzzyEvaluator();

    /**
     * 单指标隶属度手算（x = 88）：
     * <pre>
     * 优：(88-85)/(90-85) = 0.6
     * 良：(93-88)/(93-86) = 5/7 ≈ 0.714286
     * 中 / 差 / 故障：0
     * </pre>
     */
    @Test
    void testMemberships_score88() {
        double[] memberships = evaluator.memberships(88d);

        assertEquals(5, memberships.length);
        assertEquals(0.6d, memberships[0], 1e-9);
        assertEquals(5d / 7, memberships[1], 1e-9);
        assertEquals(0d, memberships[2], 1e-9);
        assertEquals(0d, memberships[3], 1e-9);
        assertEquals(0d, memberships[4], 1e-9);
    }

    /**
     * 梯形隶属度函数的边界行为（左右肩）
     */
    @Test
    void testTrapezoid() {
        // 左肩外 / 上升段 / 平顶 / 右肩顶点（d 取 101 使 x = 100 落在平顶内）/ 右肩外
        assertEquals(0d, FuzzyEvaluator.trapezoid(84d, 85d, 90d, 100d, 101d), 1e-9);
        assertEquals(0.5d, FuzzyEvaluator.trapezoid(87.5d, 85d, 90d, 100d, 101d), 1e-9);
        assertEquals(1d, FuzzyEvaluator.trapezoid(95d, 85d, 90d, 100d, 101d), 1e-9);
        assertEquals(1d, FuzzyEvaluator.trapezoid(100d, 85d, 90d, 100d, 101d), 1e-9);
        assertEquals(0d, FuzzyEvaluator.trapezoid(101d, 85d, 90d, 100d, 101d), 1e-9);
        // 故障等级的左肩：x = 0 时隶属度为 1
        assertEquals(1d, FuzzyEvaluator.trapezoid(0d, -1d, 0d, 30d, 42d), 1e-9);
        // 与类内实际参数保持一致
        assertEquals(1d, FuzzyEvaluator.trapezoid(95d, FuzzyEvaluator.TRAPEZOIDS[0][0], FuzzyEvaluator.TRAPEZOIDS[0][1],
                FuzzyEvaluator.TRAPEZOIDS[0][2], FuzzyEvaluator.TRAPEZOIDS[0][3]), 1e-9);
    }

    /**
     * 最大隶属度定级结果与 {@code HealthLevelEnum} 的分档一致
     * （90 / 75 / 60 / 40 为分界点）
     */
    @Test
    void testEvaluate_levels() {
        assertEquals(1, evaluator.evaluate(100d).getLevel());
        assertEquals(1, evaluator.evaluate(95d).getLevel());
        assertEquals(1, evaluator.evaluate(90d).getLevel());
        assertEquals(2, evaluator.evaluate(88d).getLevel());
        assertEquals(2, evaluator.evaluate(80d).getLevel());
        assertEquals(2, evaluator.evaluate(75d).getLevel());
        assertEquals(3, evaluator.evaluate(65d).getLevel());
        assertEquals(3, evaluator.evaluate(60d).getLevel());
        assertEquals(4, evaluator.evaluate(50d).getLevel());
        assertEquals(4, evaluator.evaluate(40d).getLevel());
        assertEquals(5, evaluator.evaluate(35d).getLevel());
        assertEquals(5, evaluator.evaluate(0d).getLevel());
    }

    /**
     * 单点满分：隶属度仅「优」为 1 → 清晰化得分 = 代表值 95
     */
    @Test
    void testEvaluate_defuzzifiedScore() {
        FuzzyEvaluator.FuzzyResult result = evaluator.evaluate(95d);

        assertEquals(1d, result.getMemberships()[0], 1e-9);
        assertEquals(0d, result.getMemberships()[1], 1e-9);
        assertEquals(95d, result.getDefuzzifiedScore(), 1e-9);
        assertEquals("优", result.getLevelName());
    }

    /**
     * 模糊综合评判（M(·,+) 算子）：五个维度全部 40 分 → 全部落在「差」→ 等级 4、清晰化 47
     */
    @Test
    void testEvaluate_multiFactor() {
        FuzzyEvaluator.FuzzyResult result = evaluator.evaluate(
                new double[]{40d, 40d, 40d, 40d, 40d}, new double[]{0.3d, 0.25d, 0.25d, 0.1d, 0.1d});

        assertEquals(4, result.getLevel());
        // 实现按注释做了归一化：raw(差)=1.0、raw(故障)=1/6 ⇒ 归一化后 差=6/7
        assertEquals(6d / 7d, result.getMemberships()[3], 1e-9);
        assertEquals((6d / 7d) * 47d + (1d / 7d) * 18d, result.getDefuzzifiedScore(), 1e-9);
    }

    /**
     * 模糊综合评判：全部 100 分 → 等级 1、清晰化 95；权重为空时等权
     */
    @Test
    void testEvaluate_multiFactorExcellent() {
        FuzzyEvaluator.FuzzyResult result = evaluator.evaluate(
                new double[]{100d, 100d, 100d, 100d, 100d}, null);

        assertEquals(1, result.getLevel());
        assertEquals(95d, result.getDefuzzifiedScore(), 1e-9);
    }

}
