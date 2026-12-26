<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, ref, shallowRef, useId } from 'vue'
import { onBeforeRouteLeave, onBeforeRouteUpdate, useRouter } from 'vue-router'

import { useElementSize } from '@vueuse/core'

import { ArrowLeft, ArrowRight, CheckCircle2, ListVideo, VideoOff } from '@lucide/vue'

import I18nText from '@/components/common/I18nText.vue'
import CourseStudyTabs from '@/components/trainingCenter/CourseStudyTabs.vue'
import CourseSyllabus from '@/components/trainingCenter/CourseSyllabus.vue'
import CourseVideoControls from '@/components/trainingCenter/CourseVideoControls.vue'
import { useLanguage } from '@/composables/core/useLanguage'
import { useNotifications } from '@/composables/core/useNotifications'
import {
  type CenterLesson,
  fetchTrainingLesson,
  playTrainingLesson,
  trainingLessonMediaPath,
} from '@/utils/trainingCenterApi'
import { CdnSegmentLoader } from '@/utils/trainingCenterCdnSegment'
import { consumeLessonAutoplay, lessonLocation } from '@/utils/trainingCenterNavigation'
import { COURSE_SPEEDS, type CourseMedia, trackLesson } from '@/utils/trainingCenterPlayback'
import {
  LESSON_QUIZ_SIZE,
  type LessonUpdate,
  mergeQuizProgress,
  quizPending,
} from '@/utils/trainingCenterProgress'
import { replayKey } from '@/utils/trainingCenterSeek'
import { type LessonStudy, activeCue } from '@/utils/trainingCenterStudy'

const props = withDefaults(
  defineProps<{ lessonId: string; courseId?: string; siblings?: CenterLesson[] }>(),
  { siblings: () => [] }
)
const emit = defineEmits<{
  back: []
  restore: []
  progress: [id: string, result: LessonUpdate]
}>()
const router = useRouter()
const autoplay = consumeLessonAutoplay(router.options.history, props.lessonId)
const { isZh } = useLanguage()
const notify = useNotifications()
const playerId = `mg-center-${useId().replace(/:/g, '')}`
const root = ref<HTMLElement>()
const { width } = useElementSize(root)
const expanded = ref<boolean>()
const showOutline = computed(() => expanded.value ?? width.value >= 850)
const lesson = ref<CenterLesson | null>(null)
const slot = ref(0)
const loading = ref(true)
const failure = ref('')
const saveError = ref(false)
const currentMs = ref(0)
const furthestMs = ref(0)
const ranges = ref<[number, number][]>()
const stage = ref<HTMLElement>()
const videoElement = ref<HTMLVideoElement | null>(null)
const studyTabs = ref<InstanceType<typeof CourseStudyTabs>>()
const study = shallowRef<LessonStudy>()
const activeId = computed(() => activeCue(study.value?.cues ?? [], currentMs.value)?.id)
const hasStudyTools = computed(
  () => lesson.value?.playback === 'file' && lesson.value.has_video && !!lesson.value.watched_ranges
)
const heights = ref<number[]>([])
let stream: import('hls.js').default | undefined
let playback: ReturnType<typeof trackLesson> | undefined
let generation = 0

const catalog = computed(() => {
  const current = lesson.value
  if (!current) return props.siblings
  if (!props.siblings.length) return [current]
  return props.siblings.map((item) =>
    item.id === current.id ? { ...current, lecture_title: item.lecture_title } : item
  )
})
const index = computed(() => catalog.value.findIndex((item) => item.id === props.lessonId))
const previous = computed(() =>
  catalog.value
    .slice(0, index.value)
    .reverse()
    .find((item) => item.has_video)
)
const next = computed(() => catalog.value.slice(index.value + 1).find((item) => item.has_video))
const chapter = computed(() => {
  let active
  for (const item of lesson.value?.chapters ?? []) {
    if (item.start_ms > currentMs.value) break
    active = item
  }
  return active
})

