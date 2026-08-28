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
      const page = await messagesApi.conversations(50)
      if (my !== seq) return
      unread.value = page.items.reduce((sum, c) => sum + c.unread, 0)
    } catch {
      // 角标刷新失败不打扰用户（拉取会话的页面会正常报错）
    }
  }

  return { unread, refreshUnread }
})
