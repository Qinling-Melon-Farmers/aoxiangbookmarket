import { beforeEach, describe, expect, it, vi } from 'vitest'

const httpMock = vi.hoisted(() => ({ get: vi.fn(), post: vi.fn() }))

vi.mock('./client', () => ({ http: httpMock }))

import { messagesApi } from './messages'
import type { Message, Page } from '@/types/api'

const latestPage: Page<Message> = {
  items: [
    {
      id: 51,
      listing_id: 8,
      from_user_id: 2,
      to_user_id: 1,
      content: '最新消息',
      is_read: false,
      created_at: '2026-08-29T08:00:00Z',
    },
  ],
  total: 51,
  limit: 50,
  offset: 0,
}

describe('消息分页契约', () => {
  beforeEach(() => {
    httpMock.get.mockReset()
    httpMock.post.mockReset()
  })

  it('线程直接返回 Page<Message>，offset=0 请求最新一页', async () => {
    httpMock.get.mockResolvedValueOnce({ data: latestPage })
    expect(await messagesApi.thread(8, 2)).toEqual(latestPage)
    expect(httpMock.get).toHaveBeenCalledWith('/messages/thread', {
      params: { listing_id: 8, peer_id: 2, limit: 50, offset: 0 },
    })
  })

  it('线程允许显式请求更早分页', async () => {
    const olderPage = { ...latestPage, offset: 50 }
    httpMock.get.mockResolvedValueOnce({ data: olderPage })
    expect(await messagesApi.thread(8, 2, 50, 50)).toEqual(olderPage)
    expect(httpMock.get).toHaveBeenCalledWith('/messages/thread', {
      params: { listing_id: 8, peer_id: 2, limit: 50, offset: 50 },
    })
  })
})
