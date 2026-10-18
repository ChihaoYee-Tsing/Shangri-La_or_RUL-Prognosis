<template>
  <!-- RUL 退化轨迹与预测区间：历史实线 / 预测均值虚线 / 上下界半透明带 / 失效阈值红色虚线 -->
  <div ref="chartRef" v-loading="loading" :style="{ height: height + 'px', width: '100%' }"></div>
</template>

<script setup lang="ts">
import { onBeforeUnmount, onMounted, ref, watch, nextTick } from 'vue'
import * as echarts from 'echarts'
import type { RulCurveVO } from '@/api/phm/rul'

defineOptions({ name: 'RulCurveChart' })

const props = withDefaults(
  defineProps<{
    /** 曲线数据（GET /phm/rul/curve） */
    curve?: RulCurveVO | null
    /** Y 轴名称，如「退化量」 */
    yAxisName?: string
    /** 图表高度 px */
    height?: number
    /** 是否加载中 */
    loading?: boolean
  }>(),
  {
    curve: null,
    yAxisName: '退化量',
    height: 340,
    loading: false
  }
)

const chartRef = ref<HTMLDivElement>()
let chart: echarts.ECharts | undefined

const isDark = () => {
  if (typeof document === 'undefined') return false
  return document.documentElement.classList.contains('dark')
}

/** 全部为空时给出占位提示 */
const isEmpty = () => {
  const c = props.curve
  if (!c) return true
  const size =
    (c.historyY?.length || 0) + (c.predictY?.length || 0) + (c.historyX?.length || 0)
  return size === 0
}

/** 数字安全转换（null -> null，折线断点） */
const toNumOrNull = (value: any) => {
  if (value === null || value === undefined || value === '') return null
  const num = Number(value)
  return Number.isNaN(num) ? null : num
}

