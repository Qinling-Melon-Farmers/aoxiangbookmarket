<script setup lang="ts">
/** 出售列表：第三入口「列表筛选」——院系筛选 + 排序 + 分页。 */
import { computed, onMounted, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import { ElMessage } from 'element-plus'

import { errMsg } from '@/api/client'
import { catalogApi } from '@/api/catalog'
import { listingsApi } from '@/api/listings'
import ListingCard from '@/components/ListingCard.vue'
import type { College, Listing } from '@/types/api'

const route = useRoute()

const textbookId = computed(() =>
  route.query.textbook_id ? Number(route.query.textbook_id) : undefined,
)
const courseId = computed(() => (route.query.course_id ? Number(route.query.course_id) : undefined))
const contextTitle = computed(() => (route.query.title ? String(route.query.title) : ''))

const colleges = ref<College[]>([])
const collegeFilter = ref<number | undefined>(
  route.query.college_id ? Number(route.query.college_id) : undefined,
)
const sort = ref<'newest' | 'price_asc' | 'price_desc'>('newest')
const grade = ref<number | undefined>(route.query.grade ? Number(route.query.grade) : undefined)
const minPrice = ref<number | undefined>()
const maxPrice = ref<number | undefined>()

const items = ref<Listing[]>([])
const total = ref(0)
const page = ref(1)
const LIMIT = 12
const loading = ref(false)

const headTitle = computed(() => {
  if (contextTitle.value && textbookId.value) return `《${contextTitle.value}》的在售书籍`
  if (contextTitle.value && courseId.value) return `${contextTitle.value}的在售教材`
  if (courseId.value) return '该课程的在售教材'
  return '全部在售教材'
})

async function load(): Promise<void> {
  loading.value = true
  try {
    const resp = await listingsApi.list({
      textbook_id: textbookId.value,
      course_id: courseId.value,
      college_id: collegeFilter.value,
      grade: grade.value,
      min_price_fen: minPrice.value === undefined ? undefined : Math.round(minPrice.value * 100),
      max_price_fen: maxPrice.value === undefined ? undefined : Math.round(maxPrice.value * 100),
      sort: sort.value,
      limit: LIMIT,
      offset: (page.value - 1) * LIMIT,
    })
    items.value = resp.items
    total.value = resp.total
  } catch (e) {
    ElMessage.error(errMsg(e))
  } finally {
    loading.value = false
  }
}

// 入口跳转带来的筛选条件变化（同组件实例复用，需手动响应）
watch(
  () => [route.query.textbook_id, route.query.course_id],
  () => {
    page.value = 1
    void load()
  },
)

watch([collegeFilter, grade, minPrice, maxPrice, sort], () => {
  page.value = 1
  void load()
})

onMounted(async () => {
  try {
    colleges.value = await catalogApi.colleges()
  } catch {
    // 筛选器加载失败不影响列表展示
  }
  await load()
})
</script>

<template>
  <div>
    <div class="list-head">
      <h2 class="title">{{ headTitle }}</h2>
      <div class="filters">
        <el-button v-if="courseId" type="primary" plain @click="$router.push({ path: '/publish', query: { course_id: String(courseId) } })">发布该课程教材</el-button>
        <el-select v-model="collegeFilter" clearable placeholder="全部院系" class="college-select">
          <el-option v-for="c in colleges" :key="c.id" :label="c.name" :value="c.id" />
        </el-select>
        <el-input-number v-model="grade" :min="2015" :max="2100" :controls="false" placeholder="卖家年级" class="small-filter" />
        <el-input-number v-model="minPrice" :min="0" :precision="2" :controls="false" placeholder="最低元" class="small-filter" />
        <span class="range">至</span>
        <el-input-number v-model="maxPrice" :min="0" :precision="2" :controls="false" placeholder="最高元" class="small-filter" />
        <el-select v-model="sort" class="sort-select">
          <el-option label="最新发布" value="newest" />
          <el-option label="价格从低到高" value="price_asc" />
          <el-option label="价格从高到低" value="price_desc" />
        </el-select>
      </div>
    </div>

    <div v-loading="loading" class="card-grid min-height">
      <ListingCard v-for="l in items" :key="l.id" :listing="l" />
    </div>

    <el-empty
      v-if="!loading && items.length === 0"
      description="暂无在售书籍，换个筛选条件，或把这个页面分享给要卖书的同学"
    />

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
  </div>
</template>

<style scoped>
.list-head {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 16px;
  flex-wrap: wrap;
  margin-bottom: 16px;
}

.title {
  margin: 0;
}

.filters {
  display: flex;
  gap: 10px;
  align-items: center;
  flex-wrap: wrap;
}
.small-filter{width:110px}.range{color:#909399;font-size:13px}

.college-select {
  width: 180px;
}

.sort-select {
  width: 150px;
}

.min-height {
  min-height: 240px;
}

.pager {
  display: flex;
  justify-content: center;
  margin-top: 24px;
}
</style>
