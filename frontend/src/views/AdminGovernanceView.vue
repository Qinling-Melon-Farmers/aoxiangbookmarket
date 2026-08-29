<script setup lang="ts">
import { reactive, ref, watch } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'

import { adminApi } from '@/api/admin'
import { errMsg } from '@/api/client'
import type { CatalogAlias, ListingStatus } from '@/types/api'

const loading = ref(false)
const listing = reactive({ id: undefined as number | undefined, status: '已下架' as ListingStatus })
const course = reactive({ id: undefined as number | undefined, name: '', alias: '' })
const textbook = reactive({
  id: undefined as number | undefined,
  title: '',
  isbn: '',
  author: '',
  publisher: '',
  edition: '',
  alias: '',
})
const courseLoadedId = ref<number | undefined>()
const textbookLoadedId = ref<number | undefined>()
const courseAliases = ref<CatalogAlias[]>([])
const textbookAliases = ref<CatalogAlias[]>([])

watch(
  () => course.id,
  () => {
    courseLoadedId.value = undefined
    course.name = ''
    course.alias = ''
    courseAliases.value = []
  },
)
watch(
  () => textbook.id,
  () => {
    textbookLoadedId.value = undefined
    textbook.title = ''
    textbook.isbn = ''
    textbook.author = ''
    textbook.publisher = ''
    textbook.edition = ''
    textbook.alias = ''
    textbookAliases.value = []
  },
)

async function run(action: () => Promise<unknown>, success = '已保存'): Promise<boolean> {
  loading.value = true
  try {
    await action()
    ElMessage.success(success)
    return true
  } catch (error) {
    ElMessage.error(errMsg(error))
    return false
  } finally {
    loading.value = false
  }
}

async function loadCourse(): Promise<void> {
  const id = course.id
  if (!id) return
  await run(async () => {
    const [current, aliases] = await Promise.all([
      adminApi.getCourse(id),
      adminApi.courseAliases(id),
    ])
    if (course.id !== id) return
    course.name = current.name
    courseAliases.value = aliases.items
    courseLoadedId.value = id
  }, '课程信息已加载')
}

async function saveCourse(): Promise<void> {
  const id = course.id
  if (!id || courseLoadedId.value !== id || !course.name.trim()) return
  await run(async () => {
    const current = await adminApi.updateCourse(id, { name: course.name.trim() })
    if (course.id === id) course.name = current.name
  })
}

async function refreshCourseAliases(id: number): Promise<void> {
  const result = await adminApi.courseAliases(id)
  if (course.id === id) courseAliases.value = result.items
}

async function addCourseAlias(): Promise<void> {
  const id = course.id
  const alias = course.alias.trim()
  if (!id || courseLoadedId.value !== id || !alias) return
  await run(async () => {
    await adminApi.addCourseAlias(id, alias)
    course.alias = ''
    await refreshCourseAliases(id)
  })
}

async function deleteCourseAlias(alias: CatalogAlias): Promise<void> {
  const id = course.id
  if (!id || courseLoadedId.value !== id) return
  try {
    await ElMessageBox.confirm(`确认删除课程别名“${alias.alias}”？`, '删除别名', {
      type: 'warning',
    })
  } catch {
    return
  }
  await run(async () => {
    await adminApi.deleteCourseAlias(id, alias.id)
    await refreshCourseAliases(id)
  }, '别名已删除')
}

async function loadTextbook(): Promise<void> {
  const id = textbook.id
  if (!id) return
  await run(async () => {
    const [current, aliases] = await Promise.all([
      adminApi.getTextbook(id),
      adminApi.textbookAliases(id),
    ])
    if (textbook.id !== id) return
    textbook.title = current.title
    textbook.isbn = current.isbn ?? ''
    textbook.author = current.author ?? ''
    textbook.publisher = current.publisher ?? ''
    textbook.edition = current.edition ?? ''
    textbookAliases.value = aliases.items
    textbookLoadedId.value = id
  }, '教材信息已加载')
}

async function saveTextbook(): Promise<void> {
  const id = textbook.id
  if (!id || textbookLoadedId.value !== id || !textbook.title.trim()) return
  await run(async () => {
    const current = await adminApi.updateTextbook(id, {
      title: textbook.title.trim(),
      isbn: textbook.isbn.trim() || null,
      author: textbook.author.trim() || null,
      publisher: textbook.publisher.trim() || null,
      edition: textbook.edition.trim() || null,
    })
    if (textbook.id !== id) return
    textbook.title = current.title
    textbook.isbn = current.isbn ?? ''
    textbook.author = current.author ?? ''
    textbook.publisher = current.publisher ?? ''
    textbook.edition = current.edition ?? ''
  })
}

async function refreshTextbookAliases(id: number): Promise<void> {
  const result = await adminApi.textbookAliases(id)
  if (textbook.id === id) textbookAliases.value = result.items
}

async function addTextbookAlias(): Promise<void> {
  const id = textbook.id
  const alias = textbook.alias.trim()
  if (!id || textbookLoadedId.value !== id || !alias) return
  await run(async () => {
    await adminApi.addTextbookAlias(id, alias)
    textbook.alias = ''
    await refreshTextbookAliases(id)
  })
}

