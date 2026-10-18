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
 * PHM 故障历史 DO，对应表 {@code phm_fault_record}
 *
 * @author PHM
 */
@TableName("phm_fault_record")
@KeySequence("phm_fault_record_seq")
@Data
@EqualsAndHashCode(callSuper = true)
@Builder
@NoArgsConstructor
@AllArgsConstructor
public class FaultRecordDO extends BaseDO {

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
     * 故障码
     */
    private String faultCode;
    /**
     * 故障名称
     */
    private String faultName;
    /**
     * 故障等级：1 轻微 2 一般 3 严重 4 致命
     *
     * 枚举 {@link cn.iocoder.yudao.module.phm.enums.FaultLevelEnum}
     */
    private Integer faultLevel;
    /**
     * 故障模式（FMEA：磨损 / 松动 / 过热 / 堵塞…）
     */
    private String faultMode;
    /**
     * 发生时间
     */
    private LocalDateTime occurTime;
    /**
     * 恢复时间
     */
    private LocalDateTime recoverTime;
    /**
     * 停机小时
     */
    private Double downtimeHours;
    /**
     * 原因
     */
    private String cause;
    /**
     * 处理措施
     */
    private String solution;
    /**
     * 租户编号（框架自动填充）
     */
    @TableField(fill = FieldFill.INSERT)
    private Long tenantId;

}
