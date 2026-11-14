package cn.iocoder.yudao.module.phm.dal.dataobject;

import cn.iocoder.yudao.framework.tenant.core.db.TenantBaseDO;
import com.baomidou.mybatisplus.annotation.KeySequence;
import com.baomidou.mybatisplus.annotation.TableId;
import com.baomidou.mybatisplus.annotation.TableName;
import lombok.*;

import java.time.LocalDateTime;

/**
 * PHM 健康指数结果 DO
 *
 * 对应表 {@code phm_health_index}（见 {@code yudao/sql/phm_schema.sql} 第 8 节），
 * 字段与表列一一对应（下划线转驼峰）。
 *
 * @author PHM
 */
@TableName("phm_health_index")
@KeySequence("phm_health_index_seq") // 仅 Oracle/PostgreSQL/Kingbase/DB2 等需要序列的数据库使用
@Data
@EqualsAndHashCode(callSuper = true)
@Builder
@NoArgsConstructor
@AllArgsConstructor
public class HealthIndexDO extends TenantBaseDO {

    /**
     * 主键
     */
    @TableId
    private Long id;

    /**
     * 设备ID（{@code phm_device.id}）
     */
    private Long deviceId;

    /**
     * 计算时间（{@code calc_time}）
     */
    private LocalDateTime calcTime;

    /**
     * 数据窗口起（{@code window_start}）
     */
    private LocalDateTime windowStart;

    /**
     * 数据窗口止（{@code window_end}）
     */
    private LocalDateTime windowEnd;

    /**
     * 健康指数 0-100（{@code hi_score}）
     */
    private Double hiScore;

    /**
     * 健康等级：1优 2良 3中 4差 5故障（{@code health_level}）
     *
     * 枚举 {@link cn.iocoder.yudao.module.phm.enums.HealthLevelEnum}
     */
    private Integer healthLevel;

    /**
     * 退化阶段：NORMAL 平稳 / DEGRADING 退化 / CRITICAL 临界（{@code degradation_stage}）
     *
     * 枚举 {@link cn.iocoder.yudao.module.phm.enums.DegradationStageEnum}
     */
    private String degradationStage;

    /**
     * 评估方法：ENTROPY|AHP|COMBINED_WEIGHT|MAHALANOBIS|PCA_FUSION|FUZZY（{@code method}）
     *
     * 枚举 {@link cn.iocoder.yudao.module.phm.enums.HiMethodEnum}
     */
    private String method;

    /**
     * 维度得分 JSON，结构 {@code [{"key","name","score","weight","detail"}]}（{@code sub_scores}）
     *
     * 注意：数据库为 VARCHAR(2048)，Java 侧统一用 {@code String} 承载，
     * 由 Service 层用 {@code JsonUtils} 读写（见 docs/06 第 4 节第 1 条）。
     */
    private String subScores;

    /**
     * 主要扣分项 JSON，结构 {@code [{"name","contribution","suggestion"}]}（{@code top_factors}）
     */
    private String topFactors;

    /**
     * 特征快照 JSON，例如 {@code {"rms":0.412,"kurtosis":3.18,"mtbfHours":1560}}（{@code feature_snapshot}）
     */
    private String featureSnapshot;

    /**
     * 退化特征单调性指标（{@code monotonicity}）
     */
    private Double monotonicity;

    /**
     * 趋势性指标（{@code trendability}）
     */
    private Double trendability;

    /**
     * 鲁棒性指标（{@code robustness}）
     */
    private Double robustness;

    /**
     * 模型/规则版本（{@code model_version}）
     */
    private String modelVersion;

}
