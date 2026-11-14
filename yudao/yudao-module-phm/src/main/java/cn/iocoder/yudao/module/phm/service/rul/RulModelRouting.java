package cn.iocoder.yudao.module.phm.service.rul;

import lombok.AllArgsConstructor;
import lombok.Builder;
import lombok.Data;
import lombok.NoArgsConstructor;

/**
 * RUL 模型路由元数据：记录「请求的模型 / 实际执行的模型 / 来源 / 回退原因 / traceId」。
 *
 * <p>存在原因（外部评审 #4）：算法服务拒绝某个模型时，Java 会降级到内置模型；
 * 若不显式标记，响应会把内置预测**伪装**成调用方请求模型的结果。本类保证调用方
 * 能区分 {@link #SOURCE_ALGORITHM}、{@link #SOURCE_BUILT_IN}、{@link #SOURCE_INTERNAL_FALLBACK}。
 */
@Data
@Builder
@NoArgsConstructor
@AllArgsConstructor
public class RulModelRouting {

    /** 实际由算法服务（Python）执行 */
    public static final String SOURCE_ALGORITHM = "ALGORITHM_SERVICE";
    /** 请求本身就是内置模型（Java） */
    public static final String SOURCE_BUILT_IN = "BUILT_IN";
    /** 算法服务拒绝/失败后回退到内置模型（必须显式告知调用方） */
    public static final String SOURCE_INTERNAL_FALLBACK = "INTERNAL_FALLBACK";

    /** 调用方请求的模型（可能为 null：未指定） */
    private String requestedModel;
    /** 实际执行的模型 */
    private String actualModel;
    /** 来源：ALGORITHM_SERVICE / BUILT_IN / INTERNAL_FALLBACK */
    private String modelSource;
    /** 回退原因（仅 INTERNAL_FALLBACK 非空） */
    private String fallbackReason;
    /** 请求追踪 ID（与 WARN 日志一一对应） */
    private String traceId;

    public static RulModelRouting algorithmService(String requestedModel, String actualModel, String traceId) {
        return RulModelRouting.builder()
                .requestedModel(requestedModel).actualModel(actualModel)
                .modelSource(SOURCE_ALGORITHM).traceId(traceId).build();
    }

    public static RulModelRouting builtIn(String requestedModel, String actualModel, String traceId) {
        return RulModelRouting.builder()
                .requestedModel(requestedModel).actualModel(actualModel)
                .modelSource(SOURCE_BUILT_IN).traceId(traceId).build();
    }

    /**
     * 算法服务拒绝/失败后的内置回退。
     *
     * @param requestedModel 调用方请求的模型
     * @param actualModel    实际回退执行的模型
     * @param reason         回退原因（算法服务错误信息）
     * @param traceId        请求追踪 ID
     * @param builtInAvailable 内置模型是否可用；不可用时**显式抛错**，禁止静默
     * @return 带 INTERNAL_FALLBACK 标记的路由元数据
     */
    public static RulModelRouting internalFallback(String requestedModel, String actualModel,
                                                   String reason, String traceId,
                                                   boolean builtInAvailable) {
        if (!builtInAvailable) {
            throw new IllegalStateException("请求模型(" + requestedModel + ")不可用，且内置模型("
                    + actualModel + ")不存在，无法回退：" + reason);
        }
        return RulModelRouting.builder()
                .requestedModel(requestedModel).actualModel(actualModel)
                .modelSource(SOURCE_INTERNAL_FALLBACK)
                .fallbackReason(reason == null ? "算法服务不可用" : reason)
                .traceId(traceId).build();
    }

    public boolean isFallback() {
        return SOURCE_INTERNAL_FALLBACK.equals(modelSource);
    }
}
