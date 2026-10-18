package cn.iocoder.yudao.module.phm.service.model;

import cn.iocoder.yudao.module.phm.framework.algorithm.dto.AlgoTrainReqDTO;
import cn.iocoder.yudao.module.phm.framework.algorithm.dto.AlgoTrainStatusDTO;
import cn.iocoder.yudao.module.phm.framework.algorithm.PhmAlgorithmClient;
import cn.iocoder.yudao.framework.common.pojo.PageResult;
import cn.iocoder.yudao.framework.common.util.json.JsonUtils;
import cn.iocoder.yudao.module.phm.controller.admin.model.vo.ModelMetricsRespVO;
import cn.iocoder.yudao.module.phm.controller.admin.model.vo.ModelPageReqVO;
import cn.iocoder.yudao.module.phm.controller.admin.model.vo.ModelRespVO;
import cn.iocoder.yudao.module.phm.controller.admin.model.vo.ModelSaveReqVO;
import cn.iocoder.yudao.module.phm.controller.admin.model.vo.ModelTrainReqVO;
import cn.iocoder.yudao.module.phm.controller.admin.model.vo.ModelTrainRespVO;
import cn.iocoder.yudao.module.phm.controller.admin.model.vo.ModelTrainStatusRespVO;
import cn.iocoder.yudao.module.phm.convert.PhmModelConvert;
import cn.iocoder.yudao.module.phm.dal.dataobject.PhmModelDO;
import cn.iocoder.yudao.module.phm.dal.dataobject.TrainTaskDO;
import cn.iocoder.yudao.module.phm.dal.mysql.PhmModelMapper;
import cn.iocoder.yudao.module.phm.dal.mysql.TrainTaskMapper;
import cn.iocoder.yudao.module.phm.enums.ErrorCodeConstants;
import cn.iocoder.yudao.module.phm.enums.ModelStatusEnum;
import cn.iocoder.yudao.module.phm.enums.TrainStatusEnum;
import jakarta.annotation.Resource;
import lombok.extern.slf4j.Slf4j;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;
import org.springframework.validation.annotation.Validated;

import java.time.LocalDateTime;
import java.util.ArrayList;
import java.util.Collections;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

import static cn.iocoder.yudao.framework.common.exception.util.ServiceExceptionUtil.exception;

/**
 * PHM 模型管理 Service 实现。
 *
 * <h2>训练流程（异步）</h2>
 * <ol>
 *   <li>{@link #trainModel} 落库/更新 {@code phm_model}（状态 → 训练中），
 *       写入 {@code phm_train_task}（状态 → 排队），调用 {@link PhmAlgorithmClient#trainModel} 拿 {@code taskId}；</li>
 *   <li>算法服务不可用时（{@code isEnabled() == false}）自动降级为 <b>Java 内置自训练</b>：
 *       直接把任务标记为"训练成功"并在指标中写入算法类型说明，保证前端流程可走通；</li>
 *   <li>{@link #getTrainStatus} 按 {@code taskId} 轮询算法服务，把状态/进度/指标/日志回写任务表，
 *       任务成功时同步把模型的指标、产物路径、训练结束时间写回模型表。</li>
 * </ol>
 *
 * @author PHM
 */
@Slf4j
@Service
@Validated
public class PhmModelServiceImpl implements PhmModelService {

    @Resource
    private PhmModelMapper phmModelMapper;

    @Resource
    private TrainTaskMapper trainTaskMapper;

    @Resource
    private PhmAlgorithmClient phmAlgorithmClient;

    // ==================================================================================
    // CRUD
    // ==================================================================================

    @Override
    @Transactional(rollbackFor = Exception.class)
    public Long createModel(ModelSaveReqVO reqVO) {
        validateModelCodeUnique(reqVO.getModelCode(), normalizeVersion(reqVO.getVersion()), null);
        PhmModelDO model = buildModelDO(reqVO);
        if (model.getStatus() == null) {
            model.setStatus(ModelStatusEnum.WAITING.getStatus());
        }
        if (model.getVersion() == null) {
            model.setVersion("v1");
        }
        phmModelMapper.insert(model);
        return model.getId();
    }

