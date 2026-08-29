import { beforeEach, describe, expect, it, vi } from 'vitest'

const httpMock = vi.hoisted(() => ({ get: vi.fn(), post: vi.fn() }))

vi.mock('./client', () => ({ http: httpMock }))

import { verificationApi } from './verification'
import type { VerificationRequest } from '@/types/api'

const request: VerificationRequest = {
  id: 3,
  method: 'campus_card',
  status: '待审核',
  review_reason: null,
  reviewed_at: null,
  expires_at: '2026-09-28T00:00:00Z',
  created_at: '2026-08-29T00:00:00Z',
  material_count: 1,
}

describe('一卡通审核接口契约', () => {
  beforeEach(() => {
    httpMock.get.mockReset()
    httpMock.post.mockReset()
  })

  it('提交材料与查询本人状态使用批准路径', async () => {
    httpMock.post.mockResolvedValueOnce({ data: request })
    const file = new File(['image'], 'card.png', { type: 'image/png' })
    await verificationApi.submit([file])
    const [path, body] = httpMock.post.mock.calls[0] as [string, FormData]
    expect(path).toBe('/verifications/student-card')
    expect(body.getAll('files')).toEqual([file])

    httpMock.get.mockResolvedValueOnce({ data: request })
    await verificationApi.mine()
    expect(httpMock.get).toHaveBeenLastCalledWith('/verifications/me')
  })

  it('管理员列表直接提供材料元数据，不调用不存在的详情接口', async () => {
    const page = { items: [], total: 0, limit: 20, offset: 0 }
    httpMock.get.mockResolvedValueOnce({ data: page })
    expect(await verificationApi.list('待审核', 20, 40)).toEqual(page)
    expect(httpMock.get).toHaveBeenCalledWith('/admin/verifications', {
      params: { status: '待审核', limit: 20, offset: 40 },
    })
    expect('detail' in verificationApi).toBe(false)
  })

  it('材料读取与审核决定使用同一管理员资源路径', async () => {
    const blob = new Blob(['image'], { type: 'image/webp' })
    httpMock.get.mockResolvedValueOnce({ data: blob })
    await verificationApi.material(7, 11)
    expect(httpMock.get).toHaveBeenCalledWith('/admin/verifications/7/materials/11', {
      responseType: 'blob',
    })

    httpMock.post.mockResolvedValueOnce({ data: request })
    await verificationApi.decide(7, '拒绝', '  图片不清晰  ')
    expect(httpMock.post).toHaveBeenCalledWith('/admin/verifications/7/decision', {
      decision: '拒绝',
      reason: '图片不清晰',
    })
  })
})
