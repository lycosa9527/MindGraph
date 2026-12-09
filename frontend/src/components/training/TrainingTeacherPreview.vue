<script setup lang="ts">
import { computed, nextTick, onUnmounted, ref, useTemplateRef, watch } from 'vue'

import TrainingInteractPane from '@/components/training/TrainingInteractPane.vue'
import TrainingPlayControls from '@/components/training/TrainingPlayControls.vue'
import TrainingPlaySlide from '@/components/training/TrainingPlaySlide.vue'
import TrainingSideColumn from '@/components/training/TrainingSideColumn.vue'
import TrainingSlideAudio from '@/components/training/TrainingSlideAudio.vue'
import TrainingVoiceSubtitle from '@/components/training/TrainingVoiceSubtitle.vue'
import { useLanguage } from '@/composables'
import type { TrainingSteerMode } from '@/composables/training/applyTrainingSnapshot'
import { applyTrainingUiTarget } from '@/composables/training/applyTrainingUiTarget'
import { builderStageAnims } from '@/composables/training/builderStageAnims'
import { dragExerciseHolding, watchAutoSlideLeave } from '@/composables/training/trainingDragKnock'
import { slideshowIgnores, slideshowKeyAction } from '@/composables/training/trainingSlideshowKeys'
import { useElementAnims } from '@/composables/training/useElementAnims'
import { useSlideEntrance } from '@/composables/training/useSlideEntrance'
import {
  slideVoiceKey,
  startVoiceSubtitle,
  stopVoiceSubtitle,
} from '@/composables/training/voiceSubtitleClock'
import { hasTrainingLivePreview } from '@/config/trainingPageLive'
import type { TrainingCourseStep } from '@/types/training'

const props = withDefaults(
  defineProps<{
    step: TrainingCourseStep
    canPrev?: boolean
    canNext?: boolean
    free?: boolean
    showMode?: boolean
    /** The builder stage sits underneath and draws canvas slides itself. */
    stageBehind?: boolean
  }>(),
  {
    canPrev: false,
    canNext: false,
    free: false,
    showMode: true,
    stageBehind: false,
  }
)

const emit = defineEmits<{
  close: []
  prev: []
  next: []
  jump: [target: number | 'first' | 'last']
  mode: [value: TrainingSteerMode]
  resize: [size: { width: number; height: number }]
}>()

const { t } = useLanguage()
const playSlide = useTemplateRef<{ root: HTMLElement | null }>('playSlide')
const isCanvas = computed(() => props.step.page_key === 'canvas' || props.step.type === 'canvas')
const throughStage = computed(() => props.stageBehind && isCanvas.value)
const showLive = computed(() => hasTrainingLivePreview(props.step.page_key))
const usesDrag = computed(
  () =>
    isCanvas.value &&
    props.step.interact?.mode === 'drag' &&
    props.step.interact.sequence_saved === true &&
    (props.step.interact.blanks?.length ?? 0) > 0
)
const { entranceClass, entranceStyle } = useSlideEntrance(
  () => props.step.id || props.step.position,
  () => props.step.transition
)
const own = useElementAnims(
  () => props.step.id || props.step.position,
  () => props.step,
  () => !throughStage.value,
  0,
  () => playSlide.value?.root ?? null
)
const driver = computed(() => (throughStage.value && builderStageAnims.value) || own)
const motions = computed(() => driver.value.motions.value)
const settled = computed(() => driver.value.settled.value)
const built = computed(() => driver.value.built.value)
/** Came back with Previous: the slide shows fully built and does not leave on its own. */
const revisit = ref(false)
const ended = ref(false)

function advance(): boolean {
  return driver.value.advance()
}
const clicksLeft = computed(() => Object.values(motions.value).some((motion) => motion.waiting))
const dragHeld = computed(() => dragExerciseHolding(props.step))
const voiceClear = ref(true)
let voiceStep = ''

watch(
  () => `${props.step.id || props.step.position}:${(props.step.voice_url || '').trim()}`,
  () => {
    voiceStep = ''
    voiceClear.value = !(props.step.voice_url || '').trim()
  },
  { immediate: true }
)

watchAutoSlideLeave(
  () => props.step,
  () => settled.value && voiceClear.value && props.canNext && !revisit.value,
  () => emit('next')
)

watch(
  () => props.step.id || props.step.position,
  () => {
    ended.value = false
    if (!revisit.value) return
    void nextTick().then(() => driver.value.showBuilt(Number.MAX_SAFE_INTEGER))
  }
)

function nextSlide(): void {
  revisit.value = false
  if (props.canNext) emit('next')
  else ended.value = true
}

