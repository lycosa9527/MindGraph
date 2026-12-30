/**
 * Load one 纪要 template and the written timeline. A failed call leaves the draft empty.
 * Generated drafts are cached so reopening the same transcript does not regenerate.
 */
import { type Ref, onBeforeUnmount, ref, watch } from 'vue'

import { useLanguage } from '@/composables/core/useLanguage'
import {
  type FaceChatMinutesModel,
  type FaceChatTemplateId,
  type FaceChatTimelineCard,
  type FaceChatVerbatimLine,
  faceChatMinutesFromTemplateDraft,
  faceChatPromptTranscript,
  faceChatSpeakerList,
  faceChatTimelineFromDraft,
  faceChatVerbatimFromDraft,
  faceChatVerbatimLines,
} from '@/utils/seminarFaceChatReview'
import {
  type FaceChatStudioCacheScope,
  clearFaceChatStudioDrafts,
  faceChatTranscriptFingerprint,
  readFaceChatStudioCache,
  writeFaceChatStudioCache,
} from '@/utils/seminarFaceChatStudioCache'
import { requestFaceChatTemplateDraft } from '@/utils/seminarFaceChatTemplate'
import type { VoiceNotesTurn } from '@/utils/voiceNotesTranscript'

export function useFaceChatReviewDrafts(input: {
  turns: Ref<VoiceNotesTurn[]>
  sessionId: Ref<string>
  fileId: Ref<string>
  template: Ref<FaceChatTemplateId>
  labelForSpeakerId: (speakerId: number) => string
  includeVerbatim?: boolean
}): {
  drafted: Ref<FaceChatMinutesModel | null>
  drafting: Ref<boolean>
  timelineDrafting: Ref<boolean>
  verbatimDrafting: Ref<boolean>
  timelineDraft: Ref<FaceChatTimelineCard[] | null>
  verbatimDraft: Ref<FaceChatVerbatimLine[] | null>
  retryDrafts: () => void
} {
  const { isZh, promptLanguage } = useLanguage()
  const drafted = ref<FaceChatMinutesModel | null>(null)
  const drafting = ref(false)
  const timelineDrafting = ref(false)
  const verbatimDrafting = ref(false)
  const timelineDraft = ref<FaceChatTimelineCard[] | null>(null)
  const verbatimDraft = ref<FaceChatVerbatimLine[] | null>(null)
  const draftCache = new Map<string, FaceChatMinutesModel>()
  const timelineCache = new Map<string, FaceChatTimelineCard[]>()
  const verbatimCache = new Map<string, FaceChatVerbatimLine[]>()
  let cacheSession = ''

  function cacheScope(): FaceChatStudioCacheScope {
    return { sessionId: input.sessionId.value, fileId: input.fileId.value }
  }

  function rememberSession(): void {
    const token = `${input.sessionId.value}:${input.fileId.value}`
    if (cacheSession === token) return
    cacheSession = token
    draftCache.clear()
    timelineCache.clear()
    verbatimCache.clear()
  }
  let draftTicket = 0
  let draftAbort: AbortController | null = null
  let timelineTicket = 0
  let timelineAbort: AbortController | null = null
  let verbatimTicket = 0
  let verbatimAbort: AbortController | null = null

  function transcriptKey(): string {
    const transcript = faceChatPromptTranscript(input.turns.value, input.labelForSpeakerId)
    return faceChatTranscriptFingerprint(transcript)
  }

  async function loadTemplateDraft(): Promise<void> {
    rememberSession()
    const transcript = faceChatPromptTranscript(input.turns.value, input.labelForSpeakerId)
    const fingerprint = faceChatTranscriptFingerprint(transcript)
    const key = [
      input.sessionId.value,
      promptLanguage.value,
      input.template.value,
      fingerprint,
    ].join(':')
    const mine = ++draftTicket
    draftAbort?.abort()
    draftAbort = null
    const cached = draftCache.get(key)
    if (cached) {
      drafted.value = cached
      drafting.value = false
      return
    }
    const stored = readFaceChatStudioCache(cacheScope(), promptLanguage.value, fingerprint)
      ?.minutes[input.template.value]
    if (stored) {
      draftCache.set(key, stored)
      drafted.value = stored
      drafting.value = false
      return
    }
    const controller = new AbortController()
    draftAbort = controller
    drafted.value = null
    if (!input.sessionId.value || !transcript.trim()) {
      drafting.value = false
      return
    }
    drafting.value = true
    try {
      const speakers = faceChatSpeakerList(input.turns.value, input.labelForSpeakerId)
      const text = await requestFaceChatTemplateDraft({
        sessionId: input.sessionId.value,
        template: input.template.value,
        language: promptLanguage.value,
        zh: isZh.value,
        speakers,
        transcript,
        signal: controller.signal,
      })
      if (mine !== draftTicket) return
      const parsed = faceChatMinutesFromTemplateDraft(input.template.value, text, speakers)
      drafted.value = parsed
      if (parsed) {
        draftCache.set(key, parsed)
        writeFaceChatStudioCache(cacheScope(), promptLanguage.value, fingerprint, {
          minutes: { [input.template.value]: parsed },
        })
      }
    } catch (error) {
      if (mine !== draftTicket) return
      if (error instanceof DOMException && error.name === 'AbortError') return
      drafted.value = null
    } finally {
      if (mine === draftTicket) drafting.value = false
    }
  }

  async function loadTimelineDraft(): Promise<void> {
    rememberSession()
    const transcript = faceChatPromptTranscript(input.turns.value, input.labelForSpeakerId)
    const fingerprint = faceChatTranscriptFingerprint(transcript)
    const key = [input.sessionId.value, promptLanguage.value, fingerprint].join(':')
    const mine = ++timelineTicket
    timelineAbort?.abort()
    timelineAbort = null
    const cached = timelineCache.get(key)
    if (cached) {
      timelineDraft.value = cached
      timelineDrafting.value = false
      return
    }
    const stored = readFaceChatStudioCache(
      cacheScope(),
      promptLanguage.value,
      fingerprint
    )?.timeline
    if (stored) {
      timelineCache.set(key, stored)
      timelineDraft.value = stored
      timelineDrafting.value = false
      return
    }
    const controller = new AbortController()
    timelineAbort = controller
    timelineDraft.value = null
    if (!input.sessionId.value || !transcript.trim()) {
      timelineDrafting.value = false
      return
    }
    timelineDrafting.value = true
    try {
      const text = await requestFaceChatTemplateDraft({
        sessionId: input.sessionId.value,
        template: 'timeline',
        language: promptLanguage.value,
        zh: isZh.value,
        speakers: faceChatSpeakerList(input.turns.value, input.labelForSpeakerId),
        transcript,
        signal: controller.signal,
      })
      if (mine !== timelineTicket) return
      const parsed = faceChatTimelineFromDraft(text)
      timelineDraft.value = parsed
      if (parsed) {
        timelineCache.set(key, parsed)
        writeFaceChatStudioCache(cacheScope(), promptLanguage.value, fingerprint, {
          timeline: parsed,
        })
      }
    } catch (error) {
      if (mine !== timelineTicket) return
      if (error instanceof DOMException && error.name === 'AbortError') return
      timelineDraft.value = null
    } finally {
      if (mine === timelineTicket) timelineDrafting.value = false
    }
  }

  async function loadVerbatimDraft(): Promise<void> {
    rememberSession()
    const original = faceChatVerbatimLines(input.turns.value, input.labelForSpeakerId)
    const transcript = faceChatPromptTranscript(input.turns.value, input.labelForSpeakerId)
    const fingerprint = faceChatTranscriptFingerprint(transcript)
    const key = [input.sessionId.value, promptLanguage.value, fingerprint].join(':')
    const mine = ++verbatimTicket
    verbatimAbort?.abort()
    verbatimAbort = null
    const cached = verbatimCache.get(key)
    if (cached) {
      verbatimDraft.value = cached
      verbatimDrafting.value = false
      return
    }
    const controller = new AbortController()
    verbatimAbort = controller
    verbatimDraft.value = null
    if (!input.sessionId.value || !transcript.trim()) {
      verbatimDrafting.value = false
      return
    }
    verbatimDrafting.value = true
    try {
      const text = await requestFaceChatTemplateDraft({
        sessionId: input.sessionId.value,
        template: 'verbatim',
        language: promptLanguage.value,
        zh: isZh.value,
        speakers: faceChatSpeakerList(input.turns.value, input.labelForSpeakerId),
        transcript,
        signal: controller.signal,
      })
      if (mine !== verbatimTicket) return
      const parsed = faceChatVerbatimFromDraft(text, original)
      verbatimDraft.value = parsed
      if (parsed) verbatimCache.set(key, parsed)
    } catch (error) {
      if (mine !== verbatimTicket) return
      if (error instanceof DOMException && error.name === 'AbortError') return
      verbatimDraft.value = null
    } finally {
      if (mine === verbatimTicket) verbatimDrafting.value = false
    }
  }

  watch(
    () =>
      [
        promptLanguage.value,
        input.template.value,
        input.sessionId.value,
        input.fileId.value,
        faceChatPromptTranscript(input.turns.value, input.labelForSpeakerId),
      ] as const,
    () => {
      void loadTemplateDraft()
    },
    { immediate: true }
  )

  watch(
    () =>
      [
        promptLanguage.value,
        input.sessionId.value,
        input.fileId.value,
        faceChatPromptTranscript(input.turns.value, input.labelForSpeakerId),
      ] as const,
    () => {
      void loadTimelineDraft()
      if (input.includeVerbatim !== false) void loadVerbatimDraft()
    },
    { immediate: true }
  )

  function retryDrafts(): void {
    draftCache.clear()
    timelineCache.clear()
    clearFaceChatStudioDrafts(cacheScope(), promptLanguage.value, transcriptKey())
    void loadTemplateDraft()
    void loadTimelineDraft()
    if (input.includeVerbatim !== false) {
      verbatimCache.clear()
      void loadVerbatimDraft()
    }
  }

  onBeforeUnmount(() => {
    draftAbort?.abort()
    timelineAbort?.abort()
    verbatimAbort?.abort()
  })

  return {
    drafted,
    drafting,
    timelineDrafting,
    verbatimDrafting,
    timelineDraft,
    verbatimDraft,
    retryDrafts,
  }
}
