package cn.iocoder.yudao.module.phm.convert;

import cn.iocoder.yudao.framework.common.pojo.PageResult;
import cn.iocoder.yudao.module.phm.controller.admin.alarm.vo.AlarmRespVO;
import cn.iocoder.yudao.module.phm.dal.dataobject.AlarmDO;
import cn.iocoder.yudao.module.phm.enums.AlarmStatusEnum;
import cn.iocoder.yudao.module.phm.enums.AlarmTypeEnum;
import org.mapstruct.Mapper;
import org.mapstruct.Mapping;
import org.mapstruct.Named;
import org.mapstruct.factory.Mappers;

import java.util.List;

/**
 * 健康告警 Convert（DO ⇄ VO）。
 *
 * <p>设备编码/名称由 Service 层补全（{@code PhmAlarmServiceImpl} 通过 {@code DeviceService} 批量查询）。
 *
 * @author PHM
 */
@Mapper
public interface AlarmConvert {

    AlarmConvert INSTANCE = Mappers.getMapper(AlarmConvert.class);

    /**
     * DO → Response VO
     *
     * @param bean DO
     * @return Response VO
     */
    @Mapping(target = "alarmTypeName", source = "alarmType", qualifiedByName = "alarmTypeLabel")
    @Mapping(target = "statusName", expression = "java(statusName(bean.getStatus()))")
    @Mapping(target = "levelName", expression = "java(levelName(bean.getLevel()))")
    AlarmRespVO convert(AlarmDO bean);

    /**
     * DO 列表 → Response VO 列表
     *
     * @param list DO 列表
     * @return VO 列表
     */
    List<AlarmRespVO> convertList(List<AlarmDO> list);

    /**
     * DO 分页 → Response VO 分页
     *
     * @param page DO 分页
     * @return VO 分页
     */
    default PageResult<AlarmRespVO> convertPage(PageResult<AlarmDO> page) {
        return new PageResult<>(convertList(page.getList()), page.getTotal());
    }

    /**
     * 告警类型 → 中文名
     *
     * @param alarmType 告警类型
     * @return 中文名，未知返回 null
     */
    @Named("alarmTypeLabel")
    default String alarmTypeName(String alarmType) {
        if (alarmType == null) {
            return null;
        }
        for (AlarmTypeEnum item : AlarmTypeEnum.values()) {
            if (item.getType().equalsIgnoreCase(alarmType)) {
                return item.getName();
            }
        }
        return null;
    }

    /**
     * 告警状态 → 中文名
     *
     * @param status 状态
     * @return 中文名，未知返回 null
     */
    default String statusName(Integer status) {
        if (status == null) {
            return null;
        }
        for (AlarmStatusEnum item : AlarmStatusEnum.values()) {
            if (item.getStatus().equals(status)) {
                return item.getName();
            }
        }
        return null;
    }

    /**
     * 告警级别 → 中文名。
     *
     * <p>{@code phm_alarm.level} 的口径为 1提示 2一般 3严重 4紧急（见 phm_schema.sql 第 13 节），
     * 与 {@code FaultLevelEnum}（1轻微 2一般 3严重 4致命）语义不同，故此处<b>不使用</b>枚举，
     * 直接按告警口径映射，避免误导。
     *
     * @param level 告警级别
     * @return 中文名
     */
    default String levelName(Integer level) {
        if (level == null) {
            return null;
        }
        switch (level) {
            case 1:
                return "提示";
            case 2:
                return "一般";
            case 3:
                return "严重";
            case 4:
                return "紧急";
            default:
                return null;
        }
    }

}
