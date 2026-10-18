// ==================== PHM 模块 API 统一出口 ====================
// 用法：import { getDevicePage, DeviceApi, HealthIndexApi } from '@/api/phm'
// 说明：为避免不同模块间同名函数（getDevice / getDataset）冲突，此处按需显式导出。

export * as DeviceApi from './device'
export * as HealthIndexApi from './healthIndex'
export * as RulApi from './rul'
export * as PhmModelApi from './phmModel'
export * as AlarmApi from './alarm'
export * as IngestApi from './ingest'
export * as DatasetApi from './dataset'

// ---- device ----
export { getDevicePage, getDevice, getDeviceSimpleList, createDevice, updateDevice, deleteDevice } from './device'
export type { DeviceVO, DevicePageParams, DeviceSaveVO } from './device'

// ---- healthIndex ----
export {
  getHealthIndexPage,
  getHealthIndexLatest,
  getHealthIndexTrend,
  calculateHealthIndex,
  getHealthOverview,
  isHealthNoDataError,
  HEALTH_INDEX_NO_DATA
} from './healthIndex'
export type {
  HealthIndexVO,
  HealthCalcReqVO,
  HealthIndexTrendVO,
  HealthOverviewVO,
  SubScoreVO,
  TopFactorVO
} from './healthIndex'

// ---- rul ----
export { getRulPage, getRulLatest, getRulTrend, getRulCurve, predictRul } from './rul'
export type { RulPredictionVO, RulCurveVO, RulPredictReqVO, RulMetricsVO } from './rul'

// ---- phmModel ----
export {
  getModelPage,
  getModel,
  createModel,
  updateModel,
  deleteModel,
  trainModel,
  getTrainStatus,
  publishModel,
  offlineModel,
  getModelMetrics,
  ALGORITHM_TYPE_OPTIONS,
  MODEL_STATUS_OPTIONS,
  TRAIN_STATUS_OPTIONS
} from './phmModel'
export type { PhmModelVO, ModelTrainReqVO, TrainStatusVO, ModelMetricsVO } from './phmModel'

// ---- alarm ----
export { getAlarmPage, handleAlarm, getUnhandledAlarmCount, ALARM_TYPE_OPTIONS, ALARM_LEVEL_OPTIONS, ALARM_STATUS_OPTIONS } from './alarm'
export type { AlarmVO } from './alarm'

// ---- ingest ----
export { ingestMeasurement, ingestRunLog, ingestMaintenance, ingestFault } from './ingest'
export type { MeasurementItemVO, MeasurementIngestReqVO, RunLogIngestReqVO, IngestRespVO } from './ingest'

// ---- dataset ----
export { getDatasetPage, getDatasetSimpleList, getDataset } from './dataset'
export type { DatasetVO } from './dataset'
