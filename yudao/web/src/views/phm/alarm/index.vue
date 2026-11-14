<template>
  <!-- 健康告警：告警列表 + 处理弹窗 -->
  <div class="phm-alarm">
    <ContentWrap>
      <!-- 搜索表单 -->
      <el-form ref="queryFormRef" :inline="true" :model="queryParams" class="-mb-15px">
        <el-form-item label="设备" prop="deviceId">
          <el-select
            v-model="queryParams.deviceId"
            placeholder="请选择设备"
            clearable
            filterable
            class="!w-240px"
          >
            <el-option
              v-for="item in deviceList"
              :key="item.id"
              :label="`${item.deviceName || '-'}（${item.deviceCode || '-'}）`"
              :value="item.id!"
            />
          </el-select>
        </el-form-item>
        <el-form-item label="告警类型" prop="alarmType">
          <el-select
            v-model="queryParams.alarmType"
            placeholder="请选择告警类型"
            clearable
            class="!w-200px"
          >
            <el-option
              v-for="item in ALARM_TYPE_OPTIONS"
              :key="item.value"
              :label="item.label"
              :value="item.value"
            />
          </el-select>
        </el-form-item>
        <el-form-item label="告警等级" prop="level">
          <el-select v-model="queryParams.level" placeholder="请选择等级" clearable class="!w-140px">
            <el-option
              v-for="item in ALARM_LEVEL_OPTIONS"
              :key="item.value"
              :label="item.label"
              :value="item.value"
            />
          </el-select>
        </el-form-item>
        <el-form-item label="处理状态" prop="status">
          <el-select v-model="queryParams.status" placeholder="请选择状态" clearable class="!w-140px">
            <el-option
              v-for="item in ALARM_STATUS_OPTIONS"
              :key="item.value"
              :label="item.label"
              :value="item.value"
            />
          </el-select>
        </el-form-item>
        <el-form-item label="触发时间" prop="triggerTime">
          <el-date-picker
            v-model="triggerTimeRange"
            type="daterange"
            value-format="YYYY-MM-DD"
            start-placeholder="开始日期"
            end-placeholder="结束日期"
            class="!w-240px"
          />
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
      <el-table v-loading="loading" :data="list" :stripe="true" :show-overflow-tooltip="true">
        <el-table-column label="序号" type="index" width="60" align="center" />
        <el-table-column label="设备编码" prop="deviceCode" min-width="110" />
        <el-table-column label="设备名称" prop="deviceName" min-width="160" />
        <el-table-column label="告警类型" min-width="130">
          <template #default="{ row }">
            {{ row?.alarmTypeName || getAlarmTypeLabel(row?.alarmType) }}
          </template>
        </el-table-column>
        <el-table-column label="告警等级" width="100" align="center">
          <template #default="{ row }">
            <el-tag :type="getLevelTagType(row?.level)" disable-transitions>
              {{ row?.levelName || getLevelLabel(row?.level) }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column label="告警内容" prop="message" min-width="240" />
        <el-table-column label="触发值" width="100" align="center">
          <template #default="{ row }">{{ formatNum(row?.metricValue) }}</template>
        </el-table-column>
        <el-table-column label="阈值" width="100" align="center">
          <template #default="{ row }">{{ formatNum(row?.threshold) }}</template>
        </el-table-column>
        <el-table-column label="状态" width="100" align="center">
          <template #default="{ row }">
            <el-tag :type="getStatusTagType(row?.status)" disable-transitions>
              {{ row?.statusName || getStatusLabel(row?.status) }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column label="触发时间" prop="triggerTime" min-width="160" />
        <el-table-column label="处理时间" prop="handleTime" min-width="160">
          <template #default="{ row }">{{ row?.handleTime || '-' }}</template>
        </el-table-column>
        <el-table-column label="处理备注" prop="handleRemark" min-width="180">
          <template #default="{ row }">{{ row?.handleRemark || '-' }}</template>
        </el-table-column>
        <el-table-column label="操作" fixed="right" width="100" align="center">
          <template #default="{ row }">
            <el-button
              link
              type="primary"
              :disabled="row?.status !== 0"
              @click="handleOpenHandle(row)"
            >
              处理
            </el-button>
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

    <!-- 告警处理弹窗 -->
    <el-dialog v-model="handleVisible" title="处理健康告警" width="560px" append-to-body>
      <el-descriptions :column="1" border class="mb-12px">
        <el-descriptions-item label="设备">
          {{ currentAlarm?.deviceName || '-' }}（{{ currentAlarm?.deviceCode || '-' }}）
        </el-descriptions-item>
        <el-descriptions-item label="告警类型">
          {{ currentAlarm?.alarmTypeName || getAlarmTypeLabel(currentAlarm?.alarmType) }}
        </el-descriptions-item>
        <el-descriptions-item label="告警内容">{{ currentAlarm?.message || '-' }}</el-descriptions-item>
        <el-descriptions-item label="触发值 / 阈值">
          {{ formatNum(currentAlarm?.metricValue) }} / {{ formatNum(currentAlarm?.threshold) }}
        </el-descriptions-item>
      </el-descriptions>
      <el-form ref="handleFormRef" :model="handleForm" :rules="handleRules" label-width="90px">
        <el-form-item label="处理备注" prop="handleRemark">
          <el-input
            v-model="handleForm.handleRemark"
            type="textarea"
            :rows="4"
            maxlength="500"
            show-word-limit
            placeholder="请填写处理措施与结果"
          />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button type="primary" :loading="handleLoading" @click="submitHandle">确认处理</el-button>
        <el-button @click="handleVisible = false">取消</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup lang="ts">
import { onMounted, reactive, ref } from 'vue'
import { ElMessage, type FormInstance, type FormRules } from 'element-plus'
import { Refresh, Search } from '@element-plus/icons-vue'
import {
  ALARM_LEVEL_OPTIONS,
  ALARM_STATUS_OPTIONS,
  ALARM_TYPE_OPTIONS,
  getAlarmPage,
  handleAlarm,
  type AlarmVO
} from '@/api/phm/alarm'
import { getDeviceSimpleList, type DeviceVO } from '@/api/phm/device'

defineOptions({ name: 'PhmAlarm' })

const loading = ref(false) // 列表加载中
const total = ref(0) // 总条数
const list = ref<AlarmVO[]>([]) // 告警列表
const deviceList = ref<DeviceVO[]>([]) // 设备下拉
const queryFormRef = ref()
const triggerTimeRange = ref<string[]>([])

const queryParams = reactive({
  pageNo: 1,
  pageSize: 10,
  deviceId: undefined as number | undefined,
  alarmType: '',
  level: undefined as number | undefined,
  status: undefined as number | undefined,
  startTime: '',
  endTime: ''
})

// ==================== 展示辅助（null 安全） ====================

/** 数字统一 toFixed(1) */
const formatNum = (value?: number | null) =>
  value === null || value === undefined || Number.isNaN(Number(value))
    ? '-'
    : Number(value).toFixed(1)

/** 告警类型名称 */
const getAlarmTypeLabel = (value?: string | null) =>
  value ? ALARM_TYPE_OPTIONS.find((item) => item.value === value)?.label || value : '-'

/** 告警等级：1提示 2一般 3严重 4紧急 */
const getLevelLabel = (level?: number | null) =>
  level === null || level === undefined
    ? '-'
    : ALARM_LEVEL_OPTIONS.find((item) => item.value === level)?.label || '-'
const getLevelTagType = (level?: number | null): string => {
  switch (level) {
    case 1:
      return 'info'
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

/** 处理状态：0未处理 1已处理 2已忽略 */
const getStatusLabel = (status?: number | null) =>
  status === null || status === undefined
    ? '-'
    : ALARM_STATUS_OPTIONS.find((item) => item.value === status)?.label || '-'
const getStatusTagType = (status?: number | null): string => {
  switch (status) {
    case 1:
      return 'success'
    case 2:
      return 'info'
    default:
      return 'danger'
  }
}

// ==================== 数据加载 ====================

const loadDevices = async () => {
  try {
    const data = await getDeviceSimpleList()
    deviceList.value = Array.isArray(data) ? data : []
  } catch (e) {
    deviceList.value = []
  }
}

const getList = async () => {
  loading.value = true
  try {
    queryParams.startTime = triggerTimeRange.value?.[0] ? `${triggerTimeRange.value[0]} 00:00:00` : ''
    queryParams.endTime = triggerTimeRange.value?.[1] ? `${triggerTimeRange.value[1]} 23:59:59` : ''
    const data = await getAlarmPage({
      pageNo: queryParams.pageNo,
      pageSize: queryParams.pageSize,
      deviceId: queryParams.deviceId,
      alarmType: queryParams.alarmType || undefined,
      level: queryParams.level,
      status: queryParams.status,
      startTime: queryParams.startTime || undefined,
      endTime: queryParams.endTime || undefined
    })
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
  queryParams.deviceId = undefined
  queryParams.alarmType = ''
  queryParams.level = undefined
  queryParams.status = undefined
  triggerTimeRange.value = []
  handleQuery()
}

// ==================== 告警处理 ====================

const handleVisible = ref(false)
const handleLoading = ref(false)
const currentAlarm = ref<AlarmVO | null>(null)
const handleFormRef = ref<FormInstance>()
const handleForm = reactive({
  id: undefined as number | undefined,
  handleRemark: ''
})

const handleRules: FormRules = {
  handleRemark: [{ required: true, message: '请填写处理备注', trigger: 'blur' }]
}

const handleOpenHandle = (row: AlarmVO) => {
  currentAlarm.value = { ...row }
  handleForm.id = row?.id
  handleForm.handleRemark = ''
  handleVisible.value = true
  handleFormRef.value?.clearValidate()
}

const submitHandle = async () => {
  if (!handleFormRef.value) return
  try {
    await handleFormRef.value.validate()
  } catch (e) {
    return
  }
  if (!handleForm.id) {
    ElMessage.warning('告警ID缺失，无法处理')
    return
  }
  handleLoading.value = true
  try {
    await handleAlarm({ id: handleForm.id, handleRemark: handleForm.handleRemark })
    ElMessage.success('处理成功')
    handleVisible.value = false
    await getList()
  } catch (e) {
    // 请求层已提示错误
  } finally {
    handleLoading.value = false
  }
}

onMounted(async () => {
  await Promise.all([loadDevices(), getList()])
})
</script>

<style scoped lang="scss">
.phm-alarm {
  :deep(.el-table) {
    .el-button + .el-button {
      margin-left: 8px;
    }
  }
}
</style>
