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
 * PHM 设备运行记录（日）DO，对应表 {@code phm_run_log}
 *
 * <p>低频设备健康评分的主要数据源：run 维度（run_hours / start_count / load_ratio）、
 * env 维度（env_temp / env_humidity）与 MTBF 分母都取自本表。
 *
 * @author PHM
 */
@TableName("phm_run_log")
@KeySequence("phm_run_log_seq")
@Data
@EqualsAndHashCode(callSuper = true)
@Builder
@NoArgsConstructor
@AllArgsConstructor
public class RunLogDO extends BaseDO {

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
     * 运行日期
     */
    private LocalDate runDate;
    /**
     * 当日运行小时
     */
    private Double runHours;
    /**
     * 当日启停次数
     */
    private Integer startCount;
    /**
     * 平均负载率 0-1
     */
    private Double loadRatio;
    /**
     * 环境温度 ℃
     */
    private Double envTemp;
    /**
     * 环境湿度 %
     */
    private Double envHumidity;
    /**
     * 当日耗电 kWh
     */
    private Double powerKwh;
    /**
     * 当日产出（打印件数 / 测试次数等）
     */
    private Integer outputCount;
    /**
     * 是否异常日：1 是 0 否
     */
    private Integer abnormalFlag;
    /**
     * 备注
     */
    private String remark;
    /**
     * 租户编号（框架自动填充）
     */
    @TableField(fill = FieldFill.INSERT)
    private Long tenantId;

}
