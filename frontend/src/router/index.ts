import { createRouter, createWebHistory } from 'vue-router'
import { ElMessage } from 'element-plus'

import { useAuthStore } from '@/stores/auth'
import { pendingAccountRedirect } from '@/router/authGuard'

declare module 'vue-router' {
  interface RouteMeta {
    /** 需要登录（未登录跳登录页，登录后回跳） */
    requiresAuth?: boolean
    /** 需要已认证学生身份（status=正常），未认证回到首页并提示 */
    requiresActive?: boolean
    /** 仅待验证账号可进入 */
    requiresPending?: boolean
    /** 仅正常管理员可进入 */
    requiresAdmin?: boolean
  }
}

const router = createRouter({
  history: createWebHistory(),
  routes: [
    { path: '/', name: 'home', component: () => import('@/views/HomeView.vue') },
    {
      path: '/listings',
      name: 'listing-list',
      component: () => import('@/views/ListingListView.vue'),
    },
    {
      path: '/listings/:id',
      name: 'listing-detail',
      component: () => import('@/views/ListingDetailView.vue'),
    },
    {
      path: '/publish',
      name: 'publish',
      component: () => import('@/views/ListingCreateView.vue'),
      meta: { requiresAuth: true, requiresActive: true },
    },
    {
      path: '/mine',
      name: 'my-listings',
      component: () => import('@/views/MyListingsView.vue'),
      meta: { requiresAuth: true, requiresActive: true },
    },
    {
      path: '/messages',
      name: 'messages',
      component: () => import('@/views/MessagesView.vue'),
      meta: { requiresAuth: true, requiresActive: true },
    },
    {
      path: '/profile',
      name: 'profile',
      component: () => import('@/views/ProfileView.vue'),
      meta: { requiresAuth: true },
    },
    { path: '/verification', name: 'verification', component: () => import('@/views/VerificationView.vue'), meta: { requiresAuth: true, requiresPending: true } },
    { path: '/admin/verification', name: 'admin-verification', component: () => import('@/views/AdminVerificationView.vue'), meta: { requiresAuth: true, requiresActive: true, requiresAdmin: true } },
    { path: '/admin/governance', name: 'admin-governance', component: () => import('@/views/AdminGovernanceView.vue'), meta: { requiresAuth: true, requiresActive: true, requiresAdmin: true } },
    { path: '/login', name: 'login', component: () => import('@/views/LoginView.vue') },
    { path: '/register', name: 'register', component: () => import('@/views/RegisterView.vue') },
    { path: '/:pathMatch(.*)*', redirect: '/' },
  ],
  scrollBehavior: () => ({ top: 0 }),
})

router.beforeEach(async (to) => {
  const auth = useAuthStore()
  await auth.bootstrap()
  if (to.meta.requiresAuth && !auth.isLoggedIn) {
    return { name: 'login', query: { redirect: to.fullPath } }
  }
  if (to.meta.requiresPending && !auth.isPending) return { name: 'home' }
  const pendingRedirect = pendingAccountRedirect(auth.isPending, to.name)
  if (pendingRedirect) return pendingRedirect
  if (to.meta.requiresActive && auth.isLoggedIn && !auth.isActive) {
    ElMessage.warning('账号尚未完成校园成员认证，暂不能进入业务区')
    return { name: 'home' }
  }
  if (to.meta.requiresAdmin && !auth.isAdmin) {
    ElMessage.warning('需要管理员权限')
    return { name: 'home' }
  }
})

export default router
