/** 登录态与当前用户信息。 */

import { computed, ref } from 'vue'
import { defineStore } from 'pinia'

import { authApi } from '@/api/auth'
import { onAuthLost } from '@/api/client'
import {
  clearSession,
  getAccessToken,
  getVerificationToken,
  getVerificationUser,
  setTokens,
  setVerificationSession,
} from '@/api/token'
import type { LoginOut, User } from '@/types/api'

export const useAuthStore = defineStore('auth', () => {
  const user = ref<User | null>(null)
  // 缓存进行中的恢复流程：守卫与 App 同时调用时必须等到同一个结果，
  // 否则后到者拿不到 user 就把已登录用户踢去登录页（竞态 bug）
  let bootstrapPromise: Promise<void> | null = null

  const isLoggedIn = computed(() => user.value !== null)
  const isActive = computed(() => user.value?.status === '正常')
  const isPending = computed(() => user.value?.status === '待验证')
  const isAdmin = computed(() => user.value?.role === 'admin' && isActive.value)

  /** 登录 / 验证成功后写入令牌与用户信息。 */
  function applySession(session: LoginOut): void {
    if (session.session_scope === 'business') {
      setTokens(session.access_token, session.refresh_token)
    } else {
      setVerificationSession(session.verification_token, session.user)
    }
    user.value = session.user
  }

  /** 刷新页面后恢复登录态：本地有 token 时拉取一次个人信息。 */
  function bootstrap(): Promise<void> {
    if (!bootstrapPromise) {
      bootstrapPromise = (async () => {
        if (!getAccessToken()) {
          if (getVerificationToken()) user.value = getVerificationUser()
          else user.value = null
          return
        }
        try {
          user.value = await authApi.me()
        } catch {
          // access 失效时 client 会先尝试续期；走到这里说明登录态已彻底失效
          user.value = null
        }
      })()
    }
    return bootstrapPromise
  }

  async function logout(): Promise<void> {
    clearSession()
    user.value = null
    bootstrapPromise = null
  }

  onAuthLost(() => {
    clearSession()
    user.value = null
    bootstrapPromise = null
  })

  return { user, isLoggedIn, isActive, isPending, isAdmin, applySession, bootstrap, logout }
})
