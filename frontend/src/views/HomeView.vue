<script setup lang="ts">
/** 首页：三入口搜索中的两个入口（课程定向 / 教材直搜）+ 最新发布。 */
import { onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import { Search } from '@element-plus/icons-vue'

import { errMsg } from '@/api/client'
import { catalogApi } from '@/api/catalog'
import { listingsApi } from '@/api/listings'
import ListingCard from '@/components/ListingCard.vue'
import type { Course, Listing, TextbookSearchItem } from '@/types/api'

const router = useRouter()

const tab = ref<'course' | 'textbook'>('course')
const keyword = ref('')
const searching = ref(false)
const searched = ref(false)
const courses = ref<Course[]>([])
const textbooks = ref<TextbookSearchItem[]>([])

const latest = ref<Listing[]>([])
const latestLoading = ref(false)

async function doSearch(): Promise<void> {
  const q = keyword.value.trim()
  if (!q) {
    ElMessage.warning('请输入搜索内容')
    return
  }
  searching.value = true
  searched.value = true
  try {
    if (tab.value === 'course') {
      courses.value = (await catalogApi.searchCourses(q, 10)).items
    } else {
      textbooks.value = (await catalogApi.searchTextbooks(q, 10)).items
    }
  } catch (e) {
    ElMessage.error(errMsg(e))
  } finally {
    searching.value = false
  }
}

function switchTab(value: 'course' | 'textbook'): void {
  tab.value = value
  // 已有搜索词时切换入口立即重搜
  if (searched.value && keyword.value.trim()) void doSearch()
}

function goTextbookListings(textbookId: number, title: string): void {
  void router.push({ path: '/listings', query: { textbook_id: String(textbookId), title } })
}

onMounted(async () => {
  latestLoading.value = true
  try {
    latest.value = (await listingsApi.list({ limit: 12, sort: 'newest' })).items
  } catch (e) {
    ElMessage.error(errMsg(e))
  } finally {
    latestLoading.value = false
  }
})
</script>

<template>
  <div class="home">
    <section class="hero">
      <h1>翱翔书库</h1>
      <p>按课程找到教材，向学长学姐买到便宜的同款书 · 站内留言 · 线下面交</p>
      <div class="search-box">
        <el-radio-group :model-value="tab" class="search-tabs" @update:model-value="switchTab($event as 'course' | 'textbook')">
          <el-radio-button value="course">按课程搜</el-radio-button>
          <el-radio-button value="textbook">按教材搜</el-radio-button>
        </el-radio-group>
        <el-input
          v-model="keyword"
          size="large"
          clearable
          class="search-input"
          :placeholder="
            tab === 'course'
              ? '输入课程号或课程名，如：高数 / 数据结构'
              : '输入教材名或 ISBN，如：高等数学'
          "
          @keyup.enter="doSearch"
        >
          <template #append>
            <el-button :icon="Search" :loading="searching" @click="doSearch">搜索</el-button>
          </template>
        </el-input>
      </div>
    </section>

    <section v-if="searched" class="results">
      <template v-if="tab === 'course'">
        <h2>课程结果</h2>
        <el-empty
          v-if="courses.length === 0 && !searching"
          description="没有找到相关课程（课程目录待教务数据导入，可试试「按教材搜」）"
        />
        <el-card v-for="c in courses" :key="c.id" class="course-card" shadow="never">
          <div class="course-head">
            <span class="course-code">{{ c.course_code }}</span>
            <span class="course-name">{{ c.name }}</span>
            <span class="course-college">{{ c.college?.name }}</span>
          </div>
          <div class="course-books">
            <template v-if="c.textbooks.length">
              <span class="label">课程教材：</span>
              <el-tag
                v-for="tb in c.textbooks"
                :key="tb.id"
                class="book-tag"
                effect="plain"
                @click="goTextbookListings(tb.id, tb.title)"
              >
                {{ tb.title }}
              </el-tag>
            </template>
            <span v-else class="no-book">该课程暂未录入教材信息</span>
          </div>
        </el-card>
      </template>

      <template v-else>
        <h2>教材结果</h2>
        <el-empty v-if="textbooks.length === 0 && !searching" description="没有找到相关教材，换个关键词试试" />
        <el-card
          v-for="t in textbooks"
          :key="t.id"
          class="textbook-card"
          shadow="never"
          @click="goTextbookListings(t.id, t.title)"
        >
          <div class="tb-main">
            <span class="tb-title">{{ t.title }}</span>
            <span class="tb-meta">{{ [t.author, t.publisher, t.edition].filter(Boolean).join(' · ') }}</span>
          </div>
          <div class="tb-right">
            <span class="on-sale">{{ t.on_sale_count }}</span>
            <span class="on-sale-label">本在售</span>
          </div>
        </el-card>
      </template>
    </section>

    <section class="latest">
      <div class="section-head">
        <h2>最新发布</h2>
        <el-button link type="primary" @click="router.push('/listings')">浏览全部 →</el-button>
      </div>
      <div v-loading="latestLoading" class="card-grid">
        <ListingCard v-for="l in latest" :key="l.id" :listing="l" />
      </div>
      <el-empty v-if="!latestLoading && latest.length === 0" description="还没有人发布，快来抢个沙发" />
    </section>
  </div>
</template>

<style scoped>
.hero {
  text-align: center;
  padding: 36px 0 8px;
}

.hero h1 {
  margin: 0 0 8px;
  font-size: 30px;
  color: #2f54eb;
}

.hero p {
  margin: 0 0 24px;
  color: #909399;
}

.search-box {
  max-width: 640px;
  margin: 0 auto;
}

.search-tabs {
  margin-bottom: 14px;
}

.search-input {
  width: 100%;
}

.course-card {
  margin-bottom: 12px;
}

.course-head {
  display: flex;
  align-items: baseline;
  gap: 10px;
  flex-wrap: wrap;
}

.course-code {
  color: #409eff;
  font-weight: 600;
}

.course-name {
  font-size: 15px;
  font-weight: 600;
}

.course-college {
  color: #909399;
  font-size: 13px;
}

.course-books {
  margin-top: 10px;
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
}

.book-tag {
  cursor: pointer;
}

.no-book {
  color: #c0c4cc;
  font-size: 13px;
}

.textbook-card {
  margin-bottom: 12px;
  cursor: pointer;
}

.textbook-card :deep(.el-card__body) {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 16px;
}

.tb-main {
  display: flex;
  flex-direction: column;
  gap: 4px;
  min-width: 0;
}

.tb-title {
  font-weight: 600;
}

.tb-meta {
  font-size: 13px;
  color: #909399;
}

.tb-right {
  text-align: center;
  white-space: nowrap;
}

.on-sale {
  font-size: 22px;
  font-weight: 700;
  color: #e6501e;
}

.on-sale-label {
  font-size: 12px;
  color: #909399;
  margin-left: 4px;
}
</style>
