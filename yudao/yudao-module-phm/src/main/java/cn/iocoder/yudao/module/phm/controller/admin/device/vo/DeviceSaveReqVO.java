package cn.iocoder.yudao.module.phm.controller.admin.device.vo;

import io.swagger.v3.oas.annotations.media.Schema;
import jakarta.validation.constraints.NotEmpty;
import jakarta.validation.constraints.Size;
import lombok.Data;

import java.time.LocalDate;

/**
 * 管理后台 - PHM 设备新增/修改 Request VO
 *
 * @author PHM
 */
@Schema(description = "管理后台 - PHM 设备新增/修改 Request VO")
@Data
public class DeviceSaveReqVO {

    @Schema(description = "主键，新增时为空", example = "1")
    private Long id;

    @Schema(description = "设备编码", requiredMode = Schema.RequiredMode.REQUIRED, example = "SLA")
    @NotEmpty(message = "设备编码不能为空")
    @Size(max = 64, message = "设备编码长度不能超过 64")
    private String deviceCode;

    @Schema(description = "设备名称", requiredMode = Schema.RequiredMode.REQUIRED, example = "光固化3D打印机")
    @NotEmpty(message = "设备名称不能为空")
    @Size(max = 128, message = "设备名称长度不能超过 128")
    private String deviceName;

    @Schema(description = "设备型号", example = "AsterRay")
    private String deviceModel;

    @Schema(description = "设备类别", example = "增材制造设备")
    private String category;

    @Schema(description = "使用部门ID", example = "100")
    private Long deptId;

    @Schema(description = "使用部门名称", example = "总部")
    private String deptName;

    @Schema(description = "存放/安装位置", example = "3F-301")
    private String location;

    @Schema(description = "生命周期阶段：1采购 2入库 3使用 4维修 5停用 6报废", example = "3")
    private Integer lifecycleStage;

    @Schema(description = "设备状态：1正常 2关注 3预警 4故障 5停用", example = "1")
    private Integer status;

    @Schema(description = "监测方式：HIGH_FREQ/LOW_FREQ/EVENT", example = "LOW_FREQ")
    private String monitorMode;

    @Schema(description = "重要度 1-5，5 最高", example = "4")
    private Integer importanceLevel;

    @Schema(description = "采购日期", example = "2023-05-01")
    private LocalDate purchaseDate;

    @Schema(description = "投运日期", example = "2023-06-01")
    private LocalDate commissionDate;

    @Schema(description = "设计寿命（小时）", example = "20000")
    private Integer designLifeHours;

    @Schema(description = "累计运行小时", example = "4320")
    private Integer accumulatedHours;

    @Schema(description = "额定参数 JSON", example = "{\"power\":\"3kW\"}")
    private String ratedParams;

    @Schema(description = "资产编号")
    private String assetNo;

    @Schema(description = "供应商")
    private String supplier;

    @Schema(description = "备注")
    private String remark;

}
