/**
 * Hide deleted MindMate private-chat turns. Dify cannot drop a single message,
 * so the client remembers the turn and filters it out of later history loads.
 */
import type { MindMateMessage } from '@/stores/mindmateActiveThread'

const STORAGE_PREFIX = 'mindgraph.mindmate.hiddenTurns.'

interface HiddenMindmateTurns {
  localIds: string[]
  difyIds: string[]
}

function storageKey(conversationId: string | null | undefined): string {
  const id = (conversationId || '').trim() || '_local'
  return `${STORAGE_PREFIX}${id}`
}

function readHidden(conversationId: string | null | undefined): HiddenMindmateTurns {
  if (typeof localStorage === 'undefined') {
    return { localIds: [], difyIds: [] }
  }
  try {
    const raw = localStorage.getItem(storageKey(conversationId))
    if (!raw) {
      return { localIds: [], difyIds: [] }
    }
    const parsed = JSON.parse(raw) as Partial<HiddenMindmateTurns>
    return {
      localIds: Array.isArray(parsed.localIds)
        ? parsed.localIds.filter((id): id is string => typeof id === 'string' && id.trim() !== '')
        : [],
      difyIds: Array.isArray(parsed.difyIds)
        ? parsed.difyIds.filter((id): id is string => typeof id === 'string' && id.trim() !== '')
        : [],
    }
  } catch {
    return { localIds: [], difyIds: [] }
  }
}

function writeHidden(conversationId: string | null | undefined, hidden: HiddenMindmateTurns): void {
  if (typeof localStorage === 'undefined') {
    return
  }
  localStorage.setItem(storageKey(conversationId), JSON.stringify(hidden))
}

export function hideMindmateTurn(
  conversationId: string | null | undefined,
  turn: { localIds: string[]; difyMessageId?: string; difyMessageIds?: string[] }
): void {
  const hidden = readHidden(conversationId)
  const localIds = new Set(hidden.localIds)
  const difyIds = new Set(hidden.difyIds)
  for (const id of turn.localIds) {
    const trimmed = id.trim()
    if (trimmed) {
      localIds.add(trimmed)
    }
  }
  const pendingDifyIds = [...(turn.difyMessageIds ?? []), turn.difyMessageId ?? '']
  for (const difyId of pendingDifyIds) {
    const trimmed = difyId.trim()
    if (trimmed) {
      difyIds.add(trimmed)
    }
  }
  writeHidden(conversationId, {
    localIds: [...localIds],
    difyIds: [...difyIds],
  })
}

export function withoutHiddenMindmateMessages(
  conversationId: string | null | undefined,
  messages: MindMateMessage[]
): MindMateMessage[] {
  const hidden = readHidden(conversationId)
  if (hidden.localIds.length === 0 && hidden.difyIds.length === 0) {
    return messages
  }
  const localIds = new Set(hidden.localIds)
  const difyIds = new Set(hidden.difyIds)
  const visible: MindMateMessage[] = []
  for (const message of messages) {
    if (localIds.has(message.id)) {
      continue
    }
    if (
      message.role === 'assistant' &&
      message.difyMessageId &&
      difyIds.has(message.difyMessageId)
    ) {
      if (visible.length > 0 && visible[visible.length - 1]?.role === 'user') {
        visible.pop()
      }
      continue
    }
    visible.push(message)
  }
  return visible
}
