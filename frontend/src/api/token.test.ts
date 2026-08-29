import { beforeEach, describe, expect, it } from 'vitest'
import { clearSession, getAccessToken, getVerificationToken, getVerificationUser, setTokens, setVerificationSession } from './token'
import type { User } from '@/types/api'

const pendingUser: User = {
  id: 1, student_id: '2023000000', nickname: '用户12345678', student_type: '本科', grade: 2023,
  campus_email: null, verification_method: 'campus_card', contact: null, role: 'student', status: '待验证',
  created_at: '2026-08-29T00:00:00+08:00', college: null,
}

describe('受限认证会话', () => {
  beforeEach(clearSession)
  it('不会与业务令牌共存', () => {
    setTokens('access', 'refresh')
    setVerificationSession('verification', pendingUser)
    expect(getAccessToken()).toBeNull()
    expect(getVerificationToken()).toBe('verification')
    expect(getVerificationUser()?.status).toBe('待验证')
  })
  it('写入业务令牌时清除待验证会话', () => {
    setVerificationSession('verification', pendingUser)
    setTokens('access', 'refresh')
    expect(getVerificationToken()).toBeNull()
    expect(getAccessToken()).toBe('access')
  })
})
