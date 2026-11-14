package cn.iocoder.yudao.module.phm.dal.mysql;

import cn.iocoder.yudao.framework.common.pojo.PageResult;
import cn.iocoder.yudao.framework.mybatis.core.mapper.BaseMapperX;
import cn.iocoder.yudao.framework.mybatis.core.query.LambdaQueryWrapperX;
import cn.iocoder.yudao.module.phm.controller.admin.rul.vo.RulPageReqVO;
import cn.iocoder.yudao.module.phm.dal.dataobject.RulPredictionDO;
import org.apache.ibatis.annotations.Mapper;

import java.time.LocalDateTime;
import java.util.List;

/**
 * PHM 剩余寿命预测结果 Mapper
 *
 * @author PHM
 */
@Mapper
public interface RulPredictionMapper extends BaseMapperX<RulPredictionDO> {

    /**
     * 分页查询寿命预测记录
     *
     * @param reqVO 分页查询条件
     * @return 分页结果
     */
    default PageResult<RulPredictionDO> selectPage(RulPageReqVO reqVO) {
        return selectPage(reqVO, new LambdaQueryWrapperX<RulPredictionDO>()
                .eqIfPresent(RulPredictionDO::getDeviceId, reqVO.getDeviceId())
                .eqIfPresent(RulPredictionDO::getModelCode, reqVO.getModelCode())
                .eqIfPresent(RulPredictionDO::getWarningLevel, reqVO.getWarningLevel())
                .betweenIfPresent(RulPredictionDO::getCalcTime, reqVO.getStartTime(), reqVO.getEndTime())
                .orderByDesc(RulPredictionDO::getCalcTime));
    }

    /**
     * 查询某设备的最新一条寿命预测
     *
     * @param deviceId 设备ID
     * @return 最新预测，无记录返回 {@code null}
     */
    default RulPredictionDO selectLatestByDeviceId(Long deviceId) {
        return selectOne(new LambdaQueryWrapperX<RulPredictionDO>()
                .eq(RulPredictionDO::getDeviceId, deviceId)
                .orderByDesc(RulPredictionDO::getCalcTime)
                .last("LIMIT 1"));
    }

    /**
     * 查询某设备最近 N 条寿命预测（按计算时间降序），用于趋势图
     *
     * @param deviceId 设备ID
     * @param limit    条数
     * @return 预测记录列表（降序）
     */
    default List<RulPredictionDO> selectRecentListByDeviceId(Long deviceId, Integer limit) {
        return selectList(new LambdaQueryWrapperX<RulPredictionDO>()
                .eq(RulPredictionDO::getDeviceId, deviceId)
                .orderByDesc(RulPredictionDO::getCalcTime)
                .last("LIMIT " + (limit == null || limit <= 0 ? 30 : limit)));
    }

    /**
     * 查询某设备在指定时间之后的全部预测（升序），用于回测精度评估
     *
     * @param deviceId 设备ID
     * @param begin    起始时间（含）
     * @return 预测记录列表（升序）
     */
    default List<RulPredictionDO> selectListByDeviceIdAfter(Long deviceId, LocalDateTime begin) {
        return selectList(new LambdaQueryWrapperX<RulPredictionDO>()
                .eq(RulPredictionDO::getDeviceId, deviceId)
                .geIfPresent(RulPredictionDO::getCalcTime, begin)
                .orderByAsc(RulPredictionDO::getCalcTime));
    }

}
