package cn.iocoder.yudao.module.phm.controller.admin.ingest;

import cn.iocoder.yudao.framework.common.pojo.CommonResult;
import cn.iocoder.yudao.module.phm.controller.admin.ingest.vo.FaultRecordIngestReqVO;
import cn.iocoder.yudao.module.phm.controller.admin.ingest.vo.IngestRespVO;
import cn.iocoder.yudao.module.phm.controller.admin.ingest.vo.MaintenanceRecordIngestReqVO;
import cn.iocoder.yudao.module.phm.controller.admin.ingest.vo.MeasurementIngestReqVO;
import cn.iocoder.yudao.module.phm.controller.admin.ingest.vo.RunLogIngestReqVO;
import cn.iocoder.yudao.module.phm.service.ingest.PhmIngestService;
import io.swagger.v3.oas.annotations.Operation;
import io.swagger.v3.oas.annotations.tags.Tag;
import jakarta.annotation.Resource;
import jakarta.validation.Valid;
import org.springframework.security.access.prepost.PreAuthorize;
import org.springframework.validation.annotation.Validated;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;

import static cn.iocoder.yudao.framework.common.pojo.CommonResult.success;

/**
 * 管理后台 - PHM 数据接入（供采集服务 / 边缘网关 / 算法服务回写）。
 *
 * <p>接口路径严格遵循 {@code docs/05-API契约.md} §6。
 *
 * <p><b>权限说明</b>：契约 §0 的权限标识清单未列出 ingest 专用标识（它由网关/采集服务内部调用），
 * 为避免出现"未声明权限串"导致前端菜单与后端不一致，这里统一沿用
 * {@code phm:device:create}（写入类数据接入）——与设备台账的写权限同源，
 * 运维只需给采集服务账号授予该权限即可。如后续新增 {@code phm:ingest:write}，改动点仅本类 4 处注解。
 *
 * @author PHM
 */
@Tag(name = "管理后台 - PHM 数据接入")
@RestController
@RequestMapping("/phm/ingest")
@Validated
public class PhmIngestController {

    @Resource
    private PhmIngestService phmIngestService;

    @PostMapping("/measurement")
    @Operation(summary = "批量接入测量数据")
    @PreAuthorize("@ss.hasPermission('phm:device:create')")
    public CommonResult<IngestRespVO> ingestMeasurement(@Valid @RequestBody MeasurementIngestReqVO reqVO) {
        return success(phmIngestService.ingestMeasurement(reqVO));
    }

    @PostMapping("/run-log")
    @Operation(summary = "接入设备运行记录（写入后累加累计运行小时）")
    @PreAuthorize("@ss.hasPermission('phm:device:create')")
    public CommonResult<Boolean> ingestRunLog(@Valid @RequestBody RunLogIngestReqVO reqVO) {
        return success(phmIngestService.ingestRunLog(reqVO));
    }

    @PostMapping("/maintenance")
    @Operation(summary = "接入维保记录")
    @PreAuthorize("@ss.hasPermission('phm:device:create')")
    public CommonResult<Long> ingestMaintenance(@Valid @RequestBody MaintenanceRecordIngestReqVO reqVO) {
        return success(phmIngestService.ingestMaintenance(reqVO));
    }

    @PostMapping("/fault")
    @Operation(summary = "接入故障记录")
    @PreAuthorize("@ss.hasPermission('phm:device:create')")
    public CommonResult<Long> ingestFault(@Valid @RequestBody FaultRecordIngestReqVO reqVO) {
        return success(phmIngestService.ingestFault(reqVO));
    }

}
