package cn.iocoder.yudao.module.phm.framework.algorithm;

import cn.iocoder.yudao.module.phm.framework.algorithm.dto.AlgoHealthIndexReqDTO;
import cn.iocoder.yudao.module.phm.framework.algorithm.dto.AlgoHealthIndexRespDTO;
import cn.iocoder.yudao.module.phm.framework.algorithm.dto.AlgoRulReqDTO;
import cn.iocoder.yudao.module.phm.framework.algorithm.dto.AlgoRulRespDTO;
import cn.iocoder.yudao.module.phm.framework.algorithm.dto.AlgoTrainReqDTO;
import cn.iocoder.yudao.module.phm.framework.algorithm.dto.AlgoTrainStatusDTO;
import cn.iocoder.yudao.module.phm.framework.algorithm.dto.AlgoWeibullReqDTO;
import cn.iocoder.yudao.module.phm.framework.algorithm.dto.AlgoWeibullRespDTO;
import org.springframework.boot.autoconfigure.condition.ConditionalOnProperty;
import org.springframework.stereotype.Service;

import static cn.iocoder.yudao.framework.common.exception.util.ServiceExceptionUtil.exception;
import static cn.iocoder.yudao.module.phm.enums.ErrorCodeConstants.ALGORITHM_SERVICE_ERROR;

/**
 * PHM 算法服务客户端 —— 关闭态兜底实现
 *
 * <p>当 {@code phm.algorithm.enabled} 为 {@code false} 或未配置时注册本 Bean：
 * {@link #isEnabled()} 恒为 {@code false}，且<b>绝不发起任何网络请求</b>；
 * 其余方法被调用说明调用方没有先判断 {@code isEnabled()}，直接抛业务异常以便定位。
 *
 * <p>健康评分在关闭态自动降级为 Java 内置算法（见 {@code HealthIndexServiceImpl}）。
 *
 * @author PHM
 */
@Service
@ConditionalOnProperty(prefix = "phm.algorithm", name = "enabled", havingValue = "false", matchIfMissing = true)
public class DisabledPhmAlgorithmClient implements PhmAlgorithmClient {

    @Override
    public boolean isEnabled() {
        return false;
    }

    @Override
    public AlgoHealthIndexRespDTO calculateHealthIndex(AlgoHealthIndexReqDTO req) {
        throw exception(ALGORITHM_SERVICE_ERROR, "算法服务未启用（phm.algorithm.enabled=false）");
    }

    @Override
    public AlgoRulRespDTO predictRul(AlgoRulReqDTO req) {
        throw exception(ALGORITHM_SERVICE_ERROR, "算法服务未启用（phm.algorithm.enabled=false）");
    }

    @Override
    public String trainModel(AlgoTrainReqDTO req) {
        throw exception(ALGORITHM_SERVICE_ERROR, "算法服务未启用（phm.algorithm.enabled=false）");
    }

    @Override
    public AlgoTrainStatusDTO getTrainStatus(String taskId) {
        throw exception(ALGORITHM_SERVICE_ERROR, "算法服务未启用（phm.algorithm.enabled=false）");
    }

    @Override
    public AlgoWeibullRespDTO weibull(AlgoWeibullReqDTO req) {
        throw exception(ALGORITHM_SERVICE_ERROR, "算法服务未启用（phm.algorithm.enabled=false）");
    }

}
