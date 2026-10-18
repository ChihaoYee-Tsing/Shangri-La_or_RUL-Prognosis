import request from '@/config/axios'

// ==================== 类型定义（与 docs/05-API契约.md 第 6 节一致） ====================

/** 时序测量数据项 */
export interface MeasurementItemVO {
  sensorId?: number
  sensorCode?: string
  ts?: string // yyyy-MM-dd HH:mm:ss
  metricKey?: string // rms / kurtosis / temp / current ...
  value?: number
  quality?: number // 1有效 0无效 2可疑
}

/** 时序测量数据上报 */
export interface MeasurementIngestReqVO {
  deviceId: number
  items: MeasurementItemVO[]
}

/** 运行记录上报 */
export interface RunLogIngestReqVO {
  deviceId: number
  runDate?: string
  runHours?: number
  startCount?: number
  loadRatio?: number
  envTemp?: number
  envHumidity?: number
}

/** 上报结果 */
export interface IngestRespVO {
  accepted?: number
  rejected?: number
}

// ==================== 接口请求 ====================

/** 上报时序测量数据 */
export const ingestMeasurement = (data: MeasurementIngestReqVO) =>
  request.post({ url: '/phm/ingest/measurement', data })

/** 上报运行记录（日） */
export const ingestRunLog = (data: RunLogIngestReqVO) =>
  request.post({ url: '/phm/ingest/run-log', data })

/** 上报维保记录 */
export const ingestMaintenance = (data: any) =>
  request.post({ url: '/phm/ingest/maintenance', data })

/** 上报故障记录 */
export const ingestFault = (data: any) => request.post({ url: '/phm/ingest/fault', data })
