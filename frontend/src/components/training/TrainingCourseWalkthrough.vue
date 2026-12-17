<script setup lang="ts">
/**
 * Full-page step-through of a course. The slide is the real page, not a preview dialog.
 */
import { computed, onUnmounted, ref, useTemplateRef, watch } from 'vue'

import TrainingInteractPane from '@/components/training/TrainingInteractPane.vue'
import TrainingPlaySlide from '@/components/training/TrainingPlaySlide.vue'
import TrainingSideColumn from '@/components/training/TrainingSideColumn.vue'
import TrainingSlideAudio from '@/components/training/TrainingSlideAudio.vue'
import TrainingVoiceSubtitle from '@/components/training/TrainingVoiceSubtitle.vue'
import { useLanguage } from '@/composables/core/useLanguage'
import { dragExerciseHolding, watchAutoSlideLeave } from '@/composables/training/trainingDragKnock'
import { playableSteps } from '@/composables/training/trainingPlayCursor'
import { useElementAnims } from '@/composables/training/useElementAnims'
import { useSlideEntrance } from '@/composables/training/useSlideEntrance'
import {
  slideVoiceKey,
  startVoiceSubtitle,
  stopVoiceSubtitle,
} from '@/composables/training/voiceSubtitleClock'
import type { TrainingCourse, TrainingCourseStep } from '@/types/training'

const visible = defineModel<boolean>({ default: false })

const props = defineProps<{
  course: TrainingCourse | null
  loading?: boolean
}>()

const { t } = useLanguage()
const index = ref(0)
const playSlide = useTemplateRef<{ root: HTMLElement | null }>('playSlide')

const steps = computed(() => playableSteps(props.course?.steps || []))
const step = computed<TrainingCourseStep | null>(() => steps.value[index.value] || null)
const last = computed(() => steps.value.length > 0 && index.value >= steps.value.length - 1)
const { entranceClass, entranceStyle } = useSlideEntrance(
  () => step.value?.id || index.value,
  () => step.value?.transition
)
const { motions, advance, settled } = useElementAnims(
  () => step.value?.id || index.value,
  () => step.value,
  () => visible.value,
  0,
  () => playSlide.value?.root ?? null
)
const clicksLeft = computed(() => Object.values(motions.value).some((motion) => motion.waiting))
const dragHeld = computed(() => Boolean(step.value && dragExerciseHolding(step.value)))
const voiceClear = ref(true)
let voiceStep = ''
const subtitleKey = computed(() =>
  step.value ? slideVoiceKey(step.value.id, step.value.position) : ''
)

watch(
  () => {
    const current = step.value
    const line = (current?.voice_line || '').trim()
    if (!visible.value || !line) return ''
    return subtitleKey.value
  },
  (key, previous) => {
    if (previous) stopVoiceSubtitle(previous, 'slide')
    if (key) startVoiceSubtitle(key, 'slide')
  },
  { immediate: true }
)

onUnmounted(() => {
  if (subtitleKey.value) stopVoiceSubtitle(subtitleKey.value, 'slide')
})

watch(
  () => `${step.value?.id || index.value}:${(step.value?.voice_url || '').trim()}`,
  () => {
    voiceStep = ''
    voiceClear.value = !(step.value?.voice_url || '').trim()
  },
  { immediate: true }
)

function onVoice(playing: boolean): void {
  const key = String(step.value?.id || index.value)
  if (playing) {
    voiceStep = key
    voiceClear.value = false
    return
  }
  if (voiceStep === '' || voiceStep === key) voiceClear.value = true
}

watchAutoSlideLeave(
  () => step.value,
  () => settled.value && voiceClear.value,
  () => {
    if (last.value) return
    index.value += 1
  }
)
const usesDrag = computed(() => {
  const interact = step.value?.interact
  return (
    interact?.mode === 'drag' &&
    interact.sequence_saved === true &&
    (interact.blanks?.length ?? 0) > 0
  )
})

watch(
  () => props.course?.id,
  () => {
    index.value = 0
  }
)

watch(visible, (open) => {
  if (open) index.value = 0
})

function close(): void {
  visible.value = false
}

function onNext(): void {
  if (advance()) return
  if (step.value && dragExerciseHolding(step.value)) return
  if (last.value) {
    close()
    return
  }
  index.value += 1
}

const STAGE_CLICK_SKIP =
  'button, a, input, textarea, select, label, video, [contenteditable="true"], .live-frame'

