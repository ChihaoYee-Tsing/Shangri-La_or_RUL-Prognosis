package cn.iocoder.yudao.module.phm.service.device;

import cn.iocoder.yudao.framework.common.pojo.PageResult;
import cn.iocoder.yudao.module.phm.controller.admin.device.vo.DevicePageReqVO;
import cn.iocoder.yudao.module.phm.controller.admin.device.vo.DeviceSaveReqVO;
import cn.iocoder.yudao.module.phm.convert.DeviceConvert;
import cn.iocoder.yudao.module.phm.dal.dataobject.DeviceDO;
import cn.iocoder.yudao.module.phm.dal.mysql.DeviceMapper;
import cn.iocoder.yudao.module.phm.enums.DeviceStatusEnum;
import cn.iocoder.yudao.module.phm.enums.LifecycleStageEnum;
import cn.iocoder.yudao.module.phm.enums.MonitorModeEnum;
import jakarta.annotation.Resource;
import lombok.extern.slf4j.Slf4j;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;
import org.springframework.validation.annotation.Validated;

import java.util.Collection;
import java.util.Collections;
import java.util.List;

import static cn.iocoder.yudao.framework.common.exception.util.ServiceExceptionUtil.exception;
import static cn.iocoder.yudao.module.phm.enums.ErrorCodeConstants.DEVICE_CODE_DUPLICATE;
import static cn.iocoder.yudao.module.phm.enums.ErrorCodeConstants.DEVICE_NOT_EXISTS;

/**
 * PHM 设备台账 Service 实现
 *
 * @author PHM
 */
@Service
@Validated
@Slf4j
public class DeviceServiceImpl implements DeviceService {

    /**
     * 默认重要度
     */
    private static final int DEFAULT_IMPORTANCE_LEVEL = 3;

    @Resource
    private DeviceMapper deviceMapper;

    @Override
    @Transactional(rollbackFor = Exception.class)
    public Long createDevice(DeviceSaveReqVO reqVO) {
        validateDeviceCodeUnique(null, reqVO.getDeviceCode());
        DeviceDO device = DeviceConvert.INSTANCE.convert(reqVO);
        applyDefaultValue(device);
        deviceMapper.insert(device);
        return device.getId();
    }

    @Override
    @Transactional(rollbackFor = Exception.class)
    public void updateDevice(DeviceSaveReqVO reqVO) {
        validateDeviceExists(reqVO.getId());
        validateDeviceCodeUnique(reqVO.getId(), reqVO.getDeviceCode());
        DeviceDO device = DeviceConvert.INSTANCE.convert(reqVO);
        // 避免把 NOT NULL 字段更新为空
        if (device.getLifecycleStage() == null) {
            device.setLifecycleStage(LifecycleStageEnum.IN_USE.getStage());
        }
        if (device.getStatus() == null) {
            device.setStatus(DeviceStatusEnum.NORMAL.getStatus());
        }
        if (device.getAccumulatedHours() == null) {
            device.setAccumulatedHours(0);
        }
        deviceMapper.updateById(device);
    }

    @Override
    @Transactional(rollbackFor = Exception.class)
    public void deleteDevice(Long id) {
        validateDeviceExists(id);
        deviceMapper.deleteById(id);
    }

    @Override
    public DeviceDO getDevice(Long id) {
        if (id == null) {
            return null;
        }
        return deviceMapper.selectById(id);
    }

    @Override
    public DeviceDO validateDeviceExists(Long id) {
        DeviceDO device = getDevice(id);
        if (device == null) {
            throw exception(DEVICE_NOT_EXISTS);
        }
        return device;
    }

    @Override
    public DeviceDO validateDeviceExistsForUpdate(Long id) {
        DeviceDO device = deviceMapper.selectByIdForUpdate(id);
        if (device == null) {
            throw exception(DEVICE_NOT_EXISTS);
        }
        return device;
    }

    @Override
    public PageResult<DeviceDO> getDevicePage(DevicePageReqVO reqVO) {
        return deviceMapper.selectPage(reqVO);
    }

    @Override
    public List<DeviceDO> getDeviceList(Collection<Long> ids) {
        if (ids == null || ids.isEmpty()) {
            return Collections.emptyList();
        }
        return deviceMapper.selectListByIds(ids);
    }

    @Override
    public List<DeviceDO> getDeviceListByCategory(String category) {
        if (category == null || category.isEmpty()) {
            return Collections.emptyList();
        }
        return deviceMapper.selectListByCategory(category);
    }

    @Override
    public List<DeviceDO> getEnabledDeviceList() {
        return deviceMapper.selectEnabledList();
    }

    @Override
    @Transactional(rollbackFor = Exception.class)
    public void updateAccumulatedHours(Long deviceId, Integer addHours) {
        if (deviceId == null || addHours == null || addHours <= 0) {
            return;
        }
        applyRunHoursDelta(validateDeviceExistsForUpdate(deviceId), addHours);
    }

    @Override
    public void applyRunHoursDelta(DeviceDO device, long delta) {
        if (delta == 0) {
            return;
        }
        int current = device.getAccumulatedHours() == null ? 0 : device.getAccumulatedHours();
        DeviceDO updateObj = new DeviceDO();
        updateObj.setId(device.getId());
        updateObj.setAccumulatedHours(Math.toIntExact(Math.max(0L, current + delta)));
        deviceMapper.updateById(updateObj);
        log.info("[updateAccumulatedHours][设备({}) 累计运行小时 {} -> {}]",
                device.getId(), current, updateObj.getAccumulatedHours());
    }

    /**
     * 校验设备编码唯一
     *
     * @param id         设备编号，新增时传 {@code null}
     * @param deviceCode 设备编码
     */
    private void validateDeviceCodeUnique(Long id, String deviceCode) {
        if (deviceCode == null || deviceCode.isEmpty()) {
            return;
        }
        DeviceDO device = deviceMapper.selectByDeviceCode(deviceCode);
        if (device == null) {
            return;
        }
        if (id == null || !device.getId().equals(id)) {
            throw exception(DEVICE_CODE_DUPLICATE);
        }
    }

    /**
     * 补齐数据库默认值（避免 MP 只在非 null 时写入导致的条件查询歧义）
     */
    private void applyDefaultValue(DeviceDO device) {
        if (device.getLifecycleStage() == null) {
            device.setLifecycleStage(LifecycleStageEnum.IN_USE.getStage());
        }
        if (device.getStatus() == null) {
            device.setStatus(DeviceStatusEnum.NORMAL.getStatus());
        }
        if (device.getMonitorMode() == null) {
            device.setMonitorMode(MonitorModeEnum.LOW_FREQ.getMode());
        }
        if (device.getImportanceLevel() == null) {
            device.setImportanceLevel(DEFAULT_IMPORTANCE_LEVEL);
        }
        if (device.getAccumulatedHours() == null) {
            device.setAccumulatedHours(0);
        }
    }

}
