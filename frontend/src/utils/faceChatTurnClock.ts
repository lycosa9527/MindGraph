/**
 * Restore spoken-turn clocks when markdown only kept placeholder offsets.
 */
import type { VoiceNotesTurn } from '@/utils/voiceNotesTranscript'

export function faceChatTurnsLackClock(turns: readonly VoiceNotesTurn[]): boolean {
  if (!turns.length) return false
  return turns.every((turn, index) => turn.startTime === index * 10)
}

export function restoreFaceChatTurnClock(
  turns: readonly VoiceNotesTurn[],
  elapsedMs: number
): VoiceNotesTurn[] {
  if (!faceChatTurnsLackClock(turns)) return turns.map((turn) => ({ ...turn }))
  const span = Number.isFinite(elapsedMs) && elapsedMs >= 1000 ? Math.floor(elapsedMs) : 0
  if (!span) return turns.map((turn) => ({ ...turn }))
  if (turns.length === 1) return [{ ...turns[0], startTime: 0 }]
  return turns.map((turn, index) => ({
    ...turn,
    startTime: Math.round((index * span) / turns.length),
  }))
}
