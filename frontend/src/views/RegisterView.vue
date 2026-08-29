<script setup lang="ts">
import { onMounted, onUnmounted, reactive, ref } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage, type FormInstance, type FormRules } from 'element-plus'
import { authApi } from '@/api/auth'
import { catalogApi } from '@/api/catalog'
import { errMsg } from '@/api/client'
import { STUDENT_CARD_PRIVACY_NOTICE } from '@/constants/verification'
import { useAuthStore } from '@/stores/auth'
import { registrationCampusEmail, registrationDestination } from '@/utils/registration'
import type { College, VerificationMethod } from '@/types/api'

const router = useRouter()
const auth = useAuthStore()
const formRef = ref<FormInstance>()
const colleges = ref<College[]>([])
const loading = ref(false)
const step = ref<'form' | 'email'>('form')
const campusEmail = ref('')
const code = ref('')
const devCode = ref('')
const cooldown = ref(0)
let timer: number | undefined
const years = Array.from({ length: new Date().getFullYear() - 2015 + 1 }, (_, i) => new Date().getFullYear() - i)
const form = reactive({
  student_id: '', nickname: '', grade: undefined as number | undefined,
  college_id: undefined as number | undefined, campus_email: '', password: '', confirm: '',
  contact: '', verification_method: 'email' as VerificationMethod,
})
const rules: FormRules = {
  student_id: [{ required: true, message: '请输入学号', trigger: 'blur' }, { pattern: /^\d{6,15}$/, message: '学号须为 6 至 15 位数字', trigger: 'blur' }],
  college_id: [{ required: true, message: '请选择学院', trigger: 'change' }],
  grade: [{ required: true, message: '请选择入学年份', trigger: 'change' }],
  campus_email: [{ validator: (_r, value: string, cb) => {
    if (form.verification_method !== 'email') return cb()
    if (!value) return cb(new Error('校园邮箱认证需要填写邮箱'))
    return value.toLowerCase().endsWith('@mail.nwpu.edu.cn') ? cb() : cb(new Error('须使用 @mail.nwpu.edu.cn 校园邮箱'))
  }, trigger: 'blur' }],
  password: [{ required: true, message: '请输入密码', trigger: 'blur' }, { min: 8, max: 64, message: '密码长度须为 8 至 64 位', trigger: 'blur' }],
  confirm: [{ validator: (_r, value: string, cb) => value === form.password ? cb() : cb(new Error('两次密码不一致')), trigger: 'blur' }],
}

onMounted(async () => { try { colleges.value = await catalogApi.colleges() } catch (e) { ElMessage.error(errMsg(e)) } })
onUnmounted(() => { if (timer) window.clearInterval(timer) })
function startCooldown(): void {
  if (timer) window.clearInterval(timer)
  cooldown.value = 60
  timer = window.setInterval(() => { cooldown.value -= 1; if (cooldown.value <= 0 && timer) window.clearInterval(timer) }, 1000)
}
async function register(): Promise<void> {
  const valid = await formRef.value?.validate().then(() => true).catch(() => false)
  if (!valid || form.grade === undefined || form.college_id === undefined) return
  loading.value = true
  try {
    const response = await authApi.register({
      student_id: form.student_id.trim(), nickname: form.nickname.trim() || null,
      student_type: '本科', grade: form.grade, college_id: form.college_id,
      campus_email: registrationCampusEmail(form.verification_method, form.campus_email),
      password: form.password, contact: form.contact.trim() || null,
      verification_method: form.verification_method,
    })
    auth.applySession(response)
    if (registrationDestination(form.verification_method) === 'verification') {
      await router.replace('/verification')
      return
    }
    campusEmail.value = form.campus_email.trim()
    devCode.value = response.dev_code ?? ''
    step.value = 'email'
    startCooldown()
  } catch (e) { ElMessage.error(errMsg(e)) } finally { loading.value = false }
}
async function verify(): Promise<void> {
  if (!/^\d{6}$/.test(code.value)) {
    ElMessage.warning('请输入 6 位数字验证码')
    return
  }
  loading.value = true
  try {
    auth.applySession(await authApi.verifyEmail(campusEmail.value, code.value))
    ElMessage.success('校园成员认证已完成')
    await router.replace('/')
  } catch (e) { ElMessage.error(errMsg(e)) } finally { loading.value = false }
}
async function resend(): Promise<void> {
  if (cooldown.value) return
  try { const result = await authApi.sendCode(campusEmail.value); devCode.value = result.dev_code ?? ''; startCooldown() }
  catch (e) { ElMessage.error(errMsg(e)) }
}
</script>

