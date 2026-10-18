package cn.iocoder.yudao.module.phm.service.ingest;

import cn.iocoder.yudao.module.phm.controller.admin.ingest.vo.FaultRecordIngestReqVO;
import cn.iocoder.yudao.module.phm.controller.admin.ingest.vo.IngestRespVO;
import cn.iocoder.yudao.module.phm.controller.admin.ingest.vo.MaintenanceRecordIngestReqVO;
import cn.iocoder.yudao.module.phm.controller.admin.ingest.vo.MeasurementIngestReqVO;
import cn.iocoder.yudao.module.phm.controller.admin.ingest.vo.RunLogIngestReqVO;
import cn.iocoder.yudao.module.phm.dal.dataobject.FaultRecordDO;
import cn.iocoder.yudao.module.phm.dal.dataobject.MaintenanceRecordDO;
import cn.iocoder.yudao.module.phm.dal.dataobject.MeasurementDO;
import cn.iocoder.yudao.module.phm.dal.dataobject.RunLogDO;
import cn.iocoder.yudao.module.phm.dal.dataobject.SensorDO;
import cn.iocoder.yudao.module.phm.dal.mysql.FaultRecordMapper;
import cn.iocoder.yudao.module.phm.dal.mysql.MaintenanceRecordMapper;
import cn.iocoder.yudao.module.phm.dal.mysql.MeasurementMapper;
import cn.iocoder.yudao.module.phm.dal.mysql.RunLogMapper;
import cn.iocoder.yudao.module.phm.dal.mysql.SensorMapper;
import cn.iocoder.yudao.module.phm.service.device.DeviceService;
import jakarta.annotation.Resource;
import lombok.extern.slf4j.Slf4j;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;
import org.springframework.validation.annotation.Validated;

import java.util.HashMap;
import java.util.Map;

/**
 * PHM 数据接入 Service 实现。
 *
 * <h2>1. 测量数据（{@code phm_measurement}，窄表）</h2>
 * <ul>
 *   <li>测点解析：{@code sensorId} 优先；否则按 {@code sensorCode} + {@code deviceId} 反查 {@code phm_sensor}；</li>
 *   <li>校验：{@code ts}/{@code value} 非空、{@code quality ∈ {0,1,2}}（缺省 1）、测点必须能解析；</li>
 *   <li>{@code metricKey} 缺省时取测点的 {@code metric_key}；</li>
 *   <li>逐条写入，单条失败只累加 {@code rejected} 并记录原因，不影响其余数据（边缘网关网络抖动场景）。</li>
 * </ul>
 *
 * <h2>2. 运行记录（{@code phm_run_log}）</h2>
 * 按 {@code (device_id, run_date)} 幂等 upsert（同一天重复上报覆盖当日数据），
 * 写入成功后调用 {@link DeviceService#updateAccumulatedHours(Long, Integer)} 累加设备累计运行小时
 * —— 这正是 {@code HiCalculator} 计算"运行状态"维度得分的输入。
 *
 * @author PHM
 */
@Slf4j
@Service
@Validated
public class PhmIngestServiceImpl implements PhmIngestService {

    /** 允许的测量质量取值 */
    private static final int[] VALID_QUALITY = {0, 1, 2};

    @Resource
    private MeasurementMapper measurementMapper;

    @Resource
    private SensorMapper sensorMapper;

    @Resource
    private RunLogMapper runLogMapper;

    @Resource
    private MaintenanceRecordMapper maintenanceRecordMapper;

    @Resource
    private FaultRecordMapper faultRecordMapper;

    @Resource
    private DeviceService deviceService;

    // ==================================================================================
    // 测量数据
    // ==================================================================================

    @Override
    @Transactional(rollbackFor = Exception.class)
    public IngestRespVO ingestMeasurement(MeasurementIngestReqVO reqVO) {
        IngestRespVO resp = new IngestRespVO();
        deviceService.validateDeviceExists(reqVO.getDeviceId());
        // 测点缓存：同一批次内 sensorCode 可能重复出现，避免反复查库
        Map<String, SensorDO> sensorCache = new HashMap<>();
        for (MeasurementIngestReqVO.Item item : reqVO.getItems()) {
            try {
                String reason = validateItem(item);
                if (reason != null) {
                    resp.addRejected(reason);
                    continue;
                }
                SensorDO sensor = resolveSensor(reqVO.getDeviceId(), item, sensorCache);
                if (sensor == null) {
                    resp.addRejected(String.format("测点不存在(sensorId=%s,sensorCode=%s)",
                            item.getSensorId(), item.getSensorCode()));
                    continue;
                }
                String metricKey = item.getMetricKey() != null && !item.getMetricKey().isBlank()
                        ? item.getMetricKey() : sensor.getMetricKey();
                if (metricKey == null || metricKey.isBlank()) {
                    resp.addRejected("指标键为空且测点未配置 metric_key");
                    continue;
                }
                MeasurementDO measurement = new MeasurementDO();
                measurement.setDeviceId(reqVO.getDeviceId());
                measurement.setSensorId(sensor.getId());
                measurement.setMetricKey(metricKey);
                measurement.setTs(item.getTs());
                measurement.setValue(item.getValue());
                measurement.setQuality(item.getQuality() == null ? 1 : item.getQuality());
                measurementMapper.insert(measurement);
                resp.addAccepted();
            } catch (Exception ex) {
                // 单条写库异常隔离，不整批回滚
                resp.addRejected("写库失败:" + ex.getMessage());
                log.warn("[ingestMeasurement][设备({})单条写入失败：{}]", reqVO.getDeviceId(), ex.getMessage());
            }
        }
        log.info("[ingestMeasurement][设备({})接入测量数据：成功 {} 条，拒绝 {} 条]",
                reqVO.getDeviceId(), resp.getAccepted(), resp.getRejected());
        return resp;
    }