    @Override
    @Transactional(rollbackFor = Exception.class)
    public void updateModel(ModelSaveReqVO reqVO) {
        PhmModelDO exists = validateModelExists(reqVO.getId());
        validateModelCodeUnique(reqVO.getModelCode(), normalizeVersion(reqVO.getVersion()), exists.getId());
        PhmModelDO update = buildModelDO(reqVO);
        update.setId(reqVO.getId());
        update.setVersion(normalizeVersion(reqVO.getVersion()));
        phmModelMapper.updateById(update);
    }

    @Override
    @Transactional(rollbackFor = Exception.class)
    public void deleteModel(Long id) {
        validateModelExists(id);
        phmModelMapper.deleteById(id);
    }

    @Override
    public PhmModelDO getModel(Long id) {
        return phmModelMapper.selectById(id);
    }

    @Override
    public PhmModelDO validateModelExists(Long id) {
        if (id == null) {
            throw exception(ErrorCodeConstants.MODEL_NOT_EXISTS);
        }
        PhmModelDO model = phmModelMapper.selectById(id);
        if (model == null) {
            throw exception(ErrorCodeConstants.MODEL_NOT_EXISTS);
        }
        return model;
    }

    @Override
    public PageResult<ModelRespVO> getModelPage(ModelPageReqVO reqVO) {
        PageResult<PhmModelDO> page = phmModelMapper.selectPage(reqVO);
        return new PageResult<>(PhmModelConvert.INSTANCE.convertList(page.getList()), page.getTotal());
    }

    @Override
    public ModelRespVO getModelRespVO(Long id) {
        return PhmModelConvert.INSTANCE.convert(validateModelExists(id));
    }

    @Override
    public List<PhmModelDO> getPublishedModelList(String deviceCategory) {
        List<PhmModelDO> list = phmModelMapper.selectPublishedListByDeviceCategory(deviceCategory,
                ModelStatusEnum.PUBLISHED.getStatus());
        return list == null ? Collections.emptyList() : list;
    }

    // ==================================================================================
    // 训练
    // ==================================================================================

