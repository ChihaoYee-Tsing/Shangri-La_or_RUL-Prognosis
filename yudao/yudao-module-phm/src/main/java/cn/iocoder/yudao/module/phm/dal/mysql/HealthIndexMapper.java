package cn.iocoder.yudao.module.phm.dal.mysql;

import cn.iocoder.yudao.framework.common.pojo.PageResult;
import cn.iocoder.yudao.framework.mybatis.core.mapper.BaseMapperX;
import cn.iocoder.yudao.framework.mybatis.core.query.LambdaQueryWrapperX;
import cn.iocoder.yudao.module.phm.controller.admin.health.vo.HealthIndexPageReqVO;
import cn.iocoder.yudao.module.phm.dal.dataobject.HealthIndexDO;
import org.apache.ibatis.annotations.Mapper;

import java.time.LocalDateTime;
import java.util.List;

/**
 * PHM 健康指数结果 Mapper
 *
 * @author PHM
 */
@Mapper
public interface HealthIndexMapper extends BaseMapperX<HealthIndexDO> {

    /**
     * 分页查询健康评分
     *
     * @param reqVO 分页查询条件
     * @return 分页结果
     */
    default PageResult<HealthIndexDO> selectPage(HealthIndexPageReqVO reqVO) {
        return selectPage(reqVO, new LambdaQueryWrapperX<HealthIndexDO>()
                .eqIfPresent(HealthIndexDO::getDeviceId, reqVO.getDeviceId())
                .eqIfPresent(HealthIndexDO::getHealthLevel, reqVO.getHealthLevel())
                .betweenIfPresent(HealthIndexDO::getCalcTime, reqVO.getStartTime(), reqVO.getEndTime())
                .orderByDesc(HealthIndexDO::getCalcTime));
    }

    /**
     * 查询某设备的最新一条健康评分
     *
     * @param deviceId 设备ID
     * @return 最新健康评分，无记录返回 {@code null}
     */
    default HealthIndexDO selectLatestByDeviceId(Long deviceId) {
        return selectOne(new LambdaQueryWrapperX<HealthIndexDO>()
                .eq(HealthIndexDO::getDeviceId, deviceId)
                .orderByDesc(HealthIndexDO::getCalcTime)
                .last("LIMIT 1"));
    }

    /**
     * 查询某设备指定时间窗口内的健康评分（按计算时间升序），用于趋势图与退化序列组装
     *
     * @param deviceId 设备ID
     * @param begin    起始时间（含），可为 null
     * @param end      截止时间（含），可为 null
     * @return 健康评分列表（升序）
     */
    default List<HealthIndexDO> selectListByDeviceIdAndTime(Long deviceId, LocalDateTime begin, LocalDateTime end) {
        return selectList(new LambdaQueryWrapperX<HealthIndexDO>()
                .eq(HealthIndexDO::getDeviceId, deviceId)
                .betweenIfPresent(HealthIndexDO::getCalcTime, begin, end)
                .orderByAsc(HealthIndexDO::getCalcTime));
    }

    /**
     * 查询某设备最近 N 条健康评分（按计算时间降序）
     *
     * @param deviceId 设备ID
     * @param limit    条数
     * @return 健康评分列表（降序）
     */
    default List<HealthIndexDO> selectRecentListByDeviceId(Long deviceId, Integer limit) {
        return selectList(new LambdaQueryWrapperX<HealthIndexDO>()
                .eq(HealthIndexDO::getDeviceId, deviceId)
                .orderByDesc(HealthIndexDO::getCalcTime)
                .last("LIMIT " + (limit == null || limit <= 0 ? 30 : limit)));
    }

    /**
     * 查询一批设备的最新健康评分（用于首页/大屏概览）
     *
     * @return 全部健康评分（按计算时间降序），调用方自行取每台设备第一条
     */
    default List<HealthIndexDO> selectListOrderByCalcTimeDesc() {
        return selectList(new LambdaQueryWrapperX<HealthIndexDO>()
                .orderByDesc(HealthIndexDO::getCalcTime));
    }

}
