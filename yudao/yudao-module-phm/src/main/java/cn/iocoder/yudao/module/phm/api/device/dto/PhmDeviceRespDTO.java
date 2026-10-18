package cn.iocoder.yudao.module.phm.api.device.dto;

import lombok.AllArgsConstructor;
import lombok.Builder;
import lombok.Data;
import lombok.NoArgsConstructor;

/**
 * 设备信息 DTO —— 供 PHM 模块内部（api 层）跨 Service 传递
 *
 * <p>不放在 controller 的 VO 中，避免 api 层依赖 controller 层。
 *
 * @author PHM
 */
@Data
@Builder
@NoArgsConstructor
@AllArgsConstructor
public class PhmDeviceRespDTO {

    /**
     * 主键
     */
    private Long id;
    /**
     * 设备编码
     */
    private String deviceCode;
    /**
     * 设备名称
     */
    private String deviceName;
    /**
     * 设备型号
     */
    private String deviceModel;
    /**
     * 设备类别
     */
    private String category;
    /**
     * 使用部门ID
     */
    private Long deptId;
    /**
     * 使用部门名称
     */
    private String deptName;
    /**
     * 生命周期阶段
     */
    private Integer lifecycleStage;
    /**
     * 设备状态
     */
    private Integer status;
    /**
     * 监测方式
     */
    private String monitorMode;
    /**
     * 重要度 1-5
     */
    private Integer importanceLevel;
    /**
     * 设计寿命（小时）
     */
    private Integer designLifeHours;
    /**
     * 累计运行小时
     */
    private Integer accumulatedHours;

}
