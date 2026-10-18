package cn.iocoder.yudao.module.phm.service.dataset;

import cn.iocoder.yudao.module.phm.dal.dataobject.DatasetDO;

import java.util.List;

/**
 * PHM 数据集登记 Service 接口。
 *
 * <p>数据集用于登记训练数据来源（C-MAPSS / PRONOSTIA / XJTU-SY / 现场低频数据），
 * 供 {@code PhmModelService.trainModel}、{@code RulPredictionServiceImpl}（相似度模型的历史轨迹库）
 * 与前端模型管理页面使用。
 *
 * <p>注意：契约 §0-§6 未定义数据集相关的 HTTP 接口，故本 Service 只提供 Java 内部调用能力，
 * 不配套 Controller/VO，避免与契约冲突（详见交付报告"接口交界处清单"）。
 *
 * @author PHM
 */
public interface PhmDatasetService {

    /**
     * 创建数据集
     *
     * @param dataset 数据集 DO（id 由数据库生成）
     * @return 主键
     */
    Long createDataset(DatasetDO dataset);

    /**
     * 更新数据集
     *
     * @param dataset 数据集 DO（必须含 id）
     */
    void updateDataset(DatasetDO dataset);

    /**
     * 删除数据集
     *
     * @param id 主键
     */
    void deleteDataset(Long id);

    /**
     * 查询数据集
     *
     * @param id 主键
     * @return 数据集，不存在返回 {@code null}
     */
    DatasetDO getDataset(Long id);

    /**
     * 按编码查询数据集
     *
     * @param datasetCode 数据集编码，如 C-MAPSS-FD001
     * @return 数据集，不存在返回 {@code null}
     */
    DatasetDO getDatasetByCode(String datasetCode);

    /**
     * 校验数据集存在并返回
     *
     * @param id 主键
     * @return 数据集
     */
    DatasetDO validateDatasetExists(Long id);

    /**
     * 全部数据集（按 id 倒序）
     *
     * @return 数据集列表
     */
    List<DatasetDO> getDatasetList();

    /**
     * 按设备类别查询数据集
     *
     * @param deviceCategory 设备类别
     * @return 数据集列表
     */
    List<DatasetDO> getDatasetListByDeviceCategory(String deviceCategory);

    /**
     * 按来源查询数据集
     *
     * @param source 来源：NASA|FEMTO|XJTU|FIELD|SYNTHETIC
     * @return 数据集列表
     */
    List<DatasetDO> getDatasetListBySource(String source);

    /**
     * 幂等登记：不存在则插入，存在则返回既有记录。
     *
     * <p>用于现场首次启动时把内置数据集（C-MAPSS / PRONOSTIA / XJTU-SY / LAB-LOWFREQ）落库。
     *
     * @param dataset 数据集
     * @return 主键
     */
    Long saveDatasetIfAbsent(DatasetDO dataset);

}
