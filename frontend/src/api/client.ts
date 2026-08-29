/** axios 实例：统一注入 Bearer、401 自动续期重放、错误信封转 ApiError。 */

import axios, { AxiosError, type InternalAxiosRequestConfig } from 'axios'

import { clearTokens, getAccessToken, getRefreshToken, getVerificationToken, setTokens } from './token'

/** 统一业务错误：后端错误信封 {"error": {"code", "message"}} 或网络异常。 */
export class ApiError extends Error {
  readonly code: string
  readonly status: number

  constructor(code: string, message: string, status: number) {
    super(message)
    this.name = 'ApiError'
    this.code = code
    this.status = status
  }
}

/** 视图层展示错误信息用：ApiError 取后端 message，其余归为网络异常。 */
export function errMsg(e: unknown): string {
  if (e instanceof ApiError) return e.message
  return '网络异常，请稍后重试'
}

type RetriableConfig = InternalAxiosRequestConfig & { _retried?: boolean }

export const http = axios.create({ baseURL: '/api/v1', timeout: 15000 })

http.interceptors.request.use((config) => {
  const token = getAccessToken() ?? getVerificationToken()
  if (token) config.headers.Authorization = `Bearer ${token}`
  return config
})

type AuthLostHandler = () => void
let authLostHandler: AuthLostHandler | null = null

/** 登录态彻底失效（refresh 也失败）时回调；由 auth store 注册以清理界面状态。 */
export function onAuthLost(handler: AuthLostHandler): void {
  authLostHandler = handler
}

// 并发 401 时只发起一次刷新，其余请求等同一个 Promise
let refreshing: Promise<string | null> | null = null

async function refreshAccessToken(): Promise<string | null> {
  const refreshToken = getRefreshToken()
  if (!refreshToken) return null
  try {
    // 用独立 axios 实例，避免再次进入本文件的拦截器
    const { data } = await axios.post('/api/v1/auth/refresh', { refresh_token: refreshToken })
    setTokens(data.access_token, data.refresh_token)
    return data.access_token as string
  } catch {
    clearTokens()
    return null
  }
}

http.interceptors.response.use(
  (response) => response,
  async (error: AxiosError) => {
    const config = error.config as RetriableConfig | undefined
    const status = error.response?.status

    if (status === 401) {
      // 401 且非认证接口本身：用 refresh_token 续期后重放一次
      if (config && !config._retried && !config.url?.startsWith('/auth/')) {
        config._retried = true
        refreshing = refreshing ?? refreshAccessToken().finally(() => (refreshing = null))
        const token = await refreshing
        if (token) {
          config.headers.Authorization = `Bearer ${token}`
          return http.request(config)
        }
      }
      authLostHandler?.()
    }

    const payload = error.response?.data as
      | { error?: { code?: string; message?: string } }
      | undefined
    const code = payload?.error?.code ?? `http_${status ?? 0}`
    const message = payload?.error?.message ?? '网络异常，请稍后重试'
    return Promise.reject(new ApiError(code, message, status ?? 0))
  },
)
