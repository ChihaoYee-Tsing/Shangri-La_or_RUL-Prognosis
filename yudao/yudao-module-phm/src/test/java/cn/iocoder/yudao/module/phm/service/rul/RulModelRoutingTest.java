package cn.iocoder.yudao.module.phm.service.rul;

import org.junit.jupiter.api.Test;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertNotEquals;
import static org.junit.jupiter.api.Assertions.assertNotNull;
import static org.junit.jupiter.api.Assertions.assertNull;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.junit.jupiter.api.Assertions.assertTrue;

/**
 * 评审 #4 回归测试：算法服务拒绝请求模型后，回退到内置模型时响应必须**显式标记**，
 * 不能把内置预测伪装成请求模型的结果。
 *
 * <p>说明：完整的 Spring 服务测试需要 MySQL/Redis（本仓库 CI 未提供），这里对
 * 「回退决策与元数据」这一纯逻辑层做断言；服务层调用该工厂生成元数据。
 */
public class RulModelRoutingTest {

    @Test
    public void testAlgorithmServiceRoutingMarksSource() {
        RulModelRouting routing = RulModelRouting.algorithmService("CNN", "CNN", "trace-1");
        assertEquals(RulModelRouting.SOURCE_ALGORITHM, routing.getModelSource());
        assertEquals("CNN", routing.getActualModel());
        assertNull(routing.getFallbackReason());
        assertTrue(!routing.isFallback());
    }

    @Test
    public void testBuiltInRoutingMarksSource() {
        RulModelRouting routing = RulModelRouting.builtIn("WIENER_NONLINEAR", "WIENER_NONLINEAR", "t2");
        assertEquals(RulModelRouting.SOURCE_BUILT_IN, routing.getModelSource());
        assertNull(routing.getFallbackReason());
    }

    /** 核心回归：Python 拒绝 CNN → 回退内置 Wiener，响应不得声称执行了 CNN。 */
    @Test
    public void testInternalFallbackDoesNotMasqueradeAsRequestedModel() {
        RulModelRouting routing = RulModelRouting.internalFallback(
                "CNN", "WIENER_NONLINEAR",
                "不支持的 degradationModel=CNN", "trace-abc", true);
        assertEquals(RulModelRouting.SOURCE_INTERNAL_FALLBACK, routing.getModelSource());
        assertEquals("CNN", routing.getRequestedModel());
        assertEquals("WIENER_NONLINEAR", routing.getActualModel());
        assertNotEquals(routing.getRequestedModel(), routing.getActualModel(),
                "回退后 actualModel 不得等于 requestedModel");
        assertNotNull(routing.getFallbackReason());
        assertTrue(routing.getFallbackReason().contains("CNN"));
        assertEquals("trace-abc", routing.getTraceId());
        assertTrue(routing.isFallback());
    }

    /** 内置模型也不可用时必须显式抛错，禁止静默。 */
    @Test
    public void testFallbackWithoutBuiltInModelThrows() {
        IllegalStateException ex = assertThrows(IllegalStateException.class,
                () -> RulModelRouting.internalFallback("CNN", "WIENER_NONLINEAR", "rejected", "t3", false));
        assertTrue(ex.getMessage().contains("无法回退"));
    }
}
