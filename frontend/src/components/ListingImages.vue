<script setup lang="ts">
/** 卖家的商品照片管理块：缩略图墙 + 上传入口（详情页与「我的发布」共用）。 */
import { ref } from 'vue'
import { ElMessage } from 'element-plus'
import type { UploadRequestOptions } from 'element-plus'
import { Plus } from '@element-plus/icons-vue'

import { errMsg } from '@/api/client'
import { listingsApi } from '@/api/listings'
import type { ListingImage } from '@/types/api'

const props = defineProps<{ listingId: number; images: ListingImage[] }>()
const emit = defineEmits<{ changed: [] }>()

const uploading = ref(false)

const ALLOWED_TYPES = ['image/jpeg', 'image/png', 'image/webp']
const MAX_SIZE = 5 * 1024 * 1024

function beforeUpload(file: File): boolean {
  if (!ALLOWED_TYPES.includes(file.type)) {
    ElMessage.error('仅支持 jpg / png / webp 图片')
    return false
  }
  if (file.size > MAX_SIZE) {
    ElMessage.error('图片不能超过 5MB')
    return false
  }
  return true
}

async function doUpload(options: UploadRequestOptions) {
  uploading.value = true
  try {
    await listingsApi.uploadImage(props.listingId, options.file)
    ElMessage.success('图片上传成功')
    emit('changed')
  } catch (e) {
    ElMessage.error(errMsg(e))
  } finally {
    uploading.value = false
  }
}
</script>

<template>
  <div class="images-block">
    <div class="thumbs">
      <el-image
        v-for="img in images"
        :key="img.id"
        :src="img.path"
        :preview-src-list="images.map((i) => i.path)"
        :initial-index="images.findIndex((i) => i.id === img.id)"
        fit="cover"
        class="thumb"
        preview-teleported
      />
      <el-upload
        v-if="images.length < 9"
        :show-file-list="false"
        :http-request="doUpload"
        :before-upload="beforeUpload"
        accept="image/jpeg,image/png,image/webp"
      >
        <div v-loading="uploading" class="thumb upload-trigger">
          <el-icon size="20"><Plus /></el-icon>
          <span>上传照片</span>
        </div>
      </el-upload>
    </div>
    <div class="hint">第一张将作为列表封面；jpg/png/webp，单张 ≤5MB</div>
  </div>
</template>

<style scoped>
.thumbs {
  display: flex;
  flex-wrap: wrap;
  gap: 10px;
}

.thumb {
  width: 88px;
  height: 88px;
  border-radius: 6px;
  overflow: hidden;
  background: #eef1f6;
}

.upload-trigger {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 4px;
  border: 1px dashed #c0c4cc;
  color: #909399;
  cursor: pointer;
  font-size: 12px;
}

.hint {
  margin-top: 8px;
  font-size: 12px;
  color: #c0c4cc;
}
</style>
