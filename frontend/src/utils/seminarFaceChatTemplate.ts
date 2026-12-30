/**
 * Ask the seminar for one 纪要 template. A failed call leaves the minutes pane empty.
 */
import { apiRequestJson } from '@/utils/apiClient'
import type { FaceChatTemplateId } from '@/utils/seminarFaceChatReview'

export async function requestFaceChatTemplateDraft(input: {
  sessionId: string
  template: FaceChatTemplateId | 'timeline'
  language: string
  zh: boolean
  speakers: string
  transcript: string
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
      }),
      signal: input.signal,
    }
  )
  return typeof payload.text === 'string' ? payload.text : ''
}
