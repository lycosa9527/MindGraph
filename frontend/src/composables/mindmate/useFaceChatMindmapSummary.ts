/**
 * Generate a MindGraph mind-map summary from the saved face-chat transcript.
 * Generated maps are cached so reopening the same transcript does not regenerate.
 */
import { type Ref, onBeforeUnmount, ref, watch } from 'vue'

import { useLanguage } from '@/composables/core/useLanguage'
import {
  type FaceChatMindmapSpec,
  faceChatMindmapSourceText,
  faceChatMindmapSpecRightOnly,
  requestFaceChatMindmapSummary,
} from '@/utils/seminarFaceChatMindmap'
import {
  type FaceChatStudioCacheScope,
  faceChatTranscriptFingerprint,
  readFaceChatStudioCache,
  writeFaceChatStudioCache,
} from '@/utils/seminarFaceChatStudioCache'
import type { VoiceNotesTurn } from '@/utils/voiceNotesTranscript'

export function useFaceChatMindmapSummary(input: {
  turns: Ref<VoiceNotesTurn[]>
  sessionId: Ref<string>
  fileId: Ref<string>
  title: Ref<string>
  labelForSpeakerId: (speakerId: number) => string
}): {
  mindmapSpec: Ref<FaceChatMindmapSpec | null>
  mindmapGenerating: Ref<boolean>
  mindmapFailed: Ref<boolean>
  retryMindmap: () => void
} {
  const { promptLanguage } = useLanguage()
  const mindmapSpec = ref<FaceChatMindmapSpec | null>(null)
  const mindmapGenerating = ref(false)
  const mindmapFailed = ref(false)
  const cache = new Map<string, FaceChatMindmapSpec>()
  let ticket = 0
  let abort: AbortController | null = null

  function cacheScope(): FaceChatStudioCacheScope {
    return { sessionId: input.sessionId.value, fileId: input.fileId.value }
  }

  function remember(key: string, spec: FaceChatMindmapSpec, fingerprint: string): void {
    const rightOnly = faceChatMindmapSpecRightOnly(spec)
    cache.set(key, rightOnly)
    writeFaceChatStudioCache(cacheScope(), promptLanguage.value, fingerprint, {
      mindmap: rightOnly,
    })
    mindmapSpec.value = rightOnly
    mindmapFailed.value = false
  }

  async function loadMindmap(): Promise<void> {
    const transcript = faceChatMindmapSourceText(input.turns.value, input.labelForSpeakerId)
    const fingerprint = faceChatTranscriptFingerprint(transcript)
    const key = [input.sessionId.value, promptLanguage.value, fingerprint].join(':')
    const mine = ++ticket
    abort?.abort()
    abort = null
    const cached = cache.get(key)
    if (cached) {
      mindmapSpec.value = faceChatMindmapSpecRightOnly(cached)
      mindmapGenerating.value = false
      mindmapFailed.value = false
      return
    }
    const stored = readFaceChatStudioCache(cacheScope(), promptLanguage.value, fingerprint)?.mindmap
    if (stored) {
      cache.set(key, faceChatMindmapSpecRightOnly(stored))
      mindmapSpec.value = cache.get(key) ?? stored
      mindmapGenerating.value = false
      mindmapFailed.value = false
      return
    }
    mindmapSpec.value = null
    mindmapFailed.value = false
    if (!transcript) {
      mindmapGenerating.value = false
      mindmapFailed.value = true
      return
    }
    const controller = new AbortController()
    abort = controller
    mindmapGenerating.value = true
    try {
      const generated = await requestFaceChatMindmapSummary({
        transcript,
        title: input.title.value,
        language: promptLanguage.value,
        signal: controller.signal,
      })
      if (mine !== ticket) return
      remember(key, generated, fingerprint)
    } catch (error) {
      if (mine !== ticket) return
      if (error instanceof DOMException && error.name === 'AbortError') return
      mindmapSpec.value = null
      mindmapFailed.value = true
    } finally {
      if (mine === ticket) mindmapGenerating.value = false
    }
  }

  function retryMindmap(): void {
    const transcript = faceChatMindmapSourceText(input.turns.value, input.labelForSpeakerId)
    cache.clear()
    writeFaceChatStudioCache(
      cacheScope(),
      promptLanguage.value,
      faceChatTranscriptFingerprint(transcript),
      { mindmap: null }
    )
    void loadMindmap()
  }

  watch(
    () =>
      [
        promptLanguage.value,
        input.sessionId.value,
        input.fileId.value,
        input.title.value,
        faceChatMindmapSourceText(input.turns.value, input.labelForSpeakerId),
      ] as const,
    () => {
      void loadMindmap()
    },
    { immediate: true }
  )

  onBeforeUnmount(() => {
    abort?.abort()
  })

  return {
    mindmapSpec,
    mindmapGenerating,
    mindmapFailed,
    retryMindmap,
  }
}
