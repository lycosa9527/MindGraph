<script setup lang="ts">
/**
 * Plays the slide voiceover and a quieter music bed. The next slide replaces both.
 * Voice follows voiceAutoplay on its own, so a quiet music bed still speaks the line.
 */
import { computed, nextTick, onUnmounted, ref, watch } from 'vue'

import { courseAssetUrl, coursePackFile } from '@/composables/training/coursePackCache'
import type { TrainingCourseStep } from '@/types/training'
import { apiRequest } from '@/utils/apiClient'

const MUSIC_VOLUME = 0.35

const props = withDefaults(
  defineProps<{
    step: TrainingCourseStep | null
    /** Music bed. */
    autoplay?: boolean
    voiceAutoplay?: boolean
  }>(),
  { autoplay: true, voiceAutoplay: false }
)

const emit = defineEmits<{
  playing: [value: boolean]
}>()

const musicRef = ref<HTMLAudioElement | null>(null)
const voiceSrc = computed(() => courseAssetUrl(props.step?.voice_url))
const musicSrc = computed(() => courseAssetUrl(props.step?.music_url))
let voiceAudio: HTMLAudioElement | null = null
let voiceLoaded = ''
let voiceOwned = ''
let voiceOwnedFor = ''
let voiceRescue = ''
let voiceGen = 0

function audioType(url: string): string {
  const path = url.split('?')[0].toLowerCase()
  if (path.endsWith('.wav')) return 'audio/wav'
  if (path.endsWith('.m4a')) return 'audio/mp4'
  if (path.endsWith('.webm')) return 'audio/webm'
  return 'audio/mpeg'
}

function releaseOwned(): void {
  if (!voiceOwned) return
  URL.revokeObjectURL(voiceOwned)
  voiceOwned = ''
  voiceOwnedFor = ''
}

function playableVoiceSrc(url: string): string {
  const file = coursePackFile(url)
  if (!file || file.type.startsWith('audio/')) {
    if (voiceOwnedFor && voiceOwnedFor !== url) releaseOwned()
    return voiceSrc.value
  }
  if (voiceOwned && voiceOwnedFor === url) return voiceOwned
  releaseOwned()
  voiceOwned = URL.createObjectURL(new Blob([file], { type: audioType(url) }))
  voiceOwnedFor = url
  return voiceOwned
}

function ensureVoice(): HTMLAudioElement {
  if (voiceAudio) return voiceAudio
  const audio = new Audio()
  audio.preload = 'auto'
  audio.addEventListener('play', () => emit('playing', true))
  audio.addEventListener('ended', () => {
    audio.currentTime = 0
    emit('playing', false)
  })
  audio.addEventListener('error', () => {
    const src = (props.step?.voice_url || '').trim()
    if (!src || voiceLoaded.startsWith('blob:')) return
    rescueVoice(src)
  })
  voiceAudio = audio
  return audio
}

function haltVoice(): void {
  voiceGen += 1
  voiceRescue = ''
  voiceAudio?.pause()
}

function rescueVoice(src: string): void {
  if (!src || voiceRescue === src || voiceLoaded.startsWith('blob:')) return
  voiceRescue = src
  void speakFetched(src)
}

async function speakFetched(src: string): Promise<void> {
  const gen = voiceGen
  try {
    const response = await apiRequest(src)
    if (!response.ok || gen !== voiceGen || (props.step?.voice_url || '').trim() !== src) {
      if (gen === voiceGen) emit('playing', false)
      return
    }
    const bytes = await response.blob()
    const objectUrl = URL.createObjectURL(new Blob([bytes], { type: audioType(src) }))
    if (gen !== voiceGen) {
      URL.revokeObjectURL(objectUrl)
      return
    }
    if (voiceOwned && voiceOwned !== objectUrl) URL.revokeObjectURL(voiceOwned)
    voiceOwned = objectUrl
    voiceOwnedFor = src
    const audio = ensureVoice()
    voiceLoaded = objectUrl
    audio.src = objectUrl
    audio.volume = 1
    await audio.play()
  } catch {
    if (gen === voiceGen) emit('playing', false)
  }
}

function startVoice(): void {
  const raw = (props.step?.voice_url || '').trim()
  const src = raw ? playableVoiceSrc(raw) : ''
  if (!props.voiceAutoplay || !src) {
    haltVoice()
    emit('playing', false)
    return
  }
  voiceGen += 1
  voiceRescue = ''
  const audio = ensureVoice()
  if (voiceLoaded !== src) {
    voiceLoaded = src
    audio.src = src
  }
  audio.volume = 1
  void audio.play().catch(() => {
    if (!src.startsWith('blob:')) rescueVoice(raw)
    else emit('playing', false)
  })
}

function stop(element: HTMLAudioElement | null): void {
  if (!element) return
  element.pause()
  if (element.src) element.currentTime = 0
}

async function toggleVoice(): Promise<void> {
  const audio = voiceAudio
  if (!audio?.src) return
  if (!audio.paused) {
    audio.pause()
    audio.currentTime = 0
    return
  }
  audio.volume = 1
  try {
    await audio.play()
  } catch {
    const raw = (props.step?.voice_url || '').trim()
    if (raw) await speakFetched(raw)
  }
}

defineExpose({ toggleVoice })

function startMusic(): void {
  void nextTick().then(() => {
    const music = musicRef.value
    if (!music || !props.autoplay || !musicSrc.value) {
      stop(music)
      return
    }
    music.volume = MUSIC_VOLUME
    void music.play().catch(() => undefined)
  })
}

onUnmounted(() => {
  haltVoice()
  releaseOwned()
})

watch(
  () => `${props.step?.id ?? ''}|${voiceSrc.value}|${props.voiceAutoplay}`,
  () => {
    void startVoice()
  },
  { immediate: true }
)

watch(
  () => `${props.step?.id ?? ''}|${musicSrc.value}|${props.autoplay}`,
  () => {
    void startMusic()
  },
  { immediate: true }
)
</script>

<template>
  <audio
    v-if="musicSrc"
    ref="musicRef"
    :src="musicSrc"
    loop
    preload="auto"
  />
</template>
