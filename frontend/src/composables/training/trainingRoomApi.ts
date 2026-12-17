/**
 * Read and post the live class room.
 */
import { apiRequest } from '@/utils/apiClient'

import {
  type RoomHand,
  type RoomKind,
  type RoomMessage,
  parseRoomHands,
  parseRoomMessage,
  parseRoomMessages,
} from './trainingRoom'

export class TrainingRoomError extends Error {
  status: number

  constructor(status: number) {
    super(String(status))
    this.name = 'TrainingRoomError'
    this.status = status
  }
}

export async function fetchTrainingRoom(
  orgId: number,
  sessionId: string
): Promise<{ messages: RoomMessage[]; hands: RoomHand[] }> {
  const params = new URLSearchParams({ org_id: String(orgId) })
  const res = await apiRequest(
    `/api/training/sessions/${encodeURIComponent(sessionId)}/room?${params}`
  )
  if (!res.ok) throw new TrainingRoomError(res.status)
  const body = (await res.json()) as { messages?: unknown; hands?: unknown }
  return {
    messages: parseRoomMessages(body.messages),
    hands: parseRoomHands(body.hands),
  }
}

export async function postTrainingRoom(
  orgId: number,
  sessionId: string,
  body: { kind: RoomKind; text?: string }
): Promise<RoomMessage | null> {
  const params = new URLSearchParams({ org_id: String(orgId) })
  const res = await apiRequest(
    `/api/training/sessions/${encodeURIComponent(sessionId)}/room?${params}`,
    {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ kind: body.kind, text: body.text ?? '' }),
    }
  )
  if (!res.ok) throw new TrainingRoomError(res.status)
  const payload = (await res.json()) as { message?: unknown }
  if (!payload.message || typeof payload.message !== 'object') return null
  return parseRoomMessage(payload.message as Record<string, unknown>)
}
