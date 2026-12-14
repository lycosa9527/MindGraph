<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, ref, useId } from 'vue'

import CoursePlayLine from '@/components/trainingCenter/CoursePlayLine.vue'
import { useLanguage } from '@/composables/core/useLanguage'
import { useNotifications } from '@/composables/core/useNotifications'
import {
  type CenterLesson,
  beatTrainingLesson,
  fetchTrainingLesson,
  playTrainingLesson,
} from '@/utils/trainingCenterApi'
import { notePlayback, seekWithinWatched } from '@/utils/trainingCenterSeek'

interface Playable {
  dispose: () => void
  on: (event: string, handler: () => void) => void
  currentTime: (seconds?: number) => number
  duration: () => number
  pause: () => void
  playbackRate: (rate?: number) => number
}

const props = defineProps<{
  lessonId: string
}>()

const { isZh } = useLanguage()
const notify = useNotifications()
const playerId = `mg-center-${useId().replace(/:/g, '')}`
const lesson = ref<CenterLesson | null>(null)
const slot = ref(0)
const currentMs = ref(0)
const durationMs = ref(0)
const furthestMs = ref(0)
const failed = ref(false)
const sessionId = crypto.randomUUID()
let player: Playable | null = null
let generation = 0
let beatTimer: ReturnType<typeof setInterval> | null = null

const root = ref<HTMLElement | null>(null)
const chapters = computed(() =>
  (lesson.value?.chapters ?? []).map((chapter) => ({
    id: chapter.id,
    title: chapter.title,
    startMs: chapter.start_ms,
  }))
)
const currentChapter = computed(() => {
  let title = ''
  for (const chapter of chapters.value) {
    if (chapter.startMs <= currentMs.value) title = chapter.title
  }
  return title
})

function readSeconds(): number | null {
  if (!player) return null
  const seconds = player.currentTime()
  return Number.isFinite(seconds) ? seconds : null
}

function writeSeconds(seconds: number): void {
  player?.currentTime(seconds)
}

function onTime(): void {
  const seconds = readSeconds()
  if (seconds == null) return
  if (document.visibilityState === 'hidden') {
    player?.pause()
    return
  }
  const current = Math.round(seconds * 1000)
  const decision = notePlayback(current, furthestMs.value)
  furthestMs.value = decision.furthestMs
  currentMs.value = decision.snapToMs ?? current
  if (decision.snapToMs != null) writeSeconds(decision.snapToMs / 1000)
  if (player && player.playbackRate() !== 1) player.playbackRate(1)
}

function onMeta(): void {
  const duration = player?.duration()
  if (duration != null && Number.isFinite(duration) && duration > 0) {
    durationMs.value = Math.round(duration * 1000)
  }
}

function seek(ms: number): void {
  const target = seekWithinWatched(ms, furthestMs.value)
  if (target == null) return
  const seconds = readSeconds()
  if (seconds != null && target + 400 < seconds * 1000) {
    void sendBeat(true)
  }
  writeSeconds(target / 1000)
}

async function sendBeat(force = false): Promise<void> {
  if (!force && document.visibilityState === 'hidden') return
  const seconds = readSeconds()
  if (seconds == null) return
  try {
    const result = await beatTrainingLesson(props.lessonId, sessionId, seconds * 1000)
    furthestMs.value = Math.max(furthestMs.value, result.max_position_ms)
    if (result.snap_to_ms != null) {
      furthestMs.value = result.max_position_ms
      writeSeconds(result.snap_to_ms / 1000)
    }
  } catch (error) {
    const code = error instanceof Error ? error.message : ''
    if (code === 'session_held') {
      player?.pause()
      notify.errorKey('trainingCenter.sessionHeld')
    }
  }
}

async function destroyPlayer(): Promise<void> {
  if (beatTimer) {
    clearInterval(beatTimer)
    beatTimer = null
  }
  if (player) {
    player.dispose()
    player = null
  }
  slot.value = 0
  await nextTick()
}

