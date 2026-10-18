<template>
  <!-- 健康趋势折线图：数据来自 GET /phm/health-index/trend -->
  <div ref="chartRef" v-loading="loading" :style="{ height: height + 'px', width: '100%' }"></div>
</template>

<script setup lang="ts">
import { onBeforeUnmount, onMounted, ref, watch, nextTick } from 'vue'
import * as echarts from 'echarts'
import { getHealthIndexTrend } from '@/api/phm/healthIndex'

defineOptions({ name: 'HealthTrendChart' })

const props = withDefaults(
  defineProps<{
    /** 设备ID */
    deviceId?: number | null
    /** 趋势窗口天数，默认 180 天（与评分窗口一致） */
    windowDays?: number
    /** 聚合粒度：DAY | WEEK | MONTH */
    granularity?: string
    /** 图表高度 px */
    height?: number
  }>(),
  {
    deviceId: null,
    windowDays: 180,
    granularity: 'DAY',
    height: 240
  }
)

const chartRef = ref<HTMLDivElement>()
const loading = ref(false)
let chart: echarts.ECharts | undefined

const isDark = () => {
  if (typeof document === 'undefined') return false
  return document.documentElement.classList.contains('dark')
}

/** yyyy-MM-dd HH:mm:ss -> yyyy-MM-dd */
const formatDate = (value?: string | null) => {
  if (!value) return ''
  return String(value).length >= 10 ? String(value).substring(0, 10) : String(value)
}

/** 生成 yyyy-MM-dd */
const dateStr = (date: Date) => {
  const y = date.getFullYear()
  const m = `${date.getMonth() + 1}`.padStart(2, '0')
  const d = `${date.getDate()}`.padStart(2, '0')
  return `${y}-${m}-${d}`
}

const renderChart = (rows: any[]) => {
  if (!chart) return
  const dark = isDark()
  const list = (rows || []).filter((row) => !!row)
  const xData = list.map((row) => formatDate(row?.calcTime))
  const yData = list.map((row) =>
    row?.hiScore === null || row?.hiScore === undefined ? null : Number(row.hiScore)
  )

  chart.setOption(
    {
      backgroundColor: 'transparent',
      grid: { left: 46, right: 20, top: 30, bottom: 28 },
      tooltip: {
        trigger: 'axis',
        valueFormatter: (value: any) =>
          value === null || value === undefined ? '-' : Number(value).toFixed(1)
      },
      xAxis: {
        type: 'category',
        boundaryGap: false,
        data: xData,
        axisLine: { lineStyle: { color: dark ? 'rgba(255,255,255,0.24)' : 'rgba(0,0,0,0.16)' } },
        axisLabel: { color: dark ? '#cfcfcf' : '#606266', fontSize: 11 }
      },
      yAxis: {
        type: 'value',
        min: 0,
        max: 100,
        splitLine: { lineStyle: { color: dark ? 'rgba(255,255,255,0.10)' : 'rgba(0,0,0,0.06)' } },
        axisLabel: { color: dark ? '#cfcfcf' : '#606266', fontSize: 11 }
      },
      series: [
        {
          type: 'line',
          name: '健康指数',
          smooth: true,
          showSymbol: list.length <= 40,
          symbolSize: 5,
          connectNulls: true,
          data: yData,
          lineStyle: { color: '#409EFF', width: 2 },
          itemStyle: { color: '#409EFF' },
          areaStyle: {
            color: new echarts.graphic.LinearGradient(0, 0, 0, 1, [
              { offset: 0, color: 'rgba(64, 158, 255, 0.35)' },
              { offset: 1, color: 'rgba(64, 158, 255, 0.02)' }
            ])
          },
          markLine: {
            silent: true,
            symbol: 'none',
            label: { formatter: '{b}', color: dark ? '#cfcfcf' : '#909399', fontSize: 11 },
            data: [
              { yAxis: 75, name: '良', lineStyle: { color: '#409EFF', type: 'dashed' } },
              { yAxis: 60, name: '中', lineStyle: { color: '#E6A23C', type: 'dashed' } },
              { yAxis: 40, name: '失效阈值', lineStyle: { color: '#F56C6C', type: 'dashed' } }
            ]
          }
        }
      ]
    },
    true
  )
}

const loadData = async () => {
  if (!props.deviceId) {
    renderChart([])
    return
  }
  loading.value = true
  try {
    const end = new Date()
    const start = new Date()
    start.setDate(start.getDate() - (props.windowDays || 180))
    const data = await getHealthIndexTrend({
      deviceId: props.deviceId as number,
      startTime: `${dateStr(start)} 00:00:00`,
      endTime: `${dateStr(end)} 23:59:59`,
      granularity: props.granularity || 'DAY'
    })
    renderChart(Array.isArray(data) ? data : [])
  } catch (e) {
    // 无趋势数据时展示空图，不阻断弹窗
    renderChart([])
  } finally {
    loading.value = false
  }
}

const resize = () => chart?.resize()

onMounted(async () => {
  await nextTick()
  if (!chartRef.value) return
  chart = echarts.init(chartRef.value)
  renderChart([])
  window.addEventListener('resize', resize)
  await loadData()
})

onBeforeUnmount(() => {
  window.removeEventListener('resize', resize)
  chart?.dispose()
  chart = undefined
})

watch(
  () => props.deviceId,
  () => loadData()
)
</script>
