<script setup lang="ts">
/** 注册 + 校园邮箱验证码：两步流程；开发环境回显 dev_code。 */
import { onMounted, reactive, onUnmounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage, type FormInstance, type FormRules } from 'element-plus'

import { errMsg } from '@/api/client'
import { authApi } from '@/api/auth'
import { catalogApi } from '@/api/catalog'
import BrandLogo from '@/components/BrandLogo.vue'
import { useAuthStore } from '@/stores/auth'
import { useMessageStore } from '@/stores/messages'
import type { College } from '@/types/api'

const router = useRouter()
const auth = useAuthStore()
const msgStore = useMessageStore()

const CAMPUS_SUFFIX = '@mail.nwpu.edu.cn'

const step = ref<1 | 2>(1)
const formRef = ref<FormInstance>()
const loading = ref(false)
const colleges = ref<College[]>([])

// 入学年份：今年倒推回 2015
const gradeOptions: number[] = Array.from(
  { length: new Date().getFullYear() - 2015 + 1 },
  (_, i) => new Date().getFullYear() - i,
)

const form = reactive({
  student_id: '',
  real_name: '',
  college_id: undefined as number | undefined,
  grade: undefined as number | undefined,
  email: '',
  password: '',
  confirm: '',
  contact: '',
})

// ---- 第二步：验证码 ----
const verifiedEmail = ref('')
const devCode = ref('')
const sentByMail = ref(false)
const code = ref('')
const verifying = ref(false)
const resendCooldown = ref(0)
let cooldownTimer: number | undefined

const rules: FormRules = {
  student_id: [
    { required: true, message: '请输入学号', trigger: 'blur' },
    { pattern: /^\d{6,15}$/, message: '学号应为 6-15 位数字（本科 10 位）', trigger: 'blur' },
  ],
  real_name: [{ required: true, message: '请输入真实姓名', trigger: 'blur' }],
  college_id: [{ required: true, message: '请选择学院', trigger: 'change' }],
  grade: [{ required: true, message: '请选择入学年份', trigger: 'change' }],
  email: [
    { required: true, message: '请输入校园邮箱', trigger: 'blur' },
    { type: 'email', message: '邮箱格式不正确', trigger: 'blur' },
    {
      validator: (_rule, value: string, callback) =>
        value && !value.toLowerCase().endsWith(CAMPUS_SUFFIX)
          ? callback(new Error(`须为校园邮箱（${CAMPUS_SUFFIX}）`))
          : callback(),
      trigger: 'blur',
    },
  ],
  password: [
    { required: true, message: '请输入密码', trigger: 'blur' },
    { min: 8, max: 64, message: '密码长度 8-64 位', trigger: 'blur' },
  ],
  confirm: [
    { required: true, message: '请再次输入密码', trigger: 'blur' },
    {
      validator: (_rule, value: string, callback) =>
        value !== form.password ? callback(new Error('两次输入的密码不一致')) : callback(),
      trigger: 'blur',
    },
  ],
}

onMounted(async () => {
  try {
    colleges.value = await catalogApi.colleges()
  } catch (e) {
    ElMessage.error(errMsg(e))
  }
})

onUnmounted(() => {
  if (cooldownTimer) window.clearInterval(cooldownTimer)
})

async function submitRegister(): Promise<void> {
  const valid = await formRef.value?.validate().then(() => true).catch(() => false)
  if (!valid || form.grade === undefined || form.college_id === undefined) return
  loading.value = true
  try {
    const resp = await authApi.register({
      student_id: form.student_id.trim(),
      real_name: form.real_name.trim(),
      student_type: '本科',
      grade: form.grade,
      college_id: form.college_id,
      email: form.email.trim(),
      password: form.password,
      contact: form.contact.trim() || null,
    })
    verifiedEmail.value = form.email.trim()
    devCode.value = resp.dev_code ?? ''
    sentByMail.value = resp.sent_by_mail
    step.value = 2
    startCooldown()
  } catch (e) {
    ElMessage.error(errMsg(e))
  } finally {
    loading.value = false
  }
}

