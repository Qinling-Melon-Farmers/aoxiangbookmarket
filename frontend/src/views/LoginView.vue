<script setup lang="ts">
/** 登录：学号或校园邮箱 + 密码；支持 redirect 回跳。 */
import { reactive, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage, type FormInstance, type FormRules } from 'element-plus'

import { errMsg } from '@/api/client'
import { authApi } from '@/api/auth'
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
    auth.applySession(await authApi.login(form.account.trim(), form.password))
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
  <el-card class="auth-card">
    <template #header><b>登录翱翔书库</b></template>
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
      还没有账号？<router-link to="/register" class="link">用校园邮箱注册</router-link>
    </div>
  </el-card>
</template>

<style scoped>
.auth-card {
  max-width: 400px;
  margin: 40px auto;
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
  color: #409eff;
}
</style>
