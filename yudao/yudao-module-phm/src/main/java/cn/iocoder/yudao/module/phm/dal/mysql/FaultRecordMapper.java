package cn.iocoder.yudao.module.phm.dal.mysql;

import cn.iocoder.yudao.framework.mybatis.core.mapper.BaseMapperX;
import cn.iocoder.yudao.framework.mybatis.core.query.LambdaQueryWrapperX;
import cn.iocoder.yudao.module.phm.dal.dataobject.FaultRecordDO;
import org.apache.ibatis.annotations.Mapper;

import java.time.LocalDateTime;
import java.util.List;

/**
 * PHM 故障历史 Mapper
 *
 * @author PHM
 */
@Mapper
public interface FaultRecordMapper extends BaseMapperX<FaultRecordDO> {

    default FaultRecordDO selectEvent(Long deviceId, String faultCode, LocalDateTime occurTime) {
        return selectOne(new LambdaQueryWrapperX<FaultRecordDO>()
                .eq(FaultRecordDO::getDeviceId, deviceId)
                .eq(FaultRecordDO::getOccurTime, occurTime)
                .eq(FaultRecordDO::getFaultCode, faultCode)
                .orderByAsc(FaultRecordDO::getId).last("LIMIT 1"));
    }

    /**
     * 按设备 + 发生时间范围查询故障记录
     *
     * @param deviceId  设备ID
     * @param startTime 起始时间（含）
     * @param endTime   截止时间（含）
     * @return 故障记录列表（按发生时间升序）
     */
    default List<FaultRecordDO> selectListByDeviceIdAndOccurTimeBetween(Long deviceId,
                                                                       LocalDateTime startTime, LocalDateTime endTime) {
        return selectList(new LambdaQueryWrapperX<FaultRecordDO>()
                .eq(FaultRecordDO::getDeviceId, deviceId)
                .ge(FaultRecordDO::getOccurTime, startTime)
                .le(FaultRecordDO::getOccurTime, endTime)
                .orderByAsc(FaultRecordDO::getOccurTime));
    }

    /**
     * 查询设备未恢复的故障（{@code recover_time} 为空）
     *
     * @param deviceId 设备ID
     * @return 故障记录列表
     */
    default List<FaultRecordDO> selectUnrecoveredListByDeviceId(Long deviceId) {
        return selectList(new LambdaQueryWrapperX<FaultRecordDO>()
                .eq(FaultRecordDO::getDeviceId, deviceId)
                .isNull(FaultRecordDO::getRecoverTime)
                .orderByDesc(FaultRecordDO::getOccurTime));
    }

}
