package cn.iocoder.yudao.module.phm.service.rul;

import cn.iocoder.yudao.framework.common.pojo.PageResult;
import cn.iocoder.yudao.module.phm.controller.admin.rul.vo.RulCurveVO;
import cn.iocoder.yudao.module.phm.controller.admin.rul.vo.RulPageReqVO;
import cn.iocoder.yudao.module.phm.controller.admin.rul.vo.RulPredictReqVO;
import cn.iocoder.yudao.module.phm.controller.admin.rul.vo.RulPredictionRespVO;
import cn.iocoder.yudao.module.phm.controller.admin.rul.vo.RulTrendVO;

import java.util.List;

/**
 * PHM 剩余寿命预测 Service 接口。
 *
 * <p>对应契约 §3：{@code /phm/rul/page}、{@code /phm/rul/latest}、{@code /phm/rul/trend}、
 * {@code /phm/rul/predict}、{@code /phm/rul/curve}。
 *
 * @author PHM
 */
public interface RulPredictionService {

    /**
     * 分页查询寿命预测记录
     *
     * @param reqVO 分页条件
     * @return 分页结果
     */
    PageResult<RulPredictionRespVO> getRulPage(RulPageReqVO reqVO);

    /**
     * 查询某设备最新一次寿命预测
     *
     * @param deviceId 设备ID
     * @return 预测结果，无记录返回 {@code null}
     */
    RulPredictionRespVO getLatestPrediction(Long deviceId);

    /**
     * 查询某设备最近 N 次寿命预测趋势
     *
     * @param deviceId 设备ID
     * @param limit    条数，默认 30
     * @return 趋势列表（按时间升序，便于前端直接画折线）
     */
    List<RulTrendVO> getRulTrend(Long deviceId, Integer limit);

    /**
     * 执行剩余寿命预测（核心入口：组装退化序列 → 路由模型 → 计算 RUL/预警/曲线/指标 → 落库）
     *
     * @param reqVO 预测请求
     * @return 预测结果
     */
    RulPredictionRespVO predict(RulPredictReqVO reqVO);

    /**
     * 查询退化曲线（历史轨迹 + 阈值 + 预测分布）。
     *
     * <p>优先返回最近一次预测落库的 {@code curve_json}；无缓存时实时计算但不落库。
     *
     * @param deviceId  设备ID
     * @param modelCode 模型编码，可为空
     * @return 曲线
     */
    RulCurveVO getRulCurve(Long deviceId, String modelCode);

    /**
     * 批量预测全部启用设备（供定时任务 {@code PhmRulPredictJob} 使用），单设备异常隔离。
     *
     * @return 成功预测的设备台数
     */
    int predictAllEnabledDevices();

}
