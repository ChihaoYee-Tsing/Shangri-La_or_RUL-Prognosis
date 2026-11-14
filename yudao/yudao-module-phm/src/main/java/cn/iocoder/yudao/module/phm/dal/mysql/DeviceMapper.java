package cn.iocoder.yudao.module.phm.dal.mysql;

import cn.iocoder.yudao.framework.common.pojo.PageResult;
import cn.iocoder.yudao.framework.mybatis.core.mapper.BaseMapperX;
import cn.iocoder.yudao.framework.mybatis.core.query.LambdaQueryWrapperX;
import cn.iocoder.yudao.module.phm.controller.admin.device.vo.DevicePageReqVO;
import cn.iocoder.yudao.module.phm.dal.dataobject.DeviceDO;
import cn.iocoder.yudao.module.phm.enums.DeviceStatusEnum;
import cn.iocoder.yudao.module.phm.enums.LifecycleStageEnum;
import org.apache.ibatis.annotations.Mapper;

import java.util.Collection;
import java.util.List;

/**
 * PHM 设备台账 Mapper
 *
 * @author PHM
 */
@Mapper
public interface DeviceMapper extends BaseMapperX<DeviceDO> {

    /** Serialize PHM ingestion per tenant and device. Must run inside a transaction. */
    default DeviceDO selectByIdForUpdate(Long id) {
        return selectOne(new LambdaQueryWrapperX<DeviceDO>()
                .eq(DeviceDO::getId, id).last("FOR UPDATE"));
    }

    /**
     * 按设备编码查询（未删除、当前租户）
     *
     * @param deviceCode 设备编码
     * @return 设备，不存在返回 {@code null}
     */
    default DeviceDO selectByDeviceCode(String deviceCode) {
        return selectOne(DeviceDO::getDeviceCode, deviceCode);
    }

    /**
     * 设备分页查询
     *
     * <p>排序固定为 {@code orderByDesc(id)}，与契约「列表按 id 倒序」一致。
     *
     * @param reqVO 分页查询条件
     * @return 分页结果
     */
    default PageResult<DeviceDO> selectPage(DevicePageReqVO reqVO) {
        return selectPage(reqVO, new LambdaQueryWrapperX<DeviceDO>()
                .likeIfPresent(DeviceDO::getDeviceCode, reqVO.getDeviceCode())
                .likeIfPresent(DeviceDO::getDeviceName, reqVO.getDeviceName())
                .eqIfPresent(DeviceDO::getCategory, reqVO.getCategory())
                .eqIfPresent(DeviceDO::getLifecycleStage, reqVO.getLifecycleStage())
                .eqIfPresent(DeviceDO::getStatus, reqVO.getStatus())
                .eqIfPresent(DeviceDO::getDeptId, reqVO.getDeptId())
                .orderByDesc(DeviceDO::getId));
    }

    /**
     * 按设备类别查询
     *
     * @param category 设备类别
     * @return 设备列表
     */
    default List<DeviceDO> selectListByCategory(String category) {
        return selectList(new LambdaQueryWrapperX<DeviceDO>()
                .eq(DeviceDO::getCategory, category)
                .orderByDesc(DeviceDO::getId));
    }

    /**
     * 按主键集合查询
     *
     * @param ids 主键集合
     * @return 设备列表
     */
    default List<DeviceDO> selectListByIds(Collection<Long> ids) {
        return selectList(new LambdaQueryWrapperX<DeviceDO>()
                .in(DeviceDO::getId, ids)
                .orderByDesc(DeviceDO::getId));
    }

    /**
     * 查询「启用中」的设备：状态非停用，且生命周期阶段非停用 / 报废
     *
     * @return 设备列表
     */
    default List<DeviceDO> selectEnabledList() {
        return selectList(new LambdaQueryWrapperX<DeviceDO>()
                .ne(DeviceDO::getStatus, DeviceStatusEnum.DISABLED.getStatus())
                .notIn(DeviceDO::getLifecycleStage,
                        LifecycleStageEnum.SUSPENDED.getStage(), LifecycleStageEnum.SCRAPPED.getStage())
                .orderByDesc(DeviceDO::getId));
    }

}
