<script setup lang="ts">
/**
 * One slide: the sidebar, the account chip, and the page beside them.
 * Gallery cards, sidebar links, and canvas Back stay on this slide.
 */
import { computed, onUnmounted, provide, ref, useTemplateRef, watch } from 'vue'

import { ElButton } from 'element-plus'

import { PanelLeftOpen } from '@lucide/vue'

import AppSidebar from '@/components/sidebar/AppSidebar.vue'
import TrainingAnimTargetMenu from '@/components/training/TrainingAnimTargetMenu.vue'
import TrainingCanvasPreview from '@/components/training/TrainingCanvasPreview.vue'
import TrainingCanvasVoiceBadge from '@/components/training/TrainingCanvasVoiceBadge.vue'
import TrainingDiagramBoxChrome from '@/components/training/TrainingDiagramBoxChrome.vue'
import TrainingSlideAudio from '@/components/training/TrainingSlideAudio.vue'
import TrainingVoteLayout from '@/components/training/TrainingVoteLayout.vue'
import { eventBus } from '@/composables/core/useEventBus'
import { useLanguage } from '@/composables/core/useLanguage'
import { builderDiagramSession } from '@/composables/training/builderDiagramBridge'
import { builderSlideSidebarClosed } from '@/composables/training/builderSlideChrome'
import { diagramFrameSelected } from '@/composables/training/diagramBoxPick'
import { diagramFrameReady } from '@/composables/training/diagramFramePlacement'
import {
  type TrainingDeckTarget,
  applyDeckPage,
  armTrainingDeckNavigation,
  provideTrainingDeckNav,
  pushTrainingDeckSink,
} from '@/composables/training/trainingDeckNav'
import { stepUsesFullCanvas } from '@/composables/training/trainingFullCanvas'
import {
  TRAINING_DIALOG_HOST,
  provideTrainingInlineHost,
  setTrainingDialogHost,
} from '@/composables/training/trainingInlineHost'
import {
  TRAINING_LOCK_SCOPE,
  applyTrainingUiLock,
  pushTrainingLockScope,
} from '@/composables/training/trainingUiLock'
import { readVote } from '@/composables/training/trainingVote'
import { startVoiceSubtitle, voiceSubtitleKey } from '@/composables/training/voiceSubtitleClock'
import { trainingLivePage } from '@/config/trainingPageLive'
import type { TrainingPageKey } from '@/config/trainingPages'
import { slideBackgroundStyle } from '@/config/trainingSlideBackground'
import { boxStyle, diagramBox, layoutShowsDiagram } from '@/config/trainingSlideLayouts'
import { useTrainingBuilderStore } from '@/stores/trainingBuilder'
import type { TrainingCourseStep } from '@/types/training'
import { apiRequest } from '@/utils/apiClient'

provideTrainingInlineHost()
const frameEl = ref<HTMLElement | null>(null)
provide(TRAINING_DIALOG_HOST, frameEl)

const props = withDefaults(
  defineProps<{
    pageKey?: string | null
    diagramType?: string | null
    interactive?: boolean
    authoring?: boolean
    /** Null keeps playback audible and the builder quiet until the editor asks. */
    playAudio?: boolean | null
    /** Speak the slide recording. Preview does this; the glasses path stays quiet. */
    voiceAutoplay?: boolean
    step?: TrainingCourseStep | null
    courseId?: string | null
    /** Use the builder slide's sidebar instead of starting open. */
    useBuilderChrome?: boolean
  }>(),
  {
    authoring: false,
    step: null,
    playAudio: null,
    voiceAutoplay: false,
    courseId: null,
    useBuilderChrome: false,
  }
)

const regionStyle = computed(() => boxStyle(diagramBox(props.step)))
const showsDiagram = computed(() => layoutShowsDiagram(props.step?.layout))
const hasVote = computed(() => Boolean(readVote(props.step)))
const fullCanvas = computed(() => stepUsesFullCanvas(props.step))

const SLIDE_SELECTION_KEEP = [
  '.vue-flow__node',
  '.vue-flow__edge',
  '.node-floating-toolbar',
  '.node-floating-toolbar-popper',
  '.mm-summary-overlay',
  '.mg-association-stroke',
  '.diagram-box__grip',
  '.diagram-box__hit',
  '.diagram-box__size',
  '.canvas-preview__zoom',
  '.context-menu',
  '.ne-bubble',
  'button',
  'a',
  'input',
  'textarea',
  'select',
  '.el-popper',
  '[contenteditable="true"]',
].join(', ')

