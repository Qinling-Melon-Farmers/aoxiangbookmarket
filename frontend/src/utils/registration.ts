import type { VerificationMethod } from '@/types/api'

/** 两条注册路径共用的字段与跳转决策，避免一卡通路径意外提交邮箱。 */
export function registrationCampusEmail(method: VerificationMethod, email: string): string | null {
  return method === 'email' ? email.trim() : null
}

export function registrationDestination(method: VerificationMethod): 'email' | 'verification' {
  return method === 'email' ? 'email' : 'verification'
}