function openLesson(id: string): void {
  if (id !== props.lessonId) void router.push(lessonLocation(id, props.courseId))
  else if (lesson.value && quizPending(lesson.value)) void studyTabs.value?.showQuiz()
}

async function onEnded() {
  if (!lesson.value?.quiz_required) return
  const tabs = studyTabs.value
  const video = videoElement.value as
    | (HTMLVideoElement & {
        webkitDisplayingFullscreen?: boolean
        webkitExitFullscreen?: () => void
      })
    | null
  try {
    if (document.fullscreenElement && stage.value?.contains(document.fullscreenElement)) {
      await document.exitFullscreen()
    } else if (video?.webkitDisplayingFullscreen) video.webkitExitFullscreen?.()
  } catch {
    // Some native players have already begun leaving fullscreen when ended fires.
  }
  if (tabs === studyTabs.value) await tabs?.showQuiz()
}

function reportProgress(update: LessonUpdate) {
  const current = lesson.value
  if (!current) return
  Object.assign(current, update)
  emit('progress', current.id, update)
}

function completeQuiz(correct: number) {
  if (!lesson.value?.video_complete) return
  reportProgress({
    video_complete: true,
    complete: true,
    quiz_score: correct,
    quiz_answered: LESSON_QUIZ_SIZE,
  })
}

function onKey(event: KeyboardEvent): void {
  if (event.target instanceof HTMLElement && event.target.closest('button, select, input')) return
  if (event.altKey || event.ctrlKey || event.metaKey || !playback) return
  const target = replayKey(event.key, currentMs.value, furthestMs.value, ranges.value)
  if (target == null) return
  event.preventDefault()
  event.stopPropagation()
  playback.seek(target)
}

async function jumpToNode(id: string, revision: string): Promise<boolean> {
  return playback ? playback.jumpToNode(id, revision) : false
}

function selectSpeed(rate: number) {
  if (videoElement.value && COURSE_SPEEDS.includes(rate)) videoElement.value.playbackRate = rate
}

function selectQuality(height: number) {
  if (!stream) return
  const index = stream.levels.findIndex((level) => level.height === height)
  if (height === -1 || index >= 0) stream.nextLevel = height === -1 ? -1 : index
}

function bindFile(video: HTMLVideoElement, release?: () => void): CourseMedia {
  return {
    dispose() {
      release?.()
      video.pause()
      video.removeAttribute('src')
      video.load()
    },
    on(event, handler) {
      video.addEventListener(event, handler)
    },
    currentTime(seconds) {
      if (seconds != null) video.currentTime = seconds
      return video.currentTime
    },
    duration: () => video.duration,
    play: () => video.play(),
    pause: () => video.pause(),
    playbackRate(rate) {
      if (rate != null) video.playbackRate = rate
      return video.playbackRate
    },
  }
}

async function openMedia(detail: CenterLesson, gen: number): Promise<CourseMedia | undefined> {
  const video = document.getElementById(playerId)
  if (!(video instanceof HTMLVideoElement)) return
  if (detail.playback === 'file') {
    const playlist = `${trainingLessonMediaPath(detail.id)}/index.m3u8`
    const { default: Hls } = await import('hls.js')
    if (gen !== generation) return
    if (Hls.isSupported()) {
      const hls = new Hls({
        maxBufferLength: 120,
        maxMaxBufferLength: 120,
        backBufferLength: 30,
        startFragPrefetch: false,
        fLoader: CdnSegmentLoader,
        xhrSetup(xhr) {
          xhr.withCredentials = true
        },
      })
      hls.on(Hls.Events.ERROR, (_event, data) => {
        if (data.fatal && gen === generation) failed()
      })
      stream = hls
      hls.on(Hls.Events.MANIFEST_PARSED, () => {
        if (gen !== generation) return
        heights.value = [480, 720, 1080].filter((height) =>
          hls.levels.some((level) => level.height === height)
        )
      })
      hls.loadSource(playlist)
      hls.attachMedia(video)
      return bindFile(video, () => hls.destroy())
    }
    if (!video.canPlayType('application/vnd.apple.mpegurl')) return
    video.src = playlist
    return bindFile(video)
  }
  const token = await playTrainingLesson(detail.id)
  if (gen !== generation) return
  const loaded = await import('tcplayer.js')
  await import('tcplayer.js/dist/tcplayer.min.css')
  if (gen !== generation) return
  const factory = loaded.default as unknown as (
    id: string,
    options: Record<string, unknown>
  ) => CourseMedia
  return factory(playerId, {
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
    controlBar: { progressControl: true, playbackRateMenuButton: false },
    userActions: { hotkeys: false },
  })
}