async function deleteTextbookAlias(alias: CatalogAlias): Promise<void> {
  const id = textbook.id
  if (!id || textbookLoadedId.value !== id) return
  try {
    await ElMessageBox.confirm(`确认删除教材别名“${alias.alias}”？`, '删除别名', {
      type: 'warning',
    })
  } catch {
    return
  }
  await run(async () => {
    await adminApi.deleteTextbookAlias(id, alias.id)
    await refreshTextbookAliases(id)
  }, '别名已删除')
}
</script>

<template>
  <div>
    <h2>内容治理与目录纠错</h2>
    <el-alert
      type="warning"
      :closable="false"
      title="敏感管理操作会保留审计信息。只依据已核实事实更正，不根据课程名猜测教材。"
    />
    <div class="grid">
      <el-card>
        <template #header><b>商品状态管理</b></template>
        <el-form label-position="top">
          <el-form-item label="商品 ID">
            <el-input-number v-model="listing.id" :min="1" />
          </el-form-item>
          <el-form-item label="状态">
            <el-select v-model="listing.status">
              <el-option
                v-for="item in ['在售', '已预留', '已售', '已下架']"
                :key="item"
                :value="item"
              />
            </el-select>
          </el-form-item>
          <el-button
            type="primary"
            :loading="loading"
            :disabled="!listing.id"
            @click="run(() => adminApi.updateListingStatus(listing.id!, listing.status))"
          >
            保存状态
          </el-button>
        </el-form>
      </el-card>

      <el-card>
        <template #header><b>课程纠错</b></template>
        <el-form label-position="top">
          <el-form-item label="课程 ID">
            <div class="id-row">
              <el-input-number v-model="course.id" :min="1" />
              <el-button :loading="loading" :disabled="!course.id" @click="loadCourse">
                加载当前值
              </el-button>
            </div>
          </el-form-item>
          <el-form-item label="课程名">
            <el-input v-model="course.name" :disabled="courseLoadedId !== course.id" />
          </el-form-item>
          <el-button
            :loading="loading"
            :disabled="courseLoadedId !== course.id || !course.name.trim()"
            @click="saveCourse"
          >
            更新课程
          </el-button>
          <el-divider />
          <el-form-item label="已维护别名">
            <div v-if="courseAliases.length" class="alias-list">
              <el-tag v-for="alias in courseAliases" :key="alias.id" closable @close="deleteCourseAlias(alias)">
                {{ alias.alias }}（{{ alias.source }}）
              </el-tag>
            </div>
            <span v-else class="empty-note">暂无别名</span>
          </el-form-item>
          <el-form-item label="新增人工审查别名">
            <el-input v-model="course.alias" :disabled="courseLoadedId !== course.id" />
          </el-form-item>
          <el-button
            :loading="loading"
            :disabled="courseLoadedId !== course.id || !course.alias.trim()"
            @click="addCourseAlias"
          >
            新增别名
          </el-button>
        </el-form>
      </el-card>

      <el-card>
        <template #header><b>教材纠错</b></template>
        <el-form label-position="top">
          <el-form-item label="教材 ID">
            <div class="id-row">
              <el-input-number v-model="textbook.id" :min="1" />
              <el-button :loading="loading" :disabled="!textbook.id" @click="loadTextbook">
                加载当前值
              </el-button>
            </div>
          </el-form-item>
          <el-form-item label="标题">
            <el-input v-model="textbook.title" :disabled="textbookLoadedId !== textbook.id" />
          </el-form-item>
          <el-form-item label="ISBN">
            <el-input v-model="textbook.isbn" :disabled="textbookLoadedId !== textbook.id" />
          </el-form-item>
          <el-form-item label="作者">
            <el-input v-model="textbook.author" :disabled="textbookLoadedId !== textbook.id" />
          </el-form-item>
          <el-form-item label="出版社">
            <el-input v-model="textbook.publisher" :disabled="textbookLoadedId !== textbook.id" />
          </el-form-item>
          <el-form-item label="版次">
            <el-input v-model="textbook.edition" :disabled="textbookLoadedId !== textbook.id" />
          </el-form-item>
          <el-button
            :loading="loading"
            :disabled="textbookLoadedId !== textbook.id || !textbook.title.trim()"
            @click="saveTextbook"
          >
            更新教材
          </el-button>
          <el-divider />
          <el-form-item label="已维护别名">
            <div v-if="textbookAliases.length" class="alias-list">
              <el-tag
                v-for="alias in textbookAliases"
                :key="alias.id"
                closable
                @close="deleteTextbookAlias(alias)"
              >
                {{ alias.alias }}（{{ alias.source }}）
              </el-tag>
            </div>
            <span v-else class="empty-note">暂无别名</span>
          </el-form-item>
          <el-form-item label="新增人工审查别名">
            <el-input v-model="textbook.alias" :disabled="textbookLoadedId !== textbook.id" />
          </el-form-item>
          <el-button
            :loading="loading"
            :disabled="textbookLoadedId !== textbook.id || !textbook.alias.trim()"
            @click="addTextbookAlias"
          >
            新增别名
          </el-button>
        </el-form>
      </el-card>
    </div>
  </div>
</template>

<style scoped>
.grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(280px, 1fr));
  gap: 16px;
  margin-top: 16px;
}

.id-row {
  display: flex;
  gap: 8px;
  width: 100%;
}

.alias-list {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
}

.empty-note {
  color: #909399;
}
</style>
