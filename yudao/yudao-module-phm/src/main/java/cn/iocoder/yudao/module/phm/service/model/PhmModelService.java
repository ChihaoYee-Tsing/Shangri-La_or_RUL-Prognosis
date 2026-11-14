package cn.iocoder.yudao.module.phm.service.model;

import cn.iocoder.yudao.framework.common.pojo.PageResult;
import cn.iocoder.yudao.module.phm.controller.admin.model.vo.ModelMetricsRespVO;
import cn.iocoder.yudao.module.phm.controller.admin.model.vo.ModelPageReqVO;
import cn.iocoder.yudao.module.phm.controller.admin.model.vo.ModelRespVO;
import cn.iocoder.yudao.module.phm.controller.admin.model.vo.ModelSaveReqVO;
import cn.iocoder.yudao.module.phm.controller.admin.model.vo.ModelTrainReqVO;
import cn.iocoder.yudao.module.phm.controller.admin.model.vo.ModelTrainRespVO;
import cn.iocoder.yudao.module.phm.controller.admin.model.vo.ModelTrainStatusRespVO;
import cn.iocoder.yudao.module.phm.dal.dataobject.PhmModelDO;

import java.util.List;

/**
 * PHM 模型管理 Service 接口。
 *
 * <p>对应契约 §4：分页/详情/增删改、异步训练、训练进度轮询、发布/下线、指标查询。
 *
 * @author PHM
 */
public interface PhmModelService {

    /**
     * 创建模型
     *
     * @param reqVO 保存请求
     * @return 模型主键
     */
    Long createModel(ModelSaveReqVO reqVO);

    /**
     * 更新模型
     *
     * @param reqVO 保存请求（必须含 id）
     */
    void updateModel(ModelSaveReqVO reqVO);

    /**
     * 删除模型
     *
     * @param id 主键
     */
    void deleteModel(Long id);

    /**
     * 查询模型
     *
     * @param id 主键
     * @return 模型，不存在返回 {@code null}
     */
    PhmModelDO getModel(Long id);

    /**
     * 校验模型存在并返回
     *
     * @param id 主键
     * @return 模型
     */
    PhmModelDO validateModelExists(Long id);

    /**
     * 分页查询模型
     *
     * @param reqVO 分页条件
     * @return 分页结果
     */
    PageResult<ModelRespVO> getModelPage(ModelPageReqVO reqVO);

    /**
     * 模型详情（Response VO，含 JSON 字段解析）
     *
     * @param id 主键
     * @return Response VO
     */
    ModelRespVO getModelRespVO(Long id);

    /**
     * 异步训练：写入 {@code phm_train_task} 并调用算法服务，返回 taskId。
     *
     * @param reqVO 训练请求
     * @return 训练响应（taskId/modelId 等）
     */
    ModelTrainRespVO trainModel(ModelTrainReqVO reqVO);

    /**
     * 轮询算法服务训练状态并回写任务与模型（供前端轮询与定时任务复用，按 taskId 幂等）。
     *
     * @param taskId 训练任务ID
     * @return 训练状态
     */
    ModelTrainStatusRespVO getTrainStatus(String taskId);

    /**
     * 发布模型：同类别其他已发布模型置为"已训练"（保留历史版本可回溯）。
     *
     * @param id 模型主键
     * @return 是否成功
     */
    Boolean publishModel(Long id);

    /**
     * 下线模型
     *
     * @param id 模型主键
     * @return 是否成功
     */
    Boolean offlineModel(Long id);

    /**
     * 查询模型指标
     *
     * @param id 模型主键
     * @return 指标
     */
    ModelMetricsRespVO getModelMetrics(Long id);

    /**
     * 查询某设备类别下已发布的模型（供 RUL 预测路由使用）。
     *
     * @param deviceCategory 设备类别，可为空
     * @return 已发布模型列表，按 id 倒序；无则返回空列表
     */
    List<PhmModelDO> getPublishedModelList(String deviceCategory);

    /**
     * 查询某状态的训练任务（供定时任务轮询未完成任务）
     *
     * @param status 训练状态（{@code TrainStatusEnum}）
     * @return 任务列表
     */
    List<cn.iocoder.yudao.module.phm.dal.dataobject.TrainTaskDO> getTrainTaskListByStatus(Integer status);

}
