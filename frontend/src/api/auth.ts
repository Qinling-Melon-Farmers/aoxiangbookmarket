/** 认证接口：注册 / 邮箱验证码 / 登录 / 令牌 / 个人信息。 */

import { http } from './client'
import type { RegisterOut, SendCodeOut, TokenOut, User } from '@/types/api'

export interface RegisterPayload {
  student_id: string
  real_name: string
  student_type: '本科'
  grade: number
  college_id: number
  email: string
  password: string
  contact?: string | null
}

export const authApi = {
  async register(data: RegisterPayload): Promise<RegisterOut> {
    return (await http.post<RegisterOut>('/auth/register', data)).data
  },
  async sendCode(email: string): Promise<SendCodeOut> {
    return (await http.post<SendCodeOut>('/auth/send-code', { email })).data
  },
  async verifyEmail(email: string, code: string): Promise<TokenOut> {
    return (await http.post<TokenOut>('/auth/verify-email', { email, code })).data
  },
  async login(account: string, password: string): Promise<TokenOut> {
    return (await http.post<TokenOut>('/auth/login', { account, password })).data
  },
  async me(): Promise<User> {
    return (await http.get<User>('/auth/me')).data
  },
  async updateMe(contact: string | null): Promise<User> {
    return (await http.patch<User>('/auth/me', { contact })).data
  },
}
