package cn.iocoder.yudao.module.phm.service.device;

import cn.iocoder.yudao.framework.common.pojo.PageResult;
import cn.iocoder.yudao.module.phm.controller.admin.device.vo.DevicePageReqVO;
import cn.iocoder.yudao.module.phm.controller.admin.device.vo.DeviceSaveReqVO;
import cn.iocoder.yudao.module.phm.dal.dataobject.DeviceDO;

import java.util.Collection;
import java.util.List;

/**
 * PHM 设备台账 Service
 *
 * <p><b>跨切片强约束接口：J1 与 J2 共用，方法签名禁止改名 / 改签名。</b>
 * J2 的数据接入切片（{@code PhmIngestServiceImpl}）需要
 * {@link #validateDeviceExists(Long)} 与 {@link #updateAccumulatedHours(Long, Integer)}。
 *
 * @author PHM
 */
public interface DeviceService {

    /**
     * 创建设备
     *
     * @param reqVO 新增信息
     * @return 设备编号
     */
    Long createDevice(DeviceSaveReqVO reqVO);

    /**
     * 更新设备
     *
     * @param reqVO 修改信息（必须含 id）
     */
    void updateDevice(DeviceSaveReqVO reqVO);

    /**
     * 删除设备
     *
     * @param id 设备编号
     */
    void deleteDevice(Long id);

    /**
     * 获取设备
     *
     * @param id 设备编号
     * @return 设备，<b>不存在返回 {@code null}</b>
     */
    DeviceDO getDevice(Long id);

    /**
     * 校验设备存在
     *
     * @param id 设备编号
     * @return 设备
     * @throws cn.iocoder.yudao.framework.common.exception.ServiceException 设备不存在时抛
     * {@code ErrorCodeConstants.DEVICE_NOT_EXISTS}
     */
    DeviceDO validateDeviceExists(Long id);

    /** Lock the device in the caller's transaction before reading ingestion data. */
    DeviceDO validateDeviceExistsForUpdate(Long id);

    /** Apply a signed correction for an already locked device. */
    void applyRunHoursDelta(DeviceDO device, long delta);

    /**
     * 设备分页查询
     *
     * @param reqVO 分页条件
     * @return 分页结果（排序 order by id desc）
     */
    PageResult<DeviceDO> getDevicePage(DevicePageReqVO reqVO);

    /**
     * 按主键集合批量查询设备
     *
     * @param ids 设备编号集合，为空时返回空列表
     * @return 设备列表
     */
    List<DeviceDO> getDeviceList(Collection<Long> ids);

    /**
     * 按类别查询设备
     *
     * @param category 设备类别
     * @return 设备列表
     */
    List<DeviceDO> getDeviceListByCategory(String category);

    /**
     * 查询「启用中」的设备
     *
     * <p>口径：{@code status != 5（停用）} 且 {@code lifecycle_stage not in (5 停用, 6 报废)}，
     * 供健康评分定时任务、告警扫描、大屏统计使用。
     *
     * @return 设备列表
     */
    List<DeviceDO> getEnabledDeviceList();

    /**
     * 累加设备累计运行小时（运行记录写入时调用）
     *
     * <p>{@code addHours} 为 {@code null} 或 ≤0 时直接返回；设备不存在时抛
     * {@code DEVICE_NOT_EXISTS}；累加结果不会小于 0。
     *
     * @param deviceId 设备编号
     * @param addHours 新增小时数
     */
    void updateAccumulatedHours(Long deviceId, Integer addHours);

}
