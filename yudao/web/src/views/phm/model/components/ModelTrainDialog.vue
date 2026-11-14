<template>
  <!-- 模型训练弹窗：算法/数据集/超参 + 训练进度轮询（GET /phm/model/train-status） -->
  <Dialog v-model="dialogVisible" title="模型训练" width="760px" :show-footer="true">
    <el-form ref="formRef" v-loading="submitting" :model="formData" :rules="formRules" label-width="110px">
      <el-row :gutter="16">
        <el-col :span="12">
          <el-form-item label="模型编码" prop="modelCode">
            <el-input v-model="formData.modelCode" placeholder="如 cnn-lstm-fd001-v1" clearable />
          </el-form-item>
        </el-col>
        <el-col :span="12">
          <el-form-item label="模型名称" prop="modelName">
            <el-input v-model="formData.modelName" placeholder="请输入模型名称" clearable />
          </el-form-item>
        </el-col>
        <el-col :span="12">
          <el-form-item label="算法类型" prop="algorithmType">
            <el-select v-model="formData.algorithmType" placeholder="请选择算法类型" class="w-full">
              <el-option
                v-for="item in ALGORITHM_TYPE_OPTIONS"
                :key="item.value"
                :label="item.label"
                :value="item.value"
              />
            </el-select>
          </el-form-item>
        </el-col>
        <el-col :span="12">
          <el-form-item label="适用设备类别" prop="deviceCategory">
            <el-input v-model="formData.deviceCategory" placeholder="如 旋转机械" clearable />
          </el-form-item>
        </el-col>
        <el-col :span="12">
          <el-form-item label="数据集" prop="datasetCode">
            <el-select
              v-model="formData.datasetCode"
              placeholder="请选择数据集"
              filterable
              clearable
              allow-create
              default-first-option
              class="w-full"
            >
              <el-option
                v-for="item in datasetList"
                :key="item.datasetCode"
                :label="`${item.datasetName || item.datasetCode}（${item.datasetCode}）`"
                :value="item.datasetCode!"
              />
            </el-select>
          </el-form-item>
        </el-col>
      </el-row>

      <el-divider content-position="left">超参数</el-divider>
      <el-row :gutter="16">
        <el-col :span="8">
          <el-form-item label="窗口 window" label-width="130px">
            <el-input-number v-model="formData.params.window" :min="1" :max="1024" class="w-full" />
          </el-form-item>
        </el-col>
        <el-col :span="8">
          <el-form-item label="epochs" label-width="130px">
            <el-input-number v-model="formData.params.epochs" :min="1" :max="2000" class="w-full" />
          </el-form-item>
        </el-col>
        <el-col :span="8">
          <el-form-item label="学习率 lr" label-width="130px">
            <el-input-number
              v-model="formData.params.lr"
              :min="0.00001"
              :max="1"
              :step="0.0001"
              :precision="5"
              class="w-full"
            />
          </el-form-item>
        </el-col>
        <el-col :span="8">
          <el-form-item label="batchSize" label-width="130px">
            <el-input-number v-model="formData.params.batchSize" :min="1" :max="4096" class="w-full" />
          </el-form-item>
        </el-col>
        <el-col :span="8">
          <el-form-item label="hidden" label-width="130px">
            <el-input-number v-model="formData.params.hidden" :min="1" :max="2048" class="w-full" />
          </el-form-item>
        </el-col>
        <el-col :span="8">
          <el-form-item label="dropout" label-width="130px">
            <el-input-number
              v-model="formData.params.dropout"
              :min="0"
              :max="0.9"
              :step="0.05"
              :precision="2"
              class="w-full"
            />
          </el-form-item>
        </el-col>
      </el-row>
    </el-form>

    <!-- 训练进度 / 日志 -->
    <template v-if="taskStatus">
      <el-divider content-position="left">训练进度</el-divider>
      <el-steps :active="activeStep" align-center finish-status="success" class="mb-12px">
        <el-step title="排队中" />
        <el-step title="训练中" />
        <el-step :title="taskStatus?.status === 4 ? '训练失败' : '训练成功'" />
      </el-steps>
      <el-progress
        :percentage="progressValue"
        :status="progressStatus"
        :stroke-width="14"
        text-inside
      />
      <div class="mt-8px text-13px text-[var(--el-text-color-secondary)]">
        任务ID：{{ taskId || '-' }}
        <span v-if="taskStatus?.metrics?.rmse !== undefined && taskStatus?.metrics?.rmse !== null">
          ｜ RMSE {{ formatNum(taskStatus?.metrics?.rmse) }}
          ｜ MAE {{ formatNum(taskStatus?.metrics?.mae) }}
          ｜ Score {{ formatNum(taskStatus?.metrics?.score) }}
        </span>
      </div>
      <div v-if="taskStatus?.log" class="train-log">{{ taskStatus.log }}</div>
    </template>

    <template #footer>
      <el-button type="primary" :loading="submitting" @click="handleSubmit">开始训练</el-button>
      <el-button @click="dialogVisible = false">关闭</el-button>
    </template>
  </Dialog>
