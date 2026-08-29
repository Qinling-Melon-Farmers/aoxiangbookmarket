<script setup lang="ts">
import { onMounted, onUnmounted, ref } from 'vue'
import { ElMessage } from 'element-plus'

import { errMsg } from '@/api/client'
import { verificationApi } from '@/api/verification'
import { formatDateTime } from '@/utils/format'
import { PrivateImageUrlLoader } from '@/utils/privateImageUrls'
import type { VerificationRequestAdmin, VerificationStatus } from '@/types/api'

const LIMIT = 20
const rows = ref<VerificationRequestAdmin[]>([])
const status = ref<VerificationStatus | undefined>('待审核')
const loading = ref(false)
const total = ref(0)
const page = ref(1)
const active = ref<VerificationRequestAdmin | null>(null)
const dialog = ref(false)
const reason = ref('')
const imageUrls = ref<string[]>([])
const materialsLoading = ref(false)
const decisionLoading = ref(false)
const materialLoader = new PrivateImageUrlLoader()
let inspectionGeneration = 0

function closeInspector(): void {
  inspectionGeneration += 1
  materialLoader.cancel()
  imageUrls.value = []
  materialsLoading.value = false
  decisionLoading.value = false
  active.value = null
}

onUnmounted(closeInspector)

async function load(): Promise<void> {
  loading.value = true
  try {
    const result = await verificationApi.list(status.value, LIMIT, (page.value - 1) * LIMIT)
    rows.value = result.items
    total.value = result.total
  } catch (error) {
    ElMessage.error(errMsg(error))
  } finally {
    loading.value = false
  }
}

onMounted(load)

async function inspect(row: VerificationRequestAdmin): Promise<void> {
  materialLoader.cancel()
  imageUrls.value = []
  const generation = ++inspectionGeneration
  active.value = row
  reason.value = ''
  dialog.value = true
  materialsLoading.value = true
  try {
    const urls = await materialLoader.load(
      row.materials.map((material) => () => verificationApi.material(row.id, material.id)),
    )
    if (
      urls === null ||
      generation !== inspectionGeneration ||
      active.value?.id !== row.id ||
      !dialog.value
    ) {
      return
    }
    imageUrls.value = urls
  } catch (error) {
    if (
      generation === inspectionGeneration &&
      active.value?.id === row.id &&
      dialog.value
    ) {
      ElMessage.error(errMsg(error))
    }
  } finally {
    if (generation === inspectionGeneration && active.value?.id === row.id) {
      materialsLoading.value = false
    }
  }
}

async function decide(decision: '通过' | '拒绝'): Promise<void> {
  const request = active.value
  if (!request || materialsLoading.value) return
  decisionLoading.value = true
  try {
    await verificationApi.decide(request.id, decision, reason.value)
    ElMessage.success(`已${decision}`)
    dialog.value = false
    closeInspector()
    await load()
  } catch (error) {
    if (active.value?.id === request.id) ElMessage.error(errMsg(error))
  } finally {
    decisionLoading.value = false
  }
}
</script>

<template>
  <div>
    <div class="head">
      <h2>一卡通审核</h2>
      <el-select
        v-model="status"
        clearable
        placeholder="全部状态"
        @change="page = 1; load()"
      >
        <el-option
          v-for="item in ['待审核', '通过', '拒绝', '已过期']"
          :key="item"
          :value="item"
        />
      </el-select>
    </div>
    <el-table v-loading="loading" :data="rows">
      <el-table-column prop="user.nickname" label="公开昵称" />
      <el-table-column prop="user.student_id" label="学号（管理员可见）" />
      <el-table-column label="学院">
        <template #default="{ row }">{{ row.user.college?.name ?? '未填' }}</template>
      </el-table-column>
      <el-table-column prop="status" label="状态" />
      <el-table-column label="提交时间">
        <template #default="{ row }">{{ formatDateTime(row.created_at) }}</template>
      </el-table-column>
      <el-table-column label="操作">
        <template #default="{ row }">
          <el-button link type="primary" @click="inspect(row as VerificationRequestAdmin)">
            审核
          </el-button>
        </template>
      </el-table-column>
    </el-table>
    <el-pagination
      v-if="total > LIMIT"
      v-model:current-page="page"
      :page-size="LIMIT"
      :total="total"
      @current-change="load"
    />
    <el-dialog v-model="dialog" title="人工审核" width="720px" @closed="closeInspector">
      <el-alert
        type="warning"
        :closable="false"
        title="原图仅为本次校园成员资格审核使用，禁止复制、下载、OCR 或用于其他目的。"
      />
      <div v-loading="materialsLoading" class="images">
        <el-image
          v-for="url in imageUrls"
          :key="url"
          :src="url"
          fit="contain"
          :preview-src-list="imageUrls"
        />
      </div>
      <el-input
        v-model="reason"
        type="textarea"
        maxlength="500"
        show-word-limit
        placeholder="审核说明；拒绝时请填写原因"
      />
      <template #footer>
        <el-button
          type="danger"
          :loading="decisionLoading"
          :disabled="materialsLoading || !reason.trim()"
          @click="decide('拒绝')"
        >
          拒绝
        </el-button>
        <el-button
          type="primary"
          :loading="decisionLoading"
          :disabled="materialsLoading"
          @click="decide('通过')"
        >
          通过
        </el-button>
      </template>
    </el-dialog>
  </div>
</template>

<style scoped>
.head {
  display: flex;
  align-items: center;
  justify-content: space-between;
}

.images {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(220px, 1fr));
  gap: 12px;
  min-height: 80px;
  margin: 16px 0;
}

.images .el-image {
  height: 260px;
  background: #f5f7fa;
}
</style>
