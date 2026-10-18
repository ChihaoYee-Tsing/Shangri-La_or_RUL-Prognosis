package cn.iocoder.yudao.module.phm.framework.algorithm;

import cn.iocoder.yudao.module.phm.framework.algorithm.dto.AlgoHealthIndexReqDTO;
import cn.iocoder.yudao.module.phm.framework.algorithm.dto.AlgoHealthIndexRespDTO;
import cn.iocoder.yudao.module.phm.framework.algorithm.dto.AlgoRulReqDTO;
import cn.iocoder.yudao.module.phm.framework.algorithm.dto.AlgoRulRespDTO;
import cn.iocoder.yudao.module.phm.framework.algorithm.dto.AlgoTrainReqDTO;
import cn.iocoder.yudao.module.phm.framework.algorithm.dto.AlgoTrainStatusDTO;
import cn.iocoder.yudao.module.phm.framework.algorithm.dto.AlgoWeibullReqDTO;
import cn.iocoder.yudao.module.phm.framework.algorithm.dto.AlgoWeibullRespDTO;

/**
 * PHM 算法服务客户端（Python 算法服务内部契约，见 {@code docs/05-API契约.md} 第 7 节）
 *
 * <p><b>跨切片接口，方法签名由 J1 与 J2 共同锁定，禁止改名或改签名。</b>
 *
 * <p>调用约定：
 * <ul>
 *     <li>算法服务默认监听 {@code 127.0.0.1:9100}，仅内网调用，无鉴权；</li>
 *     <li>{@link #isEnabled()} 为 {@code false} 时表示使用 Java 内置轻量算法，调用方应先判断，
 *     或直接依赖实现类在关闭状态下不发起任何请求；</li>
 *     <li>算法服务异常（连接失败 / 超时 / 非 2xx / 报文解析失败）统一抛出
 *     {@code ErrorCodeConstants.ALGORITHM_SERVICE_ERROR}。</li>
 * </ul>
 *
 * @author PHM
 */
public interface PhmAlgorithmClient {

    /**
     * 算法服务是否启用（{@code phm.algorithm.enabled}）
     *
     * @return true 表示可调用 Python 算法服务
     */
    boolean isEnabled();

    /**
     * 调用算法服务计算健康指数
     *
     * @param req 健康指数计算入参（特征 + 退化序列 + 规则）
     * @return 健康指数计算结果
     */
    AlgoHealthIndexRespDTO calculateHealthIndex(AlgoHealthIndexReqDTO req);

    /**
     * 调用算法服务预测剩余寿命（RUL）
     *
     * @param req RUL 预测入参（退化序列 + 阈值 + 模型 + 置信度）
     * @return RUL 预测结果
     */
    AlgoRulRespDTO predictRul(AlgoRulReqDTO req);

    /**
     * 提交异步模型训练任务
     *
     * @param req 训练入参（模型编码 / 算法类型 / 数据集 / 超参数）
     * @return 算法服务生成的任务编号 taskId
     */
    String trainModel(AlgoTrainReqDTO req);

    /**
     * 查询异步训练任务状态
     *
     * @param taskId 任务编号
     * @return 训练状态（status / progress / metrics / log）
     */
    AlgoTrainStatusDTO getTrainStatus(String taskId);

    /**
     * 调用算法服务做威布尔可靠性分析（低频事件数据：MTBF / B10 / B50）
     *
     * @param req 威布尔分析入参（失效间隔 + 截尾数据）
     * @return 威布尔分析结果
     */
    AlgoWeibullRespDTO weibull(AlgoWeibullReqDTO req);

}