async function submitVerify(): Promise<void> {
  if (!/^\d{6}$/.test(code.value)) {
    ElMessage.warning('请输入 6 位数字验证码')
    return
  }
  verifying.value = true
  try {
    auth.applySession(await authApi.verifyEmail(verifiedEmail.value, code.value))
    ElMessage.success('认证成功，欢迎加入翱翔书库！')
    void msgStore.refreshUnread()
    await router.push('/')
  } catch (e) {
    ElMessage.error(errMsg(e))
  } finally {
    verifying.value = false
  }
}

async function resend(): Promise<void> {
  if (resendCooldown.value > 0) return
  try {
    const resp = await authApi.sendCode(verifiedEmail.value)
    devCode.value = resp.dev_code ?? ''
    sentByMail.value = resp.sent
    ElMessage.success('验证码已重新发送')
    startCooldown()
  } catch (e) {
    ElMessage.error(errMsg(e))
  }
}

function startCooldown(): void {
  resendCooldown.value = 60
  cooldownTimer = window.setInterval(() => {
    resendCooldown.value -= 1
    if (resendCooldown.value <= 0 && cooldownTimer) window.clearInterval(cooldownTimer)
  }, 1000)
}
</script>

<template>
  <div class="auth-card">
    <aside class="brand-panel">
      <BrandLogo :size="72" />
      <h2 class="brand-name brand-serif">翱翔书库</h2>
      <p class="brand-slogan">注册即认证，让教材在学长学姐间流转</p>
      <ul class="brand-points">
        <li>校园邮箱验证身份</li>
        <li>卖书买书零手续费</li>
        <li>同校面交，安全放心</li>
      </ul>
      <p class="brand-foot">西北工业大学</p>
      <BrandLogo :size="150" class="brand-watermark" />
    </aside>

    <div class="form-panel">
      <h3 class="form-title">注册翱翔书库</h3>
      <el-steps :active="step - 1" finish-status="success" simple class="steps">
        <el-step title="填写注册信息" />
        <el-step title="校园邮箱验证" />
      </el-steps>

    <!-- 第一步：注册信息 -->
    <el-form
      v-if="step === 1"
      ref="formRef"
      :model="form"
      :rules="rules"
      label-position="top"
    >
      <el-form-item label="学号" prop="student_id">
        <el-input v-model="form.student_id" placeholder="10 位本科学号" />
      </el-form-item>
      <el-form-item label="姓名" prop="real_name">
        <el-input v-model="form.real_name" maxlength="64" placeholder="真实姓名（用于线下面交互认）" />
      </el-form-item>
      <div class="row">
        <el-form-item label="学院" prop="college_id" class="grow">
          <el-select v-model="form.college_id" filterable placeholder="选择学院">
            <el-option v-for="c in colleges" :key="c.id" :label="c.name" :value="c.id" />
          </el-select>
        </el-form-item>
        <el-form-item label="入学年份" prop="grade" class="grow">
          <el-select v-model="form.grade" placeholder="如 2023">
            <el-option v-for="g in gradeOptions" :key="g" :label="`${g} 级`" :value="g" />
          </el-select>
        </el-form-item>
      </div>
      <el-form-item label="校园邮箱" prop="email">
        <el-input v-model="form.email" :placeholder="`如 2023xxxxxx${CAMPUS_SUFFIX}`" />
      </el-form-item>
      <el-form-item label="密码" prop="password">
        <el-input v-model="form.password" type="password" show-password placeholder="至少 8 位" />
      </el-form-item>
      <el-form-item label="确认密码" prop="confirm">
        <el-input v-model="form.confirm" type="password" show-password placeholder="再输入一次" />
      </el-form-item>
      <el-form-item label="联系方式（选填）">
        <el-input v-model="form.contact" maxlength="255" placeholder="微信/QQ，仅交易对象可见" />
      </el-form-item>
      <el-button type="primary" class="submit" :loading="loading" @click="submitRegister">
        注册并发送验证码
      </el-button>
      <div class="alt">
        已有账号？<router-link to="/login" class="link">直接登录</router-link>
      </div>
    </el-form>

    <!-- 第二步：邮箱验证 -->
    <div v-else class="verify">
      <p class="verify-tip">
        验证码已发送至 <b>{{ verifiedEmail }}</b
        >，10 分钟内有效。
      </p>
      <el-alert
        v-if="devCode"
        type="warning"
        :closable="false"
        show-icon
        :title="`开发环境提示：当前无 SMTP 配置，验证码为 ${devCode}`"
      />
      <el-alert
        v-else-if="sentByMail"
        type="success"
        :closable="false"
        show-icon
        title="邮件已发出，请查收（注意垃圾箱）"
      />
      <el-input v-model="code" class="code-input" maxlength="6" placeholder="6 位验证码" @keyup.enter="submitVerify" />
      <div class="verify-actions">
        <el-button @click="step = 1">返回修改</el-button>
        <el-button :disabled="resendCooldown > 0" @click="resend">
          {{ resendCooldown > 0 ? `重新发送（${resendCooldown}s）` : '重新发送' }}
        </el-button>
        <el-button type="primary" :loading="verifying" @click="submitVerify">验证并登录</el-button>
      </div>
    </div>
    </div>
  </div>
