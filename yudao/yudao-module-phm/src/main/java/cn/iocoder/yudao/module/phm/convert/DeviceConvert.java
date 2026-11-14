package cn.iocoder.yudao.module.phm.convert;

import cn.iocoder.yudao.framework.common.pojo.PageResult;
import cn.iocoder.yudao.module.phm.controller.admin.device.vo.DeviceRespVO;
import cn.iocoder.yudao.module.phm.controller.admin.device.vo.DeviceSaveReqVO;
import cn.iocoder.yudao.module.phm.dal.dataobject.DeviceDO;
import cn.iocoder.yudao.module.phm.enums.DeviceStatusEnum;
import cn.iocoder.yudao.module.phm.enums.LifecycleStageEnum;
import org.mapstruct.AfterMapping;
import org.mapstruct.Mapper;
import org.mapstruct.Mapping;
import org.mapstruct.MappingTarget;
import org.mapstruct.factory.Mappers;

import java.util.List;

/**
 * PHM 设备 Convert
 *
 * <p>枚举名与展示名（{@code categoryName / lifecycleStageName / statusName}）在
 * {@link #fillDisplayName(DeviceDO, DeviceRespVO)} 中统一补齐，避免 MapStruct 表达式依赖参数名。
 *
 * @author PHM
 */
@Mapper
public interface DeviceConvert {

    DeviceConvert INSTANCE = Mappers.getMapper(DeviceConvert.class);

    /**
     * 新增/修改 Request VO → DO（服务端不接受前端传入的展示字段）
     *
     * @param bean 请求 VO
     * @return DO
     */
    DeviceDO convert(DeviceSaveReqVO bean);

    /**
     * DO → Response VO
     *
     * <p>{@code categoryName / lifecycleStageName / statusName} 为展示字段，
     * 由 {@link #fillDisplayName(DeviceDO, DeviceRespVO)} 统一补齐，此处显式忽略以避免
     * MapStruct 未映射告警。
     *
     * @param bean DO
     * @return Response VO
     */
    @Mapping(target = "categoryName", ignore = true)
    @Mapping(target = "lifecycleStageName", ignore = true)
    @Mapping(target = "statusName", ignore = true)
    DeviceRespVO convert(DeviceDO bean);

    /**
     * DO 列表 → Response VO 列表
     *
     * @param list DO 列表
     * @return Response VO 列表
     */
    List<DeviceRespVO> convertList(List<DeviceDO> list);

    /**
     * DO 分页 → Response VO 分页
     *
     * <p>用 default 方法实现，避免 MapStruct 处理泛型分页对象的差异。
     *
     * @param page DO 分页
     * @return Response VO 分页
     */
    default PageResult<DeviceRespVO> convertPage(PageResult<DeviceDO> page) {
        return new PageResult<>(convertList(page.getList()), page.getTotal());
    }

    /**
     * 补齐展示字段：{@code categoryName}（与 category 同值）与枚举中文名
     *
     * @param source DO
     * @param target Response VO
     */
    @AfterMapping
    default void fillDisplayName(DeviceDO source, @MappingTarget DeviceRespVO target) {
        target.setCategoryName(source.getCategory());
        target.setLifecycleStageName(LifecycleStageEnum.getNameByStage(source.getLifecycleStage()));
        target.setStatusName(DeviceStatusEnum.getNameByStatus(source.getStatus()));
    }

}