/** Plays the slide's next click animation first, then moves on, like PowerPoint. */
function goNext(): void {
  if (ended.value) {
    emit('close')
    return
  }
  if (advance()) return
  if (dragHeld.value) return
  nextSlide()
}

/** Takes back the last click first; an earlier slide arrives fully built. */
function goPrev(): void {
  if (ended.value) {
    ended.value = false
    return
  }
  if (driver.value.retreat()) return
  if (!props.canPrev) return
  revisit.value = true
  emit('prev')
}

const STAGE_CLICK_SKIP =
  'button, a, input, textarea, select, label, video, [contenteditable="true"], .live-frame, .teacher-preview__pad'

function onStageClick(event: MouseEvent): void {
  const target = event.target
  if (!(target instanceof Element) || target.closest(STAGE_CLICK_SKIP)) return
  goNext()
}

/** A canvas slide is the live builder stage underneath. Clicking its empty space moves on. */
const CANVAS_CLICK_SKIP = `${STAGE_CLICK_SKIP}, .vue-flow__node, .vue-flow__edge, .vue-flow__panel`
const CLICK_SLOP_PX = 5
let pressAt: { x: number; y: number } | null = null

function onCanvasPress(event: PointerEvent): void {
  pressAt = { x: event.clientX, y: event.clientY }
}

function onCanvasClick(event: MouseEvent): void {
  if (!throughStage.value || screen.value) return
  const target = event.target
  if (!(target instanceof Element) || !target.closest('.builder-stage')) return
  if (target.closest(CANVAS_CLICK_SKIP)) return
  const moved = pressAt
    ? Math.hypot(event.clientX - pressAt.x, event.clientY - pressAt.y) > CLICK_SLOP_PX
    : false
  if (!moved) goNext()
}

const screen = ref<'black' | 'white' | null>(null)
const PENDING_SLIDE_MS = 1500
let pending = ''
let pendingTimer = 0

function clearPending(): void {
  window.clearTimeout(pendingTimer)
  pending = ''
}

function onKey(event: KeyboardEvent): void {
  if (event.isComposing || slideshowIgnores(event.target)) return
  if (screen.value) {
    event.preventDefault()
    screen.value = null
    return
  }
  const action = slideshowKeyAction(event, pending)
  if (!action) return
  event.preventDefault()
  if (action.kind === 'digit') {
    pending = `${pending}${action.digit}`.slice(-3)
    window.clearTimeout(pendingTimer)
    pendingTimer = window.setTimeout(clearPending, PENDING_SLIDE_MS)
    return
  }
  clearPending()
  if (action.kind === 'close') emit('close')
  else if (action.kind === 'next') goNext()
  else if (action.kind === 'prev') goPrev()
  else if (action.kind === 'first' || action.kind === 'last') jump(action.kind)
  else if (action.kind === 'goto') jump(action.slide - 1)
  else if (action.kind === 'screen') screen.value = action.tone
}

function jump(target: number | 'first' | 'last'): void {
  revisit.value = false
  emit('jump', target)
}

watch(
  () => [props.step.modal_key, props.step.focus_key, showLive.value] as const,
  ([modalKey, focusKey, live]) => {
    if (!live) return
    void nextTick().then(() =>
      applyTrainingUiTarget({
        modalKey,
        focusKey,
        uiLock: modalKey,
        hostModals: false,
      })
    )
  },
  { immediate: true }
)

const subtitleKey = computed(() => slideVoiceKey(props.step.id, props.step.position))

function slideVoiceOn(): boolean {
  return Boolean((props.step.voice_line || '').trim())
}

watch(
  subtitleKey,
  (key, previous) => {
    if (previous) stopVoiceSubtitle(previous, 'slide')
    if (slideVoiceOn()) startVoiceSubtitle(key, 'slide')
  },
  { immediate: true }
)

function onVoicePlaying(playing: boolean): void {
  const slideKey = String(props.step.id || props.step.position)
  if (playing) {
    voiceStep = slideKey
    voiceClear.value = false
  } else if (voiceStep === '' || voiceStep === slideKey) {
    voiceClear.value = true
  }
  if (!playing || !slideVoiceOn()) return
  const key = subtitleKey.value
  stopVoiceSubtitle(key, 'slide')
  startVoiceSubtitle(key, 'slide')
}