function onSlideEmptyClick(event: MouseEvent): void {
  if (!props.authoring || !props.interactive || builder.previewing) return
  const target = event.target
  if (!(target instanceof Element) || target.closest(SLIDE_SELECTION_KEEP)) return
  const session = builderDiagramSession.value
  if (!target.closest('.vue-flow')) eventBus.emit('canvas:pane_clicked', {})
  if (session && (session.selectedNodes.length > 0 || session.selectedConnectionId)) {
    session.clearSelection()
  }
  if (!fullCanvas.value) diagramFrameSelected.value = true
}
const pageBackground = computed(() => slideBackgroundStyle(props.step))
const mainEl = ref<HTMLElement | null>(null)

const shouldPlayAudio = computed(() =>
  props.playAudio === null ? !props.authoring : props.playAudio
)
const emit = defineEmits<{ voice: [playing: boolean] }>()
const voicePlaying = ref(false)

function onSlideVoice(playing: boolean): void {
  voicePlaying.value = playing
  emit('voice', playing)
}
const audioRef = useTemplateRef<{ toggleVoice: () => Promise<void> }>('audioRef')

const builder = useTrainingBuilderStore()
const voteEditable = computed(() =>
  Boolean(props.authoring && props.interactive && !builder.previewing)
)

async function onVoiceToggle(): Promise<void> {
  const courseId = (props.courseId || builder.courseId || '').trim()
  const index = props.step?.position
  if (!courseId || typeof index !== 'number') return
  startVoiceSubtitle(voiceSubtitleKey(courseId, index))
  await apiRequest('/api/learning-space/glasses/voice/cue', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ course_id: courseId, index }),
  })
}
const { t } = useLanguage()
/** Playback pages start open. The builder and its preview share one closed flag. */
const localSidebarClosed = ref(props.authoring)
const sharesBuilderChrome = computed(() => props.authoring || props.useBuilderChrome)
const sidebarClosed = computed({
  get: () =>
    sharesBuilderChrome.value ? builderSlideSidebarClosed.value : localSidebarClosed.value,
  set: (closed: boolean) => {
    if (sharesBuilderChrome.value) builderSlideSidebarClosed.value = closed
    else localSidebarClosed.value = closed
  },
})

function toggleSlideSidebar(): void {
  sidebarClosed.value = !sidebarClosed.value
}

const scopeId = `deck-${Math.random().toString(36).slice(2, 10)}`
provide(TRAINING_LOCK_SCOPE, scopeId)
const releaseScope = pushTrainingLockScope(scopeId)

const entry = ref<TrainingPageKey>('mindgraph')
const override = ref<TrainingDeckTarget | null>(null)

const livePage = computed(() => trainingLivePage(shownPage.value))
const isCanvas = computed(() => shownPage.value === 'canvas')
const showVoiceBadge = computed(() => {
  if (!props.authoring || !props.step) return false
  const file = (props.step.glasses_voice_url || '').trim()
  const line = (props.step.glasses_line || '').trim()
  return Boolean(file || line)
})

const shownPage = computed(() => {
  if (props.authoring && props.step?.page_key) return props.step.page_key
  return override.value?.pageKey || props.pageKey || props.step?.page_key || null
})

const shownDiagram = computed(() => {
  if (props.authoring && props.step) return props.step.diagram_type
  if (override.value) return override.value.diagramType
  return props.diagramType ?? props.step?.diagram_type
})

watch(
  () => [props.pageKey, props.diagramType, props.step?.id] as const,
  () => {
    override.value = null
  }
)

watch(
  () => [props.step?.modal_key, props.step?.id] as const,
  ([modal]) => {
    if (props.authoring) return
    applyTrainingUiLock(modal || null)
  },
  { immediate: true }
)

function currentPage(): TrainingPageKey {
  return (shownPage.value as TrainingPageKey) || 'mindgraph'
}

function openPage(pageKey: TrainingPageKey, diagramType?: string | null): void {
  const from = currentPage()
  if (pageKey === 'canvas' && from !== 'canvas') entry.value = from
  const diagram = diagramType ?? null
  if (props.authoring && props.step) {
    applyDeckPage(props.step, pageKey, diagram)
    return
  }
  override.value = { pageKey, diagramType: pageKey === 'canvas' ? diagram : null }
}

function backFromCanvas(): void {
  if (fullCanvas.value) return
  const back = entry.value === 'canvas' ? 'mindgraph' : entry.value
  openPage(back, null)
}

provideTrainingDeckNav({
  openPage,
  openDiagram: (diagramType: string) => openPage('canvas', diagramType),
  backFromCanvas,
})

const releaseSink = pushTrainingDeckSink((target) => {
  openPage(target.pageKey, target.diagramType)
})

