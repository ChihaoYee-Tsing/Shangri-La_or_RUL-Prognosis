<template>
  <!-- 设备台账：CRUD + 导出 Excel -->
  <div class="phm-device">
    <ContentWrap>
      <!-- 搜索表单 -->
      <el-form ref="queryFormRef" :inline="true" :model="queryParams" class="-mb-15px">
        <el-form-item label="设备编码" prop="deviceCode">
          <el-input
            v-model="queryParams.deviceCode"
            placeholder="请输入设备编码"
            clearable
            class="!w-220px"
            @keyup.enter="handleQuery"
          />
        </el-form-item>
        <el-form-item label="设备名称" prop="deviceName">
          <el-input
            v-model="queryParams.deviceName"
            placeholder="请输入设备名称"
            clearable
            class="!w-220px"
            @keyup.enter="handleQuery"
          />
        </el-form-item>
        <el-form-item label="设备类别" prop="category">
          <el-select v-model="queryParams.category" placeholder="请选择设备类别" clearable class="!w-200px">
            <el-option v-for="item in CATEGORY_OPTIONS" :key="item" :label="item" :value="item" />
          </el-select>
        </el-form-item>
        <el-form-item label="生命周期阶段" prop="lifecycleStage">
          <el-select
            v-model="queryParams.lifecycleStage"
            placeholder="请选择阶段"
            clearable
            class="!w-160px"
          >
            <el-option
              v-for="item in stageDictOptions"
              :key="item.value"
              :label="item.label"
              :value="item.value"
            />
          </el-select>
        </el-form-item>
        <el-form-item label="状态" prop="status">
          <el-select v-model="queryParams.status" placeholder="请选择状态" clearable class="!w-160px">
            <el-option
              v-for="item in statusDictOptions"
              :key="item.value"
              :label="item.label"
              :value="item.value"
            />
          </el-select>
        </el-form-item>
        <el-form-item label="使用部门" prop="deptId">
          <el-select
            v-model="queryParams.deptId"
            placeholder="请选择部门"
            clearable
            filterable
            class="!w-200px"
          >
            <el-option
              v-for="item in deptList"
              :key="item.id"
              :label="item.name"
              :value="item.id!"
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
        <el-button type="primary" @click="handleOpenForm('create')">
          <el-icon class="mr-5px"><Plus /></el-icon>
          新增设备
        </el-button>
        <el-button :loading="exportLoading" @click="handleExport">
          <el-icon class="mr-5px"><Download /></el-icon>
          导出 Excel
        </el-button>
      </div>

      <el-table v-loading="loading" :data="list" :stripe="true" :show-overflow-tooltip="true">
        <el-table-column label="序号" type="index" width="60" align="center" />
        <el-table-column label="设备编码" prop="deviceCode" min-width="110" />
        <el-table-column label="设备名称" prop="deviceName" min-width="170" />
        <el-table-column label="设备型号" prop="deviceModel" min-width="120" />
        <el-table-column label="设备类别" min-width="130">
          <template #default="{ row }">{{ row?.categoryName || row?.category || '-' }}</template>
        </el-table-column>
        <el-table-column label="使用部门" min-width="110">
          <template #default="{ row }">{{ row?.deptName || getDeptName(row?.deptId) }}</template>
        </el-table-column>
        <el-table-column label="生命周期阶段" width="120" align="center">
          <template #default="{ row }">
            <el-tag :type="getStageTagType(row?.lifecycleStage)" disable-transitions>
              {{ row?.lifecycleStageName || getStageLabel(row?.lifecycleStage) }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column label="状态" width="90" align="center">
          <template #default="{ row }">
            <el-tag :type="getStatusTagType(row?.status)" disable-transitions>
              {{ row?.statusName || getStatusLabel(row?.status) }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column label="监测方式" width="110" align="center">
          <template #default="{ row }">{{ getMonitorModeLabel(row?.monitorMode) }}</template>
        </el-table-column>
        <el-table-column label="重要度" width="90" align="center">
          <template #default="{ row }">{{ row?.importanceLevel ?? '-' }}</template>
        </el-table-column>
        <el-table-column label="累计运行(h)" width="110" align="center">
          <template #default="{ row }">{{ row?.accumulatedHours ?? '-' }}</template>
        </el-table-column>
        <el-table-column label="设计寿命(h)" width="110" align="center">
          <template #default="{ row }">{{ row?.designLifeHours ?? '-' }}</template>
        </el-table-column>
        <el-table-column label="创建时间" prop="createTime" min-width="160" />
        <el-table-column label="操作" fixed="right" width="140" align="center">
          <template #default="{ row }">
            <el-button link type="primary" @click="handleOpenForm('update', row)">编辑</el-button>
            <el-button link type="danger" @click="handleDelete(row)">删除</el-button>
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

    <!-- 新增 / 编辑弹窗 -->
    <Dialog v-model="formVisible" :title="formTitle" width="820px">
      <el-form ref="formRef" :model="formData" :rules="formRules" label-width="120px">
        <el-row :gutter="16">
          <el-col :span="12">
            <el-form-item label="设备编码" prop="deviceCode">
              <el-input v-model="formData.deviceCode" placeholder="如 SLA" clearable />
            </el-form-item>
          </el-col>
          <el-col :span="12">
            <el-form-item label="设备名称" prop="deviceName">
              <el-input v-model="formData.deviceName" placeholder="如 光固化3D打印机" clearable />
            </el-form-item>
          </el-col>
          <el-col :span="12">
            <el-form-item label="设备型号" prop="deviceModel">
              <el-input v-model="formData.deviceModel" placeholder="如 AsterRay" clearable />
            </el-form-item>
          </el-col>
          <el-col :span="12">
            <el-form-item label="设备类别" prop="category">
              <el-select
                v-model="formData.category"
                placeholder="请选择设备类别"
                filterable
                allow-create
                default-first-option
                class="w-full"
              >
                <el-option v-for="item in CATEGORY_OPTIONS" :key="item" :label="item" :value="item" />
              </el-select>
            </el-form-item>
          </el-col>
          <el-col :span="12">
            <el-form-item label="使用部门" prop="deptId">
              <el-select
                v-model="formData.deptId"
                placeholder="请选择使用部门"
                clearable
                filterable
                class="w-full"
              >
                <el-option
                  v-for="item in deptList"
                  :key="item.id"
                  :label="item.name"
                  :value="item.id!"
                />
              </el-select>
            </el-form-item>
          </el-col>
          <el-col :span="12">
            <el-form-item label="存放位置" prop="location">
              <el-input v-model="formData.location" placeholder="如 3F-301" clearable />
            </el-form-item>
          </el-col>
          <el-col :span="12">
            <el-form-item label="生命周期阶段" prop="lifecycleStage">
              <el-select v-model="formData.lifecycleStage" placeholder="请选择阶段" class="w-full">
                <el-option
                  v-for="item in stageDictOptions"
                  :key="item.value"
                  :label="item.label"
                  :value="item.value"
                />
              </el-select>
            </el-form-item>
          </el-col>
          <el-col :span="12">
            <el-form-item label="设备状态" prop="status">
              <el-select v-model="formData.status" placeholder="请选择状态" class="w-full">
                <el-option
                  v-for="item in statusDictOptions"
                  :key="item.value"
                  :label="item.label"
                  :value="item.value"
                />
              </el-select>
            </el-form-item>
          </el-col>
          <el-col :span="12">
            <el-form-item label="监测方式" prop="monitorMode">
              <el-select v-model="formData.monitorMode" placeholder="请选择监测方式" class="w-full">
                <el-option
                  v-for="item in monitorModeOptions"
                  :key="item.value"
                  :label="item.label"
                  :value="item.value"
                />
              </el-select>
            </el-form-item>
          </el-col>
          <el-col :span="12">
            <el-form-item label="重要度" prop="importanceLevel">
              <el-rate v-model="formData.importanceLevel" :max="5" show-score />
            </el-form-item>
          </el-col>
          <el-col :span="12">
            <el-form-item label="采购日期" prop="purchaseDate">
              <el-date-picker
                v-model="formData.purchaseDate"
                type="date"
                value-format="YYYY-MM-DD"
                placeholder="请选择采购日期"
                class="w-full"
              />
            </el-form-item>
          </el-col>
          <el-col :span="12">
            <el-form-item label="投运日期" prop="commissionDate">
              <el-date-picker
                v-model="formData.commissionDate"
                type="date"
                value-format="YYYY-MM-DD"
                placeholder="请选择投运日期"
                class="w-full"
              />
            </el-form-item>
          </el-col>
          <el-col :span="12">
            <el-form-item label="设计寿命(h)" prop="designLifeHours">
              <el-input-number
                v-model="formData.designLifeHours"
                :min="0"
                :max="1000000"
                class="w-full"
              />
            </el-form-item>
          </el-col>
          <el-col :span="12">
            <el-form-item label="累计运行(h)" prop="accumulatedHours">
              <el-input-number
                v-model="formData.accumulatedHours"
                :min="0"
                :max="1000000"
                class="w-full"
              />
            </el-form-item>
          </el-col>
          <el-col :span="24">
            <el-form-item label="备注" prop="remark">
              <el-input
                v-model="formData.remark"
                type="textarea"
                :rows="3"
                maxlength="500"
                show-word-limit
                placeholder="请输入备注"
              />
            </el-form-item>
          </el-col>
        </el-row>
      </el-form>
      <template #footer>
        <el-button type="primary" :loading="formLoading" @click="submitForm">确定</el-button>
        <el-button @click="formVisible = false">取消</el-button>
      </template>
    </Dialog>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, reactive, ref } from 'vue'
import { ElMessage, ElMessageBox, type FormInstance, type FormRules } from 'element-plus'
import { Download, Plus, Refresh, Search } from '@element-plus/icons-vue'
import {
  createDevice,
  deleteDevice,
  getDevicePage,
  updateDevice,
  type DeviceSaveVO,
  type DeviceVO
} from '@/api/phm/device'
import { getIntDictOptions } from '@/utils/dict'
import download from '@/utils/download'
import request from '@/config/axios'

defineOptions({ name: 'PhmDevice' })

/** 设备类别（表结构为 VARCHAR，非字典项；此处提供常用类别供选择且允许自定义） */
const CATEGORY_OPTIONS = ['旋转机械', '增材制造设备', '测量仪器', '环境设备', '电气设备', '其他']

const loading = ref(false) // 列表加载中
const total = ref(0) // 总条数
const list = ref<DeviceVO[]>([]) // 设备列表
const exportLoading = ref(false) // 导出中
const queryFormRef = ref()

const queryParams = reactive({
  pageNo: 1,
  pageSize: 10,
  deviceCode: '',
  deviceName: '',
  category: '',
  lifecycleStage: undefined as number | undefined,
  status: undefined as number | undefined,
  deptId: undefined as number | undefined
})

// ==================== 字典（yudao system_dict_data） ====================

/** 生命周期阶段：phm_lifecycle_stage */
const lifecycleStageOptions = computed(() => getIntDictOptions('phm_lifecycle_stage'))
/** 设备状态：phm_device_status */
const statusOptions = computed(() => getIntDictOptions('phm_device_status'))

/** 字典兜底：字典未初始化时使用契约枚举 */
const FALLBACK_STAGE = [
  { label: '采购', value: 1 },
  { label: '入库', value: 2 },
  { label: '使用', value: 3 },
  { label: '维修', value: 4 },
  { label: '停用', value: 5 },
  { label: '报废', value: 6 }
]
const FALLBACK_STATUS = [
  { label: '正常', value: 1 },
  { label: '关注', value: 2 },
  { label: '预警', value: 3 },
  { label: '故障', value: 4 },
  { label: '停用', value: 5 }
]

/** 监测方式：phm_monitor_mode（字符串值字典） */
const monitorModeOptions = [
  { label: '高频振动', value: 'HIGH_FREQ' },
  { label: '低频运行', value: 'LOW_FREQ' },
  { label: '仅事件型', value: 'EVENT' }
]

const stageDictOptions = computed(() =>
  lifecycleStageOptions.value?.length ? lifecycleStageOptions.value : FALLBACK_STAGE
)
const statusDictOptions = computed(() =>
  statusOptions.value?.length ? statusOptions.value : FALLBACK_STATUS
)

/** 使用部门下拉（复用 yudao 系统部门精简列表） */
const deptList = ref<{ id?: number; name?: string }[]>([])
const getDeptName = (deptId?: number | null) =>
  deptId ? deptList.value.find((item) => item.id === deptId)?.name || '-' : '-'

// ==================== 展示辅助 ====================

const STAGE_LABEL: Record<number, string> = {
  1: '采购',
  2: '入库',
  3: '使用',
  4: '维修',
  5: '停用',
  6: '报废'
}
const getStageLabel = (stage?: number | null) =>
  stage === null || stage === undefined
    ? '-'
    : STAGE_LABEL[stage] || stageDictOptions.value.find((i) => i.value === stage)?.label || '-'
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

const STATUS_LABEL: Record<number, string> = {
  1: '正常',
  2: '关注',
  3: '预警',
  4: '故障',
  5: '停用'
}
const getStatusLabel = (status?: number | null) =>
  status === null || status === undefined
    ? '-'
    : STATUS_LABEL[status] || statusDictOptions.value.find((i) => i.value === status)?.label || '-'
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

const MONITOR_MODE_LABEL: Record<string, string> = {
  HIGH_FREQ: '高频振动',
  LOW_FREQ: '低频运行',
  EVENT: '仅事件型'
}
const getMonitorModeLabel = (mode?: string | null) =>
  mode ? MONITOR_MODE_LABEL[mode] || mode : '-'

// ==================== 数据加载 ====================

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

const loadDepts = async () => {
  try {
    const data = await request.get({ url: '/system/dept/simple-list' })
    deptList.value = Array.isArray(data) ? data : []
  } catch (e) {
    deptList.value = []
  }
}

const handleQuery = () => {
  queryParams.pageNo = 1
  getList()
}

const resetQuery = () => {
  queryFormRef.value?.resetFields()
  queryParams.deviceCode = ''
  queryParams.deviceName = ''
  queryParams.category = ''
  queryParams.lifecycleStage = undefined
  queryParams.status = undefined
  queryParams.deptId = undefined
  handleQuery()
}

/** 导出 Excel */
const handleExport = async () => {
  exportLoading.value = true
  try {
    await download.excel(
      {
        url: '/phm/device/export-excel',
        params: {
          deviceCode: queryParams.deviceCode || undefined,
          deviceName: queryParams.deviceName || undefined,
          category: queryParams.category || undefined,
          lifecycleStage: queryParams.lifecycleStage,
          status: queryParams.status,
          deptId: queryParams.deptId
        }
      },
      '设备台账.xls'
    )
  } finally {
    exportLoading.value = false
  }
}

// ==================== 新增 / 编辑 ====================

const formVisible = ref(false)
const formLoading = ref(false)
const formType = ref<'create' | 'update'>('create')
const formRef = ref<FormInstance>()

const formTitle = computed(() => (formType.value === 'create' ? '新增设备' : '编辑设备'))

const defaultFormData = (): DeviceSaveVO => ({
  id: undefined,
  deviceCode: '',
  deviceName: '',
  deviceModel: '',
  category: '',
  deptId: undefined,
  lifecycleStage: 3, // 默认「使用」
  status: 1, // 默认「正常」
  monitorMode: 'LOW_FREQ',
  importanceLevel: 3,
  purchaseDate: '',
  commissionDate: '',
  designLifeHours: undefined,
  accumulatedHours: 0,
  location: '',
  remark: ''
})

const formData = ref<DeviceSaveVO>(defaultFormData())

const formRules: FormRules = {
  deviceCode: [{ required: true, message: '设备编码不能为空', trigger: 'blur' }],
  deviceName: [{ required: true, message: '设备名称不能为空', trigger: 'blur' }],
  lifecycleStage: [{ required: true, message: '请选择生命周期阶段', trigger: 'change' }],
  status: [{ required: true, message: '请选择设备状态', trigger: 'change' }],
  monitorMode: [{ required: true, message: '请选择监测方式', trigger: 'change' }]
}

const handleOpenForm = (type: 'create' | 'update', row?: DeviceVO) => {
  formType.value = type
  formVisible.value = true
  formData.value = type === 'update' && row ? { ...defaultFormData(), ...row } : defaultFormData()
  formRef.value?.clearValidate()
}

const submitForm = async () => {
  if (!formRef.value) return
  try {
    await formRef.value.validate()
  } catch (e) {
    return
  }
  formLoading.value = true
  try {
    if (formType.value === 'create') {
      await createDevice(formData.value)
      ElMessage.success('新增成功')
    } else {
      await updateDevice(formData.value)
      ElMessage.success('修改成功')
    }
    formVisible.value = false
    await getList()
  } catch (e) {
    // 请求层已提示错误
  } finally {
    formLoading.value = false
  }
}

const handleDelete = async (row: DeviceVO) => {
  if (!row?.id) return
  try {
    await ElMessageBox.confirm(`确认删除设备「${row.deviceName || row.deviceCode}」吗？`, '删除确认', {
      type: 'warning',
      confirmButtonText: '确定删除',
      cancelButtonText: '取消'
    })
  } catch (e) {
    return
  }
  try {
    await deleteDevice(row.id)
    ElMessage.success('删除成功')
    await getList()
  } catch (e) {
    // 请求层已提示错误
  }
}

onMounted(async () => {
  await Promise.all([loadDepts(), getList()])
})
</script>

<style scoped lang="scss">
.phm-device {
  :deep(.el-table) {
    .el-button + .el-button {
      margin-left: 8px;
    }
  }
}
</style>
