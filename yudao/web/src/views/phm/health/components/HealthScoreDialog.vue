<template>
  <!-- 设备健康评分弹窗：键值网格 + 仪表盘 + 雷达图 + 主要扣分项 + 健康趋势 -->
  <el-dialog
    v-model="innerVisible"
    title="设备健康评分"
    width="880px"
    top="6vh"
    append-to-body
    :close-on-click-modal="false"
    @closed="handleClosed"
  >
    <div v-loading="loading" class="health-score">
      <!-- 顶部 2 行 4 列键值网格（其中第 2 行第 4 列为空位） -->
      <el-descriptions :column="4" border size="default" class="info-grid">
        <el-descriptions-item label="设备名称">{{ deviceInfo?.deviceName || '-' }}</el-descriptions-item>
        <el-descriptions-item label="设备编码">{{ deviceInfo?.deviceCode || '-' }}</el-descriptions-item>
        <el-descriptions-item label="设备型号">{{ deviceInfo?.deviceModel || '-' }}</el-descriptions-item>
        <el-descriptions-item label="使用部门">{{ deviceInfo?.deptName || '-' }}</el-descriptions-item>
        <el-descriptions-item label="生命周期阶段">
          {{ deviceInfo?.lifecycleStageName || '-' }}
        </el-descriptions-item>
        <el-descriptions-item label="设备类别">{{ deviceInfo?.categoryName || deviceInfo?.category || '-' }}</el-descriptions-item>
        <el-descriptions-item label="评分方法">{{ methodLabel }}</el-descriptions-item>
        <el-descriptions-item label="评估窗口">{{ windowLabel }}</el-descriptions-item>
      </el-descriptions>

      <!-- 数据不足 / 加载失败 提示 -->
      <el-alert
        v-if="errorMsg"
        class="mt-12px"
        :title="errorMsg"
        type="warning"
        :closable="false"
        show-icon
      >
        <template #default>
          <el-button
            v-if="canRecalculate"
            type="primary"
            link
            :loading="loading"
            @click="doCalculate()"
          >
            重新评分
          </el-button>
        </template>
      </el-alert>

      <!-- 健康评分内容区 -->
      <template v-if="healthData">
        <el-row :gutter="16" class="mt-12px">
          <!-- 左：仪表盘 + 等级 + 计算时间 -->
          <el-col :span="10">
            <div class="block-title">健康指数</div>
            <HealthGaugeChart :score="healthData?.hiScore" :height="220" />
            <div class="gauge-meta">
              <HealthLevelTag
                :level="healthData?.healthLevel"
                :level-name="healthData?.healthLevelName"
                size="large"
              />
              <span class="meta-text">计算时间：{{ healthData?.calcTime || '-' }}</span>
            </div>
            <div class="meta-text">
              退化阶段：{{ degradationStageLabel }}
              <span v-if="healthData?.modelVersion"> ｜ 模型版本：{{ healthData?.modelVersion }}</span>
            </div>
          </el-col>

          <!-- 右：维度雷达图 + 维度得分/权重列表 -->
          <el-col :span="14">
            <div class="block-title">维度得分</div>
            <HealthRadarChart :sub-scores="healthData?.subScores || []" :height="220" />
            <el-table :data="healthData?.subScores || []" size="small" border class="sub-table">
              <el-table-column prop="name" label="维度" min-width="100" show-overflow-tooltip />
              <el-table-column label="得分" width="80" align="center">
                <template #default="{ row }">{{ formatNum(row?.score) }}</template>
              </el-table-column>
              <el-table-column label="权重" width="80" align="center">
                <template #default="{ row }">{{ formatPercent(row?.weight) }}</template>
              </el-table-column>
              <el-table-column prop="detail" label="说明" min-width="180" show-overflow-tooltip />
            </el-table>
          </el-col>
        </el-row>

        <!-- 主要扣分项 -->
        <div class="block-title mt-16px">主要扣分项</div>
        <el-table :data="healthData?.topFactors || []" size="small" border>
          <el-table-column prop="name" label="扣分项" min-width="120" show-overflow-tooltip />
          <el-table-column label="贡献值" width="100" align="center">
            <template #default="{ row }">
              <span :class="Number(row?.contribution) < 0 ? 'text-danger' : 'text-success'">
                {{ formatSigned(row?.contribution) }}
              </span>
            </template>
          </el-table-column>
          <el-table-column prop="suggestion" label="建议" min-width="220" show-overflow-tooltip />
          <template #empty>暂无扣分项</template>
        </el-table>

        <!-- 健康趋势 -->
        <div class="block-title mt-16px">健康趋势</div>
        <HealthTrendChart :device-id="deviceId" :window-days="windowDays" :height="220" />
      </template>
    </div>

    <template #footer>
      <el-button @click="innerVisible = false">关闭</el-button>
    </template>
  </el-dialog>
</template>

<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import HealthGaugeChart from './HealthGaugeChart.vue'
import HealthRadarChart from './HealthRadarChart.vue'
import HealthTrendChart from './HealthTrendChart.vue'
import HealthLevelTag from '@/views/phm/components/HealthLevelTag.vue'
import {
  calculateHealthIndex,
  getHealthIndexLatest,
  isHealthNoDataError,
  type HealthIndexVO
} from '@/api/phm/healthIndex'
import type { DeviceVO } from '@/api/phm/device'

defineOptions({ name: 'HealthScoreDialog' })

const props = withDefaults(
  defineProps<{
    /** 设备ID */
    deviceId?: number | null
    /** 设备基础信息（列表行数据，用于顶部网格展示） */
    deviceInfo?: DeviceVO | null
  }>(),
  {
    deviceId: null,
    deviceInfo: null
  }
)

