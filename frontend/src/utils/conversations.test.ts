import { describe, expect, it } from 'vitest'

import {
  conversationKey,
  mergeConversations,
  mergeMessages,
  resolveConversationTarget,
} from './conversations'
import type { Conversation, Message } from '@/types/api'

const conversations: Conversation[] = [
  {
    listing_id: 3,
    listing_title: '教材甲',
    peer: { id: 7, nickname: '甲', grade: 2023, contact: null, college: null },
    last_message: '你好',
    last_time: '2026-08-29T00:00:00Z',
    unread: 0,
  },
  {
    listing_id: 4,
    listing_title: '教材乙',
    peer: { id: 8, nickname: '乙', grade: 2022, contact: null, college: null },
    last_message: '还在吗',
    last_time: '2026-08-28T00:00:00Z',
    unread: 1,
  },
]

describe('会话深链选择', () => {
  it('仅匹配会话列表中 listing 与 peer 均一致的条目', () => {
    expect(resolveConversationTarget(conversations, 4, 8)).toBe(conversations[1])
    expect(conversationKey(4, 8)).toBe('4:8')
  })

  it('任意 peer 或非法参数不会构造越权会话', () => {
    expect(resolveConversationTarget(conversations, 4, 999)).toBe(conversations[0])
    expect(resolveConversationTarget(conversations, Number.NaN, 8)).toBe(conversations[0])
  })
})

describe('会话与消息分页合并', () => {
  it('轮询的新摘要优先，同时保留已经加载的后续会话页', () => {
    const refreshed = { ...conversations[1], last_message: '最新回复', unread: 2 }
    const merged = mergeConversations([refreshed], conversations)

    expect(merged).toHaveLength(2)
    expect(merged[0].last_message).toBe('最新回复')
    expect(merged[1]).toBe(conversations[0])
  })

  it('更早消息页与最新页合并后不截断且按时间正序去重', () => {
    const message = (id: number): Message => ({
      id,
      listing_id: 3,
      from_user_id: id % 2 ? 7 : 8,
      to_user_id: id % 2 ? 8 : 7,
      content: String(id),
      is_read: true,
      created_at: `2026-08-29T00:${String(id).padStart(2, '0')}:00Z`,
    })
    const merged = mergeMessages([message(1), message(2)], [message(2), message(3)])

    expect(merged.map((item) => item.id)).toEqual([1, 2, 3])
  })
})
