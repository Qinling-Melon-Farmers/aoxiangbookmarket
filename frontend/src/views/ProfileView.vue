<script setup lang="ts">
/** 个人资料：展示注册信息 + 修改联系方式（微信/QQ，仅交易对象可见）。 */
import { ref } from 'vue'
import { ElMessage } from 'element-plus'

import { errMsg } from '@/api/client'
import { authApi } from '@/api/auth'
import { useAuthStore } from '@/stores/auth'
import { formatDateTime } from '@/utils/format'

const auth = useAuthStore()
const nickname = ref(auth.user?.nickname ?? '')
const contact = ref(auth.user?.contact ?? '')
const saving = ref(false)

const STATUS_TAG: Record<string, 'success' | 'warning' | 'danger'> = {
  正常: 'success',
  待验证: 'warning',
  封禁: 'danger',
}

async function saveProfile(): Promise<void> {
  saving.value = true
  try {
    if (!nickname.value.trim()) {
      ElMessage.warning('公开昵称不能为空')
      return
    }
    const user = await authApi.updateMe({ nickname: nickname.value.trim(), contact: contact.value.trim() || null })
    auth.user = user
    ElMessage.success('已保存')
  } catch (e) {
    ElMessage.error(errMsg(e))
  } finally {
    saving.value = false
  }
}
</script>

<template>
  <el-card class="profile-card" v-if="auth.user">
    <template #header><b>个人资料</b></template>
    <el-descriptions :column="1" border>
      <el-descriptions-item label="学号">{{ auth.user.student_id }}</el-descriptions-item>
      <el-descriptions-item label="公开昵称">{{ auth.user.nickname }}</el-descriptions-item>
      <el-descriptions-item label="学院">{{ auth.user.college?.name ?? '未填' }}</el-descriptions-item>
      <el-descriptions-item label="年级">{{ auth.user.grade }} 级（入学年份）</el-descriptions-item>
      <el-descriptions-item label="校园邮箱">{{ auth.user.campus_email ?? '该认证路径不需要校园邮箱' }}</el-descriptions-item>
      <el-descriptions-item label="身份">
        {{ auth.user.student_type }} · {{ auth.user.role === 'admin' ? '管理员' : '学生' }}
      </el-descriptions-item>
      <el-descriptions-item label="账号状态">
        <el-tag :type="STATUS_TAG[auth.user.status] ?? 'info'">{{ auth.user.status }}</el-tag>
        <span class="status-tip">
          {{ auth.user.status === '正常' ? '可发布商品、参与留言' : '完成校园成员认证后可进入业务区' }}
        </span>
      </el-descriptions-item>
      <el-descriptions-item label="注册时间">{{ formatDateTime(auth.user.created_at) }}</el-descriptions-item>
    </el-descriptions>

    <div class="contact-edit">
      <div class="label">公开昵称</div>
      <el-input v-model="nickname" maxlength="64" />
      <div class="label">联系方式（微信/QQ，仅交易对象可见）</div>
      <div class="row">
        <el-input v-model="contact" maxlength="255" placeholder="如 vx：xxxx" />
        <el-button type="primary" :loading="saving" @click="saveProfile">保存</el-button>
      </div>
    </div>
  </el-card>
</template>

<style scoped>
.profile-card {
  max-width: 640px;
  margin: 0 auto;
}

.status-tip {
  margin-left: 10px;
  color: #909399;
  font-size: 13px;
}

.contact-edit {
  margin-top: 20px;
}

.contact-edit .label {
  font-size: 14px;
  margin-bottom: 8px;
  color: #606266;
}

.row {
  display: flex;
  gap: 10px;
}
</style>
