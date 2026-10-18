import request from '@/config/axios'

// ==================== 类型定义（与 docs/05-API契约.md 第 1 节一致） ====================

/** 设备台账 DeviceRespVO */
export interface DeviceVO {
  id?: number
  deviceCode?: string // 设备编码，如 SLA
  deviceName?: string // 设备名称，如 光固化3D打印机
  deviceModel?: string // 设备型号，如 AsterRay
  category?: string // 设备类别
  categoryName?: string // 设备类别名称（后端冗余）
  deptId?: number // 使用部门ID
  deptName?: string // 使用部门名称
  location?: string // 存放/安装位置
  lifecycleStage?: number // 生命周期阶段：1采购 2入库 3使用 4维修 5停用 6报废
  lifecycleStageName?: string
  status?: number // 设备状态：1正常 2关注 3预警 4故障 5停用
  statusName?: string
  importanceLevel?: number // 重要度 1-5，5 最高
  monitorMode?: string // HIGH_FREQ | LOW_FREQ | EVENT
  purchaseDate?: string // 采购日期 yyyy-MM-dd
  commissionDate?: string // 投运日期 yyyy-MM-dd
  designLifeHours?: number // 设计寿命(小时)
  accumulatedHours?: number // 累计运行小时
  assetNo?: string // 资产编号
  supplier?: string // 供应商
  remark?: string // 备注
  createTime?: string
}

/** 设备分页查询参数 */
export interface DevicePageParams {
  pageNo?: number
  pageSize?: number
  deviceCode?: string
  deviceName?: string
  category?: string
  lifecycleStage?: number
  status?: number
  deptId?: number
}

/** 设备新增/修改入参 DeviceSaveReqVO */
export interface DeviceSaveVO extends DeviceVO {}

// ==================== 接口请求 ====================

/** 设备台账分页 */
export const getDevicePage = (params: DevicePageParams) =>
  request.get({ url: '/phm/device/page', params })

/** 设备台账详情 */
export const getDevice = (id: number) => request.get({ url: '/phm/device/get', params: { id } })

/** 设备精简列表（下拉框用） */
export const getDeviceSimpleList = (category?: string) =>
  request.get({ url: '/phm/device/simple-list', params: { category } })

/** 新增设备 */
export const createDevice = (data: DeviceSaveVO) =>
  request.post({ url: '/phm/device/create', data })

/** 修改设备 */
export const updateDevice = (data: DeviceSaveVO) =>
  request.put({ url: '/phm/device/update', data })

/** 删除设备 */
export const deleteDevice = (id: number) => request.delete({ url: '/phm/device/delete', params: { id } })
