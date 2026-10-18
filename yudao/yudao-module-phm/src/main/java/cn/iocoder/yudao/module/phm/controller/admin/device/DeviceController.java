package cn.iocoder.yudao.module.phm.controller.admin.device;

import cn.iocoder.yudao.framework.common.pojo.CommonResult;
import cn.iocoder.yudao.framework.common.pojo.PageParam;
import cn.iocoder.yudao.framework.common.pojo.PageResult;
import cn.iocoder.yudao.framework.excel.core.util.ExcelUtils;
import cn.iocoder.yudao.module.phm.controller.admin.device.vo.DevicePageReqVO;
import cn.iocoder.yudao.module.phm.controller.admin.device.vo.DeviceRespVO;
import cn.iocoder.yudao.module.phm.controller.admin.device.vo.DeviceSaveReqVO;
import cn.iocoder.yudao.module.phm.convert.DeviceConvert;
import cn.iocoder.yudao.module.phm.dal.dataobject.DeviceDO;
import cn.iocoder.yudao.module.phm.service.device.DeviceService;
import io.swagger.v3.oas.annotations.Operation;
import io.swagger.v3.oas.annotations.Parameter;
import io.swagger.v3.oas.annotations.tags.Tag;
import jakarta.annotation.Resource;
import jakarta.servlet.http.HttpServletResponse;
import jakarta.validation.Valid;
import org.springframework.security.access.prepost.PreAuthorize;
import org.springframework.validation.annotation.Validated;
import org.springframework.web.bind.annotation.DeleteMapping;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.PutMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.RestController;

import java.io.IOException;
import java.util.List;

import static cn.iocoder.yudao.framework.common.pojo.CommonResult.success;

/**
 * 管理后台 - PHM 设备台账
 *
 * <p>契约见 {@code docs/05-API契约.md} 第 1 节：
 * {@code page / get / simple-list / create / update / delete / export-excel}。
 *
 * <p>权限说明：契约 {@code docs/05-API契约.md} 第 0 节为设备台账只定义了
 * {@code phm:device:query} 与 {@code phm:device:create} 两个标识，因此写操作（create/update/delete）
 * 统一使用 {@code phm:device:create}。
 *
 * @author PHM
 */
@Tag(name = "管理后台 - PHM 设备台账")
@RestController
@RequestMapping(DeviceController.PREFIX + "/phm/device")
@Validated
public class DeviceController {

    public static final String PREFIX = "";   // 新版由 WebProperties 统一加 /admin-api 前缀

    @Resource
    private DeviceService deviceService;

    @GetMapping("/page")
    @Operation(summary = "获得设备分页")
    @PreAuthorize("@ss.hasPermission('phm:device:query')")
    public CommonResult<PageResult<DeviceRespVO>> getDevicePage(@Valid DevicePageReqVO pageReqVO) {
        PageResult<DeviceDO> pageResult = deviceService.getDevicePage(pageReqVO);
        return success(DeviceConvert.INSTANCE.convertPage(pageResult));
    }

    @GetMapping("/get")
    @Operation(summary = "获得设备")
    @Parameter(name = "id", description = "设备编号", required = true, example = "1")
    @PreAuthorize("@ss.hasPermission('phm:device:query')")
    public CommonResult<DeviceRespVO> getDevice(@RequestParam("id") Long id) {
        DeviceDO device = deviceService.getDevice(id);
        return success(DeviceConvert.INSTANCE.convert(device));
    }

    @GetMapping("/simple-list")
    @Operation(summary = "获得设备精简列表（按类别过滤）")
    @Parameter(name = "category", description = "设备类别", example = "增材制造设备")
    @PreAuthorize("@ss.hasPermission('phm:device:query')")
    public CommonResult<List<DeviceRespVO>> getDeviceSimpleList(
            @RequestParam(value = "category", required = false) String category) {
        List<DeviceDO> list = category == null || category.isEmpty()
                ? deviceService.getEnabledDeviceList() : deviceService.getDeviceListByCategory(category);
        return success(DeviceConvert.INSTANCE.convertList(list));
    }

    @PostMapping("/create")
    @Operation(summary = "创建设备")
    @PreAuthorize("@ss.hasPermission('phm:device:create')")
    public CommonResult<Long> createDevice(@Valid @RequestBody DeviceSaveReqVO createReqVO) {
        return success(deviceService.createDevice(createReqVO));
    }

    @PutMapping("/update")
    @Operation(summary = "更新设备")
    @PreAuthorize("@ss.hasPermission('phm:device:update')")
    public CommonResult<Boolean> updateDevice(@Valid @RequestBody DeviceSaveReqVO updateReqVO) {
        deviceService.updateDevice(updateReqVO);
        return success(true);
    }

    @DeleteMapping("/delete")
    @Operation(summary = "删除设备")
    @Parameter(name = "id", description = "设备编号", required = true, example = "1")
    @PreAuthorize("@ss.hasPermission('phm:device:delete')")
    public CommonResult<Boolean> deleteDevice(@RequestParam("id") Long id) {
        deviceService.deleteDevice(id);
        return success(true);
    }

    @GetMapping("/export-excel")
    @Operation(summary = "导出设备 Excel")
    @PreAuthorize("@ss.hasPermission('phm:device:export')")
    public void exportDeviceExcel(@Valid DevicePageReqVO pageReqVO, HttpServletResponse response) throws IOException {
        pageReqVO.setPageSize(PageParam.PAGE_SIZE_NONE);
        List<DeviceDO> list = deviceService.getDevicePage(pageReqVO).getList();
        ExcelUtils.write(response, "PHM设备.xlsx", "数据", DeviceRespVO.class, DeviceConvert.INSTANCE.convertList(list));
    }

}