const renderChart = () => {
  if (!chart) return
  const dark = isDark()
  const c = props.curve || {}
  const historyX = (c.historyX || []).map((v) => Number(v))
  const historyY = (c.historyY || []).map(toNumOrNull)
  const predictX = (c.predictX || []).map((v) => Number(v))
  const predictY = (c.predictY || []).map(toNumOrNull)
  const lowerY = (c.lowerY || []).map(toNumOrNull)
  const upperY = (c.upperY || []).map(toNumOrNull)

  // 预测区间带：用 areaStyle 绘制 upper 与 lower 之间的半透明区域
  // 说明：lower 的「基线」由 upper 系列通过 stack 实现，故 lower 取 (lower - upper) 的差值
  const bandValues = predictY.map((_, index) => {
    const up = upperY[index]
    const low = lowerY[index]
    if (up === null || low === null) return null
    return Math.max(Number(up) - Number(low), 0)
  })
  const bandBase = upperY

  // 历史 + 预测拼接（保证预测段与历史段在图上连续）
  const allX = [...historyX, ...predictX]
  const historySeriesData: (number | null)[] = [...historyY, ...predictX.map(() => null)]
  const predictSeriesData: (number | null)[] = [
    ...historyX.map((_, index) => (index === historyX.length - 1 ? historyY[index] : null)),
    ...predictY
  ]
  const upperSeriesData: (number | null)[] = [
    ...historyX.map(() => null),
    ...bandBase
  ]
  const bandSeriesData: (number | null)[] = [
    ...historyX.map(() => null),
    ...bandValues
  ]

  const axisColor = dark ? 'rgba(255,255,255,0.24)' : 'rgba(0,0,0,0.16)'
  const splitColor = dark ? 'rgba(255,255,255,0.10)' : 'rgba(0,0,0,0.06)'
  const labelColor = dark ? '#cfcfcf' : '#606266'

  chart.setOption(
    {
      backgroundColor: 'transparent',
      grid: { left: 56, right: 24, top: 44, bottom: 40 },
      legend: {
        top: 4,
        textStyle: { color: labelColor, fontSize: 12 },
        data: ['历史退化轨迹', '预测均值', '置信区间']
      },
      tooltip: {
        trigger: 'axis',
        // 只展示对外可见的系列，隐藏堆叠底座
        formatter: (params: any) => {
          const arr = Array.isArray(params) ? params : [params]
          const visible = arr.filter((item: any) =>
            ['历史退化轨迹', '预测均值', '置信区间'].includes(item?.seriesName)
          )
          if (!visible.length) return ''
          const head = `<div style="margin-bottom:4px;">${visible[0]?.axisValueLabel ?? ''}</div>`
          const rows = visible
            .map((item: any) => {
              const value = item?.value
              const text =
                value === null || value === undefined || Number.isNaN(Number(value))
                  ? '-'
                  : Number(value).toFixed(3)
              return `<div>${item?.marker ?? ''}${item?.seriesName ?? ''}：${text}</div>`
            })
            .join('')
          return head + rows
        }
      },
      xAxis: {
        type: 'category',
        boundaryGap: false,
        data: allX,
        name: '时间序号',
        nameTextStyle: { color: labelColor },
        axisLine: { lineStyle: { color: axisColor } },
        axisLabel: { color: labelColor, fontSize: 11 }
      },
      yAxis: {
        type: 'value',
        name: props.yAxisName,
        nameTextStyle: { color: labelColor },
        scale: true,
        axisLine: { show: false },
        splitLine: { lineStyle: { color: splitColor } },
        axisLabel: { color: labelColor, fontSize: 11 }
      },
      series: [
        // 置信区间底座（透明）
        {
          name: '置信区间底座',
          type: 'line',
          stack: 'band',
          symbol: 'none',
          lineStyle: { opacity: 0 },
          areaStyle: { opacity: 0 },
          data: bandBase,
          silent: true,
          tooltip: { show: false },
          legendHoverLink: false,
          z: 1
        },
        // 置信区间带（半透明）
        {
          name: '置信区间',
          type: 'line',
          stack: 'band',
          symbol: 'none',
          lineStyle: { opacity: 0 },
          areaStyle: { color: 'rgba(230, 162, 60, 0.22)' },
          data: bandSeriesData,
          silent: true,
          z: 1
        },
        // 历史退化轨迹（实线）
        {
          name: '历史退化轨迹',
          type: 'line',
          smooth: true,
          showSymbol: false,
          connectNulls: false,
          data: historySeriesData,
          lineStyle: { color: '#409EFF', width: 2 },
          itemStyle: { color: '#409EFF' },
          z: 3
        },
        // 预测均值（虚线）
        {
          name: '预测均值',
          type: 'line',
          smooth: true,
          showSymbol: false,
          connectNulls: false,
          data: predictSeriesData,
          lineStyle: { color: '#67C23A', width: 2, type: 'dashed' },
          itemStyle: { color: '#67C23A' },
          z: 3
        },
        // 失效阈值（红色虚线 markLine）
        {
          name: '失效阈值',
          type: 'line',
          data: [],
          silent: true,
          markLine: {
            silent: true,
            symbol: 'none',
            label: {
              formatter: `失效阈值 ${toNumOrNull(c.threshold) ?? '-'}`,
              color: '#F56C6C',
              fontSize: 11,
              position: 'insideEndTop'
            },
            lineStyle: { color: '#F56C6C', type: 'dashed', width: 1.5 },
            data:
              toNumOrNull(c.threshold) === null ? [] : [{ yAxis: Number(c.threshold) }]
          }
        }
      ],
      graphic: isEmpty()
        ? [
            {
              type: 'text',
              left: 'center',
              top: 'middle',
              style: { text: '暂无退化轨迹数据，请先执行 RUL 预测', fill: labelColor, fontSize: 13 }
            }
          ]
        : []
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
  () => props.curve,
  () => renderChart(),
  { deep: true }
)
</script>
