/**
 * Save selected MindMate private-chat turns into My library as a conversation excerpt.
 */
import {
  type LibraryConversationClipMessage,
  notifyMindmateLibraryClipsChanged,
  saveLibraryConversationClip,
} from '@/utils/libraryConversationClips'
import { stripMindmateDiagramIdComments } from '@/utils/mindmateDiagramMeta'
import { stripTeachingDesignFlags } from '@/utils/mindmateTeachingDesignFlag'
import { stripMindmateThinkingBlocks } from '@/utils/stripMindmateThinking'

export interface MindmateClipSourceMessage {
  id: string
  role: string
  content: string
}

export function mindmateClipVisibleContent(content: string): string {
  return stripTeachingDesignFlags(
    stripMindmateThinkingBlocks(stripMindmateDiagramIdComments(content))
  ).trim()
}

export function mindmateClipTitle(
  messages: readonly MindmateClipSourceMessage[],
  fallback: string
): string {
  const firstUser = messages.find((message) => message.role === 'user')
  const source = firstUser?.content || messages[0]?.content || fallback
  const visible = mindmateClipVisibleContent(source)
    .replace(/!\[[^\]]*]\([^)]*\)/g, ' ')
    .replace(/[#>*_`~-]/g, ' ')
    .replace(/\s+/g, ' ')
    .trim()
  if (!visible) {
    return fallback.trim() || 'MindMate'
  }
  return visible.slice(0, 40)
}

export function mindmateClipMessages(
  messages: readonly MindmateClipSourceMessage[],
  selectedIds: readonly string[]
): LibraryConversationClipMessage[] {
  const chosen = new Set(selectedIds)
  const rows: LibraryConversationClipMessage[] = []
  for (const message of messages) {
    if (!chosen.has(message.id)) {
      continue
    }
    if (message.role !== 'user' && message.role !== 'assistant') {
      continue
    }
    const content = mindmateClipVisibleContent(message.content)
    if (!content) {
      continue
    }
    rows.push({ role: message.role, content })
  }
  return rows
}

export async function saveMindmateClipToLibrary(input: {
  title: string
  messages: readonly MindmateClipSourceMessage[]
  selectedIds: readonly string[]
}): Promise<boolean> {
  const messages = mindmateClipMessages(input.messages, input.selectedIds)
  if (messages.length === 0) {
    return false
  }
  const clipId = await saveLibraryConversationClip({
    title: mindmateClipTitle(
      input.messages.filter((message) => input.selectedIds.includes(message.id)),
      input.title
    ),
    messages,
  })
  if (!clipId) {
    return false
  }
  notifyMindmateLibraryClipsChanged()
  return true
}
