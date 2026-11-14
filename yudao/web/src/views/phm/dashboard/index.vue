<template>
  <!-- 健康大屏：设备总数 / 健康等级分布 / 平均健康指数 / 预警数 / 平均剩余寿命 -->
  <div v-loading="loading" class="phm-dashboard">
    <!-- 顶部指标卡 -->
    <el-row :gutter="16">
      <el-col v-for="card in statCards" :key="card.key" :xs="24" :sm="12" :md="8" :lg="4">
        <div class="stat-card" :class="`stat-card--${card.color}`">
          <div class="stat-icon">
            <el-icon :size="26"><component :is="card.icon" /></el-icon>
          </div>
          <div class="stat-body">
            <div class="stat-value">
              {{ card.value }}<span v-if="card.unit" class="stat-unit">{{ card.unit }}</span>
            </div>
            <div class="stat-label">{{ card.label }}</div>
          </div>
        </div>
      </el-col>
    </el-row>

    <!-- 图表区 -->
    <el-row :gutter="16" class="mt-16px">
      <el-col :xs="24" :md="12" :lg="8">
        <div class="panel">
          <div class="panel-title">健康等级分布</div>
          <div ref="levelChartRef" class="chart-box" style="height: 300px"></div>
        </div>
      </el-col>
      <el-col :xs="24" :md="12" :lg="8">
        <div class="panel">
          <div class="panel-title">生命周期阶段分布</div>
          <div ref="stageChartRef" class="chart-box" style="height: 300px"></div>
        </div>
      </el-col>
      <el-col :xs="24" :md="24" :lg="8">
        <div class="panel">
          <div class="panel-title">关键指标</div>
          <div class="key-metrics">
            <div class="key-item">
              <span class="key-label">平均健康指数</span>
              <span class="key-value">{{ formatNum(overview?.avgHiScore) }}</span>
            </div>
            <div class="key-item">
              <span class="key-label">平均剩余寿命</span>
              <span class="key-value">
                {{ formatNum(overview?.avgRulDays) }}<span class="key-unit">天</span>
              </span>
            </div>
            <div class="key-item">
              <span class="key-label">预警设备数</span>
              <span class="key-value text-warning">{{ overview?.warningCount ?? 0 }}</span>
            </div>
            <div class="key-item">
              <span class="key-label">故障设备数</span>
              <span class="key-value text-danger">{{ overview?.faultCount ?? 0 }}</span>
            </div>
            <div class="key-item">
              <span class="key-label">设备总数</span>
              <span class="key-value">{{ overview?.deviceTotal ?? 0 }}</span>
            </div>
          </div>
        </div>
      </el-col>
    </el-row>
  </div>
</template>

<script setup lang="ts">
import { computed, markRaw, onBeforeUnmount, onMounted, ref, watch, nextTick } from 'vue'
import * as echarts from 'echarts'
import {
  Bell,
  DataAnalysis,
  Odometer,
  TrendCharts,
  WarningFilled,
  Monitor
} from '@element-plus/icons-vue'
import { getHealthOverview, type HealthOverviewVO } from '@/api/phm/healthIndex'
import { getUnhandledAlarmCount } from '@/api/phm/alarm'

defineOptions({ name: 'PhmDashboard' })

const loading = ref(false)
const overview = ref<HealthOverviewVO | null>(null)
const unhandledCount = ref<number>(0)

const levelChartRef = ref<HTMLDivElement>()
const stageChartRef = ref<HTMLDivElement>()
let levelChart: echarts.ECharts | undefined
let stageChart: echarts.ECharts | undefined

/** 健康等级文案与颜色（优/良/中/差/故障） */
const LEVEL_META: { key: string; name: string; color: string }[] = [
  { key: '1', name: '优', color: '#67C23A' },
  { key: '2', name: '良', color: '#409EFF' },
  { key: '3', name: '中', color: '#E6A23C' },
  { key: '4', name: '差', color: '#F56C6C' },
  { key: '5', name: '故障', color: '#C45656' }
]

/** 生命周期阶段文案（LifecycleStageEnum） */
const STAGE_META: { key: string; name: string }[] = [
  { key: '1', name: '采购' },
  { key: '2', name: '入库' },
  { key: '3', name: '使用' },
  { key: '4', name: '维修' },
  { key: '5', name: '停用' },
  { key: '6', name: '报废' }
]

const formatNum = (value?: number | null) =>
  value === null || value === undefined || Number.isNaN(Number(value))
    ? '-'
    : Number(value).toFixed(1)

