package cn.iocoder.yudao.module.phm.dal.mysql;

import cn.iocoder.yudao.framework.mybatis.core.mapper.BaseMapperX;
import cn.iocoder.yudao.framework.mybatis.core.query.LambdaQueryWrapperX;
import cn.iocoder.yudao.module.phm.dal.dataobject.MaintenanceRecordDO;
import org.apache.ibatis.annotations.Mapper;

import java.time.LocalDateTime;
import java.util.List;

/**
 * PHM 维保记录 Mapper
 *
 * @author PHM
 */
@Mapper
public interface MaintenanceRecordMapper extends BaseMapperX<MaintenanceRecordDO> {

    default MaintenanceRecordDO selectEvent(Long deviceId, String maintNo, LocalDateTime startTime) {
        return selectOne(new LambdaQueryWrapperX<MaintenanceRecordDO>()
                .eq(MaintenanceRecordDO::getDeviceId, deviceId)
                .eq(MaintenanceRecordDO::getStartTime, startTime)
                .eq(MaintenanceRecordDO::getMaintNo, maintNo)
                .orderByAsc(MaintenanceRecordDO::getId).last("LIMIT 1"));
    }

    /**
     * 按设备 + 开始时间范围查询维保记录
     *
     * @param deviceId  设备ID
     * @param startTime 起始时间（含）
     * @param endTime   截止时间（含）
     * @return 维保记录列表（按开始时间升序）
     */
    default List<MaintenanceRecordDO> selectListByDeviceIdAndStartTimeBetween(Long deviceId,
                                                                             LocalDateTime startTime, LocalDateTime endTime) {
        return selectList(new LambdaQueryWrapperX<MaintenanceRecordDO>()
                .eq(MaintenanceRecordDO::getDeviceId, deviceId)
                .ge(MaintenanceRecordDO::getStartTime, startTime)
                .le(MaintenanceRecordDO::getStartTime, endTime)
                .orderByAsc(MaintenanceRecordDO::getStartTime));
    }

    /**
     * 查询设备最近一条维保记录（按开始时间倒序）
     *
     * @param deviceId 设备ID
     * @return 维保记录，不存在返回 {@code null}
     */
    default MaintenanceRecordDO selectLatestByDeviceId(Long deviceId) {
        return selectOne(new LambdaQueryWrapperX<MaintenanceRecordDO>()
                .eq(MaintenanceRecordDO::getDeviceId, deviceId)
                .orderByDesc(MaintenanceRecordDO::getStartTime)
                .last("LIMIT 1"));
    }

    /**
     * 按设备 + 维保类型查询
     *
     * @param deviceId  设备ID
     * @param maintType 维保类型
     * @return 维保记录列表
     */
    default List<MaintenanceRecordDO> selectListByDeviceIdAndMaintType(Long deviceId, String maintType) {
        return selectList(new LambdaQueryWrapperX<MaintenanceRecordDO>()
                .eq(MaintenanceRecordDO::getDeviceId, deviceId)
                .eqIfPresent(MaintenanceRecordDO::getMaintType, maintType)
                .orderByDesc(MaintenanceRecordDO::getStartTime));
    }

}