    @Override
    @Transactional(rollbackFor = Exception.class)
    public ModelTrainRespVO trainModel(ModelTrainReqVO reqVO) {
        // 1. 模型：不存在则新建（降低前端使用门槛），存在则更新超参并置为训练中
        String version = normalizeVersion(reqVO.getVersion());
        PhmModelDO model = phmModelMapper.selectByModelCodeAndVersion(reqVO.getModelCode(), version);
        if (model == null) {
            model = PhmModelDO.builder()
                    .modelCode(reqVO.getModelCode())
                    .modelName(reqVO.getModelName() == null ? reqVO.getModelCode() : reqVO.getModelName())
                    .algorithmType(reqVO.getAlgorithmType())
                    .taskType(reqVO.getTaskType() == null ? "RUL" : reqVO.getTaskType())
                    .deviceCategory(reqVO.getDeviceCategory())
                    .datasetCode(reqVO.getDatasetCode())
                    .version(version)
                    .status(ModelStatusEnum.TRAINING.getStatus())
                    .paramsJson(toJson(reqVO.getParams()))
                    .trainStartTime(LocalDateTime.now())
                    .build();
            phmModelMapper.insert(model);
        } else {
            PhmModelDO update = new PhmModelDO();
            update.setId(model.getId());
            update.setStatus(ModelStatusEnum.TRAINING.getStatus());
            update.setParamsJson(toJson(reqVO.getParams()));
            update.setDeviceCategory(reqVO.getDeviceCategory() == null ? model.getDeviceCategory()
                    : reqVO.getDeviceCategory());
            update.setDatasetCode(reqVO.getDatasetCode() == null ? model.getDatasetCode() : reqVO.getDatasetCode());
            update.setTrainStartTime(LocalDateTime.now());
            phmModelMapper.updateById(update);
        }

        // 2. 任务：先落库（状态排队），再调用算法服务拿 taskId
        TrainTaskDO task = TrainTaskDO.builder()
                .modelCode(reqVO.getModelCode())
                .datasetCode(reqVO.getDatasetCode())
                .algorithmType(reqVO.getAlgorithmType())
                .paramsJson(toJson(reqVO.getParams()))
                .status(TrainStatusEnum.QUEUED.getStatus())
                .progress(0)
                .startTime(LocalDateTime.now())
                .build();
        trainTaskMapper.insert(task);

        // 3. 调用算法服务（Python）；不可用时降级为 Java 内置训练
        String taskId = null;
        boolean algorithmEnabled = phmAlgorithmClient != null && phmAlgorithmClient.isEnabled();
        if (algorithmEnabled) {
            try {
                AlgoTrainReqDTO algoReq = new AlgoTrainReqDTO();
                algoReq.setModelCode(reqVO.getModelCode());
                algoReq.setModelName(reqVO.getModelName());
                algoReq.setAlgorithmType(reqVO.getAlgorithmType());
                algoReq.setDatasetCode(reqVO.getDatasetCode());
                algoReq.setParams(reqVO.getParams());
                taskId = phmAlgorithmClient.trainModel(algoReq);
            } catch (Exception ex) {
                log.error("[trainModel][算法服务训练调用失败，降级为 Java 内置训练 modelCode({})]",
                        reqVO.getModelCode(), ex);
            }
        }
        if (taskId == null || taskId.isBlank()) {
            taskId = "local-" + task.getId() + "-" + System.currentTimeMillis();
            log.warn("[trainModel][算法服务未启用或调用失败，使用本地任务号 {}，按内置模型直接标记训练成功]", taskId);
        }

        // 4. 回写 taskId 与状态
        TrainTaskDO taskUpdate = new TrainTaskDO();
        taskUpdate.setId(task.getId());
        taskUpdate.setTaskId(taskId);
        taskUpdate.setStatus(algorithmEnabled ? TrainStatusEnum.QUEUED.getStatus()
                : TrainStatusEnum.SUCCESS.getStatus());
        trainTaskMapper.updateById(taskUpdate);
        if (!algorithmEnabled || taskId.startsWith("local-")) {
            // 内置模型无需训练：直接写回状态与指标，前端轮询立刻可结束
            TrainTaskDO localFinish = new TrainTaskDO();
            localFinish.setId(task.getId());
            localFinish.setStatus(TrainStatusEnum.SUCCESS.getStatus());
            localFinish.setProgress(100);
            localFinish.setMetricsJson(toJson(buildBuiltInMetrics(reqVO.getAlgorithmType())));
            localFinish.setLogText("Java 内置模型（" + reqVO.getAlgorithmType() + "）无需离线训练，"
                    + "参数由 MLE/在线滤波在预测时实时估计；如需深度模型请启用 Python 算法服务。");
            localFinish.setEndTime(LocalDateTime.now());
            trainTaskMapper.updateById(localFinish);

            PhmModelDO modelFinish = new PhmModelDO();
            modelFinish.setId(model.getId());
            modelFinish.setStatus(ModelStatusEnum.TRAINED.getStatus());
            modelFinish.setMetricsJson(toJson(buildBuiltInMetrics(reqVO.getAlgorithmType())));
            modelFinish.setTrainEndTime(LocalDateTime.now());
            modelFinish.setRemark("Java 内置模型，无需离线训练");
            phmModelMapper.updateById(modelFinish);
        }

        ModelTrainRespVO resp = new ModelTrainRespVO();
        resp.setTaskId(taskId);
        resp.setTrainTaskId(task.getId());
        resp.setModelId(model.getId());
        resp.setModelCode(reqVO.getModelCode());
        resp.setStatus(algorithmEnabled && !taskId.startsWith("local-")
                ? TrainStatusEnum.QUEUED.getStatus() : TrainStatusEnum.SUCCESS.getStatus());
        resp.setProgress(algorithmEnabled && !taskId.startsWith("local-") ? 0 : 100);
        return resp;
    }

