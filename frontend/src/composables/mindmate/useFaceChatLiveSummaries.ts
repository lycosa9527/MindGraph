/**
 * Live three-minute notes for a face-chat recording.
 * The right column stays on a listening hint until a slice is summarized.
 */
import { type Ref, computed, onBeforeUnmount, ref, watch } from 'vue'

import { useLanguage } from '@/composables/core/useLanguage'
import {
  type FaceChatLiveSummary,
  LIVE_SUMMARY_MS,
  faceChatLiveSummaryFromDraft,
  faceChatPendingLiveTranscript,
  faceChatSliceTranscript,
  faceChatSpeakerList,
  formatFaceChatStamp,
} from '@/utils/seminarFaceChatReview'
import { requestFaceChatTemplateDraft } from '@/utils/seminarFaceChatTemplate'
import type { VoiceNotesTurn } from '@/utils/voiceNotesTranscript'

export function useFaceChatLiveSummaries(input: {
  sessionId: Ref<string>
  turns: Ref<VoiceNotesTurn[]>
  elapsedMs: Ref<number>
  active: Ref<boolean>
  topic: Ref<string>
  goals: Ref<string[]>
  labelForSpeakerId: (speakerId: number) => string
}): {
  notes: Ref<FaceChatLiveSummary[]>
  drafting: Ref<boolean>
  failed: Ref<boolean>
  canSummarizeNow: Ref<boolean>
  summarizeNow: () => Promise<void>
} {
  const { isZh, promptLanguage } = useLanguage()
  const notes = ref<FaceChatLiveSummary[]>([])
  const drafting = ref(false)
  const failed = ref(false)
  const coveredTranscript = ref('')
  const sliceStartedAt = ref(0)
  const nextBoundary = ref(LIVE_SUMMARY_MS)
  let ticket = 0
  let abort: AbortController | null = null

  function fullTranscript(): string {
    return faceChatSliceTranscript(
      input.turns.value,
      input.labelForSpeakerId,
      0,
      Number.POSITIVE_INFINITY
    )
  }

  const pendingTranscript = computed(() =>
    faceChatPendingLiveTranscript(fullTranscript(), coveredTranscript.value)
  )
  const canSummarizeNow = computed(
    () => input.active.value && !drafting.value && pendingTranscript.value.length > 0
  )

  function reset(): void {
    ticket += 1
    abort?.abort()
    abort = null
    notes.value = []
    drafting.value = false
    failed.value = false
    coveredTranscript.value = ''
    sliceStartedAt.value = 0
    nextBoundary.value = LIVE_SUMMARY_MS
  }

  async function summarizePending(): Promise<boolean> {
    const transcript = pendingTranscript.value
    const snapshot = fullTranscript()
    if (!transcript || !input.sessionId.value) return false
    const mine = ++ticket
    abort?.abort()
    const controller = new AbortController()
    abort = controller
    drafting.value = true
    failed.value = false
    const stampAt = sliceStartedAt.value
    try {
      const text = await requestLiveSummary(transcript, controller.signal)
      if (mine !== ticket) return false
      if (!text) {
        failed.value = true
        return false
      }
      notes.value = [...notes.value, { stamp: formatFaceChatStamp(stampAt), text }]
      coveredTranscript.value = snapshot
      sliceStartedAt.value = input.elapsedMs.value
      while (nextBoundary.value <= input.elapsedMs.value) nextBoundary.value += LIVE_SUMMARY_MS
      return true
    } catch (error) {
      if (mine !== ticket) return false
      if (error instanceof DOMException && error.name === 'AbortError') return false
      failed.value = true
      return false
    } finally {
      if (mine === ticket) drafting.value = false
    }
  }

  async function requestLiveSummary(transcript: string, signal: AbortSignal): Promise<string> {
    const speakers = faceChatSpeakerList(input.turns.value, input.labelForSpeakerId)
    const request = (template: 'live' | 'jiaoyan') =>
      requestFaceChatTemplateDraft({
        sessionId: input.sessionId.value,
        template,
        language: promptLanguage.value,
        zh: isZh.value,
        speakers,
        transcript,
        topic: input.topic.value,
        goals: input.goals.value,
        signal,
      })
    try {
      const live = faceChatLiveSummaryFromDraft(await request('live'))
      if (live) return live
    } catch (error) {
      if (error instanceof DOMException && error.name === 'AbortError') throw error
    }
    return faceChatLiveSummaryFromDraft(await request('jiaoyan'))
  }

  async function summarizeNow(): Promise<void> {
    if (!canSummarizeNow.value) return
    await summarizePending()
  }

  watch(
    () => input.active.value,
    (active, wasActive) => {
      if (active && !wasActive) reset()
      if (!active) {
        abort?.abort()
        drafting.value = false
      }
    }
  )

  function summarizeAtBoundary(): void {
    if (!input.active.value || drafting.value) return
    if (input.elapsedMs.value < nextBoundary.value) return
    nextBoundary.value += LIVE_SUMMARY_MS
    if (!pendingTranscript.value) return
    void summarizePending()
  }

  watch(() => input.elapsedMs.value, summarizeAtBoundary)

  watch(drafting, (busy) => {
    if (!busy) summarizeAtBoundary()
  })

  onBeforeUnmount(() => {
    abort?.abort()
  })

  return { notes, drafting, failed, canSummarizeNow, summarizeNow }
}
