<template>
  <!-- 寿命预测：设备选择 + RUL 预测 + 退化轨迹曲线 + 预测结果 + 历史记录 -->
  <div class="phm-rul">
    <ContentWrap>
      <!-- 设备选择 + 预测按钮 -->
      <el-form ref="queryFormRef" :inline="true" :model="queryParams" class="-mb-15px">
        <el-form-item label="设备" prop="deviceId">
          <el-select
            v-model="queryParams.deviceId"
            placeholder="请选择设备"
            clearable
            filterable
            class="!w-280px"
            @change="handleDeviceChange"
          >
            <el-option
              v-for="item in deviceList"
              :key="item.id"
              :label="`${item.deviceName || '-'}（${item.deviceCode || '-'}）`"
              :value="item.id!"
            />
          </el-select>
        </el-form-item>
        <el-form-item label="退化模型" prop="degradationModel">
          <el-select
            v-model="queryParams.degradationModel"
            placeholder="请选择退化模型"
            clearable
            class="!w-220px"
          >
            <el-option
              v-for="item in DEGRADATION_MODEL_OPTIONS"
              :key="item.value"
              :label="item.label"
              :value="item.value"
            />
          </el-select>
        </el-form-item>
        <el-form-item label="预测跨度">
          <el-input-number v-model="queryParams.horizonDays" :min="1" :max="3650" class="!w-140px" />
          <span class="ml-8px text-13px text-[var(--el-text-color-secondary)]">天</span>
        </el-form-item>
        <el-form-item label="置信水平">
          <el-input-number
            v-model="queryParams.confidence"
            :min="0.5"
            :max="0.99"
            :step="0.01"
            :precision="2"
            class="!w-140px"
          />
        </el-form-item>
        <el-form-item>
          <el-button type="primary" :loading="predictLoading" :disabled="!queryParams.deviceId" @click="handlePredict">
            <el-icon class="mr-5px"><TrendCharts /></el-icon>
            RUL 预测
          </el-button>
          <el-button @click="loadCurve" :disabled="!queryParams.deviceId">
            <el-icon class="mr-5px"><Refresh /></el-icon>
            刷新曲线
          </el-button>
        </el-form-item>
      </el-form>
    </ContentWrap>

    <!-- 退化轨迹曲线 -->
    <ContentWrap>
      <div class="block-title">退化轨迹与预测区间</div>
      <RulCurveChart :curve="curveData" :loading="curveLoading" :height="340" />
    </ContentWrap>

    <!-- 预测结果 -->
    <ContentWrap v-loading="predictLoading">
      <div class="block-title">预测结果</div>
      <el-empty v-if="!prediction" description="暂无预测结果，请先执行 RUL 预测" />
      <template v-else>
        <el-row :gutter="16">
          <el-col :xs="24" :sm="12" :md="6">
            <el-card shadow="never" class="metric-card">
              <div class="metric-label">剩余寿命（点估计）</div>
              <div class="metric-value">
                {{ formatNum(prediction?.rulValue) }}
                <span class="metric-unit">{{ prediction?.rulUnit || 'DAY' }}</span>
              </div>
            </el-card>
          </el-col>
          <el-col :xs="24" :sm="12" :md="6">
            <el-card shadow="never" class="metric-card">
              <div class="metric-label">置信区间（{{ formatPercent(prediction?.confidence) }}）</div>
              <div class="metric-value">
                {{ formatNum(prediction?.rulLower) }} ~ {{ formatNum(prediction?.rulUpper) }}
                <span class="metric-unit">{{ prediction?.rulUnit || 'DAY' }}</span>
              </div>
            </el-card>
          </el-col>
          <el-col :xs="24" :sm="12" :md="6">
            <el-card shadow="never" class="metric-card">
              <div class="metric-label">健康指数 / 失效阈值</div>
              <div class="metric-value">
                {{ formatNum(prediction?.healthIndex) }}
                <span class="metric-unit">/ {{ formatNum(prediction?.failureThreshold) }}</span>
              </div>
            </el-card>
          </el-col>
          <el-col :xs="24" :sm="12" :md="6">
            <el-card shadow="never" class="metric-card">
              <div class="metric-label">预警等级</div>
              <div class="metric-value">
                <el-tag :type="getWarningTagType(prediction?.warningLevel)" disable-transitions>
                  {{ prediction?.warningLevelName || getWarningLabel(prediction?.warningLevel) }}
                </el-tag>
              </div>
            </el-card>
          </el-col>
        </el-row>

        <el-descriptions :column="4" border class="mt-16px">
          <el-descriptions-item label="设备编码">{{ prediction?.deviceCode || '-' }}</el-descriptions-item>
          <el-descriptions-item label="设备名称">{{ prediction?.deviceName || '-' }}</el-descriptions-item>
          <el-descriptions-item label="退化模型">
            {{ getModelLabel(prediction?.degradationModel) }}
          </el-descriptions-item>
          <el-descriptions-item label="模型编码">{{ prediction?.modelCode || '-' }}</el-descriptions-item>
          <el-descriptions-item label="模型版本">{{ prediction?.modelVersion || '-' }}</el-descriptions-item>
          <el-descriptions-item label="计算时间">{{ prediction?.calcTime || '-' }}</el-descriptions-item>
          <el-descriptions-item label="p05 / p50 / p95">
            {{ formatNum(prediction?.percentiles?.p05) }} / {{ formatNum(prediction?.percentiles?.p50) }} /
            {{ formatNum(prediction?.percentiles?.p95) }}
          </el-descriptions-item>
          <el-descriptions-item label="模型参数">
            {{ formatParams(prediction?.params) }}
          </el-descriptions-item>
          <el-descriptions-item label="维护建议" :span="4">
            {{ prediction?.suggestion || '-' }}
          </el-descriptions-item>
        </el-descriptions>

        <!-- 精度指标 -->
        <div class="block-title mt-16px">模型精度指标</div>
        <el-row :gutter="16">
          <el-col :xs="12" :sm="6">
            <div class="metrics-item">
              <span class="metrics-label">RMSE</span>
              <span class="metrics-value">{{ formatNum(prediction?.metrics?.rmse) }}</span>
            </div>
          </el-col>
          <el-col :xs="12" :sm="6">
            <div class="metrics-item">
              <span class="metrics-label">MAE</span>
              <span class="metrics-value">{{ formatNum(prediction?.metrics?.mae) }}</span>
            </div>
          </el-col>
          <el-col :xs="12" :sm="6">
            <div class="metrics-item">
              <span class="metrics-label">Score</span>
              <span class="metrics-value">{{ formatNum(prediction?.metrics?.score) }}</span>
            </div>
          </el-col>
          <el-col :xs="12" :sm="6">
            <div class="metrics-item">
              <span class="metrics-label">PICP</span>
              <span class="metrics-value">{{ formatNum(prediction?.metrics?.picp) }}</span>
            </div>
          </el-col>
        </el-row>
      </template>
    </ContentWrap>

    <!-- 历史预测记录 -->
    <ContentWrap>
      <div class="block-title">历史预测记录</div>
      <el-table v-loading="loading" :data="list" :stripe="true" :show-overflow-tooltip="true">
        <el-table-column label="序号" type="index" width="60" align="center" />
        <el-table-column label="设备编码" prop="deviceCode" min-width="110" />
        <el-table-column label="设备名称" prop="deviceName" min-width="160" />
        <el-table-column label="计算时间" prop="calcTime" min-width="160" />
        <el-table-column label="剩余寿命" min-width="110" align="center">
          <template #default="{ row }">
            {{ formatNum(row?.rulValue) }} {{ row?.rulUnit || 'DAY' }}
          </template>
        </el-table-column>
        <el-table-column label="置信区间" min-width="150" align="center">
          <template #default="{ row }">
            {{ formatNum(row?.rulLower) }} ~ {{ formatNum(row?.rulUpper) }}
          </template>
        </el-table-column>
        <el-table-column label="置信水平" min-width="100" align="center">
          <template #default="{ row }">{{ formatPercent(row?.confidence) }}</template>
        </el-table-column>
        <el-table-column label="退化模型" min-width="130">
          <template #default="{ row }">{{ getModelLabel(row?.degradationModel) }}</template>
        </el-table-column>
        <el-table-column label="模型编码" prop="modelCode" min-width="150" />
        <el-table-column label="预警等级" min-width="100" align="center">
          <template #default="{ row }">
            <el-tag :type="getWarningTagType(row?.warningLevel)" disable-transitions>
              {{ row?.warningLevelName || getWarningLabel(row?.warningLevel) }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column label="操作" fixed="right" width="90" align="center">
          <template #default="{ row }">
            <el-button link type="primary" @click="handleViewDetail(row)">详情</el-button>
          </template>
        </el-table-column>
      </el-table>
      <Pagination
        v-model:page="queryParams.pageNo"
        v-model:limit="queryParams.pageSize"
        :total="total"
        @pagination="getList"
      />
    </ContentWrap>
  </div>
</template>

<script setup lang="ts">
import { onMounted, reactive, ref } from 'vue'
import { ElMessage } from 'element-plus'
import { Refresh, TrendCharts } from '@element-plus/icons-vue'
import { getDeviceSimpleList, type DeviceVO } from '@/api/phm/device'
import {
  getRulCurve,
  getRulPage,
  predictRul,
  type RulCurveVO,
  type RulPredictionVO
} from '@/api/phm/rul'
import RulCurveChart from './components/RulCurveChart.vue'

defineOptions({ name: 'PhmRul' })

/** 退化模型（RulModelEnum） */
const DEGRADATION_MODEL_OPTIONS = [
  { label: 'Wiener 过程', value: 'WIENER' },
  { label: '非线性 Wiener 过程', value: 'WIENER_NONLINEAR' },
  { label: 'Gamma 过程', value: 'GAMMA' },
  { label: '逆高斯过程', value: 'IG' },
  { label: '粒子滤波', value: 'PF' },
  { label: 'CNN 网络', value: 'CNN' },
  { label: 'LSTM 网络', value: 'LSTM' },
  { label: 'CNN-LSTM 混合网络', value: 'CNN_LSTM' },
  { label: '注意力网络', value: 'TRANSFORMER' },
  { label: '相似度匹配', value: 'SIMILARITY' },
  { label: 'Weibull 可靠性模型', value: 'WEIBULL' }
]

const deviceList = ref<DeviceVO[]>([]) // 设备下拉
const list = ref<RulPredictionVO[]>([]) // 历史预测记录
const total = ref(0) // 总条数
const loading = ref(false) // 列表加载中
const predictLoading = ref(false) // 预测中
const curveLoading = ref(false) // 曲线加载中
const prediction = ref<RulPredictionVO | null>(null) // 当前预测结果
const curveData = ref<RulCurveVO | null>(null) // 曲线数据
const queryFormRef = ref()

const queryParams = reactive({
  pageNo: 1,
  pageSize: 10,
  deviceId: undefined as number | undefined,
  modelCode: '',
  warningLevel: undefined as number | undefined,
  startTime: '',
  endTime: '',
  // 预测参数
  degradationModel: 'WIENER_NONLINEAR',
  horizonDays: 365,
  confidence: 0.9
})

// ==================== 展示辅助（null 安全） ====================

/** 数字统一 toFixed(1) */
const formatNum = (value?: number | null) =>
  value === null || value === undefined || Number.isNaN(Number(value))
    ? '-'
    : Number(value).toFixed(1)

/** 置信水平百分比 */
const formatPercent = (value?: number | null) =>
  value === null || value === undefined || Number.isNaN(Number(value))
    ? '-'
    : `${(Number(value) * 100).toFixed(0)}%`

/** 模型参数展示 */
const formatParams = (params?: Record<string, any> | null) => {
  if (!params) return '-'
  const keys = Object.keys(params)
  if (!keys.length) return '-'
  return keys.map((key) => `${key}=${params[key]}`).join(', ')
}

/** 退化模型名称 */
const getModelLabel = (value?: string | null) =>
  value ? DEGRADATION_MODEL_OPTIONS.find((item) => item.value === value)?.label || value : '-'

/** 预警等级：1正常 2关注 3预警 4紧急 */
const WARNING_LABEL: Record<number, string> = { 1: '正常', 2: '关注', 3: '预警', 4: '紧急' }
const getWarningLabel = (level?: number | null) =>
  level === null || level === undefined ? '-' : WARNING_LABEL[level] || '-'
const getWarningTagType = (level?: number | null): string => {
  switch (level) {
    case 1:
      return 'success'
    case 2:
      return 'warning'
    case 3:
      return 'danger'
    case 4:
      return 'danger'
    default:
      return 'info'
  }
}

// ==================== 数据加载 ====================

/** 设备下拉 */
const loadDevices = async () => {
  try {
    const data = await getDeviceSimpleList()
    deviceList.value = Array.isArray(data) ? data : []
    if (!queryParams.deviceId && deviceList.value.length) {
      queryParams.deviceId = deviceList.value[0]?.id
      await loadCurve()
      await loadLatest()
    }
  } catch (e) {
    deviceList.value = []
  }
}

/** 历史预测记录分页 */
const getList = async () => {
  loading.value = true
  try {
    const data = await getRulPage({
      pageNo: queryParams.pageNo,
      pageSize: queryParams.pageSize,
      deviceId: queryParams.deviceId,
      modelCode: queryParams.modelCode || undefined,
      warningLevel: queryParams.warningLevel,
      startTime: queryParams.startTime || undefined,
      endTime: queryParams.endTime || undefined
    })
    list.value = data?.list || []
    total.value = data?.total || 0
  } finally {
    loading.value = false
  }
}

/** 加载退化轨迹曲线 */
const loadCurve = async () => {
  if (!queryParams.deviceId) {
    curveData.value = null
    return
  }
  curveLoading.value = true
  try {
    const data = await getRulCurve(queryParams.deviceId, queryParams.modelCode || undefined)
    curveData.value = data || null
  } catch (e) {
    curveData.value = null
  } finally {
    curveLoading.value = false
  }
}

/** 加载设备最新预测结果 */
const loadLatest = async () => {
  if (!queryParams.deviceId) return
  try {
    const data = await getRulPage({
      pageNo: 1,
      pageSize: 1,
      deviceId: queryParams.deviceId
    })
    prediction.value = data?.list?.[0] || null
  } catch (e) {
    prediction.value = null
  }
}

/** 设备切换 */
const handleDeviceChange = async () => {
  queryParams.pageNo = 1
  prediction.value = null
  await Promise.all([getList(), loadCurve(), loadLatest()])
}

/** 执行 RUL 预测 */
const handlePredict = async () => {
  if (!queryParams.deviceId) {
    ElMessage.warning('请先选择设备')
    return
  }
  predictLoading.value = true
  try {
    const data = await predictRul({
      deviceId: queryParams.deviceId,
      horizonDays: queryParams.horizonDays,
      degradationModel: queryParams.degradationModel || undefined,
      modelCode: queryParams.modelCode || undefined,
      confidence: queryParams.confidence,
      save: true
    })
    if (data) {
      prediction.value = data
      ElMessage.success('预测完成')
    } else {
      ElMessage.warning('未返回预测结果，请稍后重试')
    }
    await Promise.all([loadCurve(), getList()])
  } catch (e) {
    // 请求层已提示错误，保持界面可用
  } finally {
    predictLoading.value = false
  }
}

/** 查看某条历史记录 */
const handleViewDetail = (row: RulPredictionVO) => {
  prediction.value = { ...row }
  ElMessage.info('已切换为所选记录的预测详情')
}

onMounted(async () => {
  await loadDevices()
  await getList()
})
</script>

<style scoped lang="scss">
.phm-rul {
  .block-title {
    margin-bottom: 12px;
    font-size: 14px;
    font-weight: 600;
    color: var(--el-text-color-primary);

    &::before {
      display: inline-block;
      width: 3px;
      height: 13px;
      margin-right: 6px;
      vertical-align: -1px;
      content: '';
      background-color: var(--el-color-primary);
      border-radius: 2px;
    }
  }

  .metric-card {
    margin-bottom: 8px;
    background-color: var(--el-fill-color-blank);
    border: 1px solid var(--el-border-color-lighter);
  }

  .metric-label {
    font-size: 13px;
    color: var(--el-text-color-secondary);
  }

  .metric-value {
    margin-top: 6px;
    font-size: 20px;
    font-weight: 600;
    color: var(--el-text-color-primary);
  }

  .metric-unit {
    margin-left: 4px;
    font-size: 12px;
    font-weight: 400;
    color: var(--el-text-color-secondary);
  }

  .metrics-item {
    display: flex;
    align-items: center;
    justify-content: space-between;
    padding: 10px 14px;
    background-color: var(--el-fill-color-light);
    border-radius: 4px;
  }

  .metrics-label {
    font-size: 13px;
    color: var(--el-text-color-secondary);
  }

  .metrics-value {
    font-size: 16px;
    font-weight: 600;
    color: var(--el-text-color-primary);
  }
}
</style>
