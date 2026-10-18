package cn.iocoder.yudao.module.phm.controller.admin.device.vo;

import cn.idev.excel.annotation.ExcelIgnoreUnannotated;
import cn.idev.excel.annotation.ExcelProperty;
import cn.idev.excel.annotation.format.DateTimeFormat;
import io.swagger.v3.oas.annotations.media.Schema;
import lombok.Data;

import java.time.LocalDate;
import java.time.LocalDateTime;

/**
 * 管理后台 - PHM 设备 Response VO
 *
 * <p>字段与契约 {@code docs/05-API契约.md} 第 1 节 {@code DeviceRespVO} 逐字一致，
 * 含前端展示所需的 {@code categoryName / lifecycleStageName / statusName / deptName}。
 *
 * @author PHM
 */
@Schema(description = "管理后台 - PHM 设备 Response VO")
@Data
@ExcelIgnoreUnannotated
public class DeviceRespVO {

    @Schema(description = "主键", example = "1")
    @ExcelProperty("设备编号")
    private Long id;

    @Schema(description = "设备编码", example = "SLA")
    @ExcelProperty("设备编码")
    private String deviceCode;

    @Schema(description = "设备名称", example = "光固化3D打印机")
    @ExcelProperty("设备名称")
    private String deviceName;

    @Schema(description = "设备型号", example = "AsterRay")
    @ExcelProperty("设备型号")
    private String deviceModel;

    @Schema(description = "设备类别", example = "增材制造设备")
    private String category;

    @Schema(description = "设备类别名（与 category 同值，供前端字典列展示）", example = "增材制造设备")
    @ExcelProperty("设备类别")
    private String categoryName;

    @Schema(description = "使用部门ID", example = "100")
    private Long deptId;

    @Schema(description = "使用部门名称", example = "总部")
    @ExcelProperty("使用部门")
    private String deptName;

    @Schema(description = "存放/安装位置", example = "3F-301")
    private String location;

    @Schema(description = "生命周期阶段：1采购 2入库 3使用 4维修 5停用 6报废", example = "3")
    private Integer lifecycleStage;

    @Schema(description = "生命周期阶段名", example = "使用")
    @ExcelProperty("生命周期阶段")
    private String lifecycleStageName;

    @Schema(description = "设备状态：1正常 2关注 3预警 4故障 5停用", example = "1")
    private Integer status;

    @Schema(description = "设备状态名", example = "正常")
    @ExcelProperty("设备状态")
    private String statusName;

    @Schema(description = "重要度 1-5，5 最高", example = "4")
    private Integer importanceLevel;

    @Schema(description = "监测方式：HIGH_FREQ/LOW_FREQ/EVENT", example = "LOW_FREQ")
    private String monitorMode;

    @Schema(description = "采购日期", example = "2023-05-01")
    @ExcelProperty("采购日期")
    @DateTimeFormat("yyyy-MM-dd")
    private LocalDate purchaseDate;

    @Schema(description = "投运日期", example = "2023-06-01")
    @ExcelProperty("投运日期")
    @DateTimeFormat("yyyy-MM-dd")
    private LocalDate commissionDate;

    @Schema(description = "设计寿命（小时）", example = "20000")
    @ExcelProperty("设计寿命(h)")
    private Integer designLifeHours;

    @Schema(description = "累计运行小时", example = "4320")
    @ExcelProperty("累计运行(h)")
    private Integer accumulatedHours;

    @Schema(description = "额定参数 JSON")
    private String ratedParams;

    @Schema(description = "资产编号")
    private String assetNo;

    @Schema(description = "供应商")
    private String supplier;

    @Schema(description = "备注")
    @ExcelProperty("备注")
    private String remark;

    @Schema(description = "创建时间", example = "2026-01-01 10:00:00")
    private LocalDateTime createTime;

}
