<script setup lang="ts">
/** 发布出售信息：教材（库中选/内联新建）+ 课程关联 + 价格成色自取地点。 */
import { onMounted, reactive, ref } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage, type FormInstance, type FormRules } from 'element-plus'

import { errMsg } from '@/api/client'
import { authApi } from '@/api/auth'
import { catalogApi } from '@/api/catalog'
import { listingsApi, type ListingCreatePayload } from '@/api/listings'
import { useAuthStore } from '@/stores/auth'
import { yuanToFen } from '@/utils/format'
import type { College, Course, TextbookSearchItem } from '@/types/api'

const router = useRouter()
const auth = useAuthStore()

const formRef = ref<FormInstance>()
const submitting = ref(false)
const textbookMode = ref<'existing' | 'new'>('existing')

// 常用自取地点预设，也允许自由输入
const PICKUP_PRESETS = [
  '长安校区-星天苑食堂门口',
  '长安校区-图书馆正门',
  '长安校区-教学西楼大厅',
  '长安校区-翱翔公寓门口',
  '友谊校区-图书馆门口',
  '友谊校区-东方社区门口',
]

const form = reactive({
  textbook_id: undefined as number | undefined,
  newTextbook: { title: '', isbn: '', author: '', publisher: '', edition: '' },
  course_id: undefined as number | undefined,
  college_id: undefined as number | undefined,
  priceYuan: undefined as number | undefined,
  condition: '九成新',
  delivery: '自取',
  pickup_location: '',
  description: '',
})

const rules: FormRules = {
  textbook_id: [
    {
      validator: (_rule, _value, callback) =>
        textbookMode.value === 'existing' && !form.textbook_id
          ? callback(new Error('请搜索并选择教材'))
          : callback(),
      trigger: 'change',
    },
  ],
  'newTextbook.title': [
    {
      validator: (_rule, _value, callback) =>
        textbookMode.value === 'new' && !form.newTextbook.title.trim()
          ? callback(new Error('请填写教材名称'))
          : callback(),
      trigger: 'blur',
    },
  ],
  priceYuan: [{ required: true, message: '请填写出售价格', trigger: 'blur' }],
  pickup_location: [{ required: true, message: '请填写自取地点', trigger: 'blur' }],
}

// ---- 远程搜索：教材 / 课程 ----
const textbookOptions = ref<TextbookSearchItem[]>([])
const textbookSearching = ref(false)
const courseOptions = ref<Course[]>([])
const courseSearching = ref(false)

async function remoteTextbook(q: string): Promise<void> {
  if (!q.trim()) return
  textbookSearching.value = true
  try {
    textbookOptions.value = (await catalogApi.searchTextbooks(q.trim(), 20)).items
  } catch {
    textbookOptions.value = []
  } finally {
    textbookSearching.value = false
  }
}

async function remoteCourse(q: string): Promise<void> {
  if (!q.trim()) return
  courseSearching.value = true
  try {
    courseOptions.value = (await catalogApi.searchCourses(q.trim(), 20)).items
  } catch {
    courseOptions.value = []
  } finally {
    courseSearching.value = false
  }
}

// ---- 学院（默认本人所在学院） ----
const colleges = ref<College[]>([])

onMounted(async () => {
  try {
    const [collegesData, me] = await Promise.all([catalogApi.colleges(), auth.user ? Promise.resolve(auth.user) : authApi.me()])
    colleges.value = collegesData
    form.college_id = me.college?.id
  } catch {
    // 学院下拉失败不阻塞填写，提交时后端会校验
  }
})

async function submit(): Promise<void> {
  const valid = await formRef.value?.validate().then(() => true).catch(() => false)
  if (!valid || !form.priceYuan) return

  const payload: ListingCreatePayload = {
    price_fen: yuanToFen(form.priceYuan),
    condition: form.condition,
    delivery: form.delivery,
    pickup_location: form.pickup_location.trim(),
    description: form.description.trim() || null,
    course_id: form.course_id ?? null,
    college_id: form.college_id ?? null,
  }
  if (textbookMode.value === 'existing') {
    payload.textbook_id = form.textbook_id
  } else {
    payload.textbook = {
      title: form.newTextbook.title.trim(),
      isbn: form.newTextbook.isbn.trim() || null,
      author: form.newTextbook.author.trim() || null,
      publisher: form.newTextbook.publisher.trim() || null,
      edition: form.newTextbook.edition.trim() || null,
    }
  }

  submitting.value = true
  try {
    const created = await listingsApi.create(payload)
    ElMessage.success('发布成功！可以在详情页上传书籍照片')
    await router.push(`/listings/${created.id}`)
  } catch (e) {
    ElMessage.error(errMsg(e))
  } finally {
    submitting.value = false
  }
}
</script>

