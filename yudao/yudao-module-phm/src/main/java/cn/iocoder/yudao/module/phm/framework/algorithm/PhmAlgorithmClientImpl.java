package cn.iocoder.yudao.module.phm.framework.algorithm;

import cn.iocoder.yudao.module.phm.framework.algorithm.dto.AlgoHealthIndexReqDTO;
import cn.iocoder.yudao.module.phm.framework.algorithm.dto.AlgoHealthIndexRespDTO;
import cn.iocoder.yudao.module.phm.framework.algorithm.dto.AlgoRulReqDTO;
import cn.iocoder.yudao.module.phm.framework.algorithm.dto.AlgoRulRespDTO;
import cn.iocoder.yudao.module.phm.framework.algorithm.dto.AlgoTrainReqDTO;
import cn.iocoder.yudao.module.phm.framework.algorithm.dto.AlgoTrainStatusDTO;
import cn.iocoder.yudao.module.phm.framework.algorithm.dto.AlgoWeibullReqDTO;
import cn.iocoder.yudao.module.phm.framework.algorithm.dto.AlgoWeibullRespDTO;
import com.fasterxml.jackson.databind.JsonNode;
import lombok.extern.slf4j.Slf4j;
import org.springframework.boot.autoconfigure.condition.ConditionalOnProperty;
import org.springframework.http.MediaType;
import org.springframework.http.client.BufferingClientHttpRequestFactory;
import org.springframework.http.client.SimpleClientHttpRequestFactory;
import org.springframework.stereotype.Service;
import org.springframework.web.client.RestClient;

import jakarta.annotation.Resource;

import static cn.iocoder.yudao.framework.common.exception.util.ServiceExceptionUtil.exception;
import static cn.iocoder.yudao.module.phm.enums.ErrorCodeConstants.ALGORITHM_SERVICE_ERROR;

/**
 * PHM 算法服务客户端实现（HTTP，Spring 6.1 {@link RestClient}）
 *
 * <p>仅在 {@code phm.algorithm.enabled=true} 时注册为 Bean；关闭时由
 * {@link DisabledPhmAlgorithmClient} 兜底，保证 {@code enabled=false} 不发任何请求。
 *
 * <p>超时策略：普通在线计算使用 {@code read-timeout}（默认 60s），
 * 模型训练使用 {@code train-read-timeout}（默认 600s）。
 *
 * @author PHM
 */
@Service
@ConditionalOnProperty(prefix = "phm.algorithm", name = "enabled", havingValue = "true")
@Slf4j
public class PhmAlgorithmClientImpl implements PhmAlgorithmClient {

    /**
     * 健康指数计算
     */
    private static final String PATH_HEALTH_INDEX = "/api/v1/health-index/calculate";
    /**
     * RUL 预测
     */
    private static final String PATH_RUL_PREDICT = "/api/v1/rul/predict";
    /**
     * 模型训练
     */
    private static final String PATH_MODEL_TRAIN = "/api/v1/model/train";
    /**
     * 训练状态查询
     */
    private static final String PATH_MODEL_TRAIN_STATUS = "/api/v1/model/train-status?taskId={taskId}";
    /**
     * 威布尔可靠性分析
     */
    private static final String PATH_WEIBULL = "/api/v1/reliability/weibull";

    @Resource
    private PhmAlgorithmProperties properties;

    @Override
    public boolean isEnabled() {
        return Boolean.TRUE.equals(properties.getEnabled());
    }

    @Override
    public AlgoHealthIndexRespDTO calculateHealthIndex(AlgoHealthIndexReqDTO req) {
        return doPost(PATH_HEALTH_INDEX, req, AlgoHealthIndexRespDTO.class, readTimeout());
    }

    @Override
    public AlgoRulRespDTO predictRul(AlgoRulReqDTO req) {
        return doPost(PATH_RUL_PREDICT, req, AlgoRulRespDTO.class, readTimeout());
    }

