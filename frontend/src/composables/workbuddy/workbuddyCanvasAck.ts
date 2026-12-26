/**
 * Dedup WorkBuddy canvas commands so a retry after a lost ack does not apply twice.
 */
import type { WorkbuddyCommandResult } from './workbuddyCanvasTeaching'

const MAX_REMEMBERED = 64
const remembered = new Map<string, WorkbuddyCommandResult>()
const inFlight = new Set<string>()

export function recallWorkbuddyCommandAck(commandId: string): WorkbuddyCommandResult | null {
  const id = commandId.trim()
  if (!id) return null
  return remembered.get(id) ?? null
}

export function claimWorkbuddyCommand(commandId: string): boolean {
  const id = commandId.trim()
  if (!id) return true
  if (remembered.has(id) || inFlight.has(id)) return false
  inFlight.add(id)
  return true
}

export function rememberWorkbuddyCommandAck(
  commandId: string,
  result: WorkbuddyCommandResult
): void {
  const id = commandId.trim()
  if (!id) return
  remembered.set(id, result)
  inFlight.delete(id)
  if (remembered.size > MAX_REMEMBERED) {
    const first = remembered.keys().next().value
    if (typeof first === 'string') remembered.delete(first)
  }
}

export function resetWorkbuddyCommandAcksForTests(): void {
  remembered.clear()
  inFlight.clear()
}
