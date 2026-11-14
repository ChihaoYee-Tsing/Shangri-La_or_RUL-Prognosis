import request from '@/config/axios'

// ==================== 类型定义（表结构见 yudao/sql/phm_schema.sql 第 12 节） ====================

/** 数据集 DatasetRespVO */
export interface DatasetVO {
  id?: number
  datasetCode?: string // 如 C-MAPSS-FD001 / PRONOSTIA / XJTU-SY / LAB-LOWFREQ
  datasetName?: string
  source?: string // NASA | FEMTO | XJTU | FIELD | SYNTHETIC
  deviceCategory?: string // 适用设备类别
  unit?: string // CYCLE | HOUR | DAY
  channelCount?: number
  unitCount?: number
  storagePath?: string
  downloadUrl?: string
  description?: string
  createTime?: string
}

// 说明：契约第 4 节只给出 ModelPageReqVO 的 datasetCode 入参，未定义数据集查询接口；
// 此处按 yudao 通用命名补充 /phm/dataset/page 与 /phm/dataset/simple-list，
// 后端若未实现，页面会自动降级为「手工填写数据集编码」。

/** 数据集分页 */
export const getDatasetPage = (params: any) =>
  request.get({ url: '/phm/dataset/page', params })

/** 数据集精简列表（模型训练弹窗下拉） */
export const getDatasetSimpleList = () =>
  request.get({ url: '/phm/dataset/simple-list' })

/** 数据集详情 */
export const getDataset = (id: number) => request.get({ url: '/phm/dataset/get', params: { id } })
