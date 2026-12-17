import { computed, onBeforeUnmount, onMounted, ref, shallowRef, watch } from 'vue'

import { useElementSize } from '@vueuse/core'

import type { LessonCue } from '@/utils/trainingCenterStudy'

import {
  captionTranslationLocales,
  chromeCanTranslate,
  chromeTranslatorTag,
} from './courseCaptionLanguages'

interface LanguagePair {
  sourceLanguage: string
  targetLanguage: string
}

interface LocalTranslator {
  translate: (text: string) => Promise<string>
  destroy: () => void
}

interface TranslatorApi {
  availability: (pair: LanguagePair) => Promise<string>
  create: (options: LanguagePair & { signal: AbortSignal }) => Promise<LocalTranslator>
}

function pair(targetLanguage: string): LanguagePair {
  return { sourceLanguage: 'zh', targetLanguage }
}

function cueText(text: string): string {
  return text.replaceAll('&', '&amp;').replaceAll('<', '&lt;').replaceAll('>', '&gt;')
}

/** A single native track works in fullscreen. Translation never sends lesson text off-device. */
export function useCourseSubtitles(
  video: () => HTMLVideoElement | null,
  source: () => LessonCue[] | undefined,
  activeId: () => number | undefined,
  label: string,
  controlsVisible: () => boolean
) {
  const { height } = useElementSize(video)
  const api = (globalThis as typeof globalThis & { Translator?: TranslatorApi }).Translator
  const enabled = ref(true)
  const language = ref('zh')
  const targets = shallowRef<{ code: string; nativeName: string }[]>([])
  const state = ref<'idle' | 'loading' | 'error'>('idle')
  const translated = new Map<number, string>()
  const track = shallowRef<TextTrack>()
  const ready = computed(() => !!track.value && !!source()?.length)
  let owner: HTMLVideoElement | undefined
  let nativeTrack: TextTrack | undefined
  let cues: VTTCue[] = []
  let controller: AbortController | undefined
  let translator: LocalTranslator | undefined
  let running: LocalTranslator | undefined

  onMounted(async () => {
    if (!api || typeof VTTCue === 'undefined') return
    const choices = captionTranslationLocales()
    const supported = await Promise.all(
      choices.map(async ({ tag }) => {
        try {
          const result = await api.availability(pair(tag))
          return ['available', 'downloadable', 'downloading'].includes(result)
        } catch {
          return false
        }
      })
    )
    targets.value = choices
      .filter((_, index) => supported[index])
      .map(({ code, nativeName }) => ({ code, nativeName }))
  })

  function reset() {
    controller?.abort()
    translator?.destroy()
    translator = undefined
    const original = source()
    for (const index of translated.keys()) {
      if (cues[index] && original?.[index]) cues[index].text = cueText(original[index].text)
    }
    translated.clear()
    language.value = 'zh'
    state.value = 'idle'
  }

  async function translateWindow() {
    const session = translator
    const original = source()
    if (!session || !original || running === session) return
    running = session
    try {
      // Re-evaluate the current window after every line so a map jump takes priority.
      while (translator === session) {
        const id = activeId()
        const index =
          id == null
            ? 0
            : Math.max(
                0,
                original.findIndex((row) => row.id === id)
              )
        let cursor = index
        while (cursor < index + 16 && translated.has(cursor)) cursor++
        const next = original[cursor]
        if (!next || cursor >= index + 16) break
        const result = await session.translate(next.text)
        if (translator !== session) return
        const text = cueText(result.trim() || next.text)
        translated.set(cursor, text)
        if (cues[cursor]) cues[cursor].text = text
        state.value = 'idle'
      }
    } catch {
      if (translator === session) {
        reset()
        state.value = 'error'
      }
    } finally {
      if (running === session) running = undefined
    }
  }

  async function chooseLanguage(code: string) {
    reset()
    enabled.value = true
    if (code === 'zh' || !api || !chromeCanTranslate(code)) return
    language.value = code
    state.value = 'loading'
    controller = new AbortController()
    const { signal } = controller
    try {
      // Creation may download a language pack and must start inside the user's gesture.
      const session = await api.create({ ...pair(chromeTranslatorTag(code)), signal })
      if (signal.aborted) {
        session.destroy()
        return
      }
      translator = session
      await translateWindow()
    } catch {
      if (!signal.aborted) {
        reset()
        state.value = 'error'
      }
    }
  }

  watch(activeId, translateWindow)
  watch(source, reset)
  onBeforeUnmount(reset)
  watch(
    [video, source],
    ([element, original], _, cleanup) => {
      if (!element || !original || typeof VTTCue === 'undefined' || !element.addTextTrack) return
      if (owner !== element || !nativeTrack) {
        owner = element
        nativeTrack = element.addTextTrack('captions', label, 'zh')
      }
      const captions = nativeTrack
      track.value = captions
      captions.mode = enabled.value ? 'showing' : 'disabled'
      cues = original.map((row, i) => {
        const cue = new VTTCue(
          row.start_ms / 1000,
          row.end_ms / 1000,
          translated.get(i) ?? cueText(row.text)
        )
        captions.addCue(cue)
        return cue
      })
      const sync = () => {
        enabled.value = captions.mode === 'showing'
      }
      element.textTracks.addEventListener('change', sync)
      cleanup(() => {
        element.textTracks.removeEventListener('change', sync)
        for (const cue of cues) captions.removeCue(cue)
        captions.mode = 'disabled'
        track.value = undefined
        cues = []
      })
    },
    { immediate: true }
  )
  watch(enabled, (show) => {
    if (track.value) track.value.mode = show ? 'showing' : 'disabled'
  })
  // Native WebVTT uses line offsets from the bottom. Leave room for the in-video row.
  watch(
    [track, source, activeId, height, controlsVisible],
    () => {
      const index = source()?.findIndex((row) => row.id === activeId())
      if (index == null || !cues[index]) return
      const lineHeight = Math.max(10, height.value * 0.05)
      cues[index].line = controlsVisible() ? -1 - Math.ceil(72 / lineHeight) : 'auto'
    },
    { immediate: true, flush: 'post' }
  )

  return { ready, enabled, language, targets, state, chooseLanguage }
}
