package cn.iocoder.yudao.module.phm.service.health;

import cn.iocoder.yudao.framework.common.pojo.PageResult;
import cn.iocoder.yudao.module.phm.controller.admin.health.vo.HealthCalcReqVO;
import cn.iocoder.yudao.module.phm.controller.admin.health.vo.HealthIndexPageReqVO;
import cn.iocoder.yudao.module.phm.controller.admin.health.vo.HealthIndexRespVO;
import cn.iocoder.yudao.module.phm.controller.admin.health.vo.HealthIndexTrendVO;
import cn.iocoder.yudao.module.phm.controller.admin.health.vo.HealthOverviewVO;
import cn.iocoder.yudao.module.phm.dal.dataobject.HealthIndexDO;

import java.time.LocalDateTime;
import java.util.List;

/**
 * PHM 健康评分 Service
 *
 * <p>契约见 {@code docs/05-API契约.md} 第 2 节；算法细节见
 * {@code docs/06-代码规范与包结构.md} 第 5 节。
 *
 * @author PHM
 */
public interface HealthIndexService {

    /**
     * 健康评分分页查询
     *
     * @param reqVO 分页条件
     * @return 分页结果（含设备冗余字段，排序 order by id desc）
     */
    PageResult<HealthIndexRespVO> getHealthIndexPage(HealthIndexPageReqVO reqVO);

    /**
     * 查询设备最新一条健康评分
     *
     * @param deviceId 设备编号
     * @return 健康评分，无记录返回 {@code null}
     */
    HealthIndexRespVO getLatestHealthIndex(Long deviceId);

    /**
     * 查询设备最新一条健康评分原始 DO（供告警扫描等其它切片使用）
     *
     * @param deviceId 设备编号
     * @return DO，无记录返回 {@code null}
     */
    HealthIndexDO getLatestHealthIndexDO(Long deviceId);

    /**
     * 查询设备在时间区间内的健康评分原始 DO 列表（升序，供告警扫描 / 趋势分析使用）
     *
     * @param deviceId   设备编号
     * @param startTime  起始时间（可空）
     * @param endTime    截止时间（可空）
     * @return DO 列表
     */
    List<HealthIndexDO> getHealthIndexList(Long deviceId, LocalDateTime startTime, LocalDateTime endTime);

    /**
     * 健康评分趋势（按 granularity 聚合，当前支持 DAY）
     *
     * @param deviceId    设备编号
     * @param startTime   起始时间（可空）
     * @param endTime     截止时间（可空）
     * @param granularity 聚合粒度，默认 DAY
     * @return 趋势列表（按日期升序）
     */
    List<HealthIndexTrendVO> getHealthIndexTrend(Long deviceId, LocalDateTime startTime, LocalDateTime endTime,
                                                 String granularity);

    /**
     * 计算设备健康指数
     *
     * <p>流程：读取规则 → 取运行 / 维保 / 故障 / 环境 / 性能数据 → 五维度打分 →
     * 组合赋权（熵权 + AHP，α 自适应）→ 加权融合 → 等级与退化阶段判定 → 主要扣分项；
     * 若 {@code PhmAlgorithmClient.isEnabled()} 为 true 则调用算法服务，失败自动降级为内置计算。
     *
     * @param reqVO 计算请求
     * @return 健康评分结果（含 {@code id}，当 {@code save} 非 false 时已落库）
     * @throws cn.iocoder.yudao.framework.common.exception.ServiceException 设备不存在
     * （{@code DEVICE_NOT_EXISTS}）或缺少可用数据（{@code HEALTH_INDEX_NO_DATA}）时抛出
     */
    HealthIndexRespVO calculateHealthIndex(HealthCalcReqVO reqVO);

    /**
     * 设备健康总览（数据大屏 / 首页卡片）
     *
     * @return 总览数据
     */
    HealthOverviewVO getHealthOverview();

}
