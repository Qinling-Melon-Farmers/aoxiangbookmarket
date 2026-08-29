/** 业务令牌与待验证会话分开保存，二者不会互相取得权限。 */
import type { User } from '@/types/api'
const ACCESS_KEY = 'aoxiang.access_token'
const REFRESH_KEY = 'aoxiang.refresh_token'
const VERIFICATION_KEY = 'aoxiang.verification_token'
const VERIFICATION_USER_KEY = 'aoxiang.verification_user'
export function getAccessToken(): string | null { return localStorage.getItem(ACCESS_KEY) }
export function getRefreshToken(): string | null { return localStorage.getItem(REFRESH_KEY) }
export function getVerificationToken(): string | null { return localStorage.getItem(VERIFICATION_KEY) }
export function getVerificationUser(): User | null {
  const raw = localStorage.getItem(VERIFICATION_USER_KEY)
  if (!raw) return null
  try { return JSON.parse(raw) as User } catch { clearVerificationSession(); return null }
}
export function setTokens(access: string, refresh: string): void {
  clearVerificationSession(); localStorage.setItem(ACCESS_KEY, access); localStorage.setItem(REFRESH_KEY, refresh)
}
export function setVerificationSession(token: string, user: User): void {
  clearTokens(); localStorage.setItem(VERIFICATION_KEY, token); localStorage.setItem(VERIFICATION_USER_KEY, JSON.stringify(user))
}
export function clearTokens(): void { localStorage.removeItem(ACCESS_KEY); localStorage.removeItem(REFRESH_KEY) }
export function clearVerificationSession(): void { localStorage.removeItem(VERIFICATION_KEY); localStorage.removeItem(VERIFICATION_USER_KEY) }
export function clearSession(): void { clearTokens(); clearVerificationSession() }
