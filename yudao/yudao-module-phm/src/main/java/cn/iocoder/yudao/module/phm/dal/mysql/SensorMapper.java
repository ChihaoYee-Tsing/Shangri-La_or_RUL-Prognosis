package cn.iocoder.yudao.module.phm.dal.mysql;

import cn.iocoder.yudao.framework.mybatis.core.mapper.BaseMapperX;
import cn.iocoder.yudao.framework.mybatis.core.query.LambdaQueryWrapperX;
import cn.iocoder.yudao.module.phm.dal.dataobject.SensorDO;
import org.apache.ibatis.annotations.Mapper;

import java.util.List;

/**
 * PHM 传感器 / 测点 Mapper
 *
 * @author PHM
 */
@Mapper
public interface SensorMapper extends BaseMapperX<SensorDO> {

    /**
     * 查询设备下的全部测点
     *
     * @param deviceId 设备ID
     * @return 测点列表
     */
    default List<SensorDO> selectListByDeviceId(Long deviceId) {
        return selectList(new LambdaQueryWrapperX<SensorDO>()
                .eq(SensorDO::getDeviceId, deviceId)
                .orderByAsc(SensorDO::getId));
    }

    /**
     * 查询设备下启用的测点
     *
     * @param deviceId 设备ID
     * @return 测点列表
     */
    default List<SensorDO> selectListByDeviceIdAndEnabled(Long deviceId) {
        return selectList(new LambdaQueryWrapperX<SensorDO>()
                .eq(SensorDO::getDeviceId, deviceId)
                .eq(SensorDO::getEnabled, true)
                .orderByAsc(SensorDO::getId));
    }

    /**
     * 按测点编码查询
     *
     * @param sensorCode 测点编码
     * @return 测点，不存在返回 {@code null}
     */
    default SensorDO selectBySensorCode(String sensorCode) {
        return selectOne(SensorDO::getSensorCode, sensorCode);
    }

}
