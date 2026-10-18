import request from '@/config/axios'

// ==================== 类型定义（与 docs/05-API契约.md 第 5 节一致） ====================

/** 告警类型 AlarmTypeEnum */
export const ALARM_TYPE_OPTIONS = [
  { label: '健康度骤降', value: 'HI_DROP' },
  { label: '健康度低于阈值', value: 'HI_LOW' },
  { label: '剩余寿命不足', value: 'RUL_SHORT' },
  { label: '退化趋势异常', value: 'TREND_ABNORMAL' },
  { label: '数据缺失', value: 'DATA_MISSING' },
  { label: '故障预测', value: 'FAULT_PREDICTED' }
]

/** 告警等级：1提示 2一般 3严重 4紧急 */
export const ALARM_LEVEL_OPTIONS = [
  { label: '提示', value: 1 },
  { label: '一般', value: 2 },
  { label: '严重', value: 3 },
  { label: '紧急', value: 4 }
]

/** 告警状态 AlarmStatusEnum */
export const ALARM_STATUS_OPTIONS = [
  { label: '未处理', value: 0 },
  { label: '已处理', value: 1 },
  { label: '已忽略', value: 2 }
]

/** 健康告警 AlarmRespVO */
export interface AlarmVO {
  id?: number
  deviceId?: number
  deviceCode?: string
  deviceName?: string
  alarmType?: string
  alarmTypeName?: string
  level?: number // 1提示 2一般 3严重 4紧急
  levelName?: string
  message?: string // 告警内容
  triggerTime?: string // 触发时间
  metricValue?: number // 触发值
  threshold?: number // 阈值
  status?: number // 0未处理 1已处理 2已忽略
  statusName?: string
  handleBy?: number
  handleTime?: string
  handleRemark?: string
  createTime?: string
}

// ==================== 接口请求 ====================

/** 健康告警分页 */
export const getAlarmPage = (params: any) => request.get({ url: '/phm/alarm/page', params })

/** 处理告警 */
export const handleAlarm = (data: { id: number; handleRemark?: string }) =>
  request.put({ url: '/phm/alarm/handle', data })

/** 未处理告警数量 */
export const getUnhandledAlarmCount = () =>
  request.get({ url: '/phm/alarm/unhandled-count' })
