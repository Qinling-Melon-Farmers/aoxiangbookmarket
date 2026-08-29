<script setup lang="ts">
/** 我的发布：全部状态列表 + 改价/改状态 + 照片上传。 */
import { onMounted, reactive, ref } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'

import { errMsg } from '@/api/client'
import { listingsApi } from '@/api/listings'
import ListingImages from '@/components/ListingImages.vue'
import { fenToYuan, formatDateTime, yuanToFen } from '@/utils/format'
import { DELIVERY_MODES } from '@/utils/listingPresentation'
import type { DeliveryMode, Listing, ListingCondition, ListingStatus } from '@/types/api'

const router = useRouter()

const items = ref<Listing[]>([])
const total = ref(0)
const page = ref(1)
const LIMIT = 10
const loading = ref(false)

const STATUS_TAG: Record<string, 'success' | 'warning' | 'info' | 'danger'> = {
  在售: 'success',
  已预留: 'warning',
  已售: 'info',
  已下架: 'danger',
}

// ---- 编辑弹窗 ----
const editVisible = ref(false)
const editSaving = ref(false)
const editingId = ref<number | null>(null)
const editForm = reactive({
  priceYuan: undefined as number | undefined,
  condition: '九成新' as ListingCondition,
  delivery: '买家自取' as DeliveryMode,
  handoff_location: '',
  description: '',
  status: '在售' as ListingStatus,
})

// ---- 照片弹窗 ----
const imgVisible = ref(false)
const imgLoading = ref(false)
const imgListing = ref<Listing | null>(null)

async function load(): Promise<void> {
  loading.value = true
  try {
    const resp = await listingsApi.mine(LIMIT, (page.value - 1) * LIMIT)
    items.value = resp.items
    total.value = resp.total
  } catch (e) {
    ElMessage.error(errMsg(e))
  } finally {
    loading.value = false
  }
}

onMounted(load)

function openEdit(row: Listing): void {
  editingId.value = row.id
  editForm.priceYuan = row.price_fen / 100
  editForm.condition = row.condition
  editForm.delivery = row.delivery
  editForm.handoff_location = row.handoff_location
  editForm.description = row.description ?? ''
  editForm.status = row.status
  editVisible.value = true
}

async function saveEdit(): Promise<void> {
  if (editingId.value === null || !editForm.priceYuan) return
  editSaving.value = true
  try {
    await listingsApi.update(editingId.value, {
      price_fen: yuanToFen(editForm.priceYuan),
      condition: editForm.condition,
      delivery: editForm.delivery,
      handoff_location: editForm.handoff_location.trim(),
      description: editForm.description.trim() || null,
      status: editForm.status,
    })
    ElMessage.success('已保存')
    editVisible.value = false
    await load()
  } catch (e) {
    ElMessage.error(errMsg(e))
  } finally {
    editSaving.value = false
  }
}

async function openImages(row: Listing): Promise<void> {
  imgVisible.value = true
  imgLoading.value = true
  try {
    imgListing.value = await listingsApi.detail(row.id)
  } catch (e) {
    ElMessage.error(errMsg(e))
  } finally {
    imgLoading.value = false
  }
}

/** 上传完成后：刷新弹窗内图片与表格数据。 */
async function refreshImages(): Promise<void> {
  if (!imgListing.value) return
  try {
    imgListing.value = await listingsApi.detail(imgListing.value.id)
  } catch {
    // 忽略刷新失败
  }
  await load()
}
</script>