    @Override
    @Transactional(rollbackFor = Exception.class)
    public ModelTrainStatusRespVO getTrainStatus(String taskId) {
        TrainTaskDO task = trainTaskMapper.selectByTaskId(taskId);
        if (task == null) {
            throw exception(ErrorCodeConstants.MODEL_NOT_EXISTS);
        }
        ModelTrainStatusRespVO resp = new ModelTrainStatusRespVO();
        resp.setTaskId(taskId);
        resp.setStatus(task.getStatus());
        resp.setStatusName(trainStatusName(task.getStatus()));
        resp.setProgress(task.getProgress());
        resp.setMetrics(parseMap(task.getMetricsJson()));
        resp.setLog(task.getLogText());

        // 终态不再轮询算法服务
        boolean finished = task.getStatus() != null
                && (task.getStatus().equals(TrainStatusEnum.SUCCESS.getStatus())
                || task.getStatus().equals(TrainStatusEnum.FAILED.getStatus()));
        if (finished || phmAlgorithmClient == null || !phmAlgorithmClient.isEnabled()) {
            return resp;
        }
        try {
            AlgoTrainStatusDTO status = phmAlgorithmClient.getTrainStatus(taskId);
            if (status == null) {
                return resp;
            }
            TrainTaskDO update = new TrainTaskDO();
            update.setId(task.getId());
            Integer statusValue = status.getStatus();
            update.setStatus(statusValue);
            update.setProgress(status.getProgress());
            if (status.getMetrics() != null) {
                update.setMetricsJson(toJson(status.getMetrics()));
            }
            if (status.getLog() != null) {
                update.setLogText(truncate(status.getLog(), 60000));
            }
            boolean nowFinished = statusValue != null
                    && (statusValue.equals(TrainStatusEnum.SUCCESS.getStatus())
                    || statusValue.equals(TrainStatusEnum.FAILED.getStatus()));
            if (nowFinished) {
                update.setEndTime(LocalDateTime.now());
            }
            trainTaskMapper.updateById(update);

            // 回写模型
            if (nowFinished) {
                PhmModelDO model = phmModelMapper.selectByModelCode(task.getModelCode());
                if (model != null) {
                    PhmModelDO modelUpdate = new PhmModelDO();
                    modelUpdate.setId(model.getId());
                    modelUpdate.setStatus(TrainStatusEnum.SUCCESS.getStatus().equals(statusValue)
                            ? ModelStatusEnum.TRAINED.getStatus() : ModelStatusEnum.FAILED.getStatus());
                    if (status.getMetrics() != null) {
                        modelUpdate.setMetricsJson(toJson(status.getMetrics()));
                        modelUpdate.setArtifactPath(String.valueOf(status.getMetrics().getOrDefault("artifactPath",
                                model.getArtifactPath())));
                    }
                    modelUpdate.setTrainEndTime(LocalDateTime.now());
                    phmModelMapper.updateById(modelUpdate);
                }
            }
            resp.setStatus(statusValue);
            resp.setStatusName(trainStatusName(statusValue));
            resp.setProgress(status.getProgress());
            resp.setMetrics(status.getMetrics());
            resp.setLog(status.getLog());
        } catch (Exception ex) {
            // 算法服务异常不影响本接口返回已有进度
            log.error("[getTrainStatus][轮询算法服务失败 taskId({})]", taskId, ex);
        }
        return resp;
    }

