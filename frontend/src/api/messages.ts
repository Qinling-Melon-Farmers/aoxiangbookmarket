/** 站内留言接口：发送 / 会话列表 / 会话详情。 */

import { http } from './client'
import type { Conversation, Message, Page, Thread } from '@/types/api'

export const messagesApi = {
  /**
   * 发送留言。to_user_id 统一传会话对方的 id：
   * 买家发起时后端校验（对方必须是卖家）后忽略，卖家回复时必须指定买家。
   */
  async send(listingId: number, content: string, toUserId?: number): Promise<Message> {
    return (
      await http.post<Message>('/messages', {
        listing_id: listingId,
        content,
        to_user_id: toUserId ?? null,
      })
    ).data
  },
  async conversations(limit = 50, offset = 0): Promise<Page<Conversation>> {
    return (
      await http.get<Page<Conversation>>('/messages/conversations', {
        params: { limit, offset },
      })
    ).data
  },
  async thread(listingId: number, peerId: number): Promise<Thread> {
    return (
      await http.get<Thread>('/messages/thread', {
        params: { listing_id: listingId, peer_id: peerId },
      })
    ).data
  },
}
