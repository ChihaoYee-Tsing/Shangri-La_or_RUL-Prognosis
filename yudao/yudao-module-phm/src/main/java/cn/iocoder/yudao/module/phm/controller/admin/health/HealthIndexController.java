package cn.iocoder.yudao.module.phm.controller.admin.health;

import cn.iocoder.yudao.framework.common.pojo.CommonResult;
import cn.iocoder.yudao.framework.common.pojo.PageResult;
import cn.iocoder.yudao.module.phm.controller.admin.health.vo.HealthCalcReqVO;
import cn.iocoder.yudao.module.phm.controller.admin.health.vo.HealthIndexPageReqVO;
import cn.iocoder.yudao.module.phm.controller.admin.health.vo.HealthIndexRespVO;
import cn.iocoder.yudao.module.phm.controller.admin.health.vo.HealthIndexTrendVO;
import cn.iocoder.yudao.module.phm.controller.admin.health.vo.HealthOverviewVO;
import cn.iocoder.yudao.module.phm.service.health.HealthIndexService;
import io.swagger.v3.oas.annotations.Operation;
import io.swagger.v3.oas.annotations.Parameter;
import io.swagger.v3.oas.annotations.tags.Tag;
import jakarta.annotation.Resource;
import jakarta.validation.Valid;
import org.springframework.format.annotation.DateTimeFormat;
import org.springframework.security.access.prepost.PreAuthorize;
import org.springframework.validation.annotation.Validated;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.RestController;

import java.time.LocalDateTime;
import java.util.List;

import static cn.iocoder.yudao.framework.common.pojo.CommonResult.success;

/**
 * 管理后台 - PHM 健康评分
 *
 * <p>契约见 {@code docs/05-API契约.md} 第 2 节，共 5 个接口：
 * {@code page / latest / trend / calculate / overview}。
 *
 * @author PHM
 */
@Tag(name = "管理后台 - PHM 健康评分")
@RestController
@RequestMapping(HealthIndexController.PREFIX + "/phm/health-index")
@Validated
public class HealthIndexController {

    public static final String PREFIX = "";   // 新版由 WebProperties 统一加 /admin-api 前缀

    @Resource
    private HealthIndexService healthIndexService;

    @GetMapping("/page")
    @Operation(summary = "获得健康评分分页")
    @PreAuthorize("@ss.hasPermission('phm:health:query')")
    public CommonResult<PageResult<HealthIndexRespVO>> getHealthIndexPage(@Valid HealthIndexPageReqVO pageReqVO) {
        return success(healthIndexService.getHealthIndexPage(pageReqVO));
    }

    @GetMapping("/latest")
    @Operation(summary = "获得设备最新健康评分（无记录返回 null）")
    @Parameter(name = "deviceId", description = "设备编号", required = true, example = "1")
    @PreAuthorize("@ss.hasPermission('phm:health:query')")
    public CommonResult<HealthIndexRespVO> getLatestHealthIndex(@RequestParam("deviceId") Long deviceId) {
        return success(healthIndexService.getLatestHealthIndex(deviceId));
    }

    @GetMapping("/trend")
    @Operation(summary = "获得设备健康评分趋势")
    @Parameter(name = "deviceId", description = "设备编号", required = true, example = "1")
    @Parameter(name = "granularity", description = "聚合粒度，默认 DAY", example = "DAY")
    @PreAuthorize("@ss.hasPermission('phm:health:query')")
    public CommonResult<List<HealthIndexTrendVO>> getHealthIndexTrend(
            @RequestParam("deviceId") Long deviceId,
            @RequestParam(value = "startTime", required = false)
            @DateTimeFormat(pattern = "yyyy-MM-dd HH:mm:ss") LocalDateTime startTime,
            @RequestParam(value = "endTime", required = false)
            @DateTimeFormat(pattern = "yyyy-MM-dd HH:mm:ss") LocalDateTime endTime,
            @RequestParam(value = "granularity", required = false, defaultValue = "DAY") String granularity) {
        return success(healthIndexService.getHealthIndexTrend(deviceId, startTime, endTime, granularity));
    }

    @PostMapping("/calculate")
    @Operation(summary = "计算设备健康指数")
    @PreAuthorize("@ss.hasPermission('phm:health:calc')")
    public CommonResult<HealthIndexRespVO> calculateHealthIndex(@Valid @RequestBody HealthCalcReqVO reqVO) {
        return success(healthIndexService.calculateHealthIndex(reqVO));
    }

    @GetMapping("/overview")
    @Operation(summary = "获得设备健康总览（数据大屏）")
    @PreAuthorize("@ss.hasPermission('phm:health:query')")
    public CommonResult<HealthOverviewVO> getHealthOverview() {
        return success(healthIndexService.getHealthOverview());
    }

}