</template>

<style scoped>
.auth-card {
  display: grid;
  grid-template-columns: 280px 1fr;
  max-width: 820px;
  margin: 32px auto;
  background: #fff;
  border-radius: 14px;
  overflow: hidden;
  box-shadow: 0 10px 30px rgba(1, 42, 84, 0.12);
}

.brand-panel {
  position: relative;
  overflow: hidden;
  display: flex;
  flex-direction: column;
  padding: 38px 28px 24px;
  background: linear-gradient(160deg, #013a6b 0%, #005bac 58%, #2a7fd4 100%);
  color: #fff;
}

.brand-name {
  margin: 18px 0 6px;
  font-size: 30px;
  letter-spacing: 6px;
}

.brand-slogan {
  margin: 0;
  font-size: 13px;
  color: rgba(255, 255, 255, 0.85);
}

.brand-points {
  list-style: none;
  margin: 26px 0 0;
  padding: 0;
  display: flex;
  flex-direction: column;
  gap: 12px;
  font-size: 13px;
  color: rgba(255, 255, 255, 0.92);
}

.brand-points li::before {
  content: '·';
  margin-right: 8px;
  font-weight: 700;
}

.brand-foot {
  margin: auto 0 0;
  padding-top: 30px;
  font-size: 12px;
  letter-spacing: 3px;
  color: rgba(255, 255, 255, 0.6);
}

.brand-watermark {
  position: absolute;
  right: -30px;
  bottom: -26px;
  opacity: 0.13;
  pointer-events: none;
}

.form-panel {
  padding: 30px 34px 28px;
}

.form-title {
  margin: 0 0 18px;
  font-size: 18px;
}

.steps {
  margin-bottom: 24px;
}

.row {
  display: flex;
  gap: 12px;
}

.grow {
  flex: 1;
}

.submit {
  width: 100%;
}

.alt {
  margin-top: 14px;
  text-align: center;
  color: #909399;
  font-size: 14px;
}

.link {
  color: var(--el-color-primary);
}

.verify-tip {
  color: #606266;
}

.code-input {
  margin: 16px 0;
}

.code-input :deep(input) {
  letter-spacing: 8px;
  text-align: center;
  font-size: 20px;
}

.verify-actions {
  display: flex;
  justify-content: flex-end;
  gap: 10px;
}

@media (max-width: 760px) {
  .auth-card {
    grid-template-columns: 1fr;
    margin: 24px 12px;
  }

  .brand-panel {
    display: none;
  }
}
</style>
