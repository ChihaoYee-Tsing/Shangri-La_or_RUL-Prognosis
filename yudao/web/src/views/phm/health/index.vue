<template>
  <!-- 设备健康管理：搜索 + 设备列表 + 健康评分弹窗 -->
  <div class="phm-health">
    <ContentWrap>
      <!-- 搜索表单 -->
      <el-form ref="queryFormRef" :inline="true" :model="queryParams" class="-mb-15px">
        <el-form-item label="设备名称" prop="deviceName">
          <el-input
            v-model="queryParams.deviceName"
            placeholder="请输入设备名称"
            clearable
            class="!w-240px"
            @keyup.enter="handleQuery"
          />
        </el-form-item>
        <el-form-item label="设备编码" prop="deviceCode">
          <el-input
            v-model="queryParams.deviceCode"
            placeholder="请输入设备编码"
            clearable
            class="!w-240px"
            @keyup.enter="handleQuery"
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
      <!-- 设备列表 -->
      <el-table v-loading="loading" :data="list" :stripe="true" :show-overflow-tooltip="true">
        <el-table-column label="序号" type="index" width="60" align="center" />
        <el-table-column label="设备编码" prop="deviceCode" min-width="120" />
        <el-table-column label="设备名称" prop="deviceName" min-width="180" />
        <el-table-column label="设备类别" min-width="140">
          <template #default="{ row }">
            {{ row?.categoryName || row?.category || '-' }}
          </template>
        </el-table-column>
        <el-table-column label="状态" min-width="100" align="center">
          <template #default="{ row }">
            <el-tag :type="getStatusTagType(row?.status)" disable-transitions>
              {{ row?.statusName || getStatusLabel(row?.status) }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column label="生命周期阶段" min-width="120" align="center">
          <template #default="{ row }">
            <el-tag :type="getStageTagType(row?.lifecycleStage)" disable-transitions>
              {{ row?.lifecycleStageName || getStageLabel(row?.lifecycleStage) }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column label="操作" fixed="right" width="160" align="center">
          <template #default="{ row }">
            <el-button link type="primary" @click="handleDetail(row)">详情</el-button>
            <el-button link type="primary" @click="handleHealthScore(row)">健康评分</el-button>
          </template>
        </el-table-column>
      </el-table>

      <!-- 分页：共 N 条 / 10条/页 / 上一页 下一页 / 前往 __ 页 -->
      <Pagination
        v-model:page="queryParams.pageNo"
        v-model:limit="queryParams.pageSize"
        :total="total"
        @pagination="getList"
      />
    </ContentWrap>

    <!-- 健康评分弹窗 -->
    <HealthScoreDialog
      v-model="scoreDialogVisible"
      :device-id="currentDevice?.id ?? null"
      :device-info="currentDevice"
    />

    <!-- 设备详情弹窗 -->
    <el-dialog v-model="detailVisible" title="设备详情" width="720px" append-to-body>
      <el-descriptions :column="2" border>
        <el-descriptions-item label="设备编码">{{ currentDevice?.deviceCode || '-' }}</el-descriptions-item>
        <el-descriptions-item label="设备名称">{{ currentDevice?.deviceName || '-' }}</el-descriptions-item>
        <el-descriptions-item label="设备型号">{{ currentDevice?.deviceModel || '-' }}</el-descriptions-item>
        <el-descriptions-item label="设备类别">
          {{ currentDevice?.categoryName || currentDevice?.category || '-' }}
        </el-descriptions-item>
        <el-descriptions-item label="使用部门">{{ currentDevice?.deptName || '-' }}</el-descriptions-item>
        <el-descriptions-item label="安装位置">{{ currentDevice?.location || '-' }}</el-descriptions-item>
        <el-descriptions-item label="状态">
          {{ currentDevice?.statusName || getStatusLabel(currentDevice?.status) }}
        </el-descriptions-item>
        <el-descriptions-item label="生命周期阶段">
          {{ currentDevice?.lifecycleStageName || getStageLabel(currentDevice?.lifecycleStage) }}
        </el-descriptions-item>
        <el-descriptions-item label="监测方式">{{ getMonitorModeLabel(currentDevice?.monitorMode) }}</el-descriptions-item>
        <el-descriptions-item label="重要度">{{ currentDevice?.importanceLevel ?? '-' }}</el-descriptions-item>
        <el-descriptions-item label="采购日期">{{ currentDevice?.purchaseDate || '-' }}</el-descriptions-item>
        <el-descriptions-item label="投运日期">{{ currentDevice?.commissionDate || '-' }}</el-descriptions-item>
        <el-descriptions-item label="设计寿命(h)">{{ currentDevice?.designLifeHours ?? '-' }}</el-descriptions-item>
        <el-descriptions-item label="累计运行(h)">{{ currentDevice?.accumulatedHours ?? '-' }}</el-descriptions-item>
        <el-descriptions-item label="备注" :span="2">{{ currentDevice?.remark || '-' }}</el-descriptions-item>
      </el-descriptions>
      <template #footer>
        <el-button @click="detailVisible = false">关闭</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup lang="ts">
import { onMounted, reactive, ref } from 'vue'
import { Search, Refresh } from '@element-plus/icons-vue'
import { getDevicePage, getDevice, type DeviceVO } from '@/api/phm/device'
import HealthScoreDialog from './components/HealthScoreDialog.vue'

defineOptions({ name: 'PhmHealth' })

const loading = ref(false) // 列表加载中
const total = ref(0) // 总条数
const list = ref<DeviceVO[]>([]) // 设备列表

/** 查询参数 */
const queryParams = reactive({
  pageNo: 1,
  pageSize: 10,
  deviceName: '',
  deviceCode: ''
})
const queryFormRef = ref()

/**
 * 状态标签配色：正常=success、关注=warning、预警=warning(dark)、故障=danger、停用=info
 * 返回类型放宽为 string，兼容 Element Plus 各版本 TagProps['type']
 */
const STATUS_LABEL: Record<number, string> = {
  1: '正常',
  2: '关注',
  3: '预警',
  4: '故障',
  5: '停用'
}
const getStatusLabel = (status?: number | null) =>
  status === null || status === undefined ? '-' : STATUS_LABEL[status] || '-'
const getStatusTagType = (status?: number | null): string => {
  switch (status) {
    case 1:
      return 'success'
    case 2:
    case 3:
      return 'warning'
    case 4:
      return 'danger'
    default:
      return 'info'
  }
}

/** 生命周期阶段：采购/入库=info、使用=primary、维修=warning、停用=info、报废=danger */
const STAGE_LABEL: Record<number, string> = {
  1: '采购',
  2: '入库',
  3: '使用',
  4: '维修',
  5: '停用',
  6: '报废'
}
const getStageLabel = (stage?: number | null) =>
  stage === null || stage === undefined ? '-' : STAGE_LABEL[stage] || '-'
const getStageTagType = (stage?: number | null): string => {
  switch (stage) {
    case 3:
      return 'primary'
    case 4:
      return 'warning'
    case 6:
      return 'danger'
    default:
      return 'info'
  }
}

/** 监测方式文案 */
const MONITOR_MODE_LABEL: Record<string, string> = {
  HIGH_FREQ: '高频振动',
  LOW_FREQ: '低频运行',
  EVENT: '仅事件型'
}
const getMonitorModeLabel = (mode?: string | null) =>
  mode ? MONITOR_MODE_LABEL[mode] || mode : '-'

/** 查询列表 */
const getList = async () => {
  loading.value = true
  try {
    const data = await getDevicePage(queryParams)
    list.value = data?.list || []
    total.value = data?.total || 0
  } finally {
    loading.value = false
  }
}

/** 搜索 */
const handleQuery = () => {
  queryParams.pageNo = 1
  getList()
}

/** 重置 */
const resetQuery = () => {
  queryFormRef.value?.resetFields()
  queryParams.deviceName = ''
  queryParams.deviceCode = ''
  handleQuery()
}

// ==================== 详情 / 健康评分 ====================

const currentDevice = ref<DeviceVO | null>(null)
const detailVisible = ref(false)
const scoreDialogVisible = ref(false)

/** 详情 */
const handleDetail = async (row: DeviceVO) => {
  currentDevice.value = { ...row }
  detailVisible.value = true
  if (row?.id) {
    try {
      const data = await getDevice(row.id)
      if (data) currentDevice.value = data
    } catch (e) {
      // 详情接口失败时沿用列表行数据
    }
  }
}

/** 打开健康评分弹窗 */
const handleHealthScore = (row: DeviceVO) => {
  currentDevice.value = { ...row }
  scoreDialogVisible.value = true
}

onMounted(() => {
  getList()
})
</script>

<style scoped lang="scss">
.phm-health {
  :deep(.el-table) {
    .el-button + .el-button {
      margin-left: 8px;
    }
  }
}
</style>
