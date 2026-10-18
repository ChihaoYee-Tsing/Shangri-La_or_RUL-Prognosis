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
 * PHM 设备台账 DO，对应表 {@code phm_device}
 *
 * <p>字段与 {@code yudao/sql/phm_schema.sql} 一一对应（表字段驼峰化）。
 *
 * @author PHM
 */
@TableName("phm_device")
@KeySequence("phm_device_seq")
@Data
@EqualsAndHashCode(callSuper = true)
@Builder
@NoArgsConstructor
@AllArgsConstructor
public class DeviceDO extends BaseDO {

    /**
     * 主键
     */
    @TableId
    private Long id;
    /**
     * 设备编码，如 SLA
     */
    private String deviceCode;
    /**
     * 设备名称，如 光固化3D打印机
     */
    private String deviceName;
    /**
     * 设备型号，如 AsterRay
     */
    private String deviceModel;
    /**
     * 设备类别（旋转机械 / 增材制造 / 测量仪器 / 环境设备…），同时作为前端展示的 categoryName
     */
    private String category;
    /**
     * 使用部门ID
     */
    private Long deptId;
    /**
     * 使用部门名称（冗余，便于列表展示）
     */
    private String deptName;
    /**
     * 存放 / 安装位置
     */
    private String location;
    /**
     * 生命周期阶段：1 采购 2 入库 3 使用 4 维修 5 停用 6 报废
     *
     * 枚举 {@link cn.iocoder.yudao.module.phm.enums.LifecycleStageEnum}
     */
    private Integer lifecycleStage;
    /**
     * 设备状态：1 正常 2 关注 3 预警 4 故障 5 停用
     *
     * 枚举 {@link cn.iocoder.yudao.module.phm.enums.DeviceStatusEnum}
     */
    private Integer status;
    /**
     * 监测方式：HIGH_FREQ 高频振动 / LOW_FREQ 低频运行 / EVENT 仅事件型
     *
     * 枚举 {@link cn.iocoder.yudao.module.phm.enums.MonitorModeEnum}
     */
    private String monitorMode;
    /**
     * 重要度 1-5，5 最高
     */
    private Integer importanceLevel;
    /**
     * 采购日期
     */
    private LocalDate purchaseDate;
    /**
     * 投运日期
     */
    private LocalDate commissionDate;
    /**
     * 设计寿命（小时）
     */
    private Integer designLifeHours;
    /**
     * 累计运行小时
     */
    private Integer accumulatedHours;
    /**
     * 额定参数 JSON，如 {@code {"power":"3kW","speed":"12000rpm"}}
     *
     * <p>JSON 字段统一用 String 存储，Service 层用 JsonUtils 读写。
     */
    private String ratedParams;
    /**
     * 资产编号
     */
    private String assetNo;
    /**
     * 供应商
     */
    private String supplier;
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