function onStageClick(event: MouseEvent): void {
  const target = event.target
  if (!(target instanceof Element) || target.closest(STAGE_CLICK_SKIP)) return
  onNext()
}
</script>

<template>
  <Teleport to="body">
    <div
      v-if="visible"
      class="course-walkthrough"
      role="dialog"
      :aria-label="course?.title || t('admin.userDropdown.previewTitle')"
    >
      <header class="course-walkthrough__bar">
        <p class="course-walkthrough__title">
          <template v-if="course?.title">{{ course?.title }}</template>
          <I18nText
            v-else
            k="admin.userDropdown.previewTitle"
          />
        </p>
        <p
          v-if="step"
          class="course-walkthrough__progress"
        >
          <I18nText
            k="training.required.progress"
            :params="{ n: index + 1, total: steps.length }"
          />
        </p>
        <button
          type="button"
          class="course-walkthrough__close"
          @click="close"
        >
          <I18nText k="admin.userDropdown.previewClose" />
        </button>
      </header>
      <p
        v-if="loading"
        class="course-walkthrough__status"
      >
        <I18nText k="admin.loading" />
      </p>
      <p
        v-else-if="!course || steps.length === 0"
        class="course-walkthrough__status"
      >
        <I18nText k="admin.userDropdown.previewEmpty" />
      </p>
      <div
        v-else-if="step"
        class="course-walkthrough__body"
      >
        <TrainingPlaySlide
          v-if="step"
          ref="playSlide"
          :step="step"
          :index="index"
          :motions="motions"
          :can-next="!last"
          :entrance-class="entranceClass"
          :entrance-style="entranceStyle"
          @stage-click="onStageClick"
          @next="onNext"
        />
        <TrainingSlideAudio
          v-if="step"
          :step="step"
          voice-autoplay
          @playing="onVoice"
        />
        <div class="course-walkthrough__subtitle">
          <TrainingVoiceSubtitle
            :step="step"
            source="slide"
            :run-key="subtitleKey"
          />
        </div>
        <footer class="course-walkthrough__actions">
          <button
            type="button"
            :disabled="index === 0"
            @click="index -= 1"
          >
            <I18nText k="training.required.prev" />
          </button>
          <button
            type="button"
            :disabled="dragHeld && !clicksLeft"
            @click="onNext"
          >
            <I18nText
              v-if="last"
              k="training.required.finish"
            />
            <I18nText
              v-else
              k="training.required.next"
            />
          </button>
        </footer>
        <TrainingSideColumn
          v-if="usesDrag"
          class="course-walkthrough__side"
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
    </div>
  </Teleport>
</template>

<style scoped>
.course-walkthrough {
  position: fixed;
  inset: 0;
  z-index: 1100;
  display: flex;
  flex-direction: column;
  background: #fafaf9;
}
.course-walkthrough__bar {
  display: flex;
  align-items: center;
  gap: 0.75rem;
  padding: 0.45rem 0.85rem;
  background: #1c1917;
  color: #fafaf9;
}
.course-walkthrough__title,
.course-walkthrough__progress,
.course-walkthrough__status {
  margin: 0;
}
.course-walkthrough__title {
  font-size: 0.85rem;
  font-weight: 650;
}
.course-walkthrough__progress,
.course-walkthrough__status {
  color: #d6d3d1;
  font-size: 0.75rem;
}
.course-walkthrough__status {
  padding: 1.5rem;
}
.course-walkthrough__close {
  margin-left: auto;
  border: 0;
  border-radius: 0.25rem;
  background: transparent;
  color: #fafaf9;
  cursor: pointer;
}
.course-walkthrough__body {
  position: relative;
  display: flex;
  min-height: 0;
  flex: 1;
  background: #e7e5e4;
}
.course-walkthrough__subtitle {
  position: absolute;
  inset: 0;
  z-index: 20;
  pointer-events: none;
}
.course-walkthrough__side {
  z-index: 5;
  margin-left: auto;
}
.course-walkthrough__actions {
  position: absolute;
  right: max(1rem, env(safe-area-inset-right, 0px));
  bottom: max(1rem, env(safe-area-inset-bottom, 0px));
  z-index: 6;
  display: flex;
  gap: 0.45rem;
}
.course-walkthrough__actions button {
  border: 0;
  border-radius: 0.35rem;
  padding: 0.4rem 0.8rem;
  background: #1c1917;
  color: #fff;
  cursor: pointer;
}
.course-walkthrough__actions button:disabled {
  opacity: 0.45;
}
</style>
