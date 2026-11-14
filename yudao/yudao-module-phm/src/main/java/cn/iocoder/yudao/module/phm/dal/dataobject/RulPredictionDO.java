package cn.iocoder.yudao.module.phm.dal.dataobject;

import cn.iocoder.yudao.framework.tenant.core.db.TenantBaseDO;
import com.baomidou.mybatisplus.annotation.KeySequence;
import com.baomidou.mybatisplus.annotation.TableId;
import com.baomidou.mybatisplus.annotation.TableName;
import lombok.*;

import java.time.LocalDateTime;

/**
 * PHM 剩余寿命预测结果 DO
 *
 * 对应表 {@code phm_rul_prediction}（见 {@code yudao/sql/phm_schema.sql} 第 9 节），
 * 字段与表列一一对应（下划线转驼峰）。
 *
 * @author PHM
 */
@TableName("phm_rul_prediction")
@KeySequence("phm_rul_prediction_seq")
@Data
@EqualsAndHashCode(callSuper = true)
@Builder
@NoArgsConstructor
@AllArgsConstructor
public class RulPredictionDO extends TenantBaseDO {

    /**
     * 主键
     */
    @TableId
    private Long id;

    /**
     * 设备ID（{@code device_id}）
     */
    private Long deviceId;

    /**
     * 计算时间（{@code calc_time}）
     */
    private LocalDateTime calcTime;

    /**
     * 剩余寿命点估计（{@code rul_value}）
     */
    private Double rulValue;

    /**
     * 剩余寿命单位：DAY|HOUR|CYCLE（{@code rul_unit}）
     */
    private String rulUnit;

    /**
     * 置信下界（{@code rul_lower}）
     */
    private Double rulLower;

    /**
     * 置信上界（{@code rul_upper}）
     */
    private Double rulUpper;

    /**
     * 置信水平，如 0.9（{@code confidence}）
     */
    private Double confidence;

    /**
     * 当前健康指数（{@code health_index}）
     */
    private Double healthIndex;

    /**
     * 失效阈值（{@code failure_threshold}）
     */
    private Double failureThreshold;

    /**
     * 退化模型：WIENER|WIENER_NONLINEAR|GAMMA|IG|PF|CNN_LSTM|SIMILARITY|WEIBULL（{@code degradation_model}）
     *
     * 枚举 {@link cn.iocoder.yudao.module.phm.enums.RulModelEnum}
     */
    private String degradationModel;

    /**
     * 模型编码（{@code model_code}）
     */
    private String modelCode;

    /**
     * 模型版本（{@code model_version}）
     */
    private String modelVersion;

    /**
     * 预警等级：1正常 2关注 3预警 4紧急（{@code warning_level}）
     *
     * 枚举 {@link cn.iocoder.yudao.module.phm.enums.WarningLevelEnum}
     */
    private Integer warningLevel;

    /**
     * 模型参数 JSON，例如 {@code {"mu":0.00042,"sigma":0.031,"beta":1.35,"x0":0.18}}（{@code params_json}）
     */
    private String paramsJson;

    /**
     * 精度指标 JSON：{@code rmse/mae/score/picp}（{@code metrics_json}）
     */
    private String metricsJson;

    /**
     * RUL 分位数 JSON：{@code {"p05":120,"p50":186,"p95":268}}（{@code percentiles}）
     */
    private String percentiles;

    /**
     * 退化轨迹与预测区间 JSON（供前端画图，对应契约 {@code RulCurveVO}）（{@code curve_json}）
     */
    private String curveJson;

    /**
     * 维护建议（中文）（{@code suggestion}）
     */
    private String suggestion;

}
