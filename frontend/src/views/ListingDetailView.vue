<script setup lang="ts">
/** 商品详情：图片、价格成色、卖家信息（联系方式登录可见）、留言、卖家照片管理。 */
import { computed, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import { ChatDotRound, View } from '@element-plus/icons-vue'

import { ApiError, errMsg } from '@/api/client'
import { listingsApi } from '@/api/listings'
import { messagesApi } from '@/api/messages'
import ListingImages from '@/components/ListingImages.vue'
import BrandLogo from '@/components/BrandLogo.vue'
import { useAuthStore } from '@/stores/auth'
import { fenToYuan, formatDateTime } from '@/utils/format'
import { catalogRelationLabel, visibleListingContact } from '@/utils/listingPresentation'
import type { Listing } from '@/types/api'

const route = useRoute()
const router = useRouter()
const auth = useAuthStore()

const listing = ref<Listing | null>(null)
const notFound = ref(false)
const loading = ref(true)
const currentImage = ref(0)

const msgDialog = ref(false)
const msgContent = ref('')
const sending = ref(false)

const isMine = computed(
  () => listing.value !== null && auth.user !== null && listing.value.seller.id === auth.user.id,
)
const visibleContact = computed(() =>
  listing.value === null ? null : visibleListingContact(listing.value),
)

async function load(): Promise<void> {
  loading.value = true
  notFound.value = false
  currentImage.value = 0
  try {
    listing.value = await listingsApi.detail(Number(route.params.id))
  } catch (e) {
    if (e instanceof ApiError && e.status === 404) {
      notFound.value = true
    } else {
      ElMessage.error(errMsg(e))
    }
  } finally {
    loading.value = false
  }
}

watch(
  () => route.params.id,
  () => {
    if (route.name === 'listing-detail') void load()
  },
)

onMounted(load)

async function sendMessage(): Promise<void> {
  const target = listing.value
  const content = msgContent.value.trim()
  if (!target || !content) return
  sending.value = true
  try {
    await messagesApi.send(target.id, content)
    msgDialog.value = false
    msgContent.value = ''
    ElMessage.success('留言已发送')
    await router.push({
      path: '/messages',
      query: { listing_id: String(target.id), peer_id: String(target.seller.id) },
    })
  } catch (e) {
    ElMessage.error(errMsg(e))
  } finally {
    sending.value = false
  }
}

function requireLogin(): void {
  void router.push({ name: 'login', query: { redirect: route.fullPath } })
}
</script>

<template>
  <div v-loading="loading" class="detail-page">
    <template v-if="listing">
      <el-button link class="back" @click="router.back()">← 返回</el-button>

      <div class="detail-grid">
        <!-- 左：图片 -->
        <div class="gallery">
          <el-image
            v-if="listing.images.length"
            :src="listing.images[currentImage]?.path"
            :preview-src-list="listing.images.map((i) => i.path)"
            :initial-index="currentImage"
            fit="contain"
            class="main-img"
            preview-teleported
          />
          <div v-else class="main-img placeholder"><BrandLogo :size="84" /></div>
          <div v-if="listing.images.length > 1" class="thumb-row">
            <img
              v-for="(img, idx) in listing.images"
              :key="img.id"
              :src="img.path"
              class="thumb"
              :class="{ active: idx === currentImage }"
              @click="currentImage = idx"
            />
          </div>
        </div>

        <!-- 右：信息 -->
        <div class="info">
          <div class="head">
            <h2 class="book-title">{{ listing.textbook.title }}</h2>
            <el-tag v-if="listing.status !== '在售'" :type="listing.status === '已售' ? 'info' : 'warning'">
              {{ listing.status }}
            </el-tag>
          </div>
          <div class="price-row">
            <span class="price big">¥{{ fenToYuan(listing.price_fen) }}</span>
            <el-tag effect="plain">{{ listing.condition }}</el-tag>
            <el-tag effect="plain" type="success">{{ listing.delivery }}</el-tag>
          </div>

          <el-descriptions :column="1" border class="desc">
            <el-descriptions-item label="关联课程">
              <template v-if="listing.course">
                {{ listing.course.course_code }} {{ listing.course.name }}
                <el-tag class="relation-tag" size="small" :type="listing.catalog_relation ? 'success' : 'info'">
                  {{ catalogRelationLabel(listing.catalog_relation) }}
                </el-tag>
              </template>
              <span v-else class="dim">未关联课程</span>
            </el-descriptions-item>
            <el-descriptions-item label="所属学院">
              {{ listing.college?.name ?? '未填' }}
            </el-descriptions-item>
            <el-descriptions-item :label="listing.delivery === '买家自取' ? '交接地点' : '可送达范围'">{{ listing.handoff_location }}</el-descriptions-item>
            <el-descriptions-item label="教材信息">
              <span class="dim">
                {{ [listing.textbook.author, listing.textbook.publisher, listing.textbook.edition, listing.textbook.isbn ? `ISBN ${listing.textbook.isbn}` : ''].filter(Boolean).join(' · ') || '—' }}
              </span>
            </el-descriptions-item>
            <el-descriptions-item label="发布时间">
              {{ formatDateTime(listing.created_at) }}
            </el-descriptions-item>
          </el-descriptions>

          <div v-if="listing.description" class="description">
            <h4>书籍描述</h4>
            <p class="pre-wrap">{{ listing.description }}</p>
          </div>

          <!-- 卖家照片管理（仅卖家可见） -->
          <div v-if="isMine" class="owner-images">
            <h4>书籍照片（卖家可见）</h4>
            <ListingImages
              :listing-id="listing.id"
              :images="listing.images"
              @changed="load"
            />
          </div>

          <div class="seller-card">
            <div class="seller-line">
              <b>{{ listing.seller.nickname }}</b>
              <span class="dim">{{ listing.seller.grade }}级 · {{ listing.seller.college?.name ?? '未填学院' }}</span>
            </div>
            <div class="seller-line contact">
              <template v-if="visibleContact !== null">
                联系方式：<b>{{ visibleContact }}</b>
              </template>
              <span v-else class="dim">成功交换一条该商品下的站内消息后，双方可见自愿填写的联系方式。</span>
            </div>
          </div>

          <div class="actions">
            <template v-if="isMine">
              <el-button type="primary" @click="router.push('/mine')">管理我的发布</el-button>
            </template>
            <template v-else>
              <el-button
                v-if="auth.isLoggedIn"
                type="primary"
                :icon="ChatDotRound"
                @click="msgDialog = true"
              >
                留言联系卖家
              </el-button>
              <el-button v-else type="primary" :icon="ChatDotRound" @click="requireLogin">
                登录后留言
              </el-button>
            </template>
            <span class="views"><el-icon><View /></el-icon> {{ listing.views }} 次浏览</span>
          </div>
        </div>
      </div>

      <!-- 留言弹窗 -->
      <el-dialog v-model="msgDialog" title="给卖家留言" width="440px">
        <p class="dim dialog-tip">
          关于「{{ listing.textbook.title }}」· 留言后可在右上角「留言」中继续沟通
        </p>
        <el-input
          v-model="msgContent"
          type="textarea"
          :rows="4"
          maxlength="500"
          show-word-limit
          placeholder="例如：同学你好，书还在吗？可以周末在星天苑面交吗？"
        />
        <template #footer>
          <el-button @click="msgDialog = false">取消</el-button>
          <el-button type="primary" :loading="sending" :disabled="!msgContent.trim()" @click="sendMessage">
            发送
          </el-button>
        </template>
      </el-dialog>
    </template>

    <el-empty v-else-if="notFound && !loading" description="出售信息不存在或已删除">
      <el-button type="primary" @click="router.push('/')">回首页逛逛</el-button>
    </el-empty>
  </div>
</template>

<style scoped>
.back {
  margin-bottom: 12px;
}

.detail-grid {
  display: grid;
  grid-template-columns: 400px 1fr;
  gap: 28px;
  align-items: start;
}

@media (max-width: 860px) {
  .detail-grid {
    grid-template-columns: 1fr;
  }
}

.gallery {
  position: sticky;
  top: 76px;
}

.main-img {
  width: 100%;
  height: 360px;
  border-radius: 8px;
  background: #eef1f6;
  display: flex;
  align-items: center;
  justify-content: center;
}

.main-img.placeholder {
  color: #b9c9dd;
  background: #f0f4f9;
}

.thumb-row {
  display: flex;
  gap: 8px;
  margin-top: 10px;
  flex-wrap: wrap;
}

.thumb {
  width: 64px;
  height: 64px;
  object-fit: cover;
  border-radius: 6px;
  border: 2px solid transparent;
  cursor: pointer;
}

.thumb.active {
  border-color: #409eff;
}

.head {
  display: flex;
  align-items: center;
  gap: 10px;
}

.book-title {
  margin: 0 0 8px;
  font-size: 22px;
}

.price-row {
  display: flex;
  align-items: center;
  gap: 10px;
  margin: 8px 0 16px;
}

.price.big {
  font-size: 30px;
}

.desc {
  margin-bottom: 16px;
}
.relation-tag{margin-left:8px}

.dim {
  color: #909399;
}

.description h4,
.owner-images h4 {
  margin: 16px 0 8px;
}

.pre-wrap {
  white-space: pre-wrap;
  margin: 0;
  line-height: 1.7;
}

.seller-card {
  margin-top: 16px;
  padding: 14px 16px;
  background: #f5f7fa;
  border-radius: 8px;
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.seller-line {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
}

.actions {
  margin-top: 20px;
  display: flex;
  align-items: center;
  gap: 16px;
}

.views {
  color: #909399;
  font-size: 13px;
  display: inline-flex;
  align-items: center;
  gap: 4px;
}

.dialog-tip {
  margin-top: 0;
}
</style>
