package cn.iocoder.yudao.module.phm.convert;

import cn.iocoder.yudao.framework.common.pojo.PageResult;
import cn.iocoder.yudao.framework.common.util.json.JsonUtils;
import cn.iocoder.yudao.module.phm.controller.admin.rul.vo.RulPredictionRespVO;
import cn.iocoder.yudao.module.phm.controller.admin.rul.vo.RulTrendVO;
import cn.iocoder.yudao.module.phm.dal.dataobject.RulPredictionDO;
import cn.iocoder.yudao.module.phm.enums.WarningLevelEnum;
import org.mapstruct.Mapper;
import org.mapstruct.Mapping;
import org.mapstruct.factory.Mappers;

import java.util.List;
import java.util.Map;

/**
 * 剩余寿命预测 Convert（DO ⇄ VO）。
 *
 * <p>JSON 大字段（{@code params_json}/{@code metrics_json}/{@code percentiles}/{@code curve_json}）
 * 由本 Convert 的 default 方法用 {@link JsonUtils} 解析为 Map，供前端直接消费；
 * 设备编码/名称等跨模块字段由 Service 层补全（见 {@code RulPredictionServiceImpl}）。
 *
 * @author PHM
 */
@Mapper
public interface RulPredictionConvert {

    RulPredictionConvert INSTANCE = Mappers.getMapper(RulPredictionConvert.class);

    /**
     * DO → Response VO（含 JSON 字段解析、枚举名映射）
     *
     * @param bean DO
     * @return Response VO
     */
    @Mapping(target = "params", expression = "java(parseMap(bean.getParamsJson()))")
    @Mapping(target = "metrics", expression = "java(parseMap(bean.getMetricsJson()))")
    @Mapping(target = "percentiles", expression = "java(parseDoubleMap(bean.getPercentiles()))")
    @Mapping(target = "curve", ignore = true) // only latest and direct predictions include the full curve
    @Mapping(target = "warningLevelName", expression = "java(warningLevelName(bean.getWarningLevel()))")
    RulPredictionRespVO convert(RulPredictionDO bean);

    /**
     * DO 列表 → Response VO 列表
     *
     * @param list DO 列表
     * @return VO 列表
     */
    List<RulPredictionRespVO> convertList(List<RulPredictionDO> list);

    /**
     * DO 分页 → Response VO 分页
     *
     * @param page DO 分页
     * @return VO 分页
     */
    default PageResult<RulPredictionRespVO> convertPage(PageResult<RulPredictionDO> page) {
        return new PageResult<>(convertList(page.getList()), page.getTotal());
    }

    /**
     * DO → 趋势 VO
     *
     * @param bean DO
     * @return 趋势 VO
     */
    RulTrendVO convertToTrend(RulPredictionDO bean);

    /**
     * DO 列表 → 趋势 VO 列表
     *
     * @param list DO 列表
     * @return 趋势 VO 列表
     */
    List<RulTrendVO> convertToTrendList(List<RulPredictionDO> list);

    /**
     * JSON 字符串 → Map（解析失败返回 null，不抛异常影响主流程）
     *
     * <p>约定：{@code phm_rul_prediction} 的 JSON 字段由本模块自己写入，
     * 其数值统一序列化为 Double（{@code params_json} 中的 mu/sigma/beta 等），
     * 故此处直接解析为 {@code Map<String, Object>}，数值元素在 JsonUtils 内部即被反序列化为 Double/Integer。
     *
     * @param json JSON 字符串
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
     * JSON 字符串 → {@code Map<String, Double>}（分位数字段）
     *
     * @param json JSON 字符串
     * @return Map，null 或非法 JSON 返回 null
     */
    @SuppressWarnings("unchecked")
    default Map<String, Double> parseDoubleMap(String json) {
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
     * 预警等级 → 中文名
     *
     * @param level 预警等级
     * @return 中文名，未知返回 null
     */
    default String warningLevelName(Integer level) {
        if (level == null) {
            return null;
        }
        for (WarningLevelEnum item : WarningLevelEnum.values()) {
            if (item.getLevel().equals(level)) {
                return item.getName();
            }
        }
        return null;
    }

}
