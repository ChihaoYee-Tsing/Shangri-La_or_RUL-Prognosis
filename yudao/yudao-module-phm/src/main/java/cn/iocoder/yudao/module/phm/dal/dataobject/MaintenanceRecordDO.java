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

import java.math.BigDecimal;
import java.time.LocalDateTime;

/**
 * PHM 维保记录 DO，对应表 {@code phm_maintenance_record}
 *
 * @author PHM
 */
@TableName("phm_maintenance_record")
@KeySequence("phm_maintenance_record_seq")
@Data
@EqualsAndHashCode(callSuper = true)
@Builder
@NoArgsConstructor
@AllArgsConstructor
public class MaintenanceRecordDO extends BaseDO {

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
     * 维保单号
     */
    private String maintNo;
    /**
     * 类型：INSPECT 点检 / MAINTAIN 保养 / REPAIR 维修 / REPLACE 更换 / CALIBRATE 校准
     *
     * 枚举 {@link cn.iocoder.yudao.module.phm.enums.MaintenanceTypeEnum}
     */
    private String maintType;
    /**
     * 是否计划内：1 是 0 否
     */
    private Integer planFlag;
    /**
     * 开始时间
     */
    private LocalDateTime startTime;
    /**
     * 结束时间
     */
    private LocalDateTime endTime;
    /**
     * 停机小时
     */
    private Double downtimeHours;
    /**
     * 费用
     */
    private BigDecimal cost;
    /**
     * 维保内容
     */
    private String content;
    /**
     * 更换备件
     */
    private String partsReplaced;
    /**
     * 关联故障ID
     */
    private Long faultId;
    /**
     * 执行人
     */
    private String executor;
    /**
     * 结果：OK 合格 / NG 不合格
     */
    private String result;
    /**
     * 来源：MANUAL 手工 / WORK_ORDER 工单 / IOT 自动
     */
    private String source;
    /**
     * 租户编号（框架自动填充）
     */
    @TableField(fill = FieldFill.INSERT)
    private Long tenantId;

}
