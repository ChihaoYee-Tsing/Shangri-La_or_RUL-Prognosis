package cn.iocoder.yudao.module.phm.dal.mysql;

import cn.iocoder.yudao.framework.mybatis.core.mapper.BaseMapperX;
import cn.iocoder.yudao.framework.mybatis.core.query.LambdaQueryWrapperX;
import cn.iocoder.yudao.module.phm.dal.dataobject.MeasurementDO;
import org.apache.ibatis.annotations.Mapper;

import java.time.LocalDateTime;
import java.util.List;

/**
 * PHM 时序测量数据 Mapper
 *
 * @author PHM
 */
@Mapper
public interface MeasurementMapper extends BaseMapperX<MeasurementDO> {

    /**
     * 按设备 + 指标 + 时间范围查询明细
     *
     * @param deviceId  设备ID
     * @param metricKey 指标键
     * @param startTime 起始时间（含）
     * @param endTime   截止时间（含）
     * @return 测量数据列表（按采样时间升序）
     */
    default List<MeasurementDO> selectListByDeviceIdAndMetricKeyAndTsBetween(Long deviceId, String metricKey,
                                                                            LocalDateTime startTime, LocalDateTime endTime) {
        return selectList(new LambdaQueryWrapperX<MeasurementDO>()
                .eq(MeasurementDO::getDeviceId, deviceId)
                .eqIfPresent(MeasurementDO::getMetricKey, metricKey)
                .ge(MeasurementDO::getTs, startTime)
                .le(MeasurementDO::getTs, endTime)
                .orderByAsc(MeasurementDO::getTs));
    }

    /**
     * 按设备 + 时间范围查询明细
     *
     * @param deviceId  设备ID
     * @param startTime 起始时间（含）
     * @param endTime   截止时间（含）
     * @return 测量数据列表（按采样时间升序）
     */
    default List<MeasurementDO> selectListByDeviceIdAndTsBetween(Long deviceId,
                                                                LocalDateTime startTime, LocalDateTime endTime) {
        return selectListByDeviceIdAndMetricKeyAndTsBetween(deviceId, null, startTime, endTime);
    }

}
