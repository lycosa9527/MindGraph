/**
 * MindMate share selection treats a question and its reply as one pair.
 */
export interface MindmateSharePairMessage {
  id: string
  role: string
}

export function mindmateSharePairIds(
  messages: readonly MindmateSharePairMessage[],
  messageId: string
): string[] {
  const index = messages.findIndex((message) => message.id === messageId)
  if (index < 0) {
    return [messageId]
  }
  const current = messages[index]
  if (current.role === 'assistant') {
    for (let cursor = index - 1; cursor >= 0; cursor -= 1) {
      if (messages[cursor].role === 'user') {
        return [messages[cursor].id, current.id]
      }
    }
    return [current.id]
  }
  if (current.role === 'user') {
    for (let cursor = index + 1; cursor < messages.length; cursor += 1) {
      if (messages[cursor].role === 'assistant') {
        return [current.id, messages[cursor].id]
      }
      if (messages[cursor].role === 'user') {
        break
      }
    }
    return [current.id]
  }
  return [current.id]
}

export function collectMindmatePairIds(
  messages: readonly MindmateSharePairMessage[],
  selectedIds: readonly string[]
): string[] {
  const wanted = new Set<string>()
  for (const id of selectedIds) {
    for (const pairId of mindmateSharePairIds(messages, id)) {
      wanted.add(pairId)
    }
  }
  return messages.filter((message) => wanted.has(message.id)).map((message) => message.id)
}

export function toggleMindmateSharePair(
  selectedIds: readonly string[],
  pairIds: readonly string[]
): string[] {
  const selected = new Set(selectedIds)
  const pairSelected = pairIds.every((id) => selected.has(id))
  if (pairSelected) {
    return selectedIds.filter((id) => !pairIds.includes(id))
  }
  const next = [...selectedIds]
  for (const id of pairIds) {
    if (!selected.has(id)) {
      next.push(id)
    }
  }
  return next
}
