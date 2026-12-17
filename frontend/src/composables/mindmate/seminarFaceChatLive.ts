/**
 * Face-to-face notes shared on the seminar socket.
 *
 * Each room keeps its own snapshot. Only the room on screen publishes that
 * snapshot, so a background seminar cannot clear or replace it.
 */
import { ref } from 'vue'

export type SeminarFaceChatLiveState = {
  userId: number
  name: string
  fileId: string
  content: string
}

export const seminarFaceChatLive = ref<SeminarFaceChatLiveState | null>(null)

function userIdOf(raw: Record<string, unknown>): number {
  const userId = Number(raw.user_id)
  if (!Number.isInteger(userId) || userId <= 0) return 0
  return userId
}

export function reduceSeminarFaceChatStatus(
  current: SeminarFaceChatLiveState | null,
  raw: Record<string, unknown>
): SeminarFaceChatLiveState | null {
  const phase = String(raw.phase || '')
  if (phase === 'stopped') return null
  if (phase !== 'started') return current
  const userId = userIdOf(raw)
  if (!userId) return current
  return {
    userId,
    name: typeof raw.name === 'string' ? raw.name : '',
    fileId: typeof raw.file_id === 'string' ? raw.file_id : '',
    content: current?.userId === userId ? current.content : '',
  }
}

export function reduceSeminarFaceChatText(
  current: SeminarFaceChatLiveState | null,
  raw: Record<string, unknown>
): SeminarFaceChatLiveState | null {
  const userId = userIdOf(raw)
  if (!userId) return current
  const name = typeof raw.name === 'string' ? raw.name : ''
  return {
    userId,
    name: name || (current?.userId === userId ? current.name : ''),
    fileId:
      typeof raw.file_id === 'string'
        ? raw.file_id
        : current?.userId === userId
          ? current.fileId
          : '',
    content: typeof raw.content === 'string' ? raw.content : '',
  }
}

export function publishSeminarFaceChatLive(next: SeminarFaceChatLiveState | null): void {
  seminarFaceChatLive.value = next
}

export function clearSeminarFaceChatLive(): void {
  seminarFaceChatLive.value = null
}

export function createSeminarFaceChatRoom(isForeground: () => boolean): {
  noteStatus: (raw: Record<string, unknown>) => void
  noteText: (raw: Record<string, unknown>) => void
  noteJoined: (raw: Record<string, unknown> | null) => void
  clear: () => void
  publish: () => void
} {
  const local = ref<SeminarFaceChatLiveState | null>(null)

  function publish(): void {
    if (!isForeground()) return
    publishSeminarFaceChatLive(local.value)
  }

  function noteStatus(raw: Record<string, unknown>): void {
    local.value = reduceSeminarFaceChatStatus(local.value, raw)
    publish()
  }

  function noteText(raw: Record<string, unknown>): void {
    local.value = reduceSeminarFaceChatText(local.value, raw)
    publish()
  }

  function noteJoined(raw: Record<string, unknown> | null): void {
    if (!raw) {
      local.value = null
      publish()
      return
    }
    local.value = reduceSeminarFaceChatStatus(null, { ...raw, phase: 'started' })
    local.value = reduceSeminarFaceChatText(local.value, raw)
    publish()
  }

  function clear(): void {
    local.value = null
    publish()
  }

  return { noteStatus, noteText, noteJoined, clear, publish }
}
