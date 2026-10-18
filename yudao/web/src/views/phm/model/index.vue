<template>
  <!-- 模型管理：模型列表 + 训练/发布/下线/指标详情 -->
  <div class="phm-model">
    <ContentWrap>
      <!-- 搜索表单 -->
      <el-form ref="queryFormRef" :inline="true" :model="queryParams" class="-mb-15px">
        <el-form-item label="模型编码" prop="modelCode">
          <el-input
            v-model="queryParams.modelCode"
            placeholder="请输入模型编码"
            clearable
            class="!w-220px"
            @keyup.enter="handleQuery"
          />
        </el-form-item>
        <el-form-item label="算法类型" prop="algorithmType">
          <el-select
            v-model="queryParams.algorithmType"
            placeholder="请选择算法类型"
            clearable
            class="!w-220px"
          >
            <el-option
              v-for="item in ALGORITHM_TYPE_OPTIONS"
              :key="item.value"
              :label="item.label"
              :value="item.value"
            />
          </el-select>
        </el-form-item>
        <el-form-item label="状态" prop="status">
          <el-select
            v-model="queryParams.status"
            placeholder="请选择状态"
            clearable
            class="!w-160px"
          >
            <el-option
              v-for="item in MODEL_STATUS_OPTIONS"
              :key="item.value"
              :label="item.label"
              :value="item.value"
            />
          </el-select>
        </el-form-item>
        <el-form-item>
          <el-button type="primary" @click="handleQuery">
            <el-icon class="mr-5px"><Search /></el-icon>
            搜索
          </el-button>
          <el-button @click="resetQuery">
            <el-icon class="mr-5px"><Refresh /></el-icon>
            重置
          </el-button>
        </el-form-item>
      </el-form>
    </ContentWrap>

    <ContentWrap>
      <div class="mb-12px">
        <el-button type="primary" @click="handleOpenTrain()">
          <el-icon class="mr-5px"><MagicStick /></el-icon>
          新建 / 训练模型
        </el-button>
      </div>

      <el-table v-loading="loading" :data="list" :stripe="true" :show-overflow-tooltip="true">
        <el-table-column label="模型编码" prop="modelCode" min-width="170" />
        <el-table-column label="模型名称" prop="modelName" min-width="180" />
        <el-table-column label="算法类型" min-width="150">
          <template #default="{ row }">
            {{ row?.algorithmTypeName || getAlgorithmLabel(row?.algorithmType) }}
          </template>
        </el-table-column>
        <el-table-column label="适用类别" min-width="120">
          <template #default="{ row }">{{ row?.deviceCategory || '-' }}</template>
        </el-table-column>
        <el-table-column label="数据集" min-width="140">
          <template #default="{ row }">{{ row?.datasetCode || '-' }}</template>
        </el-table-column>
        <el-table-column label="版本" prop="version" width="80" align="center" />
        <el-table-column label="状态" width="100" align="center">
          <template #default="{ row }">
            <el-tag :type="getStatusTagType(row?.status)" disable-transitions>
              {{ getStatusLabel(row?.status, row?.statusName) }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column label="RMSE" width="90" align="center">
          <template #default="{ row }">{{ formatNum(row?.metrics?.rmse) }}</template>
        </el-table-column>
        <el-table-column label="MAE" width="90" align="center">
          <template #default="{ row }">{{ formatNum(row?.metrics?.mae) }}</template>
        </el-table-column>
        <el-table-column label="Score" width="90" align="center">
          <template #default="{ row }">{{ formatNum(row?.metrics?.score) }}</template>
        </el-table-column>
        <el-table-column label="操作" fixed="right" width="240" align="center">
          <template #default="{ row }">
            <el-button link type="primary" @click="handleOpenTrain(row)">训练</el-button>
            <el-button link type="primary" :disabled="row?.status === 4" @click="handlePublish(row)">
              发布
            </el-button>
            <el-button link type="danger" :disabled="row?.status !== 4" @click="handleOffline(row)">
              下线
            </el-button>
            <el-button link type="primary" @click="handleMetrics(row)">指标详情</el-button>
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

    <!-- 模型训练弹窗 -->
    <ModelTrainDialog ref="trainDialogRef" @success="getList" />

    <!-- 指标详情弹窗 -->
    <el-dialog v-model="metricsVisible" title="模型指标详情" width="720px" append-to-body>
      <el-descriptions :column="2" border>
        <el-descriptions-item label="模型编码">{{ metricsModel?.modelCode || '-' }}</el-descriptions-item>
        <el-descriptions-item label="模型名称">{{ metricsModel?.modelName || '-' }}</el-descriptions-item>
        <el-descriptions-item label="算法类型">
          {{ getAlgorithmLabel(metricsModel?.algorithmType) }}
        </el-descriptions-item>
        <el-descriptions-item label="数据集">{{ metricsModel?.datasetCode || '-' }}</el-descriptions-item>
        <el-descriptions-item label="RMSE">{{ formatNum(metricsData?.rmse) }}</el-descriptions-item>
        <el-descriptions-item label="MAE">{{ formatNum(metricsData?.mae) }}</el-descriptions-item>
        <el-descriptions-item label="Score">{{ formatNum(metricsData?.score) }}</el-descriptions-item>
        <el-descriptions-item label="PICP">{{ formatNum(metricsData?.picp) }}</el-descriptions-item>
        <el-descriptions-item label="产物路径" :span="2">
          {{ metricsModel?.artifactPath || '-' }}
        </el-descriptions-item>
        <el-descriptions-item label="训练开始">{{ metricsModel?.trainStartTime || '-' }}</el-descriptions-item>
        <el-descriptions-item label="训练结束">{{ metricsModel?.trainEndTime || '-' }}</el-descriptions-item>
        <el-descriptions-item label="模型状态">{{ getStatusLabel(metricsModel?.status) }}</el-descriptions-item>
        <el-descriptions-item label="发布时间">{{ metricsModel?.publishedTime || '-' }}</el-descriptions-item>
      </el-descriptions>

      <div class="block-title mt-16px">超参数</div>
      <el-table :data="paramsTable" size="small" border>
        <el-table-column prop="key" label="参数" min-width="160" />
        <el-table-column prop="value" label="取值" min-width="160" />
        <template #empty>暂无超参数</template>
      </el-table>

      <template #footer>
        <el-button @click="metricsVisible = false">关闭</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, reactive, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { MagicStick, Refresh, Search } from '@element-plus/icons-vue'
import {
  ALGORITHM_TYPE_OPTIONS,
  MODEL_STATUS_OPTIONS,
  getModelMetrics,
  getModelPage,
  offlineModel,
  publishModel,
  type ModelMetricsVO,
  type PhmModelVO
} from '@/api/phm/phmModel'
import ModelTrainDialog from './components/ModelTrainDialog.vue'

defineOptions({ name: 'PhmModel' })

const loading = ref(false) // 列表加载中
const total = ref(0) // 总条数
const list = ref<PhmModelVO[]>([]) // 模型列表
const queryFormRef = ref()
const trainDialogRef = ref()

const queryParams = reactive({
  pageNo: 1,
  pageSize: 10,
  modelCode: '',
  algorithmType: '',
  status: undefined as number | undefined
})

// ==================== 展示辅助（null 安全） ====================

/** 数字统一 toFixed(1) */
const formatNum = (value?: number | null) =>
  value === null || value === undefined || Number.isNaN(Number(value))
    ? '-'
    : Number(value).toFixed(1)

/** 算法类型名称 */
const getAlgorithmLabel = (value?: string | null) =>
  value ? ALGORITHM_TYPE_OPTIONS.find((item) => item.value === value)?.label || value : '-'

/** 模型状态名称（优先使用后端 statusName） */
const getStatusLabel = (status?: number | null, statusName?: string | null) =>
  statusName ||
  (status === null || status === undefined
    ? '-'
    : MODEL_STATUS_OPTIONS.find((item) => item.value === status)?.label || '-')

/** 状态标签配色 */
const getStatusTagType = (status?: number | null): string => {
  switch (status) {
    case 4:
      return 'success' // 已发布
    case 2:
      return 'primary' // 训练中
    case 3:
      return 'info' // 已训练
    case 5:
      return 'info' // 已下线
    case 6:
      return 'danger' // 训练失败
    default:
      return 'warning' // 待训练
  }
}

// ==================== 数据加载 ====================

const getList = async () => {
  loading.value = true
  try {
    const data = await getModelPage(queryParams)
    list.value = data?.list || []
    total.value = data?.total || 0
  } finally {
    loading.value = false
  }
}

const handleQuery = () => {
  queryParams.pageNo = 1
  getList()
}

const resetQuery = () => {
  queryFormRef.value?.resetFields()
  queryParams.modelCode = ''
  queryParams.algorithmType = ''
  queryParams.status = undefined
  handleQuery()
}

// ==================== 训练 / 发布 / 下线 ====================

const handleOpenTrain = (row?: PhmModelVO) => {
  trainDialogRef.value?.open(row || undefined)
}

const handlePublish = async (row: PhmModelVO) => {
  if (!row?.id) return
  try {
    await ElMessageBox.confirm(
      `确认发布模型「${row.modelName || row.modelCode}」吗？发布后将成为该设备类别的默认模型。`,
      '发布确认',
      { type: 'warning', confirmButtonText: '确定发布', cancelButtonText: '取消' }
    )
  } catch (e) {
    return
  }
  try {
    await publishModel(row.id)
    ElMessage.success('发布成功')
    await getList()
  } catch (e) {
    // 请求层已提示错误
  }
}

const handleOffline = async (row: PhmModelVO) => {
  if (!row?.id) return
  try {
    await ElMessageBox.confirm(`确认下线模型「${row.modelName || row.modelCode}」吗？`, '下线确认', {
      type: 'warning',
      confirmButtonText: '确定下线',
      cancelButtonText: '取消'
    })
  } catch (e) {
    return
  }
  try {
    await offlineModel(row.id)
    ElMessage.success('下线成功')
    await getList()
  } catch (e) {
    // 请求层已提示错误
  }
}

// ==================== 指标详情 ====================

const metricsVisible = ref(false)
const metricsModel = ref<PhmModelVO | null>(null)
const metricsData = ref<ModelMetricsVO | null>(null)

/** 超参数表格数据 */
const paramsTable = computed(() => {
  const params = metricsModel.value?.params || {}
  return Object.keys(params).map((key) => ({
    key,
    value: params[key] === null || params[key] === undefined ? '-' : String(params[key])
  }))
})

const handleMetrics = async (row: PhmModelVO) => {
  metricsModel.value = { ...row }
  metricsData.value = row?.metrics || null
  metricsVisible.value = true
  if (row?.id) {
    try {
      const data = await getModelMetrics(row.id)
      if (data) metricsData.value = data
    } catch (e) {
      // 指标接口不可用时沿用列表指标
    }
  }
}

onMounted(() => {
  getList()
})
</script>

<style scoped lang="scss">
.phm-model {
  .block-title {
    margin-bottom: 8px;
    font-size: 14px;
    font-weight: 600;
    color: var(--el-text-color-primary);
  }

  :deep(.el-table) {
    .el-button + .el-button {
      margin-left: 8px;
    }
  }
}
</style>
