import request from '@/config/axios'

// ==================== 类型定义（与 docs/05-API契约.md 第 4 节一致） ====================

/** 算法类型（AlgorithmTypeEnum） */
export const ALGORITHM_TYPE_OPTIONS = [
  { label: 'Wiener 过程', value: 'WIENER' },
  { label: '非线性 Wiener 过程', value: 'WIENER_NONLINEAR' },
  { label: '粒子滤波 PF', value: 'PF' },
  { label: '一维卷积 CNN', value: 'CNN' },
  { label: '长短期记忆 LSTM', value: 'LSTM' },
  { label: 'CNN-LSTM 混合网络', value: 'CNN_LSTM' },
  { label: '注意力网络 TRANSFORMER', value: 'TRANSFORMER' },
  { label: '相似度匹配 SIMILARITY', value: 'SIMILARITY' },
  { label: 'Weibull 可靠性模型', value: 'WEIBULL' }
]

/** 模型状态（ModelStatusEnum） */
export const MODEL_STATUS_OPTIONS = [
  { label: '待训练', value: 1 },
  { label: '训练中', value: 2 },
  { label: '已训练', value: 3 },
  { label: '已发布', value: 4 },
  { label: '已下线', value: 5 },
  { label: '训练失败', value: 6 }
]

/** 训练任务状态（TrainStatusEnum） */
export const TRAIN_STATUS_OPTIONS = [
  { label: '排队中', value: 1 },
  { label: '训练中', value: 2 },
  { label: '训练成功', value: 3 },
  { label: '训练失败', value: 4 }
]

/** 模型指标 */
export interface ModelMetricsVO {
  rmse?: number
  mae?: number
  score?: number
  picp?: number
  coverageAlpha?: number
  curves?: Record<string, any>
}

/** 模型 ModelRespVO */
export interface PhmModelVO {
  id?: number
  modelCode?: string
  modelName?: string
  algorithmType?: string
  taskType?: string // HI | RUL | BOTH
  deviceCategory?: string
  datasetCode?: string
  version?: string
  status?: number // 1待训练 2训练中 3已训练 4已发布 5已下线 6训练失败
  statusName?: string // 后端返回的状态名
  algorithmTypeName?: string // 后端返回的算法类型名
  params?: Record<string, any>
  metrics?: ModelMetricsVO
  artifactPath?: string
  remark?: string
  publishedTime?: string
  trainStartTime?: string
  trainEndTime?: string
  createTime?: string
}

/** 模型训练入参 ModelTrainReqVO */
export interface ModelTrainReqVO {
  modelCode?: string
  modelName?: string
  algorithmType?: string
  datasetCode?: string
  deviceCategory?: string
  params?: {
    window?: number
    epochs?: number
    lr?: number
    batchSize?: number
    hidden?: number
    dropout?: number
  }
}

/** 训练任务状态返回 */
export interface TrainStatusVO {
  taskId?: string
  status?: number // 1排队 2运行中 3成功 4失败
  statusName?: string
  progress?: number // 0-100
  metrics?: ModelMetricsVO
  log?: string
}

// ==================== 接口请求 ====================

/** 模型分页 */
export const getModelPage = (params: any) => request.get({ url: '/phm/model/page', params })

/** 模型详情 */
export const getModel = (id: number) => request.get({ url: '/phm/model/get', params: { id } })

/** 新增模型 */
export const createModel = (data: PhmModelVO) => request.post({ url: '/phm/model/create', data })

/** 修改模型 */
export const updateModel = (data: PhmModelVO) => request.put({ url: '/phm/model/update', data })

/** 删除模型 */
export const deleteModel = (id: number) => request.delete({ url: '/phm/model/delete', params: { id } })

/** 触发模型训练（异步，返回 taskId） */
export const trainModel = (data: ModelTrainReqVO) =>
  request.post({ url: '/phm/model/train', data })

/** 查询训练进度 */
export const getTrainStatus = (taskId: string) =>
  request.get({ url: '/phm/model/train-status', params: { taskId } })

/** 发布模型 */
export const publishModel = (id: number) =>
  request.put({ url: '/phm/model/publish', params: { id } })

/** 下线模型 */
export const offlineModel = (id: number) =>
  request.put({ url: '/phm/model/offline', params: { id } })

/** 模型指标详情 */
export const getModelMetrics = (id: number) =>
  request.get({ url: '/phm/model/metrics', params: { id } })