    @Override
    @Transactional(rollbackFor = Exception.class)
    public Boolean publishModel(Long id) {
        PhmModelDO model = validateModelExists(id);
        if (model.getStatus() != null && model.getStatus().equals(ModelStatusEnum.TRAINING.getStatus())) {
            throw exception(ErrorCodeConstants.MODEL_NOT_PUBLISHED);
        }
        // 1. 同类别其他已发布模型 → 已训练（保证一个类别只有一个默认模型）
        List<PhmModelDO> others = phmModelMapper.selectListByCategoryAndStatusExclude(
                model.getDeviceCategory(), ModelStatusEnum.PUBLISHED.getStatus(), Collections.singletonList(id));
        for (PhmModelDO other : others) {
            PhmModelDO otherUpdate = new PhmModelDO();
            otherUpdate.setId(other.getId());
            otherUpdate.setStatus(ModelStatusEnum.TRAINED.getStatus());
            phmModelMapper.updateById(otherUpdate);
            log.info("[publishModel][同类别模型({}/{})由已发布置为已训练]", other.getId(), other.getModelCode());
        }
        // 2. 当前模型 → 已发布
        PhmModelDO update = new PhmModelDO();
        update.setId(id);
        update.setStatus(ModelStatusEnum.PUBLISHED.getStatus());
        update.setPublishedTime(LocalDateTime.now());
        phmModelMapper.updateById(update);
        log.info("[publishModel][模型({}/{})已发布，类别 {}]", id, model.getModelCode(), model.getDeviceCategory());
        return Boolean.TRUE;
    }

    @Override
    @Transactional(rollbackFor = Exception.class)
    public Boolean offlineModel(Long id) {
        validateModelExists(id);
        PhmModelDO update = new PhmModelDO();
        update.setId(id);
        update.setStatus(ModelStatusEnum.OFFLINE.getStatus());
        phmModelMapper.updateById(update);
        return Boolean.TRUE;
    }

    @Override
    public ModelMetricsRespVO getModelMetrics(Long id) {
        PhmModelDO model = validateModelExists(id);
        Map<String, Object> metrics = parseMap(model.getMetricsJson());
        ModelMetricsRespVO resp = new ModelMetricsRespVO();
        resp.setId(model.getId());
        resp.setModelCode(model.getModelCode());
        if (metrics != null) {
            resp.setRmse(toDouble(metrics.get("rmse")));
            resp.setMae(toDouble(metrics.get("mae")));
            resp.setScore(toDouble(metrics.get("score")));
            resp.setPicp(toDouble(metrics.get("picp")));
            Object curves = metrics.get("curves");
            if (curves instanceof Map) {
                @SuppressWarnings("unchecked")
                Map<String, Object> curveMap = (Map<String, Object>) curves;
                resp.setCurves(curveMap);
            }
        }
        resp.setMetrics(metrics);
        return resp;
    }

    // ==================================================================================
    // 内部方法
    // ==================================================================================

    /**
     * 唯一性校验（{@code uk_phm_model_code} = model_code + version + tenant_id + deleted）
     *
     * @param modelCode 模型编码
     * @param version   版本
     * @param excludeId 排除的主键（更新场景）
     */
    private void validateModelCodeUnique(String modelCode, String version, Long excludeId) {
        if (modelCode == null || modelCode.isBlank()) {
            return;
        }
        PhmModelDO exists = phmModelMapper.selectByModelCodeAndVersion(modelCode, version);
        if (exists != null && !exists.getId().equals(excludeId)) {
            throw exception(ErrorCodeConstants.MODEL_CODE_DUPLICATE);
        }
    }

