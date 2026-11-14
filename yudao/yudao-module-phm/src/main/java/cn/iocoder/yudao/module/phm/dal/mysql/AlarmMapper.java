package cn.iocoder.yudao.module.phm.dal.mysql;

import cn.iocoder.yudao.framework.common.pojo.PageResult;
import cn.iocoder.yudao.framework.mybatis.core.mapper.BaseMapperX;
import cn.iocoder.yudao.framework.mybatis.core.query.LambdaQueryWrapperX;
import cn.iocoder.yudao.module.phm.controller.admin.alarm.vo.AlarmPageReqVO;
import cn.iocoder.yudao.module.phm.dal.dataobject.AlarmDO;
import org.apache.ibatis.annotations.Mapper;

import java.time.LocalDateTime;
import java.util.List;

/**
 * PHM 健康告警 Mapper
 *
 * @author PHM
 */
@Mapper
public interface AlarmMapper extends BaseMapperX<AlarmDO> {

    /**
     * 分页查询告警
     *
     * @param reqVO 分页查询条件
     * @return 分页结果
     */
    default PageResult<AlarmDO> selectPage(AlarmPageReqVO reqVO) {
        return selectPage(reqVO, new LambdaQueryWrapperX<AlarmDO>()
                .eqIfPresent(AlarmDO::getDeviceId, reqVO.getDeviceId())
                .eqIfPresent(AlarmDO::getAlarmType, reqVO.getAlarmType())
                .eqIfPresent(AlarmDO::getLevel, reqVO.getLevel())
                .eqIfPresent(AlarmDO::getStatus, reqVO.getStatus())
                .betweenIfPresent(AlarmDO::getTriggerTime, reqVO.getStartTime(), reqVO.getEndTime())
                .orderByDesc(AlarmDO::getTriggerTime));
    }

    /**
     * 统计未处理告警数量（{@code /phm/alarm/unhandled-count}）
     *
     * @param unhandledStatus 未处理状态值（{@code AlarmStatusEnum.UNHANDLED.getStatus()}）
     * @return 数量
     */
    default Long selectUnhandledCount(Integer unhandledStatus) {
        return selectCount(new LambdaQueryWrapperX<AlarmDO>()
                .eq(AlarmDO::getStatus, unhandledStatus));
    }

    /**
     * 查询某设备在时间窗内的指定类型告警（用于 24 小时去重）
     *
     * @param deviceId  设备ID
     * @param alarmType 告警类型
     * @param begin     起始时间（含）
     * @return 告警列表
     */
    default List<AlarmDO> selectListByDeviceIdAndTypeAfter(Long deviceId, String alarmType, LocalDateTime begin) {
        return selectList(new LambdaQueryWrapperX<AlarmDO>()
                .eq(AlarmDO::getDeviceId, deviceId)
                .eq(AlarmDO::getAlarmType, alarmType)
                .geIfPresent(AlarmDO::getTriggerTime, begin)
                .orderByDesc(AlarmDO::getTriggerTime));
    }

    /**
     * 统计某设备在时间窗内指定类型的告警数量（24 小时去重用，COUNT 比 selectList 更省内存）
     *
     * @param deviceId  设备ID
     * @param alarmType 告警类型
     * @param begin     起始时间（含）
     * @return 数量
     */
    default Long selectCountByDeviceIdAndTypeAfter(Long deviceId, String alarmType, LocalDateTime begin) {
        return selectCount(new LambdaQueryWrapperX<AlarmDO>()
                .eq(AlarmDO::getDeviceId, deviceId)
                .eq(AlarmDO::getAlarmType, alarmType)
                .geIfPresent(AlarmDO::getTriggerTime, begin));
    }

    /**
     * 查询指定类型的未处理告警数量（统计用）
     *
     * @param alarmType 告警类型
     * @param status    状态
     * @return 数量
     */
    default Long selectCountByTypeAndStatus(String alarmType, Integer status) {
        return selectCount(new LambdaQueryWrapperX<AlarmDO>()
                .eqIfPresent(AlarmDO::getAlarmType, alarmType)
                .eqIfPresent(AlarmDO::getStatus, status));
    }

    /**
     * 查询某设备最近 N 条告警（按触发时间倒序）
     *
     * @param deviceId 设备ID
     * @param limit    条数
     * @return 告警列表
     */
    default List<AlarmDO> selectRecentListByDeviceId(Long deviceId, Integer limit) {
        return selectList(new LambdaQueryWrapperX<AlarmDO>()
                .eq(AlarmDO::getDeviceId, deviceId)
                .orderByDesc(AlarmDO::getTriggerTime)
                .last("LIMIT " + (limit == null || limit <= 0 ? 20 : limit)));
    }

    /**
     * 查询未处理的全部告警（按级别、触发时间倒序），供大屏与告警扫描复用
     *
     * @param unhandledStatus 未处理状态值
     * @return 告警列表
     */
    default List<AlarmDO> selectUnhandledList(Integer unhandledStatus) {
        return selectList(new LambdaQueryWrapperX<AlarmDO>()
                .eq(AlarmDO::getStatus, unhandledStatus)
                .orderByDesc(AlarmDO::getLevel)
                .orderByDesc(AlarmDO::getTriggerTime));
    }

}
