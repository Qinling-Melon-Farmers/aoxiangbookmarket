/** 一卡通认证申请与管理员审核。图片只按需读取，不持久化。 */
import { http } from './client'
import type { Page, VerificationRequest, VerificationRequestAdmin, VerificationStatus } from '@/types/api'

export const verificationApi = {
  async submit(files: File[]): Promise<VerificationRequest> {
    const form = new FormData()
    files.forEach((file) => form.append('files', file))
    return (await http.post<VerificationRequest>('/verifications/student-card', form)).data
  },
  async mine(): Promise<VerificationRequest> {
    return (await http.get<VerificationRequest>('/verifications/me')).data
  },
  async list(status?: VerificationStatus, limit = 20, offset = 0): Promise<Page<VerificationRequestAdmin>> {
    return (await http.get<Page<VerificationRequestAdmin>>('/admin/verifications', { params: { status: status || undefined, limit, offset } })).data
  },
  async material(requestId: number, materialId: number): Promise<Blob> {
    return (await http.get<Blob>(`/admin/verifications/${requestId}/materials/${materialId}`, { responseType: 'blob' })).data
  },
  async decide(id: number, decision: '通过' | '拒绝', reason?: string): Promise<VerificationRequestAdmin> {
    return (await http.post<VerificationRequestAdmin>(`/admin/verifications/${id}/decision`, { decision, reason: reason?.trim() || null })).data
  },
}
