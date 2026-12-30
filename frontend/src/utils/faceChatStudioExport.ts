/**
 * Download helpers for the face-chat minutes studio.
 */
import { formatFaceChatLiveStamp } from '@/utils/seminarFaceChatReview'
import type { FaceChatTimelineCard } from '@/utils/seminarFaceChatReview'
import type { VoiceNotesTurn } from '@/utils/voiceNotesTranscript'

export function downloadFaceChatBlob(filename: string, blob: Blob): void {
  const url = URL.createObjectURL(blob)
  const link = document.createElement('a')
  link.href = url
  link.download = filename
  link.click()
  URL.revokeObjectURL(url)
}

export function downloadFaceChatText(filename: string, text: string): void {
  downloadFaceChatBlob(filename, new Blob([text], { type: 'text/markdown;charset=utf-8' }))
}

export function faceChatTranscriptText(
  turns: readonly VoiceNotesTurn[],
  speakerLabel: (speakerId: number) => string
): string {
  return turns
    .filter((turn) => turn.text.trim())
    .map((turn) => {
      const speaker = speakerLabel(turn.speakerId)
      const stamp = formatFaceChatLiveStamp(turn.startTime)
      return speaker ? `${stamp} ${speaker} ${turn.text.trim()}` : `${stamp} ${turn.text.trim()}`
    })
    .join('\n')
}

export function faceChatTranscriptMarkdown(
  turns: readonly VoiceNotesTurn[],
  speakerLabel: (speakerId: number) => string
): string {
  return turns
    .filter((turn) => turn.text.trim())
    .map((turn) => {
      const speaker = speakerLabel(turn.speakerId)
      const stamp = formatFaceChatLiveStamp(turn.startTime)
      const head = speaker ? `${stamp} ${speaker}` : stamp
      return `- **${head}** ${turn.text.trim()}`
    })
    .join('\n')
}

export function faceChatTimelineText(cards: readonly FaceChatTimelineCard[]): string {
  return cards
    .map((card) => [card.stamp, card.title, card.body].filter(Boolean).join('\n'))
    .join('\n\n')
}