async function loadPlayer(): Promise<void> {
  const gen = ++generation
  failed.value = false
  await destroyPlayer()
  try {
    const detail = await fetchTrainingLesson(props.lessonId)
    if (gen !== generation) return
    lesson.value = detail
    furthestMs.value = detail.max_position_ms
    durationMs.value = detail.duration_ms
    if (!detail.has_video) {
      failed.value = true
      notify.errorKey('trainingCenter.noVideo')
      return
    }
    const token = await playTrainingLesson(props.lessonId)
    if (gen !== generation) return
    slot.value = gen
    await nextTick()
    const loaded = await import('tcplayer.js')
    await import('tcplayer.js/dist/tcplayer.min.css')
    if (gen !== generation) return
    const factory = loaded.default as unknown as (
      id: string,
      options: Record<string, unknown>
    ) => Playable
    player = factory(playerId, {
      fileID: token.fileId,
      appID: token.appId,
      psign: token.psign,
      licenseUrl: token.licenseUrl,
      licenseKey: token.licenseKey,
      language: isZh.value ? 'zh-CN' : 'en',
      autoplay: false,
      width: '100%',
      height: '100%',
      playbackRates: [],
      controlBar: { progressControl: false, playbackRateMenuButton: false },
      userActions: { hotkeys: false },
    })
    player.on('loadedmetadata', onMeta)
    player.on('timeupdate', onTime)
    player.on('ratechange', onTime)
    beatTimer = setInterval(() => {
      void sendBeat()
    }, 15000)
    void sendBeat()
  } catch {
    if (gen === generation) {
      failed.value = true
      notify.errorKey('trainingCenter.playFailed')
    }
  }
}

function onVisibility(): void {
  if (document.visibilityState !== 'hidden') return
  void sendBeat(true)
  player?.pause()
}

function onKey(event: KeyboardEvent): void {
  if (!root.value?.contains(event.target instanceof Node ? event.target : null)) return
  const forward =
    event.key === 'ArrowRight' || event.key === 'End' || event.key === 'l' || event.key === 'L'
  if (!forward && !/^[0-9]$/.test(event.key)) return
  event.preventDefault()
  event.stopPropagation()
}

onMounted(() => {
  document.addEventListener('visibilitychange', onVisibility)
  window.addEventListener('keydown', onKey, true)
  void loadPlayer()
})

onBeforeUnmount(() => {
  generation += 1
  document.removeEventListener('visibilitychange', onVisibility)
  window.removeEventListener('keydown', onKey, true)
  void (async () => {
    await sendBeat(true)
    await destroyPlayer()
  })()
})
</script>

<template>
  <div
    ref="root"
    class="course-player"
  >
    <h2 v-if="lesson">{{ lesson.course_title }} · {{ lesson.title }}</h2>
    <div
      class="course-player-stage"
      :class="{ 'is-empty': failed && !slot }"
    >
      <video
        v-if="slot"
        :id="playerId"
        :key="slot"
        class="course-player-video"
        preload="auto"
        playsinline
      />
    </div>
    <CoursePlayLine
      :duration-ms="durationMs"
      :current-ms="currentMs"
      :furthest-ms="furthestMs"
      :chapters="chapters"
      @seek="seek"
    />
    <p
      v-if="currentChapter"
      class="course-player-chapter"
    >
      {{ currentChapter }}
    </p>
    <ul
      v-if="chapters.length"
      class="course-player-chapters"
    >
      <li
        v-for="chapter in chapters"
        :key="chapter.id"
      >
        <button
          type="button"
          :disabled="chapter.startMs > furthestMs"
          @click="seek(chapter.startMs)"
        >
          {{ chapter.title }}
        </button>
      </li>
    </ul>
  </div>
</template>

<style scoped>
.course-player h2 {
  margin: 0 0 12px;
  font-size: 18px;
}

.course-player-stage {
  position: relative;
  width: min(100%, 960px);
  aspect-ratio: 16 / 9;
  background: #1c1917;
}

.course-player-stage.is-empty {
  background: #e7e5e4;
}

.course-player-video {
  width: 100%;
  height: 100%;
}

.course-player-chapter {
  margin: 8px 0 0;
}

.course-player-chapters {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  margin: 8px 0 0;
  padding: 0;
  list-style: none;
}

.course-player-chapters button:disabled {
  opacity: 0.45;
}
</style>
