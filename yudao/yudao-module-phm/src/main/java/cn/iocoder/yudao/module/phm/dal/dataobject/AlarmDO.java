package cn.iocoder.yudao.module.phm.dal.dataobject;

import cn.iocoder.yudao.framework.tenant.core.db.TenantBaseDO;
import com.baomidou.mybatisplus.annotation.KeySequence;
import com.baomidou.mybatisplus.annotation.TableId;
import com.baomidou.mybatisplus.annotation.TableName;
import lombok.*;

import java.time.LocalDateTime;

/**
 * PHM 健康告警 DO
 *
 * 对应表 {@code phm_alarm}（见 {@code yudao/sql/phm_schema.sql} 第 13 节），
 * 字段与表列一一对应（下划线转驼峰）。
 *
 * @author PHM
 */
@TableName("phm_alarm")
@KeySequence("phm_alarm_seq")
@Data
@EqualsAndHashCode(callSuper = true)
@Builder
@NoArgsConstructor
@AllArgsConstructor
public class AlarmDO extends TenantBaseDO {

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
     * 告警类型：HI_DROP|HI_LOW|RUL_SHORT|TREND_ABNORMAL|DATA_MISSING|FAULT_PREDICTED（{@code alarm_type}）
     *
     * 枚举 {@link cn.iocoder.yudao.module.phm.enums.AlarmTypeEnum}
     */
    private String alarmType;

    /**
     * 告警级别：1提示 2一般 3严重 4紧急（{@code level}）
     */
    private Integer level;

    /**
     * 告警内容（{@code message}）
     */
    private String message;

    /**
     * 触发时间（{@code trigger_time}）
     */
    private LocalDateTime triggerTime;

    /**
     * 触发值（{@code metric_value}）
     */
    private Double metricValue;

    /**
     * 阈值（{@code threshold}）
     */
    private Double threshold;

    /**
     * 状态：0未处理 1已处理 2已忽略（{@code status}）
     *
     * 枚举 {@link cn.iocoder.yudao.module.phm.enums.AlarmStatusEnum}
     */
    private Integer status;

    /**
     * 处理人ID（{@code handle_by}）
     */
    private Long handleBy;

    /**
     * 处理时间（{@code handle_time}）
     */
    private LocalDateTime handleTime;

    /**
     * 处理备注（{@code handle_remark}）
     */
    private String handleRemark;

}
