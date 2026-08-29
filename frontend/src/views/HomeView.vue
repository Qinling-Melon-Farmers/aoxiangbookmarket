<script setup lang="ts">
/** 首页：三入口搜索中的两个入口（课程定向 / 教材直搜）+ 最新发布。 */
import { onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import { Search } from '@element-plus/icons-vue'

import { errMsg } from '@/api/client'
import { catalogApi } from '@/api/catalog'
import { listingsApi } from '@/api/listings'
import BrandLogo from '@/components/BrandLogo.vue'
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
function goCourseListings(courseId: number, title: string): void {
  void router.push({ path: '/listings', query: { course_id: String(courseId), title } })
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
      <!-- 背景水印：纸飞机机群 -->
      <BrandLogo class="hero-plane p1" :size="150" />
      <BrandLogo class="hero-plane p2" :size="88" />
      <BrandLogo class="hero-plane p3" :size="54" />
      <div class="hero-body">
        <h1 class="hero-title brand-serif">翱翔书库</h1>
        <p class="hero-sub">西北工业大学学生的二手教材平台 · 按课程找书 · 站内留言 · 线下面交</p>
        <div class="search-card">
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
            <span class="course-college">{{ c.latest_term ? `最近开课：${c.latest_term}` : '暂无开课学期' }}</span>
            <el-button link type="primary" @click="goCourseListings(c.id, c.name)">查看该课程在售教材</el-button>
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
/* 全宽工大蓝渐变 hero：通过负外边距撑出 page-container */
.hero {
  position: relative;
  overflow: hidden;
  width: 100vw;
  margin: -20px 0 0 calc(50% - 50vw);
  padding: 52px 16px 64px;
  background: linear-gradient(158deg, #013a6b 0%, #005bac 52%, #2a7fd4 100%);
  color: #fff;
  text-align: center;
}

.hero-plane {
  position: absolute;
  color: #fff;
  opacity: 0.13;
  pointer-events: none;
}

.p1 {
  right: 4%;
  top: 26px;
  transform: rotate(10deg);
}

.p2 {
  right: 19%;
  bottom: 34px;
  opacity: 0.09;
  transform: rotate(-8deg);
}

.p3 {
  left: 6%;
  top: 48px;
  opacity: 0.11;
  transform: rotate(-14deg);
}

.hero-body {
  position: relative;
  max-width: 720px;
  margin: 0 auto;
}

.hero-title {
  margin: 0 0 10px;
  font-size: 44px;
  letter-spacing: 10px;
  text-indent: 10px; /* 抵消末字符字距，保持视觉居中 */
}

.hero-sub {
  margin: 0 0 26px;
  color: rgba(255, 255, 255, 0.85);
  letter-spacing: 1px;
}

.search-card {
  max-width: 620px;
  margin: 0 auto;
  padding: 18px 20px 20px;
  background: #fff;
  border-radius: 12px;
  box-shadow: 0 12px 32px rgba(1, 24, 48, 0.28);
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
