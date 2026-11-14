<template>
  <!-- 健康等级标签：优 / 良 / 中 / 差 / 故障 五色 -->
  <el-tag :type="tagType" :effect="effect" :size="size" disable-transitions>
    {{ label }}
  </el-tag>
</template>

<script setup lang="ts">
import { computed } from 'vue'

defineOptions({ name: 'HealthLevelTag' })

const props = withDefaults(
  defineProps<{
    /** 健康等级：1优 2良 3中 4差 5故障；也允许直接传等级名称 */
    level?: number | string | null
    /** 等级名称（后端 healthLevelName 优先） */
    levelName?: string | null
    /** 标签尺寸 */
    size?: 'large' | 'default' | 'small'
    /** 标签风格 */
    effect?: 'dark' | 'light' | 'plain'
  }>(),
  {
    level: undefined,
    levelName: '',
    size: 'default',
    effect: 'light'
  }
)

/** 五色映射：优=success 良=primary 中=warning 差=danger 故障=danger(dark) */
const LEVEL_COLOR: Record<number, 'success' | 'primary' | 'warning' | 'danger' | 'info'> = {
  1: 'success',
  2: 'primary',
  3: 'warning',
  4: 'danger',
  5: 'danger'
}

const LEVEL_TEXT: Record<number, string> = {
  1: '优',
  2: '良',
  3: '中',
  4: '差',
  5: '故障'
}

/** 归一化等级：支持数字、数字字符串、中文名称 */
const normalizeLevel = computed<number>(() => {
  const raw = props.level
  if (raw === null || raw === undefined || raw === '') {
    // 退化到按名称反查
    const idx = Object.values(LEVEL_TEXT).indexOf(String(props.levelName || ''))
    return idx >= 0 ? idx + 1 : 0
  }
  const num = Number(raw)
  if (!Number.isNaN(num) && num >= 1 && num <= 5) {
    return num
  }
  const idx = Object.values(LEVEL_TEXT).indexOf(String(raw))
  return idx >= 0 ? idx + 1 : 0
})

const label = computed(() => {
  if (props.levelName) return props.levelName
  return LEVEL_TEXT[normalizeLevel.value] || '未知'
})

const tagType = computed(() => LEVEL_COLOR[normalizeLevel.value] || 'info')

/** 故障级使用深色标签，突出显示 */
const effect = computed(() => {
  if (normalizeLevel.value === 5) return 'dark'
  return props.effect
})
</script>
