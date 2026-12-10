/**
 * Live class room. Danmu flies once. Hands, questions, and comments stay in the chat.
 */
import { ref } from 'vue'

export const ROOM_EMOJIS = [
  '👍',
  '👏',
  '❤️',
  '😂',
  '🤔',
  '🎉',
  '🔥',
  '💡',
  '✅',
  '❓',
  '🙌',
  '😄',
  '😮',
  '💪',
  '⭐',
  '👀',
] as const

export type RoomKind = 'hand' | 'hand_down' | 'question' | 'comment' | 'danmu' | 'emoji'

export interface RoomMessage {
  id: number
  kind: RoomKind
  user_id: number
  name: string
  text: string
  at: number
}

export interface RoomHand {
  user_id: number
  name: string
}

export interface FlyingDanmu {
  id: number
  name: string
  text: string
  emoji: boolean
  lane: number
}

const KINDS = new Set<string>(['hand', 'hand_down', 'question', 'comment', 'danmu', 'emoji'])
const CHAT_KEEP = 200
const FLY_KEEP = 24
const LANE_COUNT = 3

export const roomSessionId = ref('')
export const roomMessages = ref<RoomMessage[]>([])
export const roomHands = ref<RoomHand[]>([])
export const flyingDanmu = ref<FlyingDanmu[]>([])

const lanes = [0, 0, 0]
const seen = new Set<number>()
const pending: RoomMessage[] = []
const early: { sessionId: string; message: RoomMessage }[] = []
let loading = false

export function takeDanmuLane(readyAt: number[], now: number, gapMs: number): number {
  let best = 0
  for (let index = 1; index < readyAt.length; index += 1) {
    if ((readyAt[index] ?? 0) < (readyAt[best] ?? 0)) best = index
  }
  const start = Math.max(now, readyAt[best] ?? 0)
  readyAt[best] = start + gapMs
  return best
}

export function parseRoomMessage(raw: Record<string, unknown>): RoomMessage | null {
  const kind = raw.kind
  if (typeof kind !== 'string' || !KINDS.has(kind)) return null
  const id = Number(raw.id)
  const userId = Number(raw.user_id)
  if (!Number.isInteger(id) || id <= 0 || !Number.isInteger(userId) || userId <= 0) return null
  return {
    id,
    kind: kind as RoomKind,
    user_id: userId,
    name: typeof raw.name === 'string' ? raw.name : '',
    text: typeof raw.text === 'string' ? raw.text : '',
    at: Number(raw.at) || 0,
  }
}

export function parseRoomMessages(raw: unknown): RoomMessage[] {
  if (!Array.isArray(raw)) return []
  const rows: RoomMessage[] = []
  for (const item of raw) {
    if (!item || typeof item !== 'object') continue
    const message = parseRoomMessage(item as Record<string, unknown>)
    if (message) rows.push(message)
  }
  return rows
}

export function parseRoomHands(raw: unknown): RoomHand[] {
  if (!Array.isArray(raw)) return []
  const rows: RoomHand[] = []
  for (const item of raw) {
    if (!item || typeof item !== 'object') continue
    const row = item as Record<string, unknown>
    const userId = Number(row.user_id)
    if (!Number.isInteger(userId) || userId <= 0) continue
    rows.push({ user_id: userId, name: typeof row.name === 'string' ? row.name : '' })
  }
  return rows
}

export function parseRoomEvent(
  raw: Record<string, unknown>
): { sessionId: string; message: RoomMessage } | null {
  const sessionId = typeof raw.session_id === 'string' ? raw.session_id : ''
  const message = parseRoomMessage(raw)
  if (!sessionId || !message) return null
  return { sessionId, message }
}

function clearLanes(): void {
  for (let index = 0; index < LANE_COUNT; index += 1) lanes[index] = 0
}

export function resetTrainingRoom(): void {
  roomSessionId.value = ''
  roomMessages.value = []
  roomHands.value = []
  flyingDanmu.value = []
  seen.clear()
  pending.length = 0
  early.length = 0
  loading = false
  clearLanes()
}

function pushChat(message: RoomMessage): void {
  const next = [...roomMessages.value, message]
  roomMessages.value = next.length > CHAT_KEEP ? next.slice(-CHAT_KEEP) : next
}

function pushFly(message: RoomMessage): void {
  const lane = takeDanmuLane(lanes, Date.now(), 4000)
  const next = [
    ...flyingDanmu.value,
    {
      id: message.id,
      name: message.name,
      text: message.text,
      emoji: message.kind === 'emoji',
      lane,
    },
  ]
  flyingDanmu.value = next.length > FLY_KEEP ? next.slice(-FLY_KEEP) : next
}

function applyLive(message: RoomMessage): void {
  if (seen.has(message.id)) return
  seen.add(message.id)
  if (message.kind === 'hand') {
    const rest = roomHands.value.filter((row) => row.user_id !== message.user_id)
    roomHands.value = [...rest, { user_id: message.user_id, name: message.name }]
    pushChat(message)
    return
  }
  if (message.kind === 'hand_down') {
    roomHands.value = roomHands.value.filter((row) => row.user_id !== message.user_id)
    pushChat(message)
    return
  }
  if (message.kind === 'question' || message.kind === 'comment') {
    pushChat(message)
    return
  }
  if (message.kind === 'danmu' || message.kind === 'emoji') pushFly(message)
}

export function openRoomSession(sessionId: string): void {
  if (roomSessionId.value !== sessionId) {
    const kept = early.filter((item) => item.sessionId === sessionId)
    resetTrainingRoom()
    roomSessionId.value = sessionId
    early.push(...kept)
  }
  loading = true
  pending.length = 0
  for (const item of early.splice(0, early.length)) {
    if (item.sessionId === sessionId) pending.push(item.message)
  }
}

export function ingestLive(message: RoomMessage, sessionId: string): void {
  if (!sessionId) return
  if (!roomSessionId.value) {
    early.push({ sessionId, message })
    if (early.length > 40) early.shift()
    return
  }
  if (sessionId !== roomSessionId.value || seen.has(message.id)) return
  if (loading) {
    pending.push(message)
    return
  }
  applyLive(message)
}

export function applyRoomSnapshot(
  sessionId: string,
  messages: RoomMessage[],
  hands: RoomHand[]
): void {
  if (sessionId !== roomSessionId.value) return
  seen.clear()
  const chat: RoomMessage[] = []
  for (const message of messages) {
    seen.add(message.id)
    if (message.kind === 'danmu' || message.kind === 'emoji') continue
    chat.push(message)
  }
  roomMessages.value = chat.slice(-CHAT_KEEP)
  roomHands.value = hands
  loading = false
  const queued = pending.splice(0, pending.length)
  for (const message of queued) applyLive(message)
}

export function dismissDanmu(id: number): void {
  flyingDanmu.value = flyingDanmu.value.filter((item) => item.id !== id)
}

export function bindTrainingRoomEvents(source: EventSource): void {
  source.addEventListener('room', (event) => {
    const raw = (event as MessageEvent).data
    if (typeof raw !== 'string' || !raw) return
    try {
      const parsed = JSON.parse(raw) as unknown
      if (!parsed || typeof parsed !== 'object') return
      const packed = parseRoomEvent(parsed as Record<string, unknown>)
      if (!packed) return
      ingestLive(packed.message, packed.sessionId)
    } catch {
      return
    }
  })
}