function failed(): void {
  if (failure.value) return
  failure.value = 'trainingCenter.playFailed'
  playback?.hide()
}

async function startPlayback(media: CourseMedia, gen: number): Promise<void> {
  try {
    await media.play()
  } catch (error) {
    // Browser autoplay policy or an interrupted start leaves the normal Play control available.
    if (
      (error instanceof DOMException || error instanceof Error) &&
      (error.name === 'NotAllowedError' || error.name === 'AbortError')
    )
      return
    if (gen === generation) failed()
  }
}

async function loadPlayer(start = false): Promise<void> {
  const gen = ++generation
  stream = undefined
  heights.value = []
  loading.value = true
  failure.value = ''
  saveError.value = false
  if (playback) {
    await playback.leave()
    if (gen !== generation) return
    playback.dispose()
    playback = undefined
  }
  slot.value = 0
  try {
    const detail = await fetchTrainingLesson(props.lessonId)
    if (gen !== generation) return
    lesson.value = detail
    // Keep the reused syllabus current even if the learner never presses Play.
    emit('progress', detail.id, detail)
    currentMs.value = 0
    furthestMs.value = detail.max_position_ms
    ranges.value = detail.watched_ranges
    if (!detail.has_video) {
      failure.value = 'trainingCenter.noVideo'
      return
    }
    slot.value = gen
    await nextTick()
    if (gen !== generation) return
    const media = await openMedia(detail, gen)
    if (gen !== generation) {
      media?.dispose()
      return
    }
    if (!media) return failed()
    media.on('error', () => {
      if (gen === generation) failed()
    })
    playback = trackLesson(media, detail, {
      position(current, furthest, watched) {
        currentMs.value = current
        furthestMs.value = furthest
        ranges.value = watched
      },
      saved(result) {
        saveError.value = false
        if (lesson.value) reportProgress(mergeQuizProgress(lesson.value, result))
      },
      ended: onEnded,
      failed(held) {
        if (held) failure.value = 'trainingCenter.playbackBusy'
        else saveError.value = true
      },
    })
    if (start && !document.hidden && !failure.value && !quizPending(detail)) {
      void startPlayback(media, gen)
    }
  } catch {
    if (gen === generation) failed()
  } finally {
    if (gen === generation) loading.value = false
  }
}

function onVisibility(): void {
  if (document.hidden) playback?.hide()
}
function onPageHide(): void {
  void playback?.leave()
}
function onPageShow(event: PageTransitionEvent): void {
  if (!event.persisted) return
  // pagehide released the previous clock. Restore a fresh bookmark without autoplay.
  emit('restore')
  void loadPlayer()
}
async function leave(): Promise<void> {
  await playback?.leave()
  if (saveError.value) notify.errorKey('trainingCenter.saveFailed')
}
onBeforeRouteLeave(leave)
onBeforeRouteUpdate(async (to, from) => {
  if (to.params.lessonId !== from.params.lessonId) await leave()
})
onMounted(() => {
  document.addEventListener('visibilitychange', onVisibility)
  window.addEventListener('pagehide', onPageHide)
  window.addEventListener('pageshow', onPageShow)
  void loadPlayer(autoplay)
})
onBeforeUnmount(() => {
  generation += 1
  document.removeEventListener('visibilitychange', onVisibility)
  window.removeEventListener('pagehide', onPageHide)
  window.removeEventListener('pageshow', onPageShow)
  playback?.dispose()
})
</script>

