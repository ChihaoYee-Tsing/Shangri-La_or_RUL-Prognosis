package cn.iocoder.yudao.module.phm.dal.dataobject;

import cn.iocoder.yudao.framework.mybatis.core.dataobject.BaseDO;
import com.baomidou.mybatisplus.annotation.FieldFill;
import com.baomidou.mybatisplus.annotation.KeySequence;
import com.baomidou.mybatisplus.annotation.TableField;
import com.baomidou.mybatisplus.annotation.TableId;
import com.baomidou.mybatisplus.annotation.TableName;
import lombok.AllArgsConstructor;
import lombok.Builder;
import lombok.Data;
import lombok.EqualsAndHashCode;
import lombok.NoArgsConstructor;

/**
 * PHM 健康评分规则 DO，对应表 {@code phm_rule}
 *
 * <p>权重与分级阈值可配置，避免硬编码。规则匹配顺序：
 * 设备类别精确匹配 → {@code category} 为空的通用规则 → 取最新一条启用的规则。
 *
 * @author PHM
 */
@TableName("phm_rule")
@KeySequence("phm_rule_seq")
@Data
@EqualsAndHashCode(callSuper = true)
@Builder
@NoArgsConstructor
@AllArgsConstructor
public class RuleDO extends BaseDO {

    /**
     * 主键
     */
    @TableId
    private Long id;
    /**
     * 规则编码
     */
    private String ruleCode;
    /**
     * 规则名称
     */
    private String ruleName;
    /**
     * 适用设备类别，NULL 为通用
     */
    private String category;
    /**
     * 评估方法：ENTROPY | AHP | COMBINED_WEIGHT | MAHALANOBIS | PCA_FUSION | FUZZY
     *
     * 枚举 {@link cn.iocoder.yudao.module.phm.enums.HiMethodEnum}
     */
    private String method;
    /**
     * 维度权重 JSON，如 {@code {"run":0.3,"maint":0.25,"fault":0.25,"env":0.1,"perf":0.1}}
     */
    private String dimWeights;
    /**
     * AHP 判断矩阵 JSON（可选，5×5 二维数组）
     */
    private String ahpMatrix;
    /**
     * 健康等级阈值 JSON，默认 {@code {"1":[90,100],"2":[75,90],"3":[60,75],"4":[40,60],"5":[0,40]}}
     */
    private String levelThresholds;
    /**
     * 指标归一化上下限 JSON
     */
    private String metricBounds;
    /**
     * 评估窗口（天）
     */
    private Integer windowDays;
    /**
     * RUL 失效阈值（HI 低于该值视为失效，用于 FHT）
     */
    private Double rulThreshold;
    /**
     * 是否启用
     */
    private Boolean enabled;
    /**
     * 租户编号（框架自动填充）
     */
    @TableField(fill = FieldFill.INSERT)
    private Long tenantId;

}