window.addEventListener('keydown', onKey)
window.addEventListener('pointerdown', onCanvasPress, true)
window.addEventListener('click', onCanvasClick)
onUnmounted(() => {
  window.removeEventListener('keydown', onKey)
  window.removeEventListener('pointerdown', onCanvasPress, true)
  window.removeEventListener('click', onCanvasClick)
  window.clearTimeout(pendingTimer)
  stopVoiceSubtitle(subtitleKey.value, 'slide')
})
</script>

<template>
  <div
    class="teacher-preview"
    :class="{ 'teacher-preview--canvas': throughStage, 'teacher-preview--drag': usesDrag }"
    role="dialog"
    :aria-label="t('training.builder.preview')"
  >
    <p class="teacher-preview__kicker">
      <I18nText k="training.builder.previewHint" />
    </p>
    <div class="teacher-preview__row">
      <TrainingPlaySlide
        v-if="!throughStage"
        ref="playSlide"
        :step="step"
        :index="step.position"
        :motions="motions"
        :can-next="canNext"
        :entrance-class="entranceClass"
        :entrance-style="entranceStyle"
        @stage-click="onStageClick"
        @resize="emit('resize', $event)"
        @next="nextSlide"
      />
      <TrainingSlideAudio
        :step="step"
        autoplay
        voice-autoplay
        @playing="onVoicePlaying"
      />
      <TrainingPlayControls
        class="teacher-preview__pad"
        :can-prev="canPrev || built > 0 || ended"
        :can-next="!dragHeld || clicksLeft"
        :mode="free ? 'free' : 'pull'"
        :show-mode="showMode && Boolean(step.interact_diagram)"
        @prev="goPrev"
        @next="goNext"
        @stop="emit('close')"
        @mode="emit('mode', $event)"
      />
      <TrainingSideColumn
        v-if="usesDrag"
        class="teacher-preview__side"
        tab="interact"
        :tabs="['interact']"
        :closable="false"
      >
        <TrainingInteractPane
          mode="play"
          :step="step"
        />
      </TrainingSideColumn>
    </div>
    <div class="teacher-preview__subtitle">
      <TrainingVoiceSubtitle
        :step="step"
        source="slide"
        :run-key="subtitleKey"
      />
    </div>
    <div
      v-if="ended"
      class="teacher-preview__end"
      @click="emit('close')"
    >
      <I18nText k="training.builder.slideshowEnd" />
    </div>
    <div
      v-if="screen"
      class="teacher-preview__screen"
      :class="`is-${screen}`"
      @click="screen = null"
    />
  </div>
</template>

<style scoped>
.teacher-preview {
  position: fixed;
  inset: 0;
  z-index: 80;
  display: flex;
  flex-direction: column;
  background: #e7e5e4;
}
.teacher-preview--canvas {
  background: transparent;
  pointer-events: none;
}
.teacher-preview--canvas .teacher-preview__kicker,
.teacher-preview--canvas .teacher-preview__pad,
.teacher-preview--canvas .teacher-preview__side {
  pointer-events: auto;
}
.teacher-preview__row {
  display: flex;
  min-height: 0;
  flex: 1;
}
.teacher-preview__side {
  z-index: 40;
  margin-left: auto;
}
.teacher-preview__kicker {
  display: flex;
  flex-shrink: 0;
  align-items: center;
  gap: 0.6rem;
  margin: 0;
  padding: 0.45rem 0.85rem;
  background: #1c1917;
  color: #fafaf9;
  font-size: 0.72rem;
  font-weight: 650;
  letter-spacing: 0.04em;
}
.teacher-preview--canvas .teacher-preview__kicker {
  position: absolute;
  top: 0.55rem;
  left: 0.55rem;
  z-index: 2;
  width: max-content;
  max-width: calc(100% - 19rem);
  border-radius: 999px;
}
.teacher-preview__subtitle {
  position: absolute;
  inset: 0;
  z-index: 35;
  pointer-events: none;
}
.teacher-preview__screen {
  position: fixed;
  inset: 0;
  z-index: 90;
  pointer-events: auto;
  cursor: none;
}
.teacher-preview__end {
  position: fixed;
  inset: 0;
  z-index: 85;
  display: flex;
  align-items: flex-start;
  justify-content: center;
  padding-top: 2.5rem;
  background: #000;
  color: #e7e5e4;
  font-size: 0.95rem;
  pointer-events: auto;
  cursor: pointer;
}
.teacher-preview__screen.is-black {
  background: #000;
}
.teacher-preview__screen.is-white {
  background: #fff;
}
.teacher-preview__pad {
  position: absolute;
  right: max(1rem, env(safe-area-inset-right, 0px));
  bottom: max(1rem, env(safe-area-inset-bottom, 0px));
  z-index: 45;
  overflow: visible;
}
</style>