</template>

<script setup lang="ts">
import { computed, onBeforeUnmount, reactive, ref } from 'vue'
import { ElMessage, type FormInstance, type FormRules } from 'element-plus'
import {
  ALGORITHM_TYPE_OPTIONS,
  getTrainStatus,
  trainModel,
  type ModelTrainReqVO,
  type PhmModelVO,
  type TrainStatusVO
} from '@/api/phm/phmModel'
import { getDatasetSimpleList, type DatasetVO } from '@/api/phm/dataset'

defineOptions({ name: 'ModelTrainDialog' })

const emit = defineEmits<{
  (e: 'success'): void
}>()

const dialogVisible = ref(false)
const submitting = ref(false)
const formRef = ref<FormInstance>()
const datasetList = ref<DatasetVO[]>([])

/** 训练任务轮询 */
const taskId = ref('')
const taskStatus = ref<TrainStatusVO | null>(null)
let pollTimer: ReturnType<typeof setInterval> | undefined

/** 表单数据（超参默认值：窗口 30、epochs 80、lr 0.001、batchSize 64、hidden 64、dropout 0.2） */
const formData = reactive<
  Omit<ModelTrainReqVO, 'params'> & { params: NonNullable<ModelTrainReqVO['params']> }
>({
  modelCode: '',
  modelName: '',
  algorithmType: 'CNN_LSTM',
  datasetCode: '',
  deviceCategory: '',
  params: {
    window: 30,
    epochs: 80,
    lr: 0.001,
    batchSize: 64,
    hidden: 64,
    dropout: 0.2
  }
})

const formRules: FormRules = {
  modelCode: [{ required: true, message: '模型编码不能为空', trigger: 'blur' }],
  algorithmType: [{ required: true, message: '请选择算法类型', trigger: 'change' }]
}

const formatNum = (value?: number | null) =>
  value === null || value === undefined || Number.isNaN(Number(value))
    ? '-'
    : Number(value).toFixed(1)

const progressValue = computed(() => {
  const value = Number(taskStatus.value?.progress ?? 0)
  if (Number.isNaN(value)) return 0
  return Math.min(Math.max(Math.round(value), 0), 100)
})

const progressStatus = computed(() => {
  if (taskStatus.value?.status === 4) return 'exception'
  if (taskStatus.value?.status === 3) return 'success'
  return undefined
})

/** el-steps 当前步骤：1排队 2运行 3成功 4失败 */
const activeStep = computed(() => {
  const status = Number(taskStatus.value?.status ?? 1)
  if (status === 1) return 0
  if (status === 2) return 1
  return 3
})

