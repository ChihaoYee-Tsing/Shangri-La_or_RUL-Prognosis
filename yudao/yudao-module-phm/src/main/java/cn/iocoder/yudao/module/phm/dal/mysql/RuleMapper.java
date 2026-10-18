package cn.iocoder.yudao.module.phm.dal.mysql;

import cn.iocoder.yudao.framework.mybatis.core.mapper.BaseMapperX;
import cn.iocoder.yudao.framework.mybatis.core.query.LambdaQueryWrapperX;
import cn.iocoder.yudao.module.phm.dal.dataobject.RuleDO;
import org.apache.ibatis.annotations.Mapper;

import java.util.List;

/**
 * PHM 健康评分规则 Mapper
 *
 * @author PHM
 */
@Mapper
public interface RuleMapper extends BaseMapperX<RuleDO> {

    /**
     * 查询全部启用规则（按 id 倒序，优先取最新配置）
     *
     * @return 规则列表
     */
    default List<RuleDO> selectEnabledList() {
        return selectList(new LambdaQueryWrapperX<RuleDO>()
                .eq(RuleDO::getEnabled, true)
                .orderByDesc(RuleDO::getId));
    }

    /**
     * 按适用类别匹配启用规则
     *
     * <p>匹配顺序：类别精确匹配 → {@code category} 为空的通用规则 → 最新一条启用规则；
     * 均无则返回 {@code null}（由调用方使用 06 文档默认权重）。
     *
     * @param category 设备类别，可为 {@code null}
     * @return 规则，不存在返回 {@code null}
     */
    default RuleDO selectEnabledByCategory(String category) {
        List<RuleDO> rules = selectEnabledList();
        if (rules.isEmpty()) {
            return null;
        }
        if (category != null && !category.isEmpty()) {
            for (RuleDO rule : rules) {
                if (category.equals(rule.getCategory())) {
                    return rule;
                }
            }
        }
        for (RuleDO rule : rules) {
            if (rule.getCategory() == null || rule.getCategory().isEmpty()) {
                return rule;
            }
        }
        return rules.get(0);
    }

    /**
     * 按规则编码查询
     *
     * @param ruleCode 规则编码
     * @return 规则，不存在返回 {@code null}
     */
    default RuleDO selectByRuleCode(String ruleCode) {
        return selectOne(RuleDO::getRuleCode, ruleCode);
    }

}
