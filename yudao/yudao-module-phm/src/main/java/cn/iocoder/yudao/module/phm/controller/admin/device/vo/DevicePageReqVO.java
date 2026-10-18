package cn.iocoder.yudao.module.phm.controller.admin.device.vo;

import cn.iocoder.yudao.framework.common.pojo.PageParam;
import io.swagger.v3.oas.annotations.media.Schema;
import lombok.Data;
import lombok.EqualsAndHashCode;
import lombok.ToString;

/**
 * 管理后台 - PHM 设备分页 Request VO
 *
 * <p>对应契约 {@code GET /admin-api/phm/device/page}：
 * {@code pageNo,pageSize,deviceCode,deviceName,category,lifecycleStage,status,deptId}
 *
 * @author PHM
 */
@Schema(description = "管理后台 - PHM 设备分页 Request VO")
@Data
@EqualsAndHashCode(callSuper = true)
@ToString(callSuper = true)
public class DevicePageReqVO extends PageParam {

    @Schema(description = "设备编码，模糊匹配", example = "SLA")
    private String deviceCode;

    @Schema(description = "设备名称，模糊匹配", example = "光固化3D打印机")
    private String deviceName;

    @Schema(description = "设备类别", example = "增材制造设备")
    private String category;

    @Schema(description = "生命周期阶段：1采购 2入库 3使用 4维修 5停用 6报废", example = "3")
    private Integer lifecycleStage;

    @Schema(description = "设备状态：1正常 2关注 3预警 4故障 5停用", example = "1")
    private Integer status;

    @Schema(description = "使用部门ID", example = "100")
    private Long deptId;

}
