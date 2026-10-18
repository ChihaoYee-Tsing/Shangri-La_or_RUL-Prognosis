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
 * PHM 传感器 / 测点 DO，对应表 {@code phm_sensor}
 *
 * @author PHM
 */
@TableName("phm_sensor")
@KeySequence("phm_sensor_seq")
@Data
@EqualsAndHashCode(callSuper = true)
@Builder
@NoArgsConstructor
@AllArgsConstructor
public class SensorDO extends BaseDO {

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
     * 测点编码，如 SLA-VIB-01
     */
    private String sensorCode;
    /**
     * 测点名称
     */
    private String sensorName;
    /**
     * 类型：VIBRATION 振动 / TEMPERATURE 温度 / CURRENT 电流 / SPEED 转速 / HUMIDITY 湿度 / SWITCH 开关量 / POWER 功率
     * 以及 v1.1 新增的 LIGHT 光强 / POSITION 位置位移 / PRESSURE 压力力扭矩 / VOLTAGE 电压 / TIME 时间类 / VISCOSITY 黏度
     * （权威定义见 algo/phm/paramspec.py 的 SENSOR_TYPES；本字段为字符串，无枚举类）
     */
    private String sensorType;
    /**
     * 指标键，如 rms / kurtosis / temp / current
     */
    private String metricKey;
    /**
     * 单位，如 mm/s、℃、A
     */
    private String unit;
    /**
     * 采样率（Hz），低频设备可为空
     */
    private Integer sampleRate;
    /**
     * 安装位置
     */
    private String position;
    /**
     * 正常范围 JSON {@code [min,max]}
     */
    private String normalRange;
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
