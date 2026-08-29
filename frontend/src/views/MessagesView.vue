<script setup lang="ts">
/** 留言板：左侧会话列表（含未读数），右侧会话详情 + 发送，15s 轮询刷新。 */
import { computed, nextTick, onMounted, onUnmounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'

import { errMsg } from '@/api/client'
import { listingsApi } from '@/api/listings'
import { messagesApi } from '@/api/messages'
import { useAuthStore } from '@/stores/auth'
import { useMessageStore } from '@/stores/messages'
import { formatChatTime } from '@/utils/format'
import {
  conversationKey,
  findConversation,
  mergeConversations,
  mergeMessages,
  resolveConversationTarget,
} from '@/utils/conversations'
import { RequestGate } from '@/utils/requestGate'
import type { Conversation, Listing, Message, Page } from '@/types/api'

const route = useRoute()
const router = useRouter()
const auth = useAuthStore()
const msgStore = useMessageStore()

const conversations = ref<Conversation[]>([])
const convLoading = ref(true)
const convLoadingMore = ref(false)
const conversationTotal = ref(0)
const activeKey = ref('') // `${listing_id}:${peer_id}`
const thread = ref<Page<Message> | null>(null)
const threadLoadingOlder = ref(false)
const threadListing = ref<Listing | null>(null)
const draft = ref('')
const sending = ref(false)
const scrollRef = ref<HTMLDivElement | null>(null)

let pollTimer: number | undefined
const threadGate = new RequestGate()
const conversationGate = new RequestGate()
const listingGate = new RequestGate()
const PAGE_SIZE = 50

const activeConversation = computed(() => {
  const ids = parseActive()
  return ids ? findConversation(conversations.value, ids.listingId, ids.peerId) ?? null : null
})

function parseActive(): { listingId: number; peerId: number } | null {
  const [lid, pid] = activeKey.value.split(':')
  if (!lid || !pid) return null
  return { listingId: Number(lid), peerId: Number(pid) }
}

async function loadConversations(
  options: { append?: boolean; preserveLoaded?: boolean; silent?: boolean } = {},
): Promise<void> {
  const request = conversationGate.next()
  if (!options.silent && !options.append) convLoading.value = true
  if (options.append) convLoadingMore.value = true
  try {
    const offset = options.append ? conversations.value.length : 0
    const result = await messagesApi.conversations(PAGE_SIZE, offset)
    if (!conversationGate.isCurrent(request)) return
    if (options.append) {
      conversations.value = mergeConversations(conversations.value, result.items)
    } else if (options.preserveLoaded) {
      conversations.value = mergeConversations(result.items, conversations.value)
    } else {
      conversations.value = result.items
    }
    conversationTotal.value = result.total
  } catch (e) {
    if (!options.silent && conversationGate.isCurrent(request)) ElMessage.error(errMsg(e))
  } finally {
    if (conversationGate.isCurrent(request)) {
      convLoading.value = false
      convLoadingMore.value = false
    }
  }
}

async function loadMoreConversations(): Promise<void> {
  if (convLoadingMore.value || conversations.value.length >= conversationTotal.value) return
  await loadConversations({ append: true })
}

async function loadThread(
  options: {
    silent?: boolean
    forceScroll?: boolean
    older?: boolean
    preserveLoaded?: boolean
  } = {},
): Promise<void> {
  const ids = parseActive()
  if (!ids) return
  const key = activeKey.value
  const request = threadGate.next()
  const oldScrollHeight = options.older ? (scrollRef.value?.scrollHeight ?? 0) : 0
  const shouldStickToBottom = options.forceScroll || isNearBottom()
  try {
    // 线程 offset=0 明确表示最新一页，防止长会话停留在最早消息。
    const offset = options.older ? (thread.value?.items.length ?? 0) : 0
    const result = await messagesApi.thread(ids.listingId, ids.peerId, PAGE_SIZE, offset)
    if (!threadGate.isCurrent(request) || key !== activeKey.value) return
    const existing = thread.value?.items ?? []
    const items = options.older
      ? mergeMessages(result.items, existing)
      : options.preserveLoaded
        ? mergeMessages(result.items, existing)
        : result.items
    thread.value = { ...result, items, offset: 0 }
    await nextTick()
    if (options.older && scrollRef.value) {
      scrollRef.value.scrollTop += scrollRef.value.scrollHeight - oldScrollHeight
    } else {
      scrollToBottom(Boolean(shouldStickToBottom))
    }
    // 打开会话即读：同步头部未读角标
    void msgStore.refreshUnread()
  } catch (e) {
    if (!options.silent && threadGate.isCurrent(request) && key === activeKey.value) {
      ElMessage.error(errMsg(e))
    }
  }
}

async function loadOlderMessages(): Promise<void> {
  if (!thread.value || threadLoadingOlder.value || thread.value.items.length >= thread.value.total) {
    return
  }
  threadLoadingOlder.value = true
  try {
    await loadThread({ older: true })
  } finally {
    threadLoadingOlder.value = false
  }
}

async function openConversation(listingId: number, peerId: number, syncUrl = true): Promise<void> {
  if (!findConversation(conversations.value, listingId, peerId)) return
  threadGate.cancel()
  listingGate.cancel()
  activeKey.value = conversationKey(listingId, peerId)
  thread.value = null
  threadListing.value = null
  // 商品信息只取一次（详情接口会计浏览量，不放进轮询）
  const listingRequest = listingGate.next()
  const key = activeKey.value
  listingsApi
    .detail(listingId)
    .then((listing) => {
      if (listingGate.isCurrent(listingRequest) && activeKey.value === key) {
        threadListing.value = listing
      }
    })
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
    await loadThread({ forceScroll: true, preserveLoaded: true })
    await loadConversations({ preserveLoaded: true })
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

function isNearBottom(): boolean {
  const el = scrollRef.value
  return el === null || el.scrollHeight - el.scrollTop - el.clientHeight < 120
}

onMounted(async () => {
  await loadConversations()
  const q = route.query
  const listingId = typeof q.listing_id === 'string' ? Number(q.listing_id) : Number.NaN
  const peerId = typeof q.peer_id === 'string' ? Number(q.peer_id) : Number.NaN
  const target = resolveConversationTarget(conversations.value, listingId, peerId)
  if (target) {
    const matchedDeepLink = target.listing_id === listingId && target.peer.id === peerId
    await openConversation(target.listing_id, target.peer.id, !matchedDeepLink)
  }
  pollTimer = window.setInterval(() => {
    if (!convLoadingMore.value) {
      void loadConversations({ preserveLoaded: true, silent: true })
    }
    if (activeKey.value && !threadLoadingOlder.value) {
      void loadThread({ silent: true, preserveLoaded: true })
    }
  }, 15_000)
})

onUnmounted(() => {
  if (pollTimer) window.clearInterval(pollTimer)
  threadGate.cancel()
  conversationGate.cancel()
  listingGate.cancel()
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
            <span class="peer">{{ c.peer.nickname }}</span>
            <span class="time">{{ formatChatTime(c.last_time) }}</span>
          </div>
          <div class="conv-book">{{ c.listing_title ?? `商品 #${c.listing_id}` }}</div>
          <div class="conv-bottom">
            <span class="last">{{ c.last_message }}</span>
            <el-badge v-if="c.unread > 0" :value="c.unread" :max="99" />
          </div>
        </div>
        <div v-if="conversations.length < conversationTotal" class="page-action">
          <el-button link type="primary" :loading="convLoadingMore" @click="loadMoreConversations">
            加载更多会话（{{ conversations.length }}/{{ conversationTotal }}）
          </el-button>
        </div>
        <el-empty v-if="!convLoading && conversations.length === 0" description="暂无会话" :image-size="80" />
      </div>
    </div>

    <!-- 右：会话详情 -->
    <div class="thread-panel">
      <template v-if="thread && activeConversation">
        <div class="thread-head">
          <div>
            <b>与 {{ activeConversation.peer.nickname }} 的会话</b>
            <div class="thread-book">
              关于：
              <router-link v-if="threadListing" :to="`/listings/${activeConversation.listing_id}`" class="book-link">
                《{{ threadListing.textbook.title }}》
              </router-link>
              <span v-else>商品 #{{ activeConversation.listing_id }}</span>
            </div>
            <div class="thread-contact">联系方式：{{ activeConversation.peer.contact ?? '对方未填写' }}</div>
          </div>
          <el-button
            v-if="threadListing"
            size="small"
            @click="router.push(`/listings/${activeConversation.listing_id}`)"
          >
            查看商品
          </el-button>
        </div>

        <div ref="scrollRef" class="thread-body">
          <div v-if="thread.total > thread.items.length" class="page-action">
            <el-button link type="primary" :loading="threadLoadingOlder" @click="loadOlderMessages">
              加载更早消息（已显示 {{ thread.items.length }}/{{ thread.total }}）
            </el-button>
          </div>
          <div
            v-for="m in thread.items"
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
            v-if="thread.items.length === 0"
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

.page-action {
  color: #909399;
  font-size: 12px;
  text-align: center;
  margin: 8px 0;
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
