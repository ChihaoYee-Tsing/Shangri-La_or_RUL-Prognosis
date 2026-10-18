import request from '@/config/axios'

// ==================== 类型定义（与 docs/05-API契约.md 第 2 节一致） ====================

/** 维度得分 SubScoreVO —— 驱动雷达图 */
export interface SubScoreVO {
  key?: string // run / maint / fault / env / perf
  name?: string // 运行状态 / 维保依从 / 故障历史 / 环境工况 / 性能趋势
  score?: number // 0-100
  weight?: number // 权重 0-1
  detail?: string // 说明
}

/** 主要扣分项 TopFactorVO */
export interface TopFactorVO {
  name?: string
  contribution?: number // 贡献值，负数表示扣分
  suggestion?: string
}

/** 健康指数 HealthIndexRespVO */
export interface HealthIndexVO {
  id?: number
  deviceId?: number
  deviceCode?: string
  deviceName?: string
  deviceModel?: string
  deptName?: string
  lifecycleStageName?: string
  calcTime?: string
  hiScore?: number // 0-100
  healthLevel?: number // 1优 2良 3中 4差 5故障
  healthLevelName?: string
  degradationStage?: string // NORMAL | DEGRADING | CRITICAL
  method?: string // ENTROPY | AHP | COMBINED_WEIGHT | MAHALANOBIS | PCA_FUSION
  modelVersion?: string
  subScores?: SubScoreVO[]
  topFactors?: TopFactorVO[]
  featureSnapshot?: Record<string, any>
  windowStart?: string
  windowEnd?: string
}

/** 健康评分入参 HealthCalcReqVO */
export interface HealthCalcReqVO {
  deviceId: number
  method?: string
  windowDays?: number
  save?: boolean
}

/** 健康趋势点 HealthIndexTrendVO */
export interface HealthIndexTrendVO {
  calcTime?: string
  hiScore?: number
  healthLevel?: number
}

/** 健康总览 HealthOverviewVO */
export interface HealthOverviewVO {
  deviceTotal?: number
  levelCounts?: Record<string, number>
  avgHiScore?: number
  warningCount?: number
  faultCount?: number
  lifecycleCounts?: Record<string, number>
  avgRulDays?: number
}

/** 健康评分无可用数据错误码（ErrorCodeConstants.HEALTH_INDEX_NO_DATA） */
export const HEALTH_INDEX_NO_DATA = 1050000011

// ==================== 接口请求 ====================

/** 健康评分分页 */
export const getHealthIndexPage = (params: any) =>
  request.get({ url: '/phm/health-index/page', params })

/** 设备最新健康评分（无记录返回 null） */
export const getHealthIndexLatest = (deviceId: number) =>
  request.get({ url: '/phm/health-index/latest', params: { deviceId } })

/** 健康趋势 */
export const getHealthIndexTrend = (params: {
  deviceId: number
  startTime?: string
  endTime?: string
  granularity?: string
}) => request.get({ url: '/phm/health-index/trend', params })

/** 计算健康评分 */
export const calculateHealthIndex = (data: HealthCalcReqVO) =>
  request.post({ url: '/phm/health-index/calculate', data })

/** 健康总览（大屏） */
export const getHealthOverview = () => request.get({ url: '/phm/health-index/overview' })

/** 判断异常是否为「数据不足无法评分」 */
export const isHealthNoDataError = (error: any): boolean => {
  if (!error) return false
  return Number(error?.code) === HEALTH_INDEX_NO_DATA
}
