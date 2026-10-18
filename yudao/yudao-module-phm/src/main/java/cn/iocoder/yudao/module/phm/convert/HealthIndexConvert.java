package cn.iocoder.yudao.module.phm.convert;

import cn.iocoder.yudao.framework.common.pojo.PageResult;
import cn.iocoder.yudao.module.phm.controller.admin.health.vo.HealthIndexRespVO;
import cn.iocoder.yudao.module.phm.dal.dataobject.HealthIndexDO;
import org.mapstruct.Mapper;
import org.mapstruct.Mapping;
import org.mapstruct.factory.Mappers;

import java.util.List;

/**
 * PHM 健康评分 Convert
 *
 * <p>DO 中的 JSON 字段（{@code sub_scores / top_factors / feature_snapshot}）为 String，
 * 需由 Service 用 {@code JsonUtils} 反序列化后填充，因此在本 Mapper 中显式忽略；
 * 设备冗余字段（deviceCode / deviceName / deviceModel / deptName / lifecycleStageName）
 * 同样由 Service 关联 {@code DeviceDO} 后填充。
 *
 * @author PHM
 */
@Mapper
public interface HealthIndexConvert {

    HealthIndexConvert INSTANCE = Mappers.getMapper(HealthIndexConvert.class);

    /**
     * DO → Response VO（设备冗余字段、JSON 字段、等级名由 Service 补齐）
     *
     * @param bean DO
     * @return Response VO
     */
    @Mapping(target = "deviceCode", ignore = true)
    @Mapping(target = "deviceName", ignore = true)
    @Mapping(target = "deviceModel", ignore = true)
    @Mapping(target = "deptName", ignore = true)
    @Mapping(target = "lifecycleStageName", ignore = true)
    @Mapping(target = "healthLevelName", ignore = true)
    @Mapping(target = "subScores", ignore = true)
    @Mapping(target = "topFactors", ignore = true)
    @Mapping(target = "featureSnapshot", ignore = true)
    HealthIndexRespVO convert(HealthIndexDO bean);

    /**
     * DO 列表 → Response VO 列表
     *
     * @param list DO 列表
     * @return Response VO 列表
     */
    List<HealthIndexRespVO> convertList(List<HealthIndexDO> list);

    /**
     * DO 分页 → Response VO 分页
     *
     * <p>用 default 方法实现，避免 MapStruct 处理泛型分页对象的差异。
     *
     * @param page DO 分页
     * @return Response VO 分页
     */
    default PageResult<HealthIndexRespVO> convertPage(PageResult<HealthIndexDO> page) {
        return new PageResult<>(convertList(page.getList()), page.getTotal());
    }

}