    /**
     * 单条测量数据校验。
     *
     * @param item 数据项
     * @return 拒绝原因，校验通过返回 {@code null}
     */
    private String validateItem(MeasurementIngestReqVO.Item item) {
        if (item == null) {
            return "数据项为空";
        }
        if (item.getTs() == null) {
            return "采样时间为空";
        }
        if (item.getValue() == null || !Double.isFinite(item.getValue())) {
            return "测量值非法";
        }
        if (item.getQuality() != null) {
            boolean valid = false;
            for (int q : VALID_QUALITY) {
                if (q == item.getQuality()) {
                    valid = true;
                    break;
                }
            }
            if (!valid) {
                return "质量标记非法(仅允许 0无效/1有效/2可疑)";
            }
        }
        return null;
    }

    /**
     * 解析测点：{@code sensorId} 优先，其次 {@code sensorCode}。
     *
     * <p>注意：J1 的 {@code SensorMapper} 只提供 {@code selectBySensorCode(String)}（全局唯一键
     * {@code uk_phm_sensor_code} = sensor_code + tenant_id + deleted），没有"设备+测点编码"的复合查询，
     * 因此按编码解析后会<b>校验测点归属</b>（{@code sensor.deviceId} 必须等于请求的 deviceId），
     * 防止 A 设备的测点被 B 设备的接入请求误用。
     *
     * @param deviceId    设备ID
     * @param item        数据项
     * @param sensorCache 批次内缓存
     * @return 测点，解析失败或归属不符返回 {@code null}
     */
    private SensorDO resolveSensor(Long deviceId, MeasurementIngestReqVO.Item item,
                                   Map<String, SensorDO> sensorCache) {
        if (item.getSensorId() != null) {
            String cacheKey = "id:" + item.getSensorId();
            SensorDO cached = sensorCache.get(cacheKey);
            if (cached != null) {
                return cached;
            }
            SensorDO sensor = sensorMapper.selectById(item.getSensorId());
            if (sensor == null || !deviceId.equals(sensor.getDeviceId())) {
                return null;
            }
            sensorCache.put(cacheKey, sensor);
            return sensor;
        }
        if (item.getSensorCode() == null || item.getSensorCode().isBlank()) {
            return null;
        }
        String cacheKey = "code:" + item.getSensorCode();
        SensorDO cached = sensorCache.get(cacheKey);
        if (cached != null) {
            return deviceId.equals(cached.getDeviceId()) ? cached : null;
        }
        SensorDO sensor = sensorMapper.selectBySensorCode(item.getSensorCode());
        if (sensor == null) {
            return null;
        }
        sensorCache.put(cacheKey, sensor);
        return deviceId.equals(sensor.getDeviceId()) ? sensor : null;
    }

    // ==================================================================================
    // 运行记录
    // ==================================================================================

    @Override
    @Transactional(rollbackFor = Exception.class)
    public Boolean ingestRunLog(RunLogIngestReqVO reqVO) {
        deviceService.validateDeviceExists(reqVO.getDeviceId());
        double runHours = reqVO.getRunHours() == null ? 0.0D : reqVO.getRunHours();
        // 幂等：同设备同日期只保留一条（uk_phm_runlog）
        RunLogDO exists = runLogMapper.selectByDeviceIdAndRunDate(reqVO.getDeviceId(), reqVO.getRunDate());
        RunLogDO runLog = exists == null ? new RunLogDO() : exists;
        runLog.setDeviceId(reqVO.getDeviceId());
        runLog.setRunDate(reqVO.getRunDate());
        runLog.setRunHours(runHours);
        runLog.setStartCount(reqVO.getStartCount() == null ? 0 : reqVO.getStartCount());
        runLog.setLoadRatio(reqVO.getLoadRatio());
        runLog.setEnvTemp(reqVO.getEnvTemp());
        runLog.setEnvHumidity(reqVO.getEnvHumidity());
        runLog.setPowerKwh(reqVO.getPowerKwh());
        runLog.setOutputCount(reqVO.getOutputCount());
        runLog.setAbnormalFlag(resolveAbnormalFlag(reqVO, runHours));
        runLog.setRemark(reqVO.getRemark());
        if (exists == null) {
            runLogMapper.insert(runLog);
        } else {
            runLogMapper.updateById(runLog);
        }

        // 累加设备累计运行小时（HiCalculator "运行状态"维度的输入）
        int addHours = (int) Math.round(runHours);
        if (addHours > 0) {
            deviceService.updateAccumulatedHours(reqVO.getDeviceId(), addHours);
        }
        log.info("[ingestRunLog][设备({}){} 运行 {} 小时，累计运行小时 +{}]",
                reqVO.getDeviceId(), reqVO.getRunDate(), runHours, addHours);
        return Boolean.TRUE;
    }