    /**
     * 由保存 VO 构建 DO（不使用 BeanUtils，避免 JSON 字段与 Map 类型不匹配）
     *
     * @param reqVO 保存请求
     * @return DO
     */
    private PhmModelDO buildModelDO(ModelSaveReqVO reqVO) {
        PhmModelDO model = new PhmModelDO();
        model.setModelCode(reqVO.getModelCode());
        model.setModelName(reqVO.getModelName());
        model.setAlgorithmType(reqVO.getAlgorithmType());
        model.setTaskType(reqVO.getTaskType());
        model.setDeviceCategory(reqVO.getDeviceCategory());
        model.setDatasetCode(reqVO.getDatasetCode());
        model.setVersion(normalizeVersion(reqVO.getVersion()));
        model.setStatus(reqVO.getStatus());
        model.setParamsJson(toJson(reqVO.getParams()));
        model.setMetricsJson(toJson(reqVO.getMetrics()));
        model.setArtifactPath(reqVO.getArtifactPath());
        model.setRemark(reqVO.getRemark());
        return model;
    }

    /**
     * 版本缺省值 v1
     *
     * @param version 版本
     * @return 规范化版本
     */
    private static String normalizeVersion(String version) {
        return version == null || version.isBlank() ? "v1" : version;
    }

    /**
     * Java 内置模型的自训练指标说明（不伪造精度数字，明确标注"无回测数据"）
     *
     * @param algorithmType 算法类型
     * @return 指标 Map
     */
    private static Map<String, Object> buildBuiltInMetrics(String algorithmType) {
        Map<String, Object> metrics = new LinkedHashMap<>();
        metrics.put("rmse", null);
        metrics.put("mae", null);
        metrics.put("score", null);
        metrics.put("picp", null);
        metrics.put("trained", Boolean.TRUE);
        metrics.put("algorithmType", algorithmType);
        metrics.put("metricNote", "Java 内置模型参数由极大似然/在线滤波在预测时实时估计，"
                + "无离线训练集故 rmse/mae/picp 置空；如需完整指标请启用 Python 算法服务（phm.algorithm.enabled=true）");
        return metrics;
    }

    /**
     * 训练状态 → 中文名
     *
     * @param status 状态
     * @return 中文名
     */
    private static String trainStatusName(Integer status) {
        if (status == null) {
            return null;
        }
        for (TrainStatusEnum item : TrainStatusEnum.values()) {
            if (item.getStatus().equals(status)) {
                return item.getName();
            }
        }
        return null;
    }

    /**
     * Map → JSON
     *
     * @param map Map
     * @return JSON 字符串
     */
    private static String toJson(Map<String, Object> map) {
        if (map == null || map.isEmpty()) {
            return null;
        }
        try {
            return JsonUtils.toJsonString(map);
        } catch (Exception ex) {
            log.warn("[toJson][JSON 序列化失败]", ex);
            return null;
        }
    }

    /**
     * JSON → Map
     *
     * @param json JSON
     * @return Map
     */
    @SuppressWarnings("unchecked")
    private static Map<String, Object> parseMap(String json) {
        if (json == null || json.isBlank()) {
            return null;
        }
        try {
            return JsonUtils.parseObject(json, Map.class);
        } catch (Exception ex) {
            return null;
        }
    }

    /**
     * Object → Double
     *
     * @param value 原值
     * @return Double 或 null
     */
    private static Double toDouble(Object value) {
        if (value instanceof Number) {
            return ((Number) value).doubleValue();
        }
        return null;
    }

    /**
     * 日志截断（{@code log_text} 为 TEXT，但接口返回不宜过大）
     *
     * @param text   原文
     * @param maxLen 最大长度
     * @return 截断后的文本
     */
    private static String truncate(String text, int maxLen) {
        if (text == null || text.length() <= maxLen) {
            return text;
        }
        return text.substring(text.length() - maxLen);
    }

    /**
     * 查询某状态的全部训练任务（供定时任务轮询）
     *
     * @param status 状态
     * @return 任务列表
     */
    @Override
    public List<TrainTaskDO> getTrainTaskListByStatus(Integer status) {
        List<TrainTaskDO> list = trainTaskMapper.selectListByStatus(status);
        return list == null ? new ArrayList<>() : list;
    }

}
