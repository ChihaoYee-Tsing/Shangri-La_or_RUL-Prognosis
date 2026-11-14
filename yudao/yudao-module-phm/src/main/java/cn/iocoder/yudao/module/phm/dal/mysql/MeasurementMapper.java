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

    default MeasurementDO selectLatestValid(Long deviceId, LocalDateTime asOf) {
        return selectOne(new LambdaQueryWrapperX<MeasurementDO>()
                .select(MeasurementDO::getTs)
                .eq(MeasurementDO::getDeviceId, deviceId)
                .eq(MeasurementDO::getQuality, 1)
                .le(MeasurementDO::getTs, asOf)
                .orderByDesc(MeasurementDO::getTs).last("LIMIT 1"));
    }

    default MeasurementDO selectSample(Long deviceId, Long sensorId, LocalDateTime ts) {
        return selectOne(new LambdaQueryWrapperX<MeasurementDO>()
                .eq(MeasurementDO::getDeviceId, deviceId)
                .eq(MeasurementDO::getSensorId, sensorId)
                .eq(MeasurementDO::getTs, ts)
                .orderByAsc(MeasurementDO::getId).last("LIMIT 1"));
    }

    default List<Double> selectValidDayValues(Long deviceId, String key, LocalDateTime start, LocalDateTime end) {
        return selectList(new LambdaQueryWrapperX<MeasurementDO>()
                .select(MeasurementDO::getValue)
                .eq(MeasurementDO::getDeviceId, deviceId)
                .eq(MeasurementDO::getMetricKey, key)
                .eq(MeasurementDO::getQuality, 1)
                .ge(MeasurementDO::getTs, start)
                .lt(MeasurementDO::getTs, end)
                .orderByAsc(MeasurementDO::getValue))
                .stream().map(MeasurementDO::getValue).toList();
    }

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
