<script setup lang="ts">
import { onMounted, onUnmounted, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import { CaretBottom } from '@element-plus/icons-vue'

import { useAuthStore } from '@/stores/auth'
import { useMessageStore } from '@/stores/messages'

const router = useRouter()
const route = useRoute()
const auth = useAuthStore()
const msgStore = useMessageStore()

// 未读角标：定时 60s + 每次路由切换刷新
let unreadTimer: number | undefined

onMounted(async () => {
  await auth.bootstrap()
  void msgStore.refreshUnread()
  unreadTimer = window.setInterval(() => {
    void msgStore.refreshUnread()
  }, 60_000)
})

onUnmounted(() => {
  if (unreadTimer) window.clearInterval(unreadTimer)
})

watch(
  () => route.fullPath,
  () => {
    if (auth.isLoggedIn) void msgStore.refreshUnread()
  },
)

async function handleCommand(command: string) {
  if (command === 'profile') {
    await router.push('/profile')
  } else if (command === 'logout') {
    await auth.logout()
    msgStore.unread = 0
    ElMessage.success('已退出登录')
    await router.push('/')
  }
}
</script>

<template>
  <el-container class="layout">
    <el-header class="site-header">
      <div class="header-inner">
        <router-link to="/" class="logo">📚 翱翔书库</router-link>
        <nav class="nav">
          <router-link to="/" class="nav-link">首页</router-link>
          <router-link v-if="auth.isLoggedIn" to="/mine" class="nav-link">我的发布</router-link>
          <router-link v-if="auth.isLoggedIn" to="/messages" class="nav-link">
            <el-badge :value="msgStore.unread" :hidden="msgStore.unread === 0" :max="99">
              留言
            </el-badge>
          </router-link>
        </nav>
        <div class="actions">
          <el-button type="primary" @click="router.push('/publish')">发布教材</el-button>
          <template v-if="auth.isLoggedIn">
            <el-dropdown @command="handleCommand">
              <span class="user-name">
                {{ auth.user?.real_name }}
                <el-icon><CaretBottom /></el-icon>
              </span>
              <template #dropdown>
                <el-dropdown-menu>
                  <el-dropdown-item command="profile">个人资料</el-dropdown-item>
                  <el-dropdown-item command="logout" divided>退出登录</el-dropdown-item>
                </el-dropdown-menu>
              </template>
            </el-dropdown>
          </template>
          <template v-else>
            <el-button @click="router.push('/login')">登录</el-button>
            <el-button @click="router.push('/register')">注册</el-button>
          </template>
        </div>
      </div>
    </el-header>

    <el-main class="site-main">
      <div class="page-container">
        <router-view />
      </div>
    </el-main>

    <el-footer class="site-footer">
      翱翔书库 · 西北工业大学学生二手教材交易平台（信息撮合，线下面交）
    </el-footer>
  </el-container>
</template>

<style scoped>
.layout {
  min-height: 100vh;
}

.site-header {
  position: sticky;
  top: 0;
  z-index: 100;
  height: 60px;
  padding: 0;
  background: #fff;
  box-shadow: 0 1px 4px rgba(0, 21, 41, 0.08);
}

.header-inner {
  max-width: 1100px;
  height: 60px;
  margin: 0 auto;
  display: flex;
  align-items: center;
  gap: 28px;
  padding: 0 16px;
}

.logo {
  font-size: 20px;
  font-weight: 700;
  color: #2f54eb;
  white-space: nowrap;
}

.nav {
  display: flex;
  gap: 24px;
  flex: 1;
}

.nav-link {
  color: #303133;
  font-size: 15px;
}

.nav-link.router-link-active {
  color: #409eff;
  font-weight: 600;
}

.actions {
  display: flex;
  align-items: center;
  gap: 8px;
}

.user-name {
  cursor: pointer;
  color: #303133;
  outline: none;
  display: inline-flex;
  align-items: center;
  gap: 4px;
  white-space: nowrap;
}

.site-main {
  padding: 0;
}

.site-footer {
  height: 52px;
  display: flex;
  align-items: center;
  justify-content: center;
  color: #909399;
  font-size: 12px;
}
</style>
