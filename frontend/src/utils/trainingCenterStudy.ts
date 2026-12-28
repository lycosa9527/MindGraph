import {
  applyThinkingCoinMutation,
  extractThinkingCoinsFooter,
} from '@/composables/auth/useThinkingCoinSync'
import { apiPost, apiRequestJson } from '@/utils/apiClient'
import { consumeSseDataLines } from '@/utils/mindMateSseStream'

export interface LessonCue {
  id: number
  start_ms: number
  end_ms: number
  text: string
}

export interface StudyBranch {
  uid: string
  text: string
  children?: StudyBranch[]
}

export interface LessonMap {
  spec: { topic: string; children: StudyBranch[] }
  anchors: Record<string, number>
}

export interface LessonStudy {
  revision: string
  summary?: string | null
  cues: LessonCue[]
  map: LessonMap | null
}

function lessonPath(id: string): string {
  return `/api/certification/courses/lessons/${encodeURIComponent(id)}`
}

export function fetchLessonStudy(id: string, signal: AbortSignal): Promise<LessonStudy> {
  return apiRequestJson(`${lessonPath(id)}/study`, { signal })
}

export function activeCue(cues: LessonCue[], ms: number): LessonCue | undefined {
  let low = 0
  let high = cues.length
  while (low < high) {
    const mid = (low + high) >>> 1
    if (cues[mid].start_ms <= ms) low = mid + 1
    else high = mid
  }
  return low && ms < cues[low - 1].end_ms ? cues[low - 1] : undefined
}

interface ChatTurn {
  question: string
  language: string
  position_ms: number
  conversation_id?: string
}

export async function askLesson(
  id: string,
  turn: ChatTurn,
  signal: AbortSignal,
  update: (text: string) => void
): Promise<string | undefined> {
  const response = await apiPost(`${lessonPath(id)}/chat`, turn, { signal })
  if (response.status === 409) throw new Error('stale_conversation')
  if (!response.ok || !response.body) throw new Error('chat_unavailable')
  let conversation = turn.conversation_id
  let finished = false
  let answer = ''
  await consumeSseDataLines(
    response.body.getReader(),
    (event) => {
      if (signal.aborted) return false
      if (event.event === 'error') return false
      if (event.event === 'thinking_coins')
        applyThinkingCoinMutation(extractThinkingCoinsFooter(event))
      if (event.event === 'message_end') {
        if (typeof event.conversation_id === 'string') conversation = event.conversation_id
        finished = true
      }
      if (typeof event.answer === 'string') {
        if (event.event === 'message_replace') answer = event.answer
        else if (event.event === 'message') answer += event.answer
        else return
        update(answer)
      }
    },
    signal
  )
  if (!finished || !answer) throw new Error('chat_unavailable')
  return conversation
}
