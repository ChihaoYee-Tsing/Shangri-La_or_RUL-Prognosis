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

import java.time.LocalDate;

/**
 * PHM 测量数据日聚合 DO，对应表 {@code phm_measurement_daily}
 *
 * <p>健康评分的 perf 维度主数据源：按 {@code device_id + metric_key + stat_date} 唯一，
 * 用 {@code val_avg} 构造退化序列。
 *
 * <p><b>注意</b>：该表建表脚本中同样未包含审计列，上线前需补齐
 * {@code creator / create_time / updater / update_time / deleted}。
 *
 * @author PHM
 */
@TableName("phm_measurement_daily")
@KeySequence("phm_measurement_daily_seq")
@Data
@EqualsAndHashCode(callSuper = true)
@Builder
@NoArgsConstructor
@AllArgsConstructor
public class MeasurementDailyDO extends BaseDO {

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
     * 指标键
     */
    private String metricKey;
    /**
     * 统计日期
     */
    private LocalDate statDate;
    /**
     * 均值
     */
    private Double valAvg;
    /**
     * 最大值
     */
    private Double valMax;
    /**
     * 最小值
     */
    private Double valMin;
    /**
     * 标准差
     */
    private Double valStd;
    /**
     * 95 分位
     */
    private Double valP95;
    /**
     * 样本数
     */
    private Integer sampleCount;
    /**
     * 租户编号（框架自动填充）
     */
    @TableField(fill = FieldFill.INSERT)
    private Long tenantId;

}