    @Override
    public String trainModel(AlgoTrainReqDTO req) {
        JsonNode node = doPost(PATH_MODEL_TRAIN, req, JsonNode.class, trainReadTimeout());
        if (node == null) {
            throw exception(ALGORITHM_SERVICE_ERROR, "训练接口未返回内容");
        }
        // 兼容算法服务直接返回 {taskId} 或统一包装体 {code,data:{taskId}} 两种形式
        JsonNode taskIdNode = node.get("taskId");
        if (taskIdNode == null && node.get("data") != null) {
            taskIdNode = node.get("data").get("taskId");
        }
        if (taskIdNode == null || taskIdNode.isNull()) {
            throw exception(ALGORITHM_SERVICE_ERROR, "训练接口未返回 taskId");
        }
        return taskIdNode.asText();
    }

    @Override
    public AlgoTrainStatusDTO getTrainStatus(String taskId) {
        try {
            return buildClient(readTimeout()).get()
                    .uri(PATH_MODEL_TRAIN_STATUS, taskId)
                    .retrieve()
                    .body(AlgoTrainStatusDTO.class);
        } catch (Exception ex) {
            log.error("[getTrainStatus][调用算法服务失败 taskId({})]", taskId, ex);
            throw exception(ALGORITHM_SERVICE_ERROR, ex.getMessage());
        }
    }

    @Override
    public AlgoWeibullRespDTO weibull(AlgoWeibullReqDTO req) {
        return doPost(PATH_WEIBULL, req, AlgoWeibullRespDTO.class, readTimeout());
    }

    // ==================== 私有方法 ====================

    /**
     * POST 调用算法服务并解析响应体
     *
     * @param path        请求路径
     * @param req         请求体
     * @param respType    响应体类型
     * @param readTimeout 读超时（毫秒）
     * @param <T>         响应体泛型
     * @return 响应体；算法服务异常时抛出 {@code ALGORITHM_SERVICE_ERROR}
     */
    private <T> T doPost(String path, Object req, Class<T> respType, int readTimeout) {
        try {
            return buildClient(readTimeout).post()
                    .uri(path)
                    .contentType(MediaType.APPLICATION_JSON)
                    .accept(MediaType.APPLICATION_JSON)
                    .body(req)
                    .retrieve()
                    .body(respType);
        } catch (Exception ex) {
            log.error("[doPost][调用算法服务失败 path({})]", path, ex);
            throw exception(ALGORITHM_SERVICE_ERROR, ex.getMessage());
        }
    }

    /**
     * 构建 RestClient（每次构建以支持不同的读超时）
     *
     * @param readTimeout 读超时（毫秒）
     * @return RestClient
     */
    private RestClient buildClient(int readTimeout) {
        SimpleClientHttpRequestFactory factory = new SimpleClientHttpRequestFactory();
        factory.setConnectTimeout(timeout(properties.getConnectTimeout(), 2000));
        factory.setReadTimeout(timeout(readTimeout, 60000));
        // Python 标准库 http.server 不解析 chunked body；必须缓冲后带 Content-Length 发送，
        // 否则 Java 发出的 JSON 在 Python 侧会变成空 body（表现为 deviceId=0）。
        return RestClient.builder()
                .baseUrl(trimBaseUrl(properties.getBaseUrl()))
                .requestFactory(new BufferingClientHttpRequestFactory(factory))
                .build();
    }

    private int readTimeout() {
        return timeout(properties.getReadTimeout(), 60000);
    }

    private int trainReadTimeout() {
        return timeout(properties.getTrainReadTimeout(), 600000);
    }

    private static int timeout(Integer value, int defaultValue) {
        return value == null || value <= 0 ? defaultValue : value;
    }

    /**
     * 去掉 baseUrl 末尾的 “/”，避免拼接出 {@code //api/v1/...}
     */
    private static String trimBaseUrl(String baseUrl) {
        if (baseUrl == null || baseUrl.isEmpty()) {
            return "http://127.0.0.1:9100";
        }
        return baseUrl.endsWith("/") ? baseUrl.substring(0, baseUrl.length() - 1) : baseUrl;
    }

}
