package cn.iocoder.yudao.module.phm.dal.mysql;

import cn.iocoder.yudao.framework.common.pojo.PageResult;
import cn.iocoder.yudao.framework.mybatis.core.mapper.BaseMapperX;
import cn.iocoder.yudao.framework.mybatis.core.query.LambdaQueryWrapperX;
import cn.iocoder.yudao.module.phm.controller.admin.model.vo.ModelPageReqVO;
import cn.iocoder.yudao.module.phm.dal.dataobject.PhmModelDO;
import org.apache.ibatis.annotations.Mapper;

import java.util.Collection;
import java.util.Collections;
import java.util.List;

/**
 * PHM 模型注册 Mapper
 *
 * @author PHM
 */
@Mapper
public interface PhmModelMapper extends BaseMapperX<PhmModelDO> {

    /**
     * 分页查询模型
     *
     * @param reqVO 分页查询条件
     * @return 分页结果
     */
    default PageResult<PhmModelDO> selectPage(ModelPageReqVO reqVO) {
        return selectPage(reqVO, new LambdaQueryWrapperX<PhmModelDO>()
                .likeIfPresent(PhmModelDO::getModelCode, reqVO.getModelCode())
                .eqIfPresent(PhmModelDO::getAlgorithmType, reqVO.getAlgorithmType())
                .eqIfPresent(PhmModelDO::getStatus, reqVO.getStatus())
                .eqIfPresent(PhmModelDO::getDeviceCategory, reqVO.getDeviceCategory())
                .orderByDesc(PhmModelDO::getId));
    }

    // 注意：按主键查询直接使用继承自 BaseMapper/BaseMapperX 的 selectById(id)，不要在此重复声明，
    // 否则默认方法会自我递归调用（StackOverflowError）。

    /**
     * 按模型编码查询（可能多版本，返回最新一条）
     *
     * @param modelCode 模型编码
     * @return 模型，不存在返回 {@code null}
     */
    default PhmModelDO selectByModelCode(String modelCode) {
        return selectOne(new LambdaQueryWrapperX<PhmModelDO>()
                .eq(PhmModelDO::getModelCode, modelCode)
                .orderByDesc(PhmModelDO::getId)
                .last("LIMIT 1"));
    }

    /**
     * 按模型编码 + 版本查询（唯一键 {@code uk_phm_model_code}）
     *
     * @param modelCode 模型编码
     * @param version   版本
     * @return 模型，不存在返回 {@code null}
     */
    default PhmModelDO selectByModelCodeAndVersion(String modelCode, String version) {
        return selectOne(new LambdaQueryWrapperX<PhmModelDO>()
                .eq(PhmModelDO::getModelCode, modelCode)
                .eq(PhmModelDO::getVersion, version)
                .last("LIMIT 1"));
    }

    /**
     * 查询某状态的全部模型
     *
     * @param status 状态
     * @return 模型列表
     */
    default List<PhmModelDO> selectListByStatus(Integer status) {
        return selectList(new LambdaQueryWrapperX<PhmModelDO>()
                .eqIfPresent(PhmModelDO::getStatus, status)
                .orderByDesc(PhmModelDO::getId));
    }

    /**
     * 查询某设备类别 + 状态的全部模型
     *
     * @param deviceCategory 设备类别，可为空（为空则不按类别过滤）
     * @param status         状态
     * @return 模型列表
     */
    default List<PhmModelDO> selectListByDeviceCategoryAndStatus(String deviceCategory, Integer status) {
        return selectList(new LambdaQueryWrapperX<PhmModelDO>()
                .eqIfPresent(PhmModelDO::getDeviceCategory, deviceCategory)
                .eqIfPresent(PhmModelDO::getStatus, status)
                .orderByDesc(PhmModelDO::getId));
    }

    /**
     * 查询该设备类别下已发布的模型（可能多条，取最新发布）
     *
     * @param deviceCategory 设备类别
     * @param publishedStatus 已发布状态值（{@code ModelStatusEnum.PUBLISHED.getStatus()}）
     * @return 模型列表（按 ID 倒序）
     */
    default List<PhmModelDO> selectPublishedListByDeviceCategory(String deviceCategory, Integer publishedStatus) {
        return selectList(new LambdaQueryWrapperX<PhmModelDO>()
                .eqIfPresent(PhmModelDO::getDeviceCategory, deviceCategory)
                .eq(PhmModelDO::getStatus, publishedStatus)
                .orderByDesc(PhmModelDO::getId));
    }

    /**
     * 查询某类别下除指定 ID 之外的指定状态模型（发布时把同类别其他已发布模型置为已训练）
     *
     * @param deviceCategory 设备类别
     * @param status         状态
     * @param excludeIds     需要排除的主键集合
     * @return 模型列表
     */
    default List<PhmModelDO> selectListByCategoryAndStatusExclude(String deviceCategory, Integer status,
                                                                  Collection<Long> excludeIds) {
        return selectList(new LambdaQueryWrapperX<PhmModelDO>()
                .eqIfPresent(PhmModelDO::getDeviceCategory, deviceCategory)
                .eq(PhmModelDO::getStatus, status)
                .notIn(PhmModelDO::getId, excludeIds == null || excludeIds.isEmpty()
                        ? Collections.singletonList(-1L) : excludeIds)
                .orderByDesc(PhmModelDO::getId));
    }

}
