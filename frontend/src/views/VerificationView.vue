<script setup lang="ts">
import { onMounted, onUnmounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage, type UploadFile, type UploadFiles } from 'element-plus'
import { ApiError, errMsg } from '@/api/client'
import { authApi } from '@/api/auth'
import { verificationApi } from '@/api/verification'
import { STUDENT_CARD_PRIVACY_NOTICE } from '@/constants/verification'
import { useAuthStore } from '@/stores/auth'
import { formatDateTime } from '@/utils/format'
import type { VerificationRequest } from '@/types/api'

const router = useRouter()
const auth = useAuthStore()
const request = ref<VerificationRequest | null>(null)
const files = ref<File[]>([])
const loading = ref(false)
const code = ref('')
const devCode = ref('')
const reauthNeeded = ref(false)
let pollTimer: number | undefined

function stopPolling(): void {
  if (pollTimer !== undefined) window.clearInterval(pollTimer)
  pollTimer = undefined
}

function startPolling(): void {
  if (pollTimer !== undefined || request.value?.status !== '待审核') return
  pollTimer = window.setInterval(() => void load(true), 15_000)
}

async function load(silent = false): Promise<void> {
  try {
    request.value = await verificationApi.mine()
    if (request.value.status === '待审核') {
      startPolling()
      return
    }
    stopPolling()
    if (request.value.status === '通过' && !reauthNeeded.value) {
      reauthNeeded.value = true
      ElMessage.success('审核已通过，请重新登录进入业务区')
    }
  } catch (e) {
    if (e instanceof ApiError && e.status === 404) return
    if (silent && e instanceof ApiError && (e.status === 401 || e.status === 403)) {
      stopPolling()
      reauthNeeded.value = true
      ElMessage.info('审核状态已变化或会话已失效，请重新登录确认')
      return
    }
    if (!silent) ElMessage.error(errMsg(e))
  }
}
onMounted(() => { if (auth.user?.verification_method === 'campus_card') void load() })
onUnmounted(stopPolling)
function selectFiles(_file: UploadFile, list: UploadFiles): void { files.value = list.flatMap((item) => item.raw ? [item.raw] : []) }
async function submit(): Promise<void> {
  if (!files.value.length) {
    ElMessage.warning('请选择一卡通图片')
    return
  }
  loading.value = true
  try { request.value = await verificationApi.submit(files.value); files.value = []; ElMessage.success('已提交人工审核'); startPolling() }
  catch (e) { ElMessage.error(errMsg(e)) } finally { loading.value = false }
}
async function logout(): Promise<void> { await auth.logout(); await router.replace('/login') }
async function resendEmail(): Promise<void> {
  if (!auth.user?.campus_email) return
  try { const result = await authApi.sendCode(auth.user.campus_email); devCode.value = result.dev_code ?? ''; ElMessage.success('验证码已发送') }
  catch (e) { ElMessage.error(errMsg(e)) }
}
async function verifyEmail(): Promise<void> {
  const email = auth.user?.campus_email
  if (!email || !/^\d{6}$/.test(code.value)) { ElMessage.warning('请输入 6 位数字验证码'); return }
  loading.value = true
  try { auth.applySession(await authApi.verifyEmail(email, code.value)); ElMessage.success('校园成员认证已完成'); await router.replace('/') }
  catch (e) { ElMessage.error(errMsg(e)) } finally { loading.value = false }
}
</script>

<template>
  <el-card class="verification-card">
    <template #header><b>{{ auth.user?.verification_method === 'email' ? '校园邮箱认证' : '一卡通人工审核' }}</b></template>
    <el-alert type="info" :closable="false" title="认证只证明校园成员资格，不宣称实名，不接入教务或翱翔门户密码。" />
    <el-alert v-if="auth.user?.verification_method === 'campus_card'" class="notice" type="warning" :closable="false" :title="STUDENT_CARD_PRIVACY_NOTICE" />
    <template v-if="auth.user?.verification_method === 'email'">
      <p>验证码将发送至本人注册时填写的校园邮箱。验证码 10 分钟内有效。</p>
      <el-alert v-if="devCode" type="warning" :closable="false" :title="`仅开发环境回显验证码：${devCode}`" />
      <el-input v-model="code" class="email-code" maxlength="6" placeholder="6 位验证码" @keyup.enter="verifyEmail" />
      <div class="email-actions"><el-button @click="resendEmail">发送验证码</el-button><el-button type="primary" :loading="loading" @click="verifyEmail">验证</el-button></div>
    </template>
    <template v-else-if="request">
      <el-result :icon="request.status === '通过' ? 'success' : request.status === '拒绝' ? 'error' : 'info'" :title="`审核状态：${request.status}`">
        <template #sub-title><div>提交时间：{{ formatDateTime(request.created_at) }}</div><div v-if="request.review_reason">审核说明：{{ request.review_reason }}</div><div v-if="request.status === '通过' || reauthNeeded">请退出后重新登录进入业务区。</div></template>
        <template #extra><el-button v-if="!reauthNeeded" @click="load()">刷新状态</el-button><el-button v-if="request.status === '通过' || reauthNeeded" type="primary" @click="logout">重新登录</el-button><el-button v-if="request.status === '拒绝' || request.status === '已过期'" type="primary" @click="request = null">重新提交材料</el-button></template>
      </el-result>
    </template>
    <template v-else>
      <p>请上传清晰的一卡通图片。文件会进入私有存储，仅正常管理员在审核页按需查看。</p>
      <el-upload drag multiple :limit="2" accept="image/jpeg,image/png,image/webp" :auto-upload="false" :on-change="selectFiles" :on-remove="selectFiles"><div>点击或拖放图片到此处</div><template #tip><div class="tip">最多 2 张 JPEG、PNG 或 WebP，单张不超过 5 MB。</div></template></el-upload>
      <el-button class="submit" type="primary" :loading="loading" @click="submit">提交审核</el-button>
    </template>
  </el-card>
</template>

<style scoped>.verification-card{max-width:720px;margin:24px auto}.notice{margin:12px 0 20px}.tip{color:#909399}.submit{margin-top:16px;width:100%}.email-code{margin:16px 0}.email-actions{display:flex;justify-content:flex-end;gap:10px}</style>
