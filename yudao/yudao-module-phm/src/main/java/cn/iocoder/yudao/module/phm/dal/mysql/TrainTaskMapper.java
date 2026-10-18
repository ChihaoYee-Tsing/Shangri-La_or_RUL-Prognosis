package cn.iocoder.yudao.module.phm.dal.mysql;

import cn.iocoder.yudao.framework.mybatis.core.mapper.BaseMapperX;
import cn.iocoder.yudao.framework.mybatis.core.query.LambdaQueryWrapperX;
import cn.iocoder.yudao.module.phm.dal.dataobject.TrainTaskDO;
import org.apache.ibatis.annotations.Mapper;

import java.util.List;

/**
 * PHM 模型训练任务 Mapper
 *
 * @author PHM
 */
@Mapper
public interface TrainTaskMapper extends BaseMapperX<TrainTaskDO> {

    /**
     * 按任务ID查询训练任务
     *
     * @param taskId 算法服务返回的任务ID
     * @return 训练任务，不存在返回 {@code null}
     */
    default TrainTaskDO selectByTaskId(String taskId) {
        return selectOne(new LambdaQueryWrapperX<TrainTaskDO>()
                .eq(TrainTaskDO::getTaskId, taskId)
                .last("LIMIT 1"));
    }

    /**
     * 查询某模型编码的全部训练任务（按创建时间倒序）
     *
     * @param modelCode 模型编码
     * @return 训练任务列表
     */
    default List<TrainTaskDO> selectListByModelCode(String modelCode) {
        return selectList(new LambdaQueryWrapperX<TrainTaskDO>()
                .eq(TrainTaskDO::getModelCode, modelCode)
                .orderByDesc(TrainTaskDO::getId));
    }

    /**
     * 查询某状态的全部训练任务（供定时任务轮询未完成任务）
     *
     * @param status 状态
     * @return 训练任务列表
     */
    default List<TrainTaskDO> selectListByStatus(Integer status) {
        return selectList(new LambdaQueryWrapperX<TrainTaskDO>()
                .eqIfPresent(TrainTaskDO::getStatus, status)
                .orderByAsc(TrainTaskDO::getId));
    }

}
