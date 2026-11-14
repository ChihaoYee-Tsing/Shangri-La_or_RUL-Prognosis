package cn.iocoder.yudao.module.phm.api.device;

import cn.iocoder.yudao.module.phm.api.device.dto.PhmDeviceRespDTO;
import cn.iocoder.yudao.module.phm.dal.dataobject.DeviceDO;
import cn.iocoder.yudao.module.phm.service.device.DeviceService;
import jakarta.annotation.Resource;
import org.springframework.stereotype.Service;
import org.springframework.validation.annotation.Validated;

/**
 * 设备台账对外 API 实现
 *
 * @author PHM
 */
@Service
@Validated
public class PhmDeviceApiImpl implements PhmDeviceApi {

    @Resource
    private DeviceService deviceService;

    @Override
    public PhmDeviceRespDTO getDevice(Long id) {
        return convert(deviceService.getDevice(id));
    }

    @Override
    public PhmDeviceRespDTO validateDeviceExists(Long id) {
        return convert(deviceService.validateDeviceExists(id));
    }

    @Override
    public void updateAccumulatedHours(Long deviceId, Integer addHours) {
        deviceService.updateAccumulatedHours(deviceId, addHours);
    }

    private static PhmDeviceRespDTO convert(DeviceDO device) {
        if (device == null) {
            return null;
        }
        return PhmDeviceRespDTO.builder()
                .id(device.getId())
                .deviceCode(device.getDeviceCode())
                .deviceName(device.getDeviceName())
                .deviceModel(device.getDeviceModel())
                .category(device.getCategory())
                .deptId(device.getDeptId())
                .deptName(device.getDeptName())
                .lifecycleStage(device.getLifecycleStage())
                .status(device.getStatus())
                .monitorMode(device.getMonitorMode())
                .importanceLevel(device.getImportanceLevel())
                .designLifeHours(device.getDesignLifeHours())
                .accumulatedHours(device.getAccumulatedHours())
                .build();
    }

}
