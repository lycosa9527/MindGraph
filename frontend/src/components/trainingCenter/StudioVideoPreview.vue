<script setup lang="ts">
import { onBeforeUnmount, onMounted, ref, watch } from 'vue'

import { watchDebounced } from '@vueuse/core'

import type Hls from 'hls.js'

import I18nText from '@/components/common/I18nText.vue'
import { useLanguage } from '@/composables/core/useLanguage'
import { type StudioCue, previewPath } from '@/utils/trainingCenterStudio'

const props = defineProps<{
  source: 'jobs' | 'lessons'
  video: { id: string; title: string; duration_ms: number }
  poster?: string
  cues: (StudioCue & { end_ms?: number })[] | null
}>()
const { t } = useLanguage()
const player = ref<HTMLVideoElement>()
const failed = ref(false)
let stream: Hls | undefined
let track: TextTrack | undefined
let version = 0

function updateCaptions(): void {
  const video = player.value
  if (!video || !video.addTextTrack || typeof VTTCue === 'undefined') return
  if (!track) {
    track = video.addTextTrack('captions', t('trainingCenter.study.transcript'))
    track.mode = 'showing'
  }
  const mode = track.mode
  if (mode === 'disabled') track.mode = 'hidden'
  while (track.cues?.length) track.removeCue(track.cues[0])
  const rows = props.cues ?? []
  for (const [i, row] of rows.entries()) {
    const end = row.end_ms ?? rows[i + 1]?.start_ms ?? props.video.duration_ms
    track.addCue(new VTTCue(row.start_ms / 1000, end / 1000, row.text))
  }
  track.mode = mode
}

async function load(): Promise<void> {
  const video = player.value
  if (!video) return
  const current = ++version
  stream?.destroy()
  failed.value = false
  const url = previewPath(props.source, props.video.id)
  try {
    const { default: HlsPlayer } = await import('hls.js')
    if (current !== version) return
    if (HlsPlayer.isSupported()) {
      stream = new HlsPlayer({ maxBufferLength: 20 })
      stream.on(HlsPlayer.Events.ERROR, (_, event) => {
        if (event.fatal && current === version) failed.value = true
      })
      stream.loadSource(url)
      stream.attachMedia(video)
    } else {
      video.src = url
    }
  } catch {
    if (current === version) failed.value = true
  }
}

function seek(ms: number) {
  if (player.value) player.value.currentTime = ms / 1000
}
defineExpose({ seek })
watchDebounced(() => props.cues, updateCaptions, { debounce: 300 })
watch(() => props.video.id, load)
onMounted(load)
onBeforeUnmount(() => {
  version++
  stream?.destroy()
})
</script>

<template>
  <div class="studio-preview">
    <video
      ref="player"
      :aria-label="video.title"
      :poster="poster"
      controls
      playsinline
      preload="metadata"
      @loadedmetadata="updateCaptions"
      @error="failed = true"
    />
    <div
      v-if="failed"
      role="alert"
      class="form-actions"
    >
      <I18nText k="trainingCenter.noVideo" />
      <button
        type="button"
        class="secondary"
        @click="load"
      >
        <I18nText k="trainingCenter.retry" />
      </button>
    </div>
  </div>
</template>

<style scoped>
.studio-preview video {
  display: block;
  width: 100%;
  max-height: 40vh;
  aspect-ratio: 16 / 9;
  border-radius: 10px;
  background: #101727;
}
</style>
