<template>
  <!-- 健康维度雷达图：维度取 subScores[].name -->
  <div ref="chartRef" v-loading="loading" :style="{ height: height + 'px', width: '100%' }"></div>
</template>

<script setup lang="ts">
import { onBeforeUnmount, onMounted, ref, watch, nextTick } from 'vue'
import * as echarts from 'echarts'
import type { SubScoreVO } from '@/api/phm/healthIndex'

defineOptions({ name: 'HealthRadarChart' })

const props = withDefaults(
  defineProps<{
    /** 维度得分列表 */
    subScores?: SubScoreVO[] | null
    /** 图表高度 px */
    height?: number
    /** 是否加载中 */
    loading?: boolean
  }>(),
  {
    subScores: () => [],
    height: 260,
    loading: false
  }
)

const chartRef = ref<HTMLDivElement>()
let chart: echarts.ECharts | undefined

const isDark = () => {
  if (typeof document === 'undefined') return false
  return document.documentElement.classList.contains('dark')
}

/** 空数据占位（5 个默认维度） */
const FALLBACK_DIMENSIONS = ['运行状态', '维保依从', '故障历史', '环境工况', '性能趋势']

const renderChart = () => {
  if (!chart) return
  const dark = isDark()
  const list = (props.subScores || []).filter((item) => !!item)
  const indicators = list.length
    ? list.map((item) => ({ name: item?.name || item?.key || '维度', max: 100 }))
    : FALLBACK_DIMENSIONS.map((name) => ({ name, max: 100 }))
  const values = list.length
    ? list.map((item) => (item?.score === null || item?.score === undefined ? 0 : Number(item.score)))
    : [0, 0, 0, 0, 0]

  chart.setOption(
    {
      backgroundColor: 'transparent',
      tooltip: { trigger: 'item' },
      radar: {
        center: ['50%', '54%'],
        radius: '64%',
        indicator: indicators,
        axisName: { color: dark ? '#cfcfcf' : '#606266', fontSize: 11 },
        splitLine: { lineStyle: { color: dark ? 'rgba(255,255,255,0.18)' : 'rgba(0,0,0,0.10)' } },
        splitArea: {
          areaStyle: {
            color: dark
              ? ['rgba(255,255,255,0.02)', 'rgba(255,255,255,0.05)']
              : ['rgba(64,158,255,0.03)', 'rgba(64,158,255,0.07)']
          }
        },
        axisLine: { lineStyle: { color: dark ? 'rgba(255,255,255,0.18)' : 'rgba(0,0,0,0.10)' } }
      },
      series: [
        {
          type: 'radar',
          symbolSize: 5,
          data: [
            {
              value: values,
              name: '维度得分',
              lineStyle: { color: '#409EFF', width: 2 },
              itemStyle: { color: '#409EFF' },
              areaStyle: { color: 'rgba(64, 158, 255, 0.28)' }
            }
          ]
        }
      ]
    },
    true
  )
}

const resize = () => chart?.resize()

onMounted(async () => {
  await nextTick()
  if (!chartRef.value) return
  chart = echarts.init(chartRef.value)
  renderChart()
  window.addEventListener('resize', resize)
})

onBeforeUnmount(() => {
  window.removeEventListener('resize', resize)
  chart?.dispose()
  chart = undefined
})

watch(
  () => props.subScores,
  () => renderChart(),
  { deep: true }
)
</script>
