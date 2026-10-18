package cn.iocoder.yudao.module.phm.framework.algorithm.dto;

import lombok.AllArgsConstructor;
import lombok.Builder;
import lombok.Data;
import lombok.NoArgsConstructor;

import java.util.Map;

/**
 * 模型训练 —— 算法服务入参
 *
 * <p>字段名由跨切片契约锁定，禁止改名。
 *
 * @author PHM
 */
@Data
@Builder
@NoArgsConstructor
@AllArgsConstructor
public class AlgoTrainReqDTO {

    /**
     * 模型编码
     */
    private String modelCode;
    /**
     * 模型名称
     */
    private String modelName;
    /**
     * 算法类型：WIENER | WIENER_NONLINEAR | PF | CNN | LSTM | CNN_LSTM | TRANSFORMER | SIMILARITY | WEIBULL
     */
    private String algorithmType;
    /**
     * 数据集编码，如 C-MAPSS-FD001
     */
    private String datasetCode;
    /**
     * 超参数，如 {@code {"window":30,"epochs":80,"lr":0.001}}
     */
    private Map<String, Object> params;
    /**
     * 训练完成回调地址（可选，供算法服务主动回写结果）
     */
    private String callbackUrl;

}