const statCards = computed(() => [
  {
    key: 'deviceTotal',
    label: '设备总数',
    value: overview.value?.deviceTotal ?? 0,
    unit: '台',
    icon: markRaw(Monitor),
    color: 'primary'
  },
  {
    key: 'avgHiScore',
    label: '平均健康指数',
    value: formatNum(overview.value?.avgHiScore),
    unit: '',
    icon: markRaw(Odometer),
    color: 'success'
  },
  {
    key: 'warningCount',
    label: '预警设备数',
    value: overview.value?.warningCount ?? 0,
    unit: '台',
    icon: markRaw(WarningFilled),
    color: 'warning'
  },
  {
    key: 'faultCount',
    label: '故障设备数',
    value: overview.value?.faultCount ?? 0,
    unit: '台',
    icon: markRaw(DataAnalysis),
    color: 'danger'
  },
  {
    key: 'avgRulDays',
    label: '平均剩余寿命',
    value: formatNum(overview.value?.avgRulDays),
    unit: '天',
    icon: markRaw(TrendCharts),
    color: 'info'
  },
  {
    key: 'unhandledCount',
    label: '未处理告警',
    value: unhandledCount.value ?? 0,
    unit: '条',
    icon: markRaw(Bell),
    color: 'danger'
  }
])

/** 是否为暗色主题（yudao 布局切换 html.dark） */
const isDark = () => {
  if (typeof document === 'undefined') return false
  return document.documentElement.classList.contains('dark')
}

/** 读取主题背景色，兼容暗色大屏 */
const themeBg = () => {
  if (typeof window === 'undefined') return 'transparent'
  const value = getComputedStyle(document.documentElement)
    .getPropertyValue('--el-bg-color')
    .trim()
  if (!value) return 'transparent'
  // 仅接受可被浏览器解析的颜色写法（#hex / rgb / rgba / hsl）
  const canvas = document.createElement('canvas')
  const ctx = canvas.getContext('2d')
  if (!ctx) return 'transparent'
  ctx.fillStyle = '#000'
  ctx.fillStyle = value
  const parsed = ctx.fillStyle
  if (typeof parsed !== 'string' || !parsed) return 'transparent'
  return parsed
}

const axisLabelColor = () => (isDark() ? '#cfcfcf' : '#606266')

/** 健康等级分布饼图 */
const renderLevelChart = () => {
  if (!levelChart) return
  const counts = overview.value?.levelCounts || {}
  const data = LEVEL_META.map((item) => ({
    name: item.name,
    value: Number(counts[item.key] ?? 0),
    itemStyle: { color: item.color }
  }))
  const total = data.reduce((sum, item) => sum + (Number.isNaN(item.value) ? 0 : item.value), 0)
  levelChart.setOption(
    {
      backgroundColor: 'transparent',
      tooltip: { trigger: 'item', formatter: '{b}：{c} 台（{d}%）' },
      legend: {
        bottom: 0,
        textStyle: { color: axisLabelColor() },
        data: LEVEL_META.map((item) => item.name)
      },
      series: [
        {
          type: 'pie',
          radius: ['42%', '68%'],
          center: ['50%', '46%'],
          avoidLabelOverlap: true,
          itemStyle: { borderColor: themeBg(), borderWidth: 2 },
          label: {
            show: true,
            color: axisLabelColor(),
            formatter: '{b}\n{c}'
          },
          labelLine: { lineStyle: { color: axisLabelColor() } },
          data: total > 0 ? data : []
        }
      ],
      graphic:
        total > 0
          ? []
          : [
              {
                type: 'text',
                left: 'center',
                top: 'middle',
                style: { text: '暂无健康评分数据', fill: axisLabelColor(), fontSize: 13 }
              }
            ]
    },
    true
  )
}

/** 生命周期阶段分布柱状图 */
const renderStageChart = () => {
  if (!stageChart) return
  const counts = overview.value?.lifecycleCounts || {}
  const names = STAGE_META.map((item) => item.name)
  const values = STAGE_META.map((item) => Number(counts[item.key] ?? 0))
  stageChart.setOption(
    {
      backgroundColor: 'transparent',
      grid: { left: 40, right: 20, top: 24, bottom: 30 },
      tooltip: { trigger: 'axis', axisPointer: { type: 'shadow' } },
      xAxis: {
        type: 'category',
        data: names,
        axisLine: { lineStyle: { color: isDark() ? 'rgba(255,255,255,0.24)' : 'rgba(0,0,0,0.16)' } },
        axisLabel: { color: axisLabelColor() }
      },
      yAxis: {
        type: 'value',
        minInterval: 1,
        splitLine: { lineStyle: { color: isDark() ? 'rgba(255,255,255,0.10)' : 'rgba(0,0,0,0.06)' } },
        axisLabel: { color: axisLabelColor() }
      },
      series: [
        {
          type: 'bar',
          barWidth: '46%',
          data: values,
          itemStyle: {
            borderRadius: [4, 4, 0, 0],
            color: new echarts.graphic.LinearGradient(0, 0, 0, 1, [
              { offset: 0, color: '#409EFF' },
              { offset: 1, color: 'rgba(64, 158, 255, 0.35)' }
            ])
          },
          label: { show: true, position: 'top', color: axisLabelColor() }
        }
      ]
    },
    true
  )
}