<template>
  <div ref="root">
    <header class="classroom-head">
      <button
        type="button"
        class="back"
        @click="$emit('back')"
      >
        <ArrowLeft :size="17" /><I18nText k="trainingCenter.back" />
      </button>
      <span class="course-name">{{ lesson?.course_title }}</span>
      <button
        type="button"
        class="toggle"
        :aria-expanded="showOutline"
        :aria-controls="`${playerId}-outline`"
        @click="expanded = !showOutline"
      >
        <ListVideo :size="18" /><I18nText k="trainingCenter.catalog" />
      </button>
    </header>
    <div
      class="workspace"
      :class="{ split: showOutline && width >= 850 }"
    >
      <section class="theater">
        <div
          ref="stage"
          class="stage"
          @keydown.capture="onKey"
        >
          <video
            v-if="slot"
            :id="playerId"
            ref="videoElement"
            :key="slot"
            class="media"
            :aria-label="lesson?.title"
            preload="metadata"
            playsinline
            :controls="lesson?.playback === 'file' && !hasStudyTools"
            :tabindex="hasStudyTools ? 0 : undefined"
            controlslist="nodownload noplaybackrate noremoteplayback"
            disablepictureinpicture
            @contextmenu.prevent
          />
          <CourseVideoControls
            v-if="hasStudyTools && stage && videoElement && lesson && !loading && !failure"
            :key="`controls-${slot}`"
            :stage="stage"
            :video="videoElement"
            :current-ms="currentMs"
            :duration-ms="lesson.duration_ms"
            :ranges="ranges"
            :cues="study?.cues"
            :active-id="activeId"
            :heights="heights"
            @quality="selectQuality"
            @speed="selectSpeed"
            @seek="playback?.seek($event)"
          />
          <div
            v-if="loading"
            class="overlay"
            role="status"
          >
            <I18nText k="certification.loading" />
          </div>
          <div
            v-else-if="failure"
            class="overlay"
            role="alert"
          >
            <VideoOff :size="25" />
            <I18nText :k="failure" />
            <button
              class="course-action"
              type="button"
              @click="loadPlayer()"
            >
              <I18nText k="trainingCenter.retry" />
            </button>
          </div>
        </div>
        <div
          v-if="saveError"
          role="alert"
          class="save-alert"
        >
          <I18nText k="trainingCenter.saveFailed" />
          <button
            type="button"
            class="back"
            @click="playback?.retrySave()"
          >
            <I18nText k="trainingCenter.retry" />
          </button>
        </div>
        <template v-if="lesson">
          <CourseStudyTabs
            v-if="hasStudyTools || lesson.quiz_required"
            ref="studyTabs"
            :key="lessonId"
            :lesson="lesson"
            :current-ms="currentMs"
            :furthest-ms="furthestMs"
            :ranges="ranges"
            :active-id="activeId"
            :jump="jumpToNode"
            @study="study = $event"
            @seek="playback?.seek($event)"
            @answered="reportProgress({ quiz_answered: $event })"
            @completed="completeQuiz"
          />
          <div class="context">
            <I18nText
              v-if="index >= 0"
              k="trainingCenter.lessonNumber"
              :params="{ n: index + 1 }"
            />
            <span v-if="chapter">· {{ chapter.title }}</span>
            <span
              v-if="lesson.complete"
              class="complete"
            >
              <CheckCircle2 :size="16" /><I18nText k="trainingCenter.complete" />
            </span>
            <button
              v-else-if="quizPending(lesson)"
              type="button"
              class="back pending"
              @click="studyTabs?.showQuiz()"
            >
              <I18nText k="trainingCenter.quiz.pending" /><ArrowRight :size="16" />
            </button>
          </div>
          <h1>{{ lesson.title }}</h1>
          <p
            v-if="study?.summary"
            class="lesson-summary"
            lang="zh-Hans"
          >
            {{ study.summary }}
          </p>
          <div class="actions">
            <button
              type="button"
              class="back"
              :disabled="!previous"
              @click="previous && openLesson(previous.id)"
            >
              <ArrowLeft :size="17" /><I18nText k="trainingCenter.previousLesson" />
            </button>
            <button
              v-if="next"
              type="button"
              class="course-action"
              @click="openLesson(next.id)"
            >
              <I18nText k="trainingCenter.nextLesson" /><ArrowRight :size="17" />
            </button>
            <button
              v-else
              type="button"
              class="course-action"
              @click="$emit('back')"
            >
              <I18nText k="trainingCenter.back" />
            </button>
          </div>
        </template>
      </section>
      <CourseSyllabus
        v-if="showOutline"
        :id="`${playerId}-outline`"
        classroom
        :lessons="catalog"
        :highlight="lessonId"
        :chapter-id="chapter?.id"
        :furthest-ms="furthestMs"
        :ranges="ranges"
        @open="openLesson"
        @seek="playback?.seek($event)"
      />
    </div>
  </div>