<template>
  <el-card class="register-card">
    <template #header><b>注册翱翔书库</b></template>
    <el-alert class="privacy" type="info" :closable="false" title="认证只证明校园成员资格，不宣称实名，不接入教务或翱翔门户密码。" />
    <template v-if="step === 'form'">
      <el-form ref="formRef" :model="form" :rules="rules" label-position="top">
        <el-form-item label="认证方式">
          <el-radio-group v-model="form.verification_method">
            <el-radio-button value="email">校园邮箱验证码</el-radio-button>
            <el-radio-button value="campus_card">一卡通人工审核</el-radio-button>
          </el-radio-group>
        </el-form-item>
        <el-form-item label="学号" prop="student_id">
          <el-input v-model="form.student_id" placeholder="6 至 15 位数字" />
          <div class="tip">学号为私密字段，仅本人和管理员可见，不会出现在商品、搜索、留言或公开用户信息中。</div>
        </el-form-item>
        <el-form-item label="公开昵称（选填）">
          <el-input v-model="form.nickname" maxlength="64" placeholder="省略时由系统生成昵称" />
        </el-form-item>
        <div class="row">
          <el-form-item class="grow" label="学院" prop="college_id"><el-select v-model="form.college_id" filterable><el-option v-for="c in colleges" :key="c.id" :label="c.name" :value="c.id" /></el-select></el-form-item>
          <el-form-item class="grow" label="入学年份" prop="grade"><el-select v-model="form.grade"><el-option v-for="y in years" :key="y" :label="`${y} 级`" :value="y" /></el-select></el-form-item>
        </div>
        <el-form-item v-if="form.verification_method === 'email'" label="校园邮箱" prop="campus_email"><el-input v-model="form.campus_email" placeholder="仅用于本次校园邮箱认证，不向其他用户公开" /></el-form-item>
        <el-alert v-else class="privacy" type="warning" :closable="false" :title="STUDENT_CARD_PRIVACY_NOTICE" />
        <div class="row"><el-form-item class="grow" label="密码" prop="password"><el-input v-model="form.password" type="password" show-password /></el-form-item><el-form-item class="grow" label="确认密码" prop="confirm"><el-input v-model="form.confirm" type="password" show-password /></el-form-item></div>
        <el-form-item label="联系方式（选填）"><el-input v-model="form.contact" placeholder="本人和管理员始终可见；其他用户仅在对应商品成功交换消息后可见" /></el-form-item>
        <el-button type="primary" class="full" :loading="loading" @click="register">{{ form.verification_method === 'email' ? '注册并发送验证码' : '注册并继续上传' }}</el-button>
      </el-form>
    </template>
    <div v-else class="email-step">
      <p>验证码已发送至 {{ campusEmail }}，10 分钟内有效。</p>
      <el-alert v-if="devCode" type="warning" :closable="false" :title="`仅开发环境回显验证码：${devCode}`" />
      <el-input v-model="code" maxlength="6" placeholder="6 位验证码" @keyup.enter="verify" />
      <div class="actions"><el-button :disabled="cooldown > 0" @click="resend">{{ cooldown ? `${cooldown} 秒后重发` : '重新发送' }}</el-button><el-button type="primary" :loading="loading" @click="verify">验证</el-button></div>
    </div>
    <p class="login-link">已有账号？<router-link to="/login">登录</router-link></p>
  </el-card>
</template>

<style scoped>
.register-card{max-width:680px;margin:24px auto}.privacy{margin-bottom:18px}.row{display:flex;gap:14px}.grow{flex:1}.tip{font-size:12px;color:#909399;line-height:1.5;margin-top:5px}.full{width:100%}.email-step{display:flex;flex-direction:column;gap:16px}.actions{display:flex;justify-content:flex-end;gap:10px}.login-link{text-align:center;color:#909399}.login-link a{color:var(--el-color-primary)}@media(max-width:600px){.row{display:block}}
</style>