<template>
  <div>
    <div class="head">
      <h2>我的发布</h2>
      <el-button type="primary" @click="router.push('/publish')">+ 发布新教材</el-button>
    </div>

    <el-table v-loading="loading" :data="items" stripe>
      <el-table-column label="教材" min-width="220">
        <template #default="{ row }">
          <div class="tb-cell">
            <span class="tb-title">{{ row.textbook.title }}</span>
            <span v-if="row.course" class="tb-course">{{ row.course.course_code }} {{ row.course.name }}</span>
          </div>
        </template>
      </el-table-column>
      <el-table-column label="价格" width="100">
        <template #default="{ row }">
          <span class="price">¥{{ fenToYuan(row.price_fen) }}</span>
        </template>
      </el-table-column>
      <el-table-column prop="condition" label="成色" width="120" />
      <el-table-column label="状态" width="100">
        <template #default="{ row }">
          <el-tag :type="STATUS_TAG[row.status] ?? 'info'" size="small">{{ row.status }}</el-tag>
        </template>
      </el-table-column>
      <el-table-column prop="views" label="浏览" width="70" />
      <el-table-column label="发布时间" width="150">
        <template #default="{ row }">{{ formatDateTime(row.created_at) }}</template>
      </el-table-column>
      <el-table-column label="操作" width="210" fixed="right">
        <template #default="{ row }">
          <el-button link type="primary" @click="router.push(`/listings/${row.id}`)">详情</el-button>
          <el-button link type="primary" @click="openEdit(row as Listing)">编辑</el-button>
          <el-button link type="primary" @click="openImages(row as Listing)">照片</el-button>
        </template>
      </el-table-column>
      <template #empty>
        <el-empty description="还没有发布过，点击右上角发布第一本教材吧" />
      </template>
    </el-table>

    <div v-if="total > LIMIT" class="pager">
      <el-pagination
        v-model:current-page="page"
        :page-size="LIMIT"
        :total="total"
        layout="prev, pager, next"
        background
        @current-change="load"
      />
    </div>

    <!-- 编辑弹窗 -->
    <el-dialog v-model="editVisible" title="编辑出售信息" width="480px">
      <el-form :model="editForm" label-width="90px">
        <el-form-item label="价格（元）">
          <el-input-number v-model="editForm.priceYuan" :min="0.01" :precision="2" :step="0.5" />
        </el-form-item>
        <el-form-item label="成色">
          <el-radio-group v-model="editForm.condition">
            <el-radio-button value="全新">全新</el-radio-button>
            <el-radio-button value="九成新">九成新</el-radio-button>
            <el-radio-button value="八成新及以下">八成新及以下</el-radio-button>
          </el-radio-group>
        </el-form-item>
        <el-form-item label="状态">
          <el-select v-model="editForm.status">
            <el-option v-for="s in ['在售', '已预留', '已售', '已下架']" :key="s" :label="s" :value="s" />
          </el-select>
        </el-form-item>
        <el-form-item label="交付方式">
          <el-radio-group v-model="editForm.delivery"><el-radio-button v-for="mode in DELIVERY_MODES" :key="mode" :value="mode">{{ mode }}</el-radio-button></el-radio-group>
        </el-form-item>
        <el-form-item :label="editForm.delivery === '买家自取' ? '交接地点' : '送达范围'">
          <el-input v-model="editForm.handoff_location" maxlength="255" />
        </el-form-item>
        <el-form-item label="描述">
          <el-input v-model="editForm.description" type="textarea" :rows="3" maxlength="2000" show-word-limit />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="editVisible = false">取消</el-button>
        <el-button type="primary" :loading="editSaving" @click="saveEdit">保存</el-button>
      </template>
    </el-dialog>

    <!-- 照片弹窗 -->
    <el-dialog v-model="imgVisible" title="书籍照片" width="520px">
      <div v-loading="imgLoading">
        <template v-if="imgListing">
          <p class="img-book">{{ imgListing.textbook.title }}</p>
          <ListingImages
            :listing-id="imgListing.id"
            :images="imgListing.images"
            @changed="refreshImages"
          />
        </template>
      </div>
    </el-dialog>
  </div>
</template>

<style scoped>
.head {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 16px;
}

.head h2 {
  margin: 0;
}

.tb-cell {
  display: flex;
  flex-direction: column;
  gap: 2px;
}

.tb-title {
  font-weight: 600;
}

.tb-course {
  font-size: 12px;
  color: #909399;
}

.pager {
  display: flex;
  justify-content: center;
  margin-top: 20px;
}

.img-book {
  margin: 0 0 12px;
  font-weight: 600;
}
</style>