</template>

<style scoped>
.classroom-head,
.actions,
.context,
.save-alert,
.complete,
.back,
.toggle {
  display: flex;
  align-items: center;
  gap: 8px;
}
.classroom-head {
  gap: 16px;
  margin-bottom: 18px;
}
.course-name {
  color: var(--muted);
  text-overflow: ellipsis;
  overflow: hidden;
  white-space: nowrap;
}
.back,
.toggle {
  flex-shrink: 0;
  color: var(--muted);
  font: inherit;
  font-weight: 600;
  background: none;
  border: 0;
  padding: 10px 0;
}
.toggle {
  margin-inline-start: auto;
  padding: 9px 14px;
  background: white;
  border-radius: 10px;
  border: 1px solid var(--line);
}
.back:enabled:hover,
.toggle:hover,
.toggle[aria-expanded='true'] {
  color: var(--accent);
}
.back:disabled {
  opacity: 0.5;
}
.workspace {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  gap: 22px;
  align-items: start;
}
.workspace.split {
  grid-template-columns: minmax(0, 1fr) clamp(284px, 26%, 360px);
}
.theater {
  min-width: 0;
  width: 100%;
  max-width: 1200px;
  margin-inline: auto;
}
.stage {
  position: relative;
  container-type: inline-size;
  background: #080f1e;
  border-radius: 16px;
  aspect-ratio: 16/9;
  overflow: hidden;
  box-shadow: 0 10px 28px #101b371a;
}
.media {
  width: 100%;
  height: 100%;
  display: block;
}
.stage:fullscreen {
  width: 100%;
  height: 100%;
  border-radius: 0;
  background: black;
}
.media[tabindex='0'] {
  cursor: pointer;
}
.overlay {
  position: absolute;
  inset: 0;
  z-index: 5;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 12px;
  background: #080f1e;
  color: white;
  text-align: center;
  padding: 12px;
}
.save-alert {
  color: #a53a12;
}
.context {
  color: var(--muted);
  flex-wrap: wrap;
  margin-top: 24px;
}
.complete {
  color: #087851;
  margin-inline-start: auto;
}
.pending {
  color: var(--accent);
  margin-inline-start: auto;
}
h1 {
  font-size: clamp(21px, 2.2cqi, 30px);
  line-height: 1.3;
  margin: 8px 0 20px;
}
h1:has(+ .lesson-summary) {
  margin-bottom: 8px;
}
.lesson-summary {
  max-width: 52em;
  margin: 0 0 20px;
  color: #45546d;
  font-size: 15px;
  line-height: 1.8;
  text-wrap: pretty;
}
.actions {
  border-top: 1px solid var(--line);
  padding-top: 16px;
  justify-content: space-between;
  flex-wrap: wrap;
}
@container (max-width: 520px) {
  .course-name {
    display: none;
  }
  .stage {
    border-radius: 10px;
  }
}
</style>
