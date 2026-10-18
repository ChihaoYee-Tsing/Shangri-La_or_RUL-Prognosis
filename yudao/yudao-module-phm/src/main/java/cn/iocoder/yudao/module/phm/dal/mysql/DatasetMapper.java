package cn.iocoder.yudao.module.phm.dal.mysql;

import cn.iocoder.yudao.framework.mybatis.core.mapper.BaseMapperX;
import cn.iocoder.yudao.framework.mybatis.core.query.LambdaQueryWrapperX;
import cn.iocoder.yudao.module.phm.dal.dataobject.DatasetDO;
import org.apache.ibatis.annotations.Mapper;

import java.util.List;

/**
 * PHM 数据集登记 Mapper
 *
 * @author PHM
 */
@Mapper
public interface DatasetMapper extends BaseMapperX<DatasetDO> {

    /**
     * 按数据集编码查询（唯一键 {@code uk_phm_dataset_code}）
     *
     * @param datasetCode 数据集编码
     * @return 数据集，不存在返回 {@code null}
     */
    default DatasetDO selectByDatasetCode(String datasetCode) {
        return selectOne(new LambdaQueryWrapperX<DatasetDO>()
                .eq(DatasetDO::getDatasetCode, datasetCode)
                .last("LIMIT 1"));
    }

    /**
     * 查询全部数据集（按 ID 倒序）
     *
     * @return 数据集列表
     */
    default List<DatasetDO> selectListOrderByIdDesc() {
        return selectList(new LambdaQueryWrapperX<DatasetDO>()
                .orderByDesc(DatasetDO::getId));
    }

    /**
     * 按设备类别查询数据集
     *
     * @param deviceCategory 设备类别
     * @return 数据集列表
     */
    default List<DatasetDO> selectListByDeviceCategory(String deviceCategory) {
        return selectList(new LambdaQueryWrapperX<DatasetDO>()
                .eqIfPresent(DatasetDO::getDeviceCategory, deviceCategory)
                .orderByDesc(DatasetDO::getId));
    }

    /**
     * 按来源查询数据集，如 NASA / FEMTO / XJTU / FIELD / SYNTHETIC
     *
     * @param source 数据来源
     * @return 数据集列表
     */
    default List<DatasetDO> selectListBySource(String source) {
        return selectList(new LambdaQueryWrapperX<DatasetDO>()
                .eqIfPresent(DatasetDO::getSource, source)
                .orderByDesc(DatasetDO::getId));
    }

}
