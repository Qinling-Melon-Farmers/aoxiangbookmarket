<script setup lang="ts">
import { onMounted, onUnmounted, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import { CaretBottom } from '@element-plus/icons-vue'

import BrandLogo from '@/components/BrandLogo.vue'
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
  } else if (command === 'admin-verification') {
    await router.push('/admin/verification')
  } else if (command === 'admin-governance') {
    await router.push('/admin/governance')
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
        <router-link to="/" class="logo">
          <BrandLogo :size="30" />
          <span class="logo-text brand-serif">翱翔书库</span>
        </router-link>
        <nav class="nav">
          <router-link to="/" class="nav-link">首页</router-link>
          <router-link v-if="auth.isActive" to="/mine" class="nav-link">我的发布</router-link>
          <router-link v-if="auth.isActive" to="/messages" class="nav-link">
            <el-badge :value="msgStore.unread" :hidden="msgStore.unread === 0" :max="99">
              留言
            </el-badge>
          </router-link>
        </nav>
        <div class="actions">
          <el-button v-if="!auth.isPending" type="primary" @click="router.push('/publish')">发布教材</el-button>
          <template v-if="auth.isLoggedIn">
            <el-dropdown @command="handleCommand">
              <span class="user-name">
                {{ auth.user?.nickname }}
                <el-icon><CaretBottom /></el-icon>
              </span>
              <template #dropdown>
                <el-dropdown-menu>
                  <el-dropdown-item command="profile">个人资料</el-dropdown-item>
                  <el-dropdown-item v-if="auth.isAdmin" command="admin-verification">一卡通审核</el-dropdown-item>
                  <el-dropdown-item v-if="auth.isAdmin" command="admin-governance">内容治理</el-dropdown-item>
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
      <div class="footer-inner">
        <span class="footer-brand brand-serif">翱翔书库</span>
        <span>西北工业大学学生二手教材平台 · 长安校区 / 友谊校区</span>
        <!-- 备案通过后在此处挂 ICP 备案号并链接至 https://beian.miit.gov.cn -->
      </div>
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
  display: inline-flex;
  align-items: center;
  gap: 8px;
  color: var(--ax-blue);
}

.logo-text {
  font-size: 22px;
  letter-spacing: 3px;
  color: var(--ax-navy);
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
  color: var(--el-color-primary);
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
  height: auto;
  padding: 16px 16px;
  background: var(--ax-navy);
  color: rgba(255, 255, 255, 0.85);
  font-size: 13px;
}

.footer-inner {
  max-width: 1100px;
  margin: 0 auto;
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 14px;
  flex-wrap: wrap;
}

.footer-brand {
  font-size: 18px;
  letter-spacing: 2px;
  color: #fff;
}
</style>
