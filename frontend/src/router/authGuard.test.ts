import { describe, expect, it } from 'vitest'

import { pendingAccountRedirect } from './authGuard'

describe('待验证路由限制', () => {
  it('待验证账号访问业务区时回到认证页', () => {
    expect(pendingAccountRedirect(true, 'publish')).toEqual({ name: 'verification' })
  })

  it('认证页、本人资料页和登录页不会形成重定向循环', () => {
    expect(pendingAccountRedirect(true, 'verification')).toBeNull()
    expect(pendingAccountRedirect(true, 'profile')).toBeNull()
    expect(pendingAccountRedirect(true, 'login')).toBeNull()
    expect(pendingAccountRedirect(false, 'publish')).toBeNull()
  })
})
