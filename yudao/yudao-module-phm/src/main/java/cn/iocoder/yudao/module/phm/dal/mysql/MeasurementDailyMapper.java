package cn.iocoder.yudao.module.phm.dal.mysql;

import cn.iocoder.yudao.framework.mybatis.core.mapper.BaseMapperX;
import cn.iocoder.yudao.framework.mybatis.core.query.LambdaQueryWrapperX;
import cn.iocoder.yudao.module.phm.dal.dataobject.MeasurementDailyDO;
import org.apache.ibatis.annotations.Mapper;

import java.time.LocalDate;
import java.util.List;

/**
 * PHM 测量数据日聚合 Mapper
 *
 * @author PHM
 */
@Mapper
public interface MeasurementDailyMapper extends BaseMapperX<MeasurementDailyDO> {

    /**
     * 按设备 + 指标 + 日期范围查询日聚合序列（perf 维度退化序列）
     *
     * @param deviceId  设备ID
     * @param metricKey 指标键
     * @param startDate 起始日期（含）
     * @param endDate   截止日期（含）
     * @return 日聚合列表（按日期升序）
     */
    default List<MeasurementDailyDO> selectListByDeviceIdAndMetricKeyAndStatDateBetween(Long deviceId, String metricKey,
                                                                                       LocalDate startDate, LocalDate endDate) {
        return selectList(new LambdaQueryWrapperX<MeasurementDailyDO>()
                .eq(MeasurementDailyDO::getDeviceId, deviceId)
                .eqIfPresent(MeasurementDailyDO::getMetricKey, metricKey)
                .ge(MeasurementDailyDO::getStatDate, startDate)
                .le(MeasurementDailyDO::getStatDate, endDate)
                .orderByAsc(MeasurementDailyDO::getStatDate));
    }

    /**
     * 按设备 + 日期范围查询全部指标的日聚合
     *
     * @param deviceId  设备ID
     * @param startDate 起始日期（含）
     * @param endDate   截止日期（含）
     * @return 日聚合列表（按日期升序）
     */
    default List<MeasurementDailyDO> selectListByDeviceIdAndStatDateBetween(Long deviceId,
                                                                           LocalDate startDate, LocalDate endDate) {
        return selectListByDeviceIdAndMetricKeyAndStatDateBetween(deviceId, null, startDate, endDate);
    }

}
