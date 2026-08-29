<script setup lang="ts">
/** 商品卡片：封面图 + 价格 + 教材名 + 关键信息，整卡可点进详情。 */
import { computed } from 'vue'
import { useRouter } from 'vue-router'

import { fenToYuan, formatDateTime } from '@/utils/format'
import BrandLogo from '@/components/BrandLogo.vue'
import type { Listing } from '@/types/api'

const props = defineProps<{ listing: Listing }>()
const router = useRouter()

const cover = computed(() => props.listing.images[0]?.path ?? '')
const isOnSale = computed(() => props.listing.status === '在售')

function goDetail(): void {
  void router.push(`/listings/${props.listing.id}`)
}
</script>

<template>
  <el-card shadow="hover" class="listing-card" @click="goDetail">
    <div class="cover">
      <img v-if="cover" :src="cover" :alt="listing.textbook.title" loading="lazy" />
      <div v-else class="placeholder"><BrandLogo :size="46" /></div>
      <el-tag
        v-if="!isOnSale"
        class="status-tag"
        :type="listing.status === '已售' ? 'info' : 'warning'"
        size="small"
      >
        {{ listing.status }}
      </el-tag>
    </div>
    <div class="info">
      <div class="price">¥{{ fenToYuan(listing.price_fen) }}</div>
      <div class="title" :title="listing.textbook.title">{{ listing.textbook.title }}</div>
      <div class="meta">{{ listing.condition }} · {{ listing.delivery }} · {{ listing.handoff_location }}</div>
      <div class="foot">
        <span>{{ listing.college?.name ?? '未填学院' }}</span>
        <span>{{ formatDateTime(listing.created_at) }}</span>
      </div>
    </div>
  </el-card>
</template>

<style scoped>
.listing-card {
  cursor: pointer;
  border-radius: 8px;
  overflow: hidden;
}

.listing-card :deep(.el-card__body) {
  padding: 0;
}

.cover {
  position: relative;
  height: 170px;
  background: #eef1f6;
  display: flex;
  align-items: center;
  justify-content: center;
}

.cover img {
  width: 100%;
  height: 100%;
  object-fit: cover;
}

.placeholder {
  color: #b9c9dd;
  background: #f0f4f9;
}

.status-tag {
  position: absolute;
  top: 8px;
  right: 8px;
}

.info {
  padding: 12px 14px 14px;
}

.price {
  font-size: 20px;
}

.title {
  font-size: 14px;
  font-weight: 600;
  line-height: 20px;
  min-height: 40px;
  margin: 4px 0;
  display: -webkit-box;
  -webkit-line-clamp: 2;
  -webkit-box-orient: vertical;
  overflow: hidden;
}

.meta {
  font-size: 12px;
  color: #909399;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.foot {
  display: flex;
  justify-content: space-between;
  gap: 8px;
  font-size: 12px;
  color: #c0c4cc;
  margin-top: 8px;
}
</style>
