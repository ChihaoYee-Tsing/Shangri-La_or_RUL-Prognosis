package cn.iocoder.yudao.module.phm.dal.mysql;

import cn.iocoder.yudao.framework.mybatis.core.mapper.BaseMapperX;
import cn.iocoder.yudao.framework.mybatis.core.query.LambdaQueryWrapperX;
import cn.iocoder.yudao.module.phm.dal.dataobject.RunLogDO;
import org.apache.ibatis.annotations.Mapper;

import java.time.LocalDate;
import java.util.List;

/**
 * PHM 设备运行记录 Mapper
 *
 * @author PHM
 */
@Mapper
public interface RunLogMapper extends BaseMapperX<RunLogDO> {

    /**
     * 按设备 + 运行日期范围查询运行记录
     *
     * @param deviceId  设备ID
     * @param startDate 起始日期（含）
     * @param endDate   截止日期（含）
     * @return 运行记录列表（按日期升序）
     */
    default List<RunLogDO> selectListByDeviceIdAndRunDateBetween(Long deviceId, LocalDate startDate, LocalDate endDate) {
        return selectList(new LambdaQueryWrapperX<RunLogDO>()
                .eq(RunLogDO::getDeviceId, deviceId)
                .ge(RunLogDO::getRunDate, startDate)
                .le(RunLogDO::getRunDate, endDate)
                .orderByAsc(RunLogDO::getRunDate));
    }

    /**
     * 按设备 + 运行日期查询单条（唯一键 {@code device_id + run_date}）
     *
     * @param deviceId 设备ID
     * @param runDate  运行日期
     * @return 运行记录，不存在返回 {@code null}
     */
    default RunLogDO selectByDeviceIdAndRunDate(Long deviceId, LocalDate runDate) {
        return selectOne(new LambdaQueryWrapperX<RunLogDO>()
                .eq(RunLogDO::getDeviceId, deviceId)
                .eq(RunLogDO::getRunDate, runDate));
    }

    /**
     * 查询设备最近 N 条运行记录（按日期倒序）
     *
     * @param deviceId 设备ID
     * @param limit    限制条数
     * @return 运行记录列表
     */
    default List<RunLogDO> selectLatestListByDeviceId(Long deviceId, int limit) {
        return selectList(new LambdaQueryWrapperX<RunLogDO>()
                .eq(RunLogDO::getDeviceId, deviceId)
                .orderByDesc(RunLogDO::getRunDate)
                .last("LIMIT " + limit));
    }

}
