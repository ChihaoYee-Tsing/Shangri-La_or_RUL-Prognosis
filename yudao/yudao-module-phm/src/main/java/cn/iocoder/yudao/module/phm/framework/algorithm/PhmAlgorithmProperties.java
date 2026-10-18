package cn.iocoder.yudao.module.phm.framework.algorithm;

import lombok.Data;
import org.springframework.boot.context.properties.ConfigurationProperties;
import org.springframework.stereotype.Component;

/**
 * PHM 算法服务（Python，{@code algo/phm/serve.py}）配置
 *
 * <p>对应 {@code application.yaml}：
 * <pre>
 * phm:
 *   algorithm:
 *     enabled: true
 *     base-url: http://127.0.0.1:9100
 *     connect-timeout: 2000
 *     read-timeout: 60000
 *     train-read-timeout: 600000
 * </pre>
 *
 * @author PHM
 */
@Component
@ConfigurationProperties(prefix = "phm.algorithm")
@Data
public class PhmAlgorithmProperties {

    /**
     * 是否启用 Python 算法服务；为 {@code false} 时使用 Java 内置轻量模型，不发起任何 HTTP 请求
     */
    private Boolean enabled = false;
    /**
     * 算法服务基础地址，如 {@code http://127.0.0.1:9100}
     */
    private String baseUrl = "http://127.0.0.1:9100";
    /**
     * 连接超时（毫秒）
     */
    private Integer connectTimeout = 2000;
    /**
     * 读超时（毫秒），用于健康评分 / RUL 预测 / 威布尔等在线计算
     */
    private Integer readTimeout = 60000;
    /**
     * 读超时（毫秒），仅用于模型训练这类长耗时调用
     */
    private Integer trainReadTimeout = 600000;

}