/** 打开弹窗（传入已有模型则回填编码/名称/算法/数据集） */
const open = async (row?: PhmModelVO) => {
  dialogVisible.value = true
  resetState()
  if (row) {
    formData.modelCode = row.modelCode || ''
    formData.modelName = row.modelName || ''
    formData.algorithmType = row.algorithmType || 'CNN_LSTM'
    formData.datasetCode = row.datasetCode || ''
    formData.deviceCategory = row.deviceCategory || ''
    const params = row.params || {}
    formData.params = {
      window: Number(params.window ?? 30),
      epochs: Number(params.epochs ?? 80),
      lr: Number(params.lr ?? 0.001),
      batchSize: Number(params.batchSize ?? 64),
      hidden: Number(params.hidden ?? 64),
      dropout: Number(params.dropout ?? 0.2)
    }
  }
  await loadDatasets()
}

/** 重置状态并停止轮询 */
const resetState = () => {
  taskId.value = ''
  taskStatus.value = null
  stopPolling()
  formRef.value?.clearValidate()
}

/** 数据集下拉（接口不可用时降级为手工输入，allow-create 已支持） */
const loadDatasets = async () => {
  try {
    const data = await getDatasetSimpleList()
    datasetList.value = Array.isArray(data) ? data : []
  } catch (e) {
    datasetList.value = []
  }
}

/** 清理空值，避免把 undefined 传给后端 */
const buildParams = () => {
  const params: Record<string, number> = {}
  Object.keys(formData.params).forEach((key) => {
    const value = (formData.params as Record<string, any>)[key]
    if (value !== undefined && value !== null && value !== '') {
      params[key] = Number(value)
    }
  })
  return params
}

/** 提交训练 */
const handleSubmit = async () => {
  if (!formRef.value) return
  try {
    await formRef.value.validate()
  } catch (e) {
    return
  }
  submitting.value = true
  try {
    const data = await trainModel({
      modelCode: formData.modelCode,
      modelName: formData.modelName || formData.modelCode,
      algorithmType: formData.algorithmType,
      datasetCode: formData.datasetCode || undefined,
      deviceCategory: formData.deviceCategory || undefined,
      params: buildParams() as ModelTrainReqVO['params']
    })
    if (data?.taskId) {
      taskId.value = data.taskId
      taskStatus.value = { taskId: data.taskId, status: 1, progress: 0 }
      startPolling()
      ElMessage.success('训练任务已提交，正在轮询训练进度')
    } else {
      ElMessage.warning('未返回训练任务ID，请稍后在模型列表中查看')
    }
    emit('success')
  } catch (e) {
    // 请求层已提示错误
  } finally {
    submitting.value = false
  }
}

/** 开始轮询训练进度 */
const startPolling = () => {
  stopPolling()
  pollTimer = setInterval(async () => {
    await queryTrainStatus()
  }, 3000)
  // 立即查询一次
  queryTrainStatus()
}

const stopPolling = () => {
  if (pollTimer) {
    clearInterval(pollTimer)
    pollTimer = undefined
  }
}

/** 查询训练进度，成功后停止轮询并刷新列表 */
const queryTrainStatus = async () => {
  if (!taskId.value) return
  try {
    const data = await getTrainStatus(taskId.value)
    if (!data) return
    taskStatus.value = data
    if (data.status === 3 || data.status === 4) {
      stopPolling()
      emit('success')
      if (data.status === 3) {
        ElMessage.success('模型训练成功')
      } else {
        ElMessage.error('模型训练失败，请查看训练日志')
      }
    }
  } catch (e) {
    // 轮询失败不打断界面，等待下一次轮询
  }
}

onBeforeUnmount(() => {
  stopPolling()
})

defineExpose({ open })
</script>

<style scoped lang="scss">
.train-log {
  max-height: 180px;
  padding: 8px 12px;
  margin-top: 12px;
  overflow: auto;
  font-family: Consolas, Monaco, monospace;
  font-size: 12px;
  line-height: 1.6;
  color: var(--el-text-color-regular);
  white-space: pre-wrap;
  word-break: break-all;
  background-color: var(--el-fill-color-light);
  border: 1px solid var(--el-border-color-lighter);
  border-radius: 4px;
}
</style>
