package cn.iocoder.yudao.module.phm.controller.admin.alarm;

import cn.iocoder.yudao.framework.common.pojo.CommonResult;
import cn.iocoder.yudao.framework.common.pojo.PageResult;
import cn.iocoder.yudao.module.phm.controller.admin.alarm.vo.AlarmHandleReqVO;
import cn.iocoder.yudao.module.phm.controller.admin.alarm.vo.AlarmPageReqVO;
import cn.iocoder.yudao.module.phm.controller.admin.alarm.vo.AlarmRespVO;
import cn.iocoder.yudao.module.phm.service.alarm.PhmAlarmService;
import cn.iocoder.yudao.module.phm.service.device.DeviceService;
import io.swagger.v3.oas.annotations.Operation;
import io.swagger.v3.oas.annotations.tags.Tag;
import jakarta.annotation.Resource;
import jakarta.validation.Valid;
import org.springframework.security.access.prepost.PreAuthorize;
import org.springframework.validation.annotation.Validated;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.PutMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.RestController;

import static cn.iocoder.yudao.framework.common.pojo.CommonResult.success;

/**
 * 管理后台 - PHM 健康告警。
 *
 * <p>接口路径与权限标识严格遵循 {@code docs/05-API契约.md} §5。
 *
 * @author PHM
 */
@Tag(name = "管理后台 - PHM 健康告警")
@RestController
@RequestMapping("/phm/alarm")
@Validated
public class PhmAlarmController {

    @Resource
    private PhmAlarmService phmAlarmService;

    @Resource
    private DeviceService deviceService;

    @PostMapping("/scan")
    @Operation(summary = "立即扫描一台设备的健康告警")
    @PreAuthorize("@ss.hasPermission('phm:alarm:handle')")
    public CommonResult<Integer> scanDevice(@RequestParam Long deviceId) {
        deviceService.validateDeviceExists(deviceId);
        return success(phmAlarmService.scanDevice(deviceId));
    }

    @GetMapping("/page")
    @Operation(summary = "获得健康告警分页")
    @PreAuthorize("@ss.hasPermission('phm:alarm:query')")
    public CommonResult<PageResult<AlarmRespVO>> getAlarmPage(@Valid AlarmPageReqVO pageReqVO) {
        return success(phmAlarmService.getAlarmPage(pageReqVO));
    }

    @PutMapping("/handle")
    @Operation(summary = "处理健康告警")
    @PreAuthorize("@ss.hasPermission('phm:alarm:handle')")
    public CommonResult<Boolean> handleAlarm(@Valid @RequestBody AlarmHandleReqVO reqVO) {
        return success(phmAlarmService.handleAlarm(reqVO));
    }

    @GetMapping("/unhandled-count")
    @Operation(summary = "获得未处理告警数量")
    @PreAuthorize("@ss.hasPermission('phm:alarm:query')")
    public CommonResult<Long> getUnhandledCount() {
        return success(phmAlarmService.getUnhandledCount());
    }

}
