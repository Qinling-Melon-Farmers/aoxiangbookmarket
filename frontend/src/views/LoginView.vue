<script setup lang="ts">
/** 登录：学号或校园邮箱 + 密码；支持 redirect 回跳。 */
import { reactive, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage, type FormInstance, type FormRules } from 'element-plus'

import { errMsg } from '@/api/client'
import { authApi } from '@/api/auth'
import BrandLogo from '@/components/BrandLogo.vue'
import { useAuthStore } from '@/stores/auth'
import { useMessageStore } from '@/stores/messages'

const router = useRouter()
const route = useRoute()
const auth = useAuthStore()
const msgStore = useMessageStore()

const formRef = ref<FormInstance>()
const loading = ref(false)
const form = reactive({ account: '', password: '' })

const rules: FormRules = {
  account: [{ required: true, message: '请输入学号或校园邮箱', trigger: 'blur' }],
  password: [{ required: true, message: '请输入密码', trigger: 'blur' }],
}

async function submit(): Promise<void> {
  const valid = await formRef.value?.validate().then(() => true).catch(() => false)
  if (!valid) return
  loading.value = true
  try {
    const session = await authApi.login(form.account.trim(), form.password)
    auth.applySession(session)
    if (session.session_scope === 'verification') {
      ElMessage.info('账号尚待认证，只能继续认证流程')
      await router.replace('/verification')
      return
    }
    ElMessage.success('登录成功')
    void msgStore.refreshUnread()
    const redirect = route.query.redirect
    await router.push(typeof redirect === 'string' && redirect.startsWith('/') ? redirect : '/')
  } catch (e) {
    ElMessage.error(errMsg(e))
  } finally {
    loading.value = false
  }
}
</script>

<template>
  <div class="auth-card">
    <aside class="brand-panel">
      <BrandLogo :size="72" />
      <h2 class="brand-name brand-serif">翱翔书库</h2>
      <p class="brand-slogan">西北工业大学学生的二手教材平台</p>
      <ul class="brand-points">
        <li>校园成员资格认证</li>
        <li>按课程精准找书</li>
        <li>站内留言 · 线下面交</li>
      </ul>
      <p class="brand-foot">西北工业大学</p>
      <BrandLogo :size="150" class="brand-watermark" />
    </aside>

    <div class="form-panel">
      <h3 class="form-title">登录翱翔书库</h3>
      <el-form ref="formRef" :model="form" :rules="rules" label-position="top" @keyup.enter="submit">
        <el-form-item label="学号 / 校园邮箱" prop="account">
          <el-input v-model="form.account" placeholder="如 2023xxxxxx 或 xxx@mail.nwpu.edu.cn" autofocus />
        </el-form-item>
        <el-form-item label="密码" prop="password">
          <el-input v-model="form.password" type="password" show-password placeholder="密码" />
        </el-form-item>
        <el-button type="primary" class="submit" :loading="loading" @click="submit">登录</el-button>
      </el-form>
      <div class="alt">
        还没有账号？<router-link to="/register" class="link">注册并选择认证方式</router-link>
      </div>
    </div>
  </div>
</template>

<style scoped>
.auth-card {
  display: grid;
  grid-template-columns: 280px 1fr;
  max-width: 760px;
  margin: 48px auto;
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
  padding: 34px 36px 28px;
}

.form-title {
  margin: 0 0 20px;
  font-size: 18px;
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
