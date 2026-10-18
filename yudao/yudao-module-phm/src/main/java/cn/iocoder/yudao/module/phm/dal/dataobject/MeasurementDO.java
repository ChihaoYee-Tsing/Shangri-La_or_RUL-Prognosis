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

import java.time.LocalDateTime;

/**
 * PHM 时序测量数据 DO（窄表：metric_key + ts），对应表 {@code phm_measurement}
 *
 * <p><b>注意</b>：该表为高频写入表，建表脚本中未包含
 * {@code creator / create_time / updater / update_time / deleted} 审计列，
 * 上线前需按 {@code docs/06} 第 4.1 节的「DO 继承 BaseDO」约定补齐这些列
 * （见交付说明中的「无法编译验证的风险点」）。
 *
 * @author PHM
 */
@TableName("phm_measurement")
@KeySequence("phm_measurement_seq")
@Data
@EqualsAndHashCode(callSuper = true)
@Builder
@NoArgsConstructor
@AllArgsConstructor
public class MeasurementDO extends BaseDO {

    /**
     * 主键
     */
    @TableId
    private Long id;
    /**
     * 设备ID
     */
    private Long deviceId;
    /**
     * 测点ID
     */
    private Long sensorId;
    /**
     * 指标键
     */
    private String metricKey;
    /**
     * 采样时间
     */
    private LocalDateTime ts;
    /**
     * 测量值
     */
    private Double value;
    /**
     * 质量：1 有效 0 无效 2 可疑
     */
    private Integer quality;
    /**
     * 租户编号（框架自动填充）
     */
    @TableField(fill = FieldFill.INSERT)
    private Long tenantId;

}
