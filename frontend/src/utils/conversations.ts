import type { Conversation, Message } from '@/types/api'

export function conversationKey(listingId: number, peerId: number): string {
  return `${listingId}:${peerId}`
}

export function findConversation(
  conversations: readonly Conversation[],
  listingId: number,
  peerId: number,
): Conversation | undefined {
  return conversations.find(
    (conversation) => conversation.listing_id === listingId && conversation.peer.id === peerId,
  )
}

/** 合并分页或轮询结果；前一组的数据与顺序优先，避免旧响应覆盖新摘要。 */
export function mergeConversations(
  primary: readonly Conversation[],
  secondary: readonly Conversation[],
): Conversation[] {
  const seen = new Set<string>()
  const merged: Conversation[] = []
  for (const conversation of [...primary, ...secondary]) {
    const key = conversationKey(conversation.listing_id, conversation.peer.id)
    if (seen.has(key)) continue
    seen.add(key)
    merged.push(conversation)
  }
  return merged
}

/** 消息分页以 id 去重，并恢复整个已加载线程的时间正序。 */
export function mergeMessages(primary: readonly Message[], secondary: readonly Message[]): Message[] {
  const byId = new Map<number, Message>()
  for (const message of secondary) byId.set(message.id, message)
  for (const message of primary) byId.set(message.id, message)
  return [...byId.values()].sort((left, right) => {
    const timeDifference = Date.parse(left.created_at) - Date.parse(right.created_at)
    return timeDifference || left.id - right.id
  })
}

/** 深链只选择已由会话列表授权返回的项目，不能据 URL 任意构造 peer。 */
export function resolveConversationTarget(
  conversations: readonly Conversation[],
  listingId: number,
  peerId: number,
): Conversation | undefined {
  const linked = Number.isSafeInteger(listingId) && Number.isSafeInteger(peerId)
    ? findConversation(conversations, listingId, peerId)
    : undefined
  return linked ?? conversations[0]
}
