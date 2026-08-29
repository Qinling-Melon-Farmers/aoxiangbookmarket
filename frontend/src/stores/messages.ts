/** 头部留言未读角标：会话未读总数。 */

import { ref } from 'vue'
import { defineStore } from 'pinia'

import { messagesApi } from '@/api/messages'
import { getAccessToken } from '@/api/token'

export const useMessageStore = defineStore('messages', () => {
  const unread = ref(0)
  // 路由切换/会话打开会并发触发刷新，只采纳最后一次的结果，避免旧响应晚到把角标改回去
  let seq = 0

  async function refreshUnread(): Promise<void> {
    const my = ++seq
    if (!getAccessToken()) {
      unread.value = 0
      return
    }
    try {
      const total = await messagesApi.unreadCount()
      if (my !== seq) return
      unread.value = total
    } catch {
      // 角标刷新失败不打扰用户（拉取会话的页面会正常报错）
    }
  }

  return { unread, refreshUnread }
})
