/**
 * Ask the seminar for one 纪要 template. The review keeps a local layout if this fails.
 */
import { apiRequestJson } from '@/utils/apiClient'
import type { FaceChatTemplateId } from '@/utils/seminarFaceChatReview'

export async function requestFaceChatTemplateDraft(input: {
  sessionId: string
  template: FaceChatTemplateId | 'timeline' | 'verbatim' | 'live'
  language: string
  zh: boolean
  speakers: string
  transcript: string
  topic?: string
  goals?: string[]
  signal?: AbortSignal
}): Promise<string> {
  const payload = await apiRequestJson<{ text?: string }>(
    `/api/mindmate/seminar/${encodeURIComponent(input.sessionId)}/face-chat-template`,
    {
      method: 'POST',
      body: JSON.stringify({
        language: input.language,
        zh: input.zh,
        speakers: input.speakers,
        transcript: input.transcript,
        template: input.template,
        topic: input.topic ?? '',
        goals: input.goals ?? [],
      }),
      signal: input.signal,
    }
  )
  return typeof payload.text === 'string' ? payload.text : ''
}
