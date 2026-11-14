package cn.iocoder.yudao.module.phm.convert;

import cn.iocoder.yudao.framework.common.pojo.PageResult;
import cn.iocoder.yudao.framework.common.util.json.JsonUtils;
import cn.iocoder.yudao.module.phm.controller.admin.model.vo.ModelRespVO;
import cn.iocoder.yudao.module.phm.dal.dataobject.PhmModelDO;
import cn.iocoder.yudao.module.phm.enums.ModelStatusEnum;
import cn.iocoder.yudao.module.phm.enums.RulModelEnum;
import org.mapstruct.Mapper;
import org.mapstruct.Mapping;
import org.mapstruct.Named;
import org.mapstruct.factory.Mappers;

import java.util.List;
import java.util.Map;

/**
 * 模型 Convert（DO ⇄ VO）。
 *
 * <p>{@code params_json}/{@code metrics_json} 由 default 方法用 {@link JsonUtils} 解析为 Map；
 * 状态与算法类型的中文名由枚举逐一匹配（避免 MapStruct 对枚举名映射的隐式约定不一致）。
 *
 * @author PHM
 */
@Mapper(builder = @org.mapstruct.Builder(disableBuilder = true))
public interface PhmModelConvert {

    PhmModelConvert INSTANCE = Mappers.getMapper(PhmModelConvert.class);

    /**
     * DO → Response VO
     *
     * @param bean DO
     * @return Response VO
     */
    @Mapping(target = "params", expression = "java(parseMap(bean.getParamsJson()))")
    @Mapping(target = "metrics", expression = "java(parseMap(bean.getMetricsJson()))")
    @Mapping(target = "statusName", expression = "java(statusName(bean.getStatus()))")
    @Mapping(target = "algorithmTypeName", source = "algorithmType", qualifiedByName = "algorithmTypeLabel")
    ModelRespVO convert(PhmModelDO bean);

    /**
     * DO 列表 → Response VO 列表
     *
     * @param list DO 列表
     * @return VO 列表
     */
    List<ModelRespVO> convertList(List<PhmModelDO> list);

    /**
     * DO 分页 → Response VO 分页
     *
     * @param page DO 分页
     * @return VO 分页
     */
    default PageResult<ModelRespVO> convertPage(PageResult<PhmModelDO> page) {
        return new PageResult<>(convertList(page.getList()), page.getTotal());
    }

    /**
     * 新增/修改 VO → DO
     *
     * <p>方法名与 {@link #convert(PhmModelDO)} 区分（不能都叫 convert，否则 MapStruct 生成的
     * 实现类中会出现两个同名同参类型的方法而无法编译）。
     *
     * @param bean 保存 VO
     * @return DO
     */
    @Mapping(target = "paramsJson", expression = "java(toJson(bean.getParams()))")
    @Mapping(target = "metricsJson", expression = "java(toJson(bean.getMetrics()))")
    @Mapping(target = "id", ignore = true)
    @Mapping(target = "creator", ignore = true)
    @Mapping(target = "createTime", ignore = true)
    @Mapping(target = "updater", ignore = true)
    @Mapping(target = "updateTime", ignore = true)
    @Mapping(target = "deleted", ignore = true)
    PhmModelDO convertSaveReqVO(cn.iocoder.yudao.module.phm.controller.admin.model.vo.ModelSaveReqVO bean);

    /**
     * Map → JSON 字符串
     *
     * @param map Map
     * @return JSON，null 或序列化失败返回 null
     */
    default String toJson(Map<String, Object> map) {
        if (map == null || map.isEmpty()) {
            return null;
        }
        try {
            return JsonUtils.toJsonString(map);
        } catch (Exception ex) {
            return null;
        }
    }

    /**
     * JSON 字符串 → Map
     *
     * @param json JSON
     * @return Map，null 或非法 JSON 返回 null
     */
    @SuppressWarnings("unchecked")
    default Map<String, Object> parseMap(String json) {
        if (json == null || json.isBlank()) {
            return null;
        }
        try {
            return JsonUtils.parseObject(json, Map.class);
        } catch (Exception ex) {
            return null;
        }
    }

    /**
     * 状态 → 中文名
     *
     * @param status 状态
     * @return 中文名，未知返回 null
     */
    default String statusName(Integer status) {
        if (status == null) {
            return null;
        }
        for (ModelStatusEnum item : ModelStatusEnum.values()) {
            if (item.getStatus().equals(status)) {
                return item.getName();
            }
        }
        return null;
    }

    /**
     * 算法类型 → 中文名
     *
     * <p>{@code AlgorithmTypeEnum} 只有英文标识、没有中文名，故用同名的
     * {@link RulModelEnum}（常量名与 {@code AlgorithmTypeEnum} 一一对应）取中文名，
     * 取不到时回落为英文常量名，保证前端下拉与列表始终有可读文案。
     *
     * @param algorithmType 算法类型
     * @return 中文名，未知返回原标识
     */
    @Named("algorithmTypeLabel")
    default String algorithmTypeName(String algorithmType) {
        if (algorithmType == null) {
            return null;
        }
        for (RulModelEnum item : RulModelEnum.values()) {
            if (item.getModel().equalsIgnoreCase(algorithmType)) {
                return item.getName();
            }
        }
        return algorithmType;
    }

}
