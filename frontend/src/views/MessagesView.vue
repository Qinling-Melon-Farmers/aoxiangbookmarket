<script setup lang="ts">
/** 留言板：左侧会话列表（含未读数），右侧会话详情 + 发送，15s 轮询刷新。 */
import { nextTick, onMounted, onUnmounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'

import { errMsg } from '@/api/client'
import { listingsApi } from '@/api/listings'
import { messagesApi } from '@/api/messages'
import { useAuthStore } from '@/stores/auth'
import { useMessageStore } from '@/stores/messages'
import { formatChatTime } from '@/utils/format'
import type { Conversation, Listing, Thread } from '@/types/api'

const route = useRoute()
const router = useRouter()
const auth = useAuthStore()
const msgStore = useMessageStore()

const conversations = ref<Conversation[]>([])
const convLoading = ref(true)
const activeKey = ref('') // `${listing_id}:${peer_id}`
const thread = ref<Thread | null>(null)
const threadListing = ref<Listing | null>(null)
const draft = ref('')
const sending = ref(false)
const scrollRef = ref<HTMLDivElement | null>(null)

let pollTimer: number | undefined

function parseActive(): { listingId: number; peerId: number } | null {
  const [lid, pid] = activeKey.value.split(':')
  if (!lid || !pid) return null
  return { listingId: Number(lid), peerId: Number(pid) }
}

async function loadConversations(): Promise<void> {
  try {
    conversations.value = (await messagesApi.conversations(50)).items
  } catch (e) {
    ElMessage.error(errMsg(e))
  } finally {
    convLoading.value = false
  }
}

async function loadThread(options: { silent?: boolean; forceScroll?: boolean } = {}): Promise<void> {
  const ids = parseActive()
  if (!ids) return
  try {
    thread.value = await messagesApi.thread(ids.listingId, ids.peerId)
    await nextTick()
    scrollToBottom(options.forceScroll ?? false)
    // 打开会话即读：同步头部未读角标
    void msgStore.refreshUnread()
  } catch (e) {
    if (!options.silent) ElMessage.error(errMsg(e))
  }
}

async function openConversation(listingId: number, peerId: number, syncUrl = true): Promise<void> {
  activeKey.value = `${listingId}:${peerId}`
  threadListing.value = null
  // 商品信息只取一次（详情接口会计浏览量，不放进轮询）
  listingsApi
    .detail(listingId)
    .then((l) => (threadListing.value = l))
    .catch(() => null)
  if (syncUrl) {
    await router.replace({
      query: { listing_id: String(listingId), peer_id: String(peerId) },
    })
  }
  await loadThread({ forceScroll: true })
}

async function send(): Promise<void> {
  const ids = parseActive()
  const content = draft.value.trim()
  if (!ids || !content) return
  sending.value = true
  try {
    await messagesApi.send(ids.listingId, content, ids.peerId)
    draft.value = ''
    await loadThread({ forceScroll: true })
    await loadConversations()
  } catch (e) {
    ElMessage.error(errMsg(e))
  } finally {
    sending.value = false
  }
}

function scrollToBottom(force: boolean): void {
  const el = scrollRef.value
  if (!el) return
  const nearBottom = el.scrollHeight - el.scrollTop - el.clientHeight < 120
  if (force || nearBottom) el.scrollTop = el.scrollHeight
}

onMounted(async () => {
  await loadConversations()
  const q = route.query
  if (q.listing_id && q.peer_id) {
    await openConversation(Number(q.listing_id), Number(q.peer_id), false)
  } else if (conversations.value.length > 0) {
    const first = conversations.value[0]
    await openConversation(first.listing_id, first.peer.id, false)
  }
  pollTimer = window.setInterval(() => {
    if (activeKey.value) void loadThread({ silent: true })
  }, 15_000)
})

onUnmounted(() => {
  if (pollTimer) window.clearInterval(pollTimer)
})
</script>

<template>
  <div class="messages-layout">
    <!-- 左：会话列表 -->
    <div class="conv-panel">
      <div class="panel-title">我的会话</div>
      <div v-loading="convLoading" class="conv-list">
        <div
          v-for="c in conversations"
          :key="`${c.listing_id}:${c.peer.id}`"
          class="conv-item"
          :class="{ active: activeKey === `${c.listing_id}:${c.peer.id}` }"
          @click="openConversation(c.listing_id, c.peer.id)"
        >
          <div class="conv-top">
            <span class="peer">{{ c.peer.real_name }}</span>
            <span class="time">{{ formatChatTime(c.last_time) }}</span>
          </div>
          <div class="conv-book">{{ c.listing_title ?? `商品 #${c.listing_id}` }}</div>
          <div class="conv-bottom">
            <span class="last">{{ c.last_message }}</span>
            <el-badge v-if="c.unread > 0" :value="c.unread" :max="99" />
          </div>
        </div>
        <el-empty v-if="!convLoading && conversations.length === 0" description="暂无会话" :image-size="80" />
      </div>
    </div>

    <!-- 右：会话详情 -->
    <div class="thread-panel">
      <template v-if="thread">
        <div class="thread-head">
          <div>
            <b>与 {{ thread.peer.real_name }} 的会话</b>
            <div class="thread-book">
              关于：
              <router-link v-if="threadListing" :to="`/listings/${thread.listing_id}`" class="book-link">
                《{{ threadListing.textbook.title }}》
              </router-link>
              <span v-else>商品 #{{ thread.listing_id }}</span>
            </div>
          </div>
          <el-button
            v-if="threadListing"
            size="small"
            @click="router.push(`/listings/${thread.listing_id}`)"
          >
            查看商品
          </el-button>
        </div>

        <div ref="scrollRef" class="thread-body">
          <div
            v-for="m in thread.messages"
            :key="m.id"
            class="bubble-row"
            :class="{ mine: m.from_user_id === auth.user?.id }"
          >
            <div class="bubble">
              <div class="content">{{ m.content }}</div>
              <div class="time">{{ formatChatTime(m.created_at) }}</div>
            </div>
          </div>
          <el-empty
            v-if="thread.messages.length === 0"
            description="还没有消息，打个招呼吧"
            :image-size="80"
          />
        </div>

        <div class="thread-input">
          <el-input
            v-model="draft"
            type="textarea"
            :rows="3"
            maxlength="500"
            show-word-limit
            placeholder="输入留言内容…（Ctrl+Enter 发送）"
            @keydown.ctrl.enter="send"
          />
          <div class="input-actions">
            <el-button type="primary" :loading="sending" :disabled="!draft.trim()" @click="send">
              发送
            </el-button>
          </div>
        </div>
      </template>

      <el-empty v-else description="选择左侧会话开始沟通" :image-size="100" />
    </div>
  </div>
</template>

<style scoped>
.messages-layout {
  display: grid;
  grid-template-columns: 300px 1fr;
  gap: 16px;
  min-height: 560px;
}

@media (max-width: 760px) {
  .messages-layout {
    grid-template-columns: 1fr;
  }
}

.conv-panel,
.thread-panel {
  background: #fff;
  border-radius: 8px;
  border: 1px solid #ebeef5;
  display: flex;
  flex-direction: column;
  overflow: hidden;
}

.panel-title {
  padding: 14px 16px;
  font-weight: 600;
  border-bottom: 1px solid #ebeef5;
}

.conv-list {
  flex: 1;
  overflow-y: auto;
  max-height: 560px;
}

.conv-item {
  padding: 12px 16px;
  cursor: pointer;
  border-bottom: 1px solid #f2f4f7;
}

.conv-item:hover {
  background: #f5f7fa;
}

.conv-item.active {
  background: #ecf5ff;
}

.conv-top {
  display: flex;
  justify-content: space-between;
  align-items: center;
}

.peer {
  font-weight: 600;
}

.time {
  font-size: 12px;
  color: #c0c4cc;
}

.conv-book {
  font-size: 12px;
  color: #909399;
  margin: 2px 0 4px;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.conv-bottom {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 8px;
}

.last {
  font-size: 13px;
  color: #909399;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.thread-head {
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding: 12px 16px;
  border-bottom: 1px solid #ebeef5;
}

.thread-book {
  font-size: 13px;
  color: #909399;
  margin-top: 4px;
}

.book-link {
  color: #409eff;
}

.thread-body {
  flex: 1;
  overflow-y: auto;
  padding: 16px;
  max-height: 400px;
  min-height: 300px;
  display: flex;
  flex-direction: column;
}

.bubble-row {
  display: flex;
  margin-bottom: 12px;
}

.bubble-row.mine {
  justify-content: flex-end;
}

.bubble {
  max-width: 70%;
  background: #f4f4f5;
  border-radius: 8px;
  padding: 8px 12px;
}

.bubble-row.mine .bubble {
  background: #d9ecff;
}

.content {
  font-size: 14px;
  line-height: 1.6;
  white-space: pre-wrap;
  word-break: break-word;
}

.time {
  font-size: 11px;
  color: #a8abb2;
  margin-top: 4px;
  text-align: right;
}

.thread-input {
  border-top: 1px solid #ebeef5;
  padding: 12px 16px;
}

.input-actions {
  display: flex;
  justify-content: flex-end;
  margin-top: 8px;
}
</style>
