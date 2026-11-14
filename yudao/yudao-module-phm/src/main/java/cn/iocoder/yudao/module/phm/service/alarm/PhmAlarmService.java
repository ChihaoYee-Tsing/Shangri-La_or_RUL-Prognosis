package cn.iocoder.yudao.module.phm.service.alarm;

import cn.iocoder.yudao.framework.common.pojo.PageResult;
import cn.iocoder.yudao.module.phm.controller.admin.alarm.vo.AlarmHandleReqVO;
import cn.iocoder.yudao.module.phm.controller.admin.alarm.vo.AlarmPageReqVO;
import cn.iocoder.yudao.module.phm.controller.admin.alarm.vo.AlarmRespVO;
import cn.iocoder.yudao.module.phm.dal.dataobject.AlarmDO;

import java.util.List;

/**
 * PHM 健康告警 Service 接口。
 *
 * <p>对应契约 §5：{@code /phm/alarm/page}、{@code /phm/alarm/handle}、{@code /phm/alarm/unhandled-count}，
 * 以及定时任务 {@code PhmAlarmScanJob} 调用的规则扫描。
 *
 * @author PHM
 */
public interface PhmAlarmService {

    /**
     * 分页查询健康告警
     *
     * @param reqVO 分页条件
     * @return 分页结果
     */
    PageResult<AlarmRespVO> getAlarmPage(AlarmPageReqVO reqVO);

    /**
     * 处理告警
     *
     * @param reqVO 处理请求（id + 处理备注 + 可选状态）
     * @return 是否成功
     */
    Boolean handleAlarm(AlarmHandleReqVO reqVO);

    /**
     * 未处理告警数量
     *
     * @return 数量
     */
    Long getUnhandledCount();

    /**
     * 按规则扫描全部启用设备，触发并落库告警（同一设备同一类型 24 小时内去重）。
     *
     * @return 本次新增的告警条数
     */
    int scanAndAlarm();

    /**
     * 手工触发指定设备的告警规则
     *
     * @param deviceId 设备ID
     * @return 新增告警条数
     */
    int scanDevice(Long deviceId);

    /**
     * 查询某设备最近 N 条告警（用于健康评分弹窗与趋势联动）
     *
     * @param deviceId 设备ID
     * @param limit    条数
     * @return 告警列表
     */
    List<AlarmRespVO> getRecentAlarmList(Long deviceId, Integer limit);

    /**
     * 批量把 DO 转 VO 并补全设备编码/名称（按设备ID批量查询设备，避免 N+1）
     *
     * @param list DO 列表
     * @return VO 列表
     */
    List<AlarmRespVO> buildAlarmRespVOList(List<AlarmDO> list);

}