watch(
  () => props.step?.glasses_voice_url,
  () => {
    voicePlaying.value = false
  }
)

watch(frameEl, (el) => {
  setTrainingDialogHost(scopeId, el)
})

onUnmounted(() => {
  setTrainingDialogHost(scopeId, null)
  releaseSink()
  releaseScope()
  if (!props.authoring) applyTrainingUiLock(null)
})
</script>

<template>
  <div
    ref="frameEl"
    class="live-frame"
    :class="{ 'live-frame--interactive': interactive }"
    @click.capture="armTrainingDeckNavigation"
  >
    <div class="live-shell">
      <AppSidebar
        v-show="!fullCanvas"
        class="live-shell__side"
        :collapsed="sidebarClosed"
        @toggle-collapsed="toggleSlideSidebar"
      />
      <div
        ref="mainEl"
        class="live-shell__main"
        :class="{ 'live-shell__main--slide': isCanvas }"
        :style="isCanvas ? pageBackground : undefined"
        @click="onSlideEmptyClick"
      >
        <TrainingCanvasVoiceBadge
          v-if="showVoiceBadge"
          :playing="voicePlaying"
          :aside="sidebarClosed"
          @toggle="onVoiceToggle"
        />
        <ElButton
          v-if="sidebarClosed && !fullCanvas"
          text
          circle
          class="live-shell__expand"
          :title="t('sidebar.expandSidebar')"
          :aria-label="t('sidebar.expandSidebar')"
          @click="sidebarClosed = false"
        >
          <PanelLeftOpen
            class="h-4.5 w-4.5"
            aria-hidden="true"
          />
        </ElButton>
        <div
          v-if="isCanvas && hasVote && step"
          class="live-frame__region live-frame__region--full"
        >
          <TrainingVoteLayout
            :step="step"
            :interactive="voteEditable"
          />
        </div>
        <div
          v-else-if="isCanvas && (showsDiagram || fullCanvas)"
          class="live-frame__region"
          :class="{ 'live-frame__region--full': fullCanvas }"
          :style="fullCanvas ? undefined : regionStyle"
        >
          <TrainingCanvasPreview
            :diagram-type="shownDiagram"
            :interactive="interactive"
            :publish-bridge="authoring"
            :full-canvas="fullCanvas"
            :step="step"
          />
          <TrainingDiagramBoxChrome
            v-if="
              !fullCanvas &&
              authoring &&
              interactive &&
              step &&
              diagramFrameReady &&
              !builder.previewing
            "
            :step="step"
            :host="mainEl"
          />
        </div>
        <div
          v-else
          class="live-frame__world live-frame__world--full"
        >
          <Suspense v-if="livePage">
            <component :is="livePage" />
            <template #fallback>
              <div class="live-frame__loading">
                <I18nText k="common.loading" />
              </div>
            </template>
          </Suspense>
        </div>
      </div>
    </div>
    <TrainingAnimTargetMenu
      v-if="authoring && !builder.previewing"
      :root="frameEl"
    />
    <TrainingSlideAudio
      v-if="step && (shouldPlayAudio || showVoiceBadge)"
      ref="audioRef"
      :step="step"
      :autoplay="shouldPlayAudio"
      :voice-autoplay="voiceAutoplay"
      @playing="onSlideVoice"
    />
  </div>
</template>

<style scoped>
.live-frame {
  position: relative;
  height: 100%;
  min-height: 8rem;
  overflow: hidden;
  transform: translateZ(0);
  background: #f8fafc;
  pointer-events: none;
  user-select: none;
}
.live-frame--interactive {
  pointer-events: auto;
  user-select: auto;
}
.live-shell {
  display: flex;
  height: 100%;
  min-height: 100%;
}
.live-shell__main {
  position: relative;
  min-width: 0;
  min-height: 0;
  flex: 1;
}
.live-shell__main--slide {
  background: #fff;
}
.live-frame__region {
  position: absolute;
}
.live-frame__region--full {
  inset: 0;
}
.live-shell__expand {
  position: absolute;
  top: 0.45rem;
  left: 0.45rem;
  z-index: 5;
}
.live-frame__world--full {
  position: absolute;
  inset: 0;
  overflow: auto;
  pointer-events: auto;
  user-select: auto;
}
.live-frame__world--full > :deep(*) {
  height: auto;
  min-height: 100%;
}
.live-frame :deep(.el-overlay),
.live-frame :deep(.el-overlay-dialog) {
  position: absolute;
  overflow: auto;
}
.live-frame__loading {
  display: grid;
  height: 100%;
  place-items: center;
  color: #78716c;
  font-size: 0.85rem;
}
</style>
