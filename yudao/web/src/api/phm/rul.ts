import request from '@/config/axios'

// ==================== 类型定义（与 docs/05-API契约.md 第 3 节一致） ====================

/** RUL 精度指标 */
export interface RulMetricsVO {
  rmse?: number
  mae?: number
  score?: number
  picp?: number
}

/** 寿命预测结果 RulPredictionRespVO */
export interface RulPredictionVO {
  id?: number
  deviceId?: number
  deviceCode?: string
  deviceName?: string
  calcTime?: string
  rulValue?: number // 剩余寿命点估计
  rulUnit?: string // DAY | HOUR | CYCLE
  rulLower?: number // 置信下界
  rulUpper?: number // 置信上界
  confidence?: number // 置信水平，如 0.9
  healthIndex?: number
  failureThreshold?: number
  degradationModel?: string // WIENER_NONLINEAR / PF / CNN_LSTM / ...
  modelCode?: string
  modelVersion?: string
  warningLevel?: number // 1正常 2关注 3预警 4紧急
  warningLevelName?: string
  params?: Record<string, any>
  metrics?: RulMetricsVO
  percentiles?: Record<string, number> // p05 / p50 / p95
  suggestion?: string
  deviceModel?: string
  category?: string
  createTime?: string
}

/** 退化轨迹与预测区间 RulCurveVO */
export interface RulCurveVO {
  deviceId?: number
  deviceCode?: string
  historyX?: number[]
  historyY?: number[]
  predictX?: number[]
  predictY?: number[]
  lowerY?: number[]
  upperY?: number[]
  threshold?: number
  percentiles?: Record<string, number>
  unit?: string // DAY | HOUR | CYCLE
  degradationModel?: string
  modelCode?: string
  params?: Record<string, any>
}

/** RUL 预测入参 RulPredictReqVO */
export interface RulPredictReqVO {
  deviceId: number
  horizonDays?: number
  degradationModel?: string
  modelCode?: string
  confidence?: number
  save?: boolean
}

// ==================== 接口请求 ====================

/** 寿命预测分页 */
export const getRulPage = (params: any) => request.get({ url: '/phm/rul/page', params })

/** 设备最新寿命预测 */
export const getRulLatest = (deviceId: number) =>
  request.get({ url: '/phm/rul/latest', params: { deviceId } })

/** RUL 历史趋势 */
export const getRulTrend = (deviceId: number, limit = 30) =>
  request.get({ url: '/phm/rul/trend', params: { deviceId, limit } })

/** 退化轨迹曲线（历史 + 预测区间 + 阈值） */
export const getRulCurve = (deviceId: number, modelCode?: string) =>
  request.get({ url: '/phm/rul/curve', params: { deviceId, modelCode } })

/** 触发 RUL 预测 */
export const predictRul = (data: RulPredictReqVO) => request.post({ url: '/phm/rul/predict', data })
