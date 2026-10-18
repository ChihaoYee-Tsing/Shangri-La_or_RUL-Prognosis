<template>
  <!-- 健康指数仪表盘：0-100，按分数区间变色 -->
  <div ref="chartRef" v-loading="loading" :style="{ height: height + 'px', width: '100%' }"></div>
</template>

<script setup lang="ts">
import { onBeforeUnmount, onMounted, ref, watch, nextTick } from 'vue'
import * as echarts from 'echarts'

defineOptions({ name: 'HealthGaugeChart' })

const props = withDefaults(
  defineProps<{
    /** 健康指数 0-100，允许 null */
    score?: number | null
    /** 图表高度 px */
    height?: number
    /** 是否加载中 */
    loading?: boolean
  }>(),
  {
    score: null,
    height: 240,
    loading: false
  }
)

const chartRef = ref<HTMLDivElement>()
let chart: echarts.ECharts | undefined

/** 是否为暗色主题（读取 html.dark，由 yudao 布局切换） */
const isDark = () => {
  if (typeof document === 'undefined') return false
  return document.documentElement.classList.contains('dark')
}

/** 按分数取颜色（与健康等级五色一致） */
const scoreColor = (score: number | null | undefined) => {
  if (score === null || score === undefined || Number.isNaN(Number(score))) return '#909399'
  const val = Number(score)
  if (val >= 90) return '#67C23A' // 优
  if (val >= 75) return '#409EFF' // 良
  if (val >= 60) return '#E6A23C' // 中
  if (val >= 40) return '#F56C6C' // 差
  return '#C45656' // 故障
}

const renderChart = () => {
  if (!chart) return
  const score = props.score === null || props.score === undefined ? undefined : Number(props.score)
  const dark = isDark()
  chart.setOption(
    {
      backgroundColor: 'transparent',
      series: [
        {
          type: 'gauge',
          min: 0,
          max: 100,
          startAngle: 210,
          endAngle: -30,
          radius: '92%',
          center: ['50%', '58%'],
          splitNumber: 5,
          progress: {
            show: true,
            width: 12,
            roundCap: true,
            itemStyle: { color: scoreColor(score) }
          },
          axisLine: {
            lineStyle: {
              width: 12,
              color: [
                [0.4, '#C45656'],
                [0.6, '#F56C6C'],
                [0.75, '#E6A23C'],
                [0.9, '#409EFF'],
                [1, '#67C23A']
              ]
            }
          },
          pointer: {
            show: true,
            length: '58%',
            width: 4,
            itemStyle: { color: 'auto' }
          },
          axisTick: { distance: -14, length: 4, lineStyle: { color: dark ? '#8f8f8f' : '#c0c4cc' } },
          splitLine: { distance: -16, length: 10, lineStyle: { color: dark ? '#8f8f8f' : '#c0c4cc' } },
          axisLabel: {
            distance: 18,
            fontSize: 11,
            color: dark ? '#cfcfcf' : '#606266'
          },
          anchor: { show: true, size: 10, itemStyle: { color: scoreColor(score) } },
          title: {
            show: true,
            offsetCenter: [0, '78%'],
            fontSize: 13,
            color: dark ? '#cfcfcf' : '#909399'
          },
          detail: {
            valueAnimation: true,
            offsetCenter: [0, '46%'],
            fontSize: 26,
            fontWeight: 'bold',
            formatter: (value: number) => (value === undefined || value === null ? '-' : value.toFixed(1)),
            color: scoreColor(score)
          },
          data: [{ value: score as any, name: '健康指数' }]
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

watch(() => props.score, () => renderChart())
</script>