const resize = () => {
  levelChart?.resize()
  stageChart?.resize()
}

/** 加载总览数据 + 未处理告警数 */
const loadOverview = async () => {
  loading.value = true
  try {
    const data = await getHealthOverview()
    overview.value = data || null
  } catch (e) {
    overview.value = null
  }
  // 未处理告警数（失败不影响总览展示）
  try {
    const count = await getUnhandledAlarmCount()
    unhandledCount.value = count === null || count === undefined ? 0 : Number(count)
  } catch (e) {
    unhandledCount.value = 0
  }
  loading.value = false
  await nextTick()
  renderLevelChart()
  renderStageChart()
}

onMounted(async () => {
  await nextTick()
  if (levelChartRef.value) levelChart = echarts.init(levelChartRef.value)
  if (stageChartRef.value) stageChart = echarts.init(stageChartRef.value)
  renderLevelChart()
  renderStageChart()
  window.addEventListener('resize', resize)
  await loadOverview()
})

onBeforeUnmount(() => {
  window.removeEventListener('resize', resize)
  levelChart?.dispose()
  stageChart?.dispose()
  levelChart = undefined
  stageChart = undefined
})

watch(
  () => overview.value,
  () => {
    renderLevelChart()
    renderStageChart()
  },
  { deep: true }
)
</script>

<style scoped lang="scss">
.phm-dashboard {
  min-height: calc(100vh - 140px);
  padding: 4px;

  .stat-card {
    display: flex;
    align-items: center;
    gap: 12px;
    padding: 16px;
    margin-bottom: 16px;
    background-color: var(--el-bg-color-overlay, var(--el-bg-color));
    border: 1px solid var(--el-border-color-lighter);
    border-radius: 6px;
    transition: border-color 0.2s;

    &:hover {
      border-color: var(--el-color-primary);
    }
  }

  .stat-icon {
    display: flex;
    align-items: center;
    justify-content: center;
    width: 48px;
    height: 48px;
    border-radius: 8px;
    background-color: var(--el-fill-color-light);
  }

  .stat-body {
    flex: 1;
    min-width: 0;
  }

  .stat-value {
    font-size: 22px;
    font-weight: 600;
    line-height: 1.3;
    color: var(--el-text-color-primary);
  }

  .stat-unit {
    margin-left: 2px;
    font-size: 12px;
    font-weight: 400;
    color: var(--el-text-color-secondary);
  }

  .stat-label {
    font-size: 13px;
    color: var(--el-text-color-secondary);
  }

  .stat-card--primary .stat-icon {
    color: var(--el-color-primary);
  }

  .stat-card--success .stat-icon {
    color: var(--el-color-success);
  }

  .stat-card--warning .stat-icon {
    color: var(--el-color-warning);
  }

  .stat-card--danger .stat-icon {
    color: var(--el-color-danger);
  }

  .stat-card--info .stat-icon {
    color: var(--el-color-info);
  }

  .panel {
    padding: 16px;
    margin-bottom: 16px;
    background-color: var(--el-bg-color-overlay, var(--el-bg-color));
    border: 1px solid var(--el-border-color-lighter);
    border-radius: 6px;
  }

  .panel-title {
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

  .chart-box {
    width: 100%;
  }

  .key-metrics {
    display: flex;
    flex-direction: column;
    gap: 10px;
  }

  .key-item {
    display: flex;
    align-items: center;
    justify-content: space-between;
    padding: 10px 14px;
    background-color: var(--el-fill-color-light);
    border-radius: 4px;
  }

  .key-label {
    font-size: 13px;
    color: var(--el-text-color-secondary);
  }

  .key-value {
    font-size: 18px;
    font-weight: 600;
    color: var(--el-text-color-primary);
  }

  .key-unit {
    margin-left: 2px;
    font-size: 12px;
    font-weight: 400;
    color: var(--el-text-color-secondary);
  }

  .text-warning {
    color: var(--el-color-warning);
  }

  .text-danger {
    color: var(--el-color-danger);
  }
}
</style>