<template>
  <el-card class="publish-card">
    <template #header>
      <b>发布出售信息</b>
      <span class="sub">价格以元填写，站内仅展示信息，交易线下面交完成</span>
    </template>

    <el-form ref="formRef" :model="form" :rules="rules" label-width="110px" class="publish-form">
      <el-form-item label="教材" required>
        <el-radio-group v-model="textbookMode">
          <el-radio-button value="existing">从教材库选择</el-radio-button>
          <el-radio-button value="new">手动填写新教材</el-radio-button>
        </el-radio-group>
      </el-form-item>

      <el-form-item v-if="textbookMode === 'existing'" label="搜索教材" prop="textbook_id">
        <el-select
          v-model="form.textbook_id"
          filterable
          remote
          clearable
          :remote-method="remoteTextbook"
          :loading="textbookSearching"
          placeholder="输入教材名或 ISBN 搜索"
          class="wide"
        >
          <el-option
            v-for="t in textbookOptions"
            :key="t.id"
            :label="`${t.title}（在售 ${t.on_sale_count}）`"
            :value="t.id"
          />
        </el-select>
        <div class="tip">库中没有？切换到「手动填写新教材」，发布后会自动入库</div>
      </el-form-item>

      <template v-else>
        <el-form-item label="教材名称" prop="newTextbook.title">
          <el-input v-model="form.newTextbook.title" maxlength="255" placeholder="如：高等数学（上册）同济第八版" />
        </el-form-item>
        <el-form-item label="作者 / 出版社">
          <div class="row">
            <el-input v-model="form.newTextbook.author" placeholder="作者（选填）" />
            <el-input v-model="form.newTextbook.publisher" placeholder="出版社（选填）" />
          </div>
        </el-form-item>
        <el-form-item label="版次 / ISBN">
          <div class="row">
            <el-input v-model="form.newTextbook.edition" placeholder="版次（选填，如 第八版）" />
            <el-input v-model="form.newTextbook.isbn" placeholder="ISBN（选填）" />
          </div>
        </el-form-item>
      </template>

      <el-form-item label="关联课程">
        <el-select
          v-model="form.course_id"
          filterable
          remote
          clearable
          :remote-method="remoteCourse"
          :loading="courseSearching"
          placeholder="输入课程号或课程名搜索（选填）"
          class="wide"
        >
          <el-option
            v-for="c in courseOptions"
            :key="c.id"
            :label="`${c.course_code} ${c.name}`"
            :value="c.id"
          />
        </el-select>
        <div class="tip">关联课程后，选这门课的同学能更快找到你的书</div>
      </el-form-item>

      <el-form-item label="所属学院">
        <el-select v-model="form.college_id" clearable placeholder="默认为本人所在学院" class="wide">
          <el-option v-for="c in colleges" :key="c.id" :label="c.name" :value="c.id" />
        </el-select>
      </el-form-item>

      <el-form-item label="价格（元）" prop="priceYuan">
        <el-input-number
          v-model="form.priceYuan"
          :min="0.01"
          :max="99999"
          :step="0.5"
          :precision="2"
          placeholder="0.00"
        />
        <span class="tip inline">原价几折心里有数？定个诚心价更容易出手</span>
      </el-form-item>

      <el-form-item label="成色">
        <el-radio-group v-model="form.condition">
          <el-radio-button value="全新">全新</el-radio-button>
          <el-radio-button value="九成新">九成新</el-radio-button>
          <el-radio-button value="八成新及以下">八成新及以下</el-radio-button>
        </el-radio-group>
      </el-form-item>

      <el-form-item label="交付方式">
        <el-radio-group v-model="form.delivery">
          <el-radio-button value="自取">自取面交</el-radio-button>
          <el-radio-button value="快递">可快递</el-radio-button>
        </el-radio-group>
      </el-form-item>

      <el-form-item label="自取地点" prop="pickup_location">
        <el-select
          v-model="form.pickup_location"
          filterable
          allow-create
          default-first-option
          placeholder="选择常用地点或直接输入"
          class="wide"
        >
          <el-option v-for="p in PICKUP_PRESETS" :key="p" :label="p" :value="p" />
        </el-select>
      </el-form-item>

      <el-form-item label="书籍描述">
        <el-input
          v-model="form.description"
          type="textarea"
          :rows="4"
          maxlength="2000"
          show-word-limit
          placeholder="笔记情况、划线程度、是否有光盘/习题册等（选填）"
        />
      </el-form-item>

      <el-form-item>
        <el-button type="primary" size="large" :loading="submitting" @click="submit">发布</el-button>
      </el-form-item>
    </el-form>
  </el-card>
</template>

<style scoped>
.publish-card {
  max-width: 760px;
  margin: 0 auto;
}

.sub {
  margin-left: 12px;
  font-size: 13px;
  color: #909399;
  font-weight: normal;
}

.wide {
  width: 100%;
  max-width: 460px;
  display: block;
}

.row {
  display: flex;
  gap: 10px;
  width: 100%;
  max-width: 460px;
}

.row .el-input {
  flex: 1;
}

.tip {
  font-size: 12px;
  color: #c0c4cc;
  margin-top: 4px;
  width: 100%;
}

.tip.inline {
  margin: 0 0 0 10px;
  width: auto;
}
</style>
