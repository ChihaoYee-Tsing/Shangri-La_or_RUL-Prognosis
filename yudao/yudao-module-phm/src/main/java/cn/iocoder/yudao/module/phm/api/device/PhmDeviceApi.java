package cn.iocoder.yudao.module.phm.api.device;

import cn.iocoder.yudao.module.phm.api.device.dto.PhmDeviceRespDTO;

/**
 * 设备台账对外（模块内其它切片）API
 *
 * <p>数据接入切片（{@code PhmIngestServiceImpl}）与告警切片可直接依赖本接口，
 * 避免依赖 controller 层 VO。
 *
 * <p>实现类 {@code PhmDeviceApiImpl} 仅做转发，业务规则仍以
 * {@code DeviceService} 为准（跨切片强约束接口）。
 *
 * @author PHM
 */
public interface PhmDeviceApi {

    /**
     * 获取设备信息
     *
     * @param id 设备编号
     * @return 设备信息，不存在返回 {@code null}
     */
    PhmDeviceRespDTO getDevice(Long id);

    /**
     * 校验设备存在；不存在抛 {@code DEVICE_NOT_EXISTS}
     *
     * @param id 设备编号
     * @return 设备信息
     */
    PhmDeviceRespDTO validateDeviceExists(Long id);

    /**
     * 累加设备累计运行小时（运行记录写入时调用）
     *
     * @param deviceId  设备编号
     * @param addHours  新增小时数，null 或 &lt;=0 时不处理
     */
    void updateAccumulatedHours(Long deviceId, Integer addHours);

}
