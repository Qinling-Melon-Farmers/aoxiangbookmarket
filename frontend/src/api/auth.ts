/** 认证接口：邮箱或一卡通双路径、受限待验证会话与个人资料。 */
import { http } from './client'
import type { BusinessSession, LoginOut, RegisterOut, SendCodeOut, User, VerificationMethod } from '@/types/api'
export interface RegisterPayload {
  student_id: string; nickname?: string | null; student_type: '本科'; grade: number
  college_id: number; campus_email?: string | null; password: string; contact?: string | null
  verification_method: VerificationMethod
}
export const authApi = {
  async register(data: RegisterPayload): Promise<RegisterOut> { return (await http.post<RegisterOut>('/auth/register', data)).data },
  async sendCode(campusEmail: string): Promise<SendCodeOut> { return (await http.post<SendCodeOut>('/auth/send-code', { campus_email: campusEmail })).data },
  async verifyEmail(campusEmail: string, code: string): Promise<BusinessSession> { return (await http.post<BusinessSession>('/auth/verify-email', { campus_email: campusEmail, code })).data },
  async login(account: string, password: string): Promise<LoginOut> { return (await http.post<LoginOut>('/auth/login', { account, password })).data },
  async me(): Promise<User> { return (await http.get<User>('/auth/me')).data },
  async updateMe(data: { nickname?: string; contact?: string | null }): Promise<User> { return (await http.patch<User>('/auth/me', data)).data },
}