const emit = defineEmits<{
  (e: 'update:modelValue', value: boolean): void
}>()

/** 支持父组件通过 v-model 控制（同时兼容 ref.open()） */
const modelValue = defineModel<boolean>({ default: false })

const isOpen = ref(false)
const dialogVisible = computed(() => modelValue.value || isOpen.value)
const innerVisible = computed({
  get: () => dialogVisible.value,
  set: (val: boolean) => {
    isOpen.value = val
    if (modelValue.value !== val) emit('update:modelValue', val)
    if (!val) handleClosed()
  }
})
const loading = ref(false)
const healthData = ref<HealthIndexVO | null>(null)
const errorMsg = ref('')
const canRecalculate = ref(true)

/** 评分方法与窗口（契约默认值） */
const method = 'COMBINED_WEIGHT'
const windowDays = 180

const METHOD_LABEL: Record<string, string> = {
  ENTROPY: '熵权法',
  AHP: '层次分析法',
  COMBINED_WEIGHT: 'AHP+熵权组合赋权',
  MAHALANOBIS: '马氏距离',
  PCA_FUSION: 'PCA融合',
  FUZZY: '模糊综合评判'
}

const methodLabel = computed(() => METHOD_LABEL[healthData.value?.method || method] || method)

const windowLabel = computed(() => {
  const start = healthData.value?.windowStart
  const end = healthData.value?.windowEnd
  if (start || end) return `${start || '-'} ~ ${end || '-'}`
  return `近 ${windowDays} 天`
})

const degradationStageLabel = computed(() => {
  const stage = healthData.value?.degradationStage
  const map: Record<string, string> = { NORMAL: '平稳', DEGRADING: '退化', CRITICAL: '临界' }
  return map[stage || ''] || stage || '-'
})

/** 数字统一 toFixed(1)，null 安全 */
const formatNum = (value?: number | null) =>
  value === null || value === undefined || Number.isNaN(Number(value))
    ? '-'
    : Number(value).toFixed(1)

/** 权重百分比展示 */
const formatPercent = (value?: number | null) =>
  value === null || value === undefined || Number.isNaN(Number(value))
    ? '-'
    : `${(Number(value) * 100).toFixed(1)}%`

/** 带符号数字 */
const formatSigned = (value?: number | null) => {
  if (value === null || value === undefined || Number.isNaN(Number(value))) return '-'
  const num = Number(value)
  return `${num > 0 ? '+' : ''}${num.toFixed(1)}`
}

/** 打开弹窗：先查最新评分，无数据则自动触发计算 */
const open = async () => {
  if (!props.deviceId) return
  isOpen.value = true
  healthData.value = null
  errorMsg.value = ''
  canRecalculate.value = true
  loading.value = true
  try {
    const latest = await getHealthIndexLatest(props.deviceId)
    if (latest) {
      healthData.value = latest as HealthIndexVO
      return
    }
    // 无历史评分记录 -> 自动触发一次计算
    await doCalculate()
  } catch (e: any) {
    if (isHealthNoDataError(e)) {
      errorMsg.value = '数据不足，无法评分，请先接入运行/维保/故障数据'
      canRecalculate.value = true
    } else if (e) {
      // 请求层已弹出错误提示，这里只补充弹窗内说明
      errorMsg.value = e?.msg || e?.message || '获取健康评分失败'
      canRecalculate.value = true
    } else {
      errorMsg.value = '获取健康评分失败，请点击重新评分'
      canRecalculate.value = true
    }
  } finally {
    loading.value = false
  }
}

/** 调用评分接口 */
const doCalculate = async () => {
  if (!props.deviceId) return
  loading.value = true
  errorMsg.value = ''
  try {
    const data = await calculateHealthIndex({
      deviceId: props.deviceId,
      method,
      windowDays,
      save: true
    })
    if (data) {
      healthData.value = data as HealthIndexVO
      canRecalculate.value = true
    } else {
      errorMsg.value = '未返回评分结果，请稍后重试'
    }
  } catch (e: any) {
    healthData.value = null
    if (isHealthNoDataError(e)) {
      errorMsg.value = '数据不足，无法评分，请先接入运行/维保/故障数据'
    } else {
      errorMsg.value = e?.msg || e?.message || '健康评分计算失败，请稍后重试'
    }
  } finally {
    loading.value = false
  }
}

const handleClosed = () => {
  healthData.value = null
  errorMsg.value = ''
  loading.value = false
}

// 父组件用 v-model 打开时同步触发加载
watch(
  modelValue,
  (val) => {
    if (val && !isOpen.value) {
      isOpen.value = true
      open()
    } else if (!val) {
      isOpen.value = false
    }
  },
  { immediate: true }
)

defineExpose({ open })
</script>

<style scoped lang="scss">
.health-score {
  min-height: 320px;
}

.info-grid {
  :deep(.el-descriptions__label) {
    width: 100px;
    color: var(--el-text-color-secondary);
  }
}

.block-title {
  margin-bottom: 8px;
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

.gauge-meta {
  display: flex;
  align-items: center;
  gap: 12px;
  padding: 0 8px 6px;
}

.meta-text {
  padding: 2px 8px 6px;
  font-size: 13px;
  color: var(--el-text-color-secondary);
}

.sub-table {
  margin-top: 8px;
}

.text-danger {
  color: var(--el-color-danger);
}

.text-success {
  color: var(--el-color-success);
}

.mt-12px {
  margin-top: 12px;
}

.mt-16px {
  margin-top: 16px;
}
</style>
