package cn.iocoder.yudao.module.phm.service.ingest;

import cn.iocoder.yudao.module.phm.controller.admin.ingest.vo.FaultRecordIngestReqVO;
import cn.iocoder.yudao.module.phm.controller.admin.ingest.vo.IngestRespVO;
import cn.iocoder.yudao.module.phm.controller.admin.ingest.vo.MaintenanceRecordIngestReqVO;
import cn.iocoder.yudao.module.phm.controller.admin.ingest.vo.MeasurementIngestReqVO;
import cn.iocoder.yudao.module.phm.controller.admin.ingest.vo.RunLogIngestReqVO;

/**
 * PHM 数据接入 Service 接口（供采集服务 / 边缘网关 / 算法服务回写）。
 *
 * <p>对应契约 §6：{@code /phm/ingest/measurement}、{@code /phm/ingest/run-log}、
 * {@code /phm/ingest/maintenance}、{@code /phm/ingest/fault}。
 *
 * @author PHM
 */
public interface PhmIngestService {

    /**
     * 批量写入测量数据。
     *
     * <p>校验规则：{@code value != null}（VO 层已做 {@code @NotNull}）、
     * {@code quality ∈ {0,1,2}}（缺省按 1 处理）、{@code ts != null}；
     * {@code sensorId}/{@code sensorCode} 至少一个能解析到测点，否则该条被拒绝。
     * 单条写库异常只累加 {@code rejected}，不影响其余数据。
     *
     * @param reqVO 批量测量数据
     * @return 接入结果（accepted/rejected）
     */
    IngestRespVO ingestMeasurement(MeasurementIngestReqVO reqVO);

    /**
     * 写入运行记录，并在成功后调用 {@code DeviceService.updateAccumulatedHours} 累加设备运行小时。
     *
     * @param reqVO 运行记录
     * @return 是否成功
     */
    Boolean ingestRunLog(RunLogIngestReqVO reqVO);

    /**
     * 写入维保记录。
     *
     * @param reqVO 维保记录
     * @return 维保记录主键
     */
    Long ingestMaintenance(MaintenanceRecordIngestReqVO reqVO);

    /**
     * 写入故障记录。
     *
     * @param reqVO 故障记录
     * @return 故障记录主键
     */
    Long ingestFault(FaultRecordIngestReqVO reqVO);

}
