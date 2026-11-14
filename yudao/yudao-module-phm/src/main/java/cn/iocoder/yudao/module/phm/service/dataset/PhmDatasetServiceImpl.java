package cn.iocoder.yudao.module.phm.service.dataset;

import cn.iocoder.yudao.module.phm.dal.dataobject.DatasetDO;
import cn.iocoder.yudao.module.phm.dal.mysql.DatasetMapper;
import cn.iocoder.yudao.module.phm.enums.ErrorCodeConstants;
import jakarta.annotation.Resource;
import lombok.extern.slf4j.Slf4j;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;
import org.springframework.validation.annotation.Validated;

import java.util.Collections;
import java.util.List;

import static cn.iocoder.yudao.framework.common.exception.util.ServiceExceptionUtil.exception;

/**
 * PHM 数据集登记 Service 实现。
 *
 * @author PHM
 */
@Slf4j
@Service
@Validated
public class PhmDatasetServiceImpl implements PhmDatasetService {

    @Resource
    private DatasetMapper datasetMapper;

    @Override
    @Transactional(rollbackFor = Exception.class)
    public Long createDataset(DatasetDO dataset) {
        datasetMapper.insert(dataset);
        return dataset.getId();
    }

    @Override
    @Transactional(rollbackFor = Exception.class)
    public void updateDataset(DatasetDO dataset) {
        validateDatasetExists(dataset.getId());
        datasetMapper.updateById(dataset);
    }

    @Override
    @Transactional(rollbackFor = Exception.class)
    public void deleteDataset(Long id) {
        validateDatasetExists(id);
        datasetMapper.deleteById(id);
    }

    @Override
    public DatasetDO getDataset(Long id) {
        return id == null ? null : datasetMapper.selectById(id);
    }

    @Override
    public DatasetDO getDatasetByCode(String datasetCode) {
        if (datasetCode == null || datasetCode.isBlank()) {
            return null;
        }
        return datasetMapper.selectByDatasetCode(datasetCode);
    }

    @Override
    public DatasetDO validateDatasetExists(Long id) {
        DatasetDO dataset = getDataset(id);
        if (dataset == null) {
            throw exception(ErrorCodeConstants.DATASET_NOT_EXISTS);
        }
        return dataset;
    }

    @Override
    public List<DatasetDO> getDatasetList() {
        List<DatasetDO> list = datasetMapper.selectListOrderByIdDesc();
        return list == null ? Collections.emptyList() : list;
    }

    @Override
    public List<DatasetDO> getDatasetListByDeviceCategory(String deviceCategory) {
        List<DatasetDO> list = datasetMapper.selectListByDeviceCategory(deviceCategory);
        return list == null ? Collections.emptyList() : list;
    }

    @Override
    public List<DatasetDO> getDatasetListBySource(String source) {
        List<DatasetDO> list = datasetMapper.selectListBySource(source);
        return list == null ? Collections.emptyList() : list;
    }

    @Override
    @Transactional(rollbackFor = Exception.class)
    public Long saveDatasetIfAbsent(DatasetDO dataset) {
        if (dataset == null || dataset.getDatasetCode() == null || dataset.getDatasetCode().isBlank()) {
            throw exception(ErrorCodeConstants.DATASET_NOT_EXISTS);
        }
        DatasetDO exists = datasetMapper.selectByDatasetCode(dataset.getDatasetCode());
        if (exists != null) {
            return exists.getId();
        }
        datasetMapper.insert(dataset);
        log.info("[saveDatasetIfAbsent][登记数据集 {}/{}]", dataset.getDatasetCode(), dataset.getDatasetName());
        return dataset.getId();
    }

}