    /**
     * 判定"异常日"（{@code phm_run_log.abnormal_flag}）。
     *
     * <p>口径（可按现场运维习惯调整）：
     * <ol>
     *   <li>调用方显式给出 {@code abnormalFlag} 时以调用方为准；</li>
     *   <li>否则当"当日运行小时 = 0 但有启停记录"（异常停机）或"负载率 &lt; 0.3"（低载运行）时置 1；</li>
     *   <li>其余情况置 0。</li>
     * </ol>
     *
     * @param reqVO    运行记录请求
     * @param runHours 当日运行小时
     * @return 1 异常 / 0 正常
     */
    private static Integer resolveAbnormalFlag(RunLogIngestReqVO reqVO, double runHours) {
        if (reqVO.getAbnormalFlag() != null) {
            return reqVO.getAbnormalFlag();
        }
        boolean stoppedUnexpectedly = runHours <= 0.0D && reqVO.getStartCount() != null
                && reqVO.getStartCount() > 0;
        boolean lowLoad = reqVO.getLoadRatio() != null && reqVO.getLoadRatio() < 0.3D;
        return stoppedUnexpectedly || lowLoad ? 1 : 0;
    }

    // ==================================================================================
    // 维保记录
    // ==================================================================================

    @Override
    @Transactional(rollbackFor = Exception.class)
    public Long ingestMaintenance(MaintenanceRecordIngestReqVO reqVO) {
        deviceService.validateDeviceExists(reqVO.getDeviceId());
        MaintenanceRecordDO record = new MaintenanceRecordDO();
        record.setDeviceId(reqVO.getDeviceId());
        record.setMaintNo(reqVO.getMaintNo());
        record.setMaintType(reqVO.getMaintType());
        // plan_flag：调用方未给出时按"计划外"（0）处理，与建表脚本默认值一致
        record.setPlanFlag(reqVO.getPlanFlag() == null ? 0 : reqVO.getPlanFlag());
        record.setStartTime(reqVO.getStartTime());
        record.setEndTime(reqVO.getEndTime());
        record.setDowntimeHours(reqVO.getDowntimeHours());
        record.setCost(reqVO.getCost());
        record.setContent(reqVO.getContent());
        record.setPartsReplaced(reqVO.getPartsReplaced());
        record.setFaultId(reqVO.getFaultId());
        record.setExecutor(reqVO.getExecutor());
        record.setResult(reqVO.getResult());
        record.setSource(reqVO.getSource() == null || reqVO.getSource().isBlank() ? "MANUAL" : reqVO.getSource());
        maintenanceRecordMapper.insert(record);
        log.info("[ingestMaintenance][设备({})接入{}记录，主键 {}]",
                reqVO.getDeviceId(), reqVO.getMaintType(), record.getId());
        return record.getId();
    }

    // ==================================================================================
    // 故障记录
    // ==================================================================================

    @Override
    @Transactional(rollbackFor = Exception.class)
    public Long ingestFault(FaultRecordIngestReqVO reqVO) {
        deviceService.validateDeviceExists(reqVO.getDeviceId());
        FaultRecordDO record = new FaultRecordDO();
        record.setDeviceId(reqVO.getDeviceId());
        record.setFaultCode(reqVO.getFaultCode());
        record.setFaultName(reqVO.getFaultName());
        // fault_level 缺省 2（一般），建表脚本第 6 节默认值一致
        record.setFaultLevel(reqVO.getFaultLevel() == null ? 2 : reqVO.getFaultLevel());
        // fault_mode 属于 FMEA 故障模式（磨损/松动/过热/堵塞…），由调用方显式给出
        record.setFaultMode(reqVO.getFaultMode());
        record.setOccurTime(reqVO.getOccurTime());
        record.setRecoverTime(reqVO.getRecoverTime());
        record.setDowntimeHours(reqVO.getDowntimeHours());
        record.setCause(reqVO.getCause());
        record.setSolution(reqVO.getSolution());
        faultRecordMapper.insert(record);
        log.info("[ingestFault][设备({})接入故障 {}（等级 {}），主键 {}]",
                reqVO.getDeviceId(), reqVO.getFaultName(), record.getFaultLevel(), record.getId());
        return record.getId();
    }

}
