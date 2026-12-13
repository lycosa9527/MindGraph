<script setup lang="ts">
import { computed, inject, nextTick, onMounted, onUnmounted, ref, watch } from 'vue'
import { useRoute } from 'vue-router'

import { storeToRefs } from 'pinia'

import { Move, Trash2 } from '@lucide/vue'

import MindMapStatusBar from '@/canvas-ribbon/MindMapStatusBar.vue'
import { CanvasChrome, CanvasTopBar, MindMapSidePanel, ZoomControls } from '@/components/canvas'
import I18nText from '@/components/common/I18nText.vue'
import I18nTooltip from '@/components/common/I18nTooltip.vue'
import DiagramCanvasHost from '@/components/diagram/DiagramCanvasHost.vue'
import DiagramSessionProvider from '@/components/diagram/DiagramSessionProvider.vue'
import { OnlineCollabModal } from '@/components/workshop'
import { isDiagramDeleteKey } from '@/composables/canvasPage/diagramDeleteKey'
import { normalizeDiagramTypeKey } from '@/composables/canvasPage/newCanvasBootstrap'
import { useMindMapSideToolbarState } from '@/composables/canvasToolbar/useMindMapSideToolbarState'
import { eventBus } from '@/composables/core/useEventBus'
import { useLanguage } from '@/composables/core/useLanguage'
import { DIAGRAM_FRAME_SIZED_ATTR } from '@/composables/diagramCanvas/tightFitResize'
import { useNodeActions } from '@/composables/editor/useNodeActions'
import {
  dragPracticeSetupOpen,
  exitDragPractice,
  isDragPracticeSplitOpen,
} from '@/composables/mindMap/useDragPractice'
import { claimBuilderFullCanvas } from '@/composables/training/builderCanvasRibbon'
import {
  bindBuilderDiagramSession,
  builderDiagramNodes,
  builderDiagramSpecEpoch,
  isBoundToStep,
  sameBoundStep,
  trainingStepKey,
} from '@/composables/training/builderDiagramBridge'
import { diagramFrameSelected } from '@/composables/training/diagramBoxPick'
import { holdDiagramFrame } from '@/composables/training/diagramFramePlacement'
import { fitDiagramToSlide } from '@/composables/training/fitDiagramToSlide'
import { applyBlankSlide } from '@/composables/training/trainingBuilderSteps'
import {
  preferMindMapTreeIfRicher,
  readStepDiagramSpec,
  releaseBuilderDiagramBinding,
  writeStepDiagramSpec,
} from '@/composables/training/trainingCanvasSpec'
import { useTrainingDeckNav } from '@/composables/training/trainingDeckNav'
import {
  bindTrainingDragSurface,
  clearTrainingDragMarks,
  closeTrainingDragHint,
  trainingDragDropActive,
  trainingDragFilledIds,
  trainingDragMarks,
} from '@/composables/training/trainingDragKnock'
import { bindFullCanvasViewBridge } from '@/composables/training/trainingFullCanvas'
import { emptyInteract, readInteract, writeInteract } from '@/composables/training/trainingInteract'
import { alignInteractWithDiagram } from '@/composables/training/trainingInteractAlign'
import { isTypingTarget } from '@/composables/training/trainingMarkKeys'
import { applyTrainingTopicToDiagram } from '@/composables/training/trainingTopicApply'
import { TRAINING_LOCK_SCOPE, registerTrainingUiLock } from '@/composables/training/trainingUiLock'
import {
  type VoteSideName,
  readVoteSideSpec,
  writeVoteSideSpec,
} from '@/composables/training/trainingVote'
import { useDiagramBoxPointer } from '@/composables/training/useDiagramBoxPointer'
import { trainingMarkHasSelection } from '@/composables/training/useStepMarkEditor'
import { useTrainingDiagramFrame } from '@/composables/training/useTrainingDiagramFrame'
import { diagramToolStyle } from '@/config/diagramToolPlacement'
import {
  DRAG_PRACTICE_ANIM_ID,
  ensureDragPracticeAnim,
  readStepAnim,
} from '@/config/trainingElementAnims'
import { diagramBox } from '@/config/trainingSlideLayouts'
import type { DiagramSession } from '@/stores/diagram'
import { defaultTemplateForUi } from '@/stores/specLoader/defaultTemplates'
import { useTrainingBuilderStore } from '@/stores/trainingBuilder'
import { useUIStore } from '@/stores/ui'
import type { MindMapCanvasMode } from '@/stores/ui'
import type { DiagramType } from '@/types'
import type { TrainingCourseStep } from '@/types/training'
import {
  readEffectiveMindMapCanvasMode,
  resolveSessionMindMapCanvasMode,
} from '@/utils/mindMapCanvasMode'
import { cloneShowcaseDiagramSpec } from '@/utils/showcaseDiagramThumbnail'
import { isTrainingBuilderPath } from '@/utils/trainingClient'
import { assignTrainingStepField } from '@/utils/trainingStepPatch'

const props = withDefaults(
  defineProps<{
    diagramType?: string | null
    interactive?: boolean
    /** The builder canvas publishes its nodes and spec. Playback must not replace them. */
    publishBridge?: boolean
    /** Live canvas: full page, top toolbar, and bottom toolbar. */
    fullCanvas?: boolean
    step?: TrainingCourseStep | null
    /** When set, this canvas is one side of a vote instead of the slide's own diagram. */
    voteSide?: VoteSideName | null
  }>(),
  { publishBridge: true, fullCanvas: false, step: null, voteSide: null }
)

const route = useRoute()
const uiStore = useUIStore()
const builder = useTrainingBuilderStore()
const { previewing } = storeToRefs(builder)
const { t } = useLanguage()
const deckNav = useTrainingDeckNav()
const inBuilder = computed(() => isTrainingBuilderPath(route.path))
/** Boxed slides fold the canvas ribbon into the course bar. A full canvas keeps its own bar. */
const mergedRibbon = computed(() => inBuilder.value && !props.fullCanvas)
/** Full-canvas slides keep the live toolbars, including while a course plays. */
const showFullCanvasBar = computed(() => props.fullCanvas)
const canvasZoom = ref<number | null>(null)
const lockScope = inject(TRAINING_LOCK_SCOPE, '')

const normalizedType = computed(() => {
  const key = normalizeDiagramTypeKey(props.diagramType) || 'mindmap'
  return key as DiagramType
})

const spec = ref<Record<string, unknown> | null>(null)
const { activeTool, closeActiveTool } = useMindMapSideToolbarState()

const sessionMode = computed<MindMapCanvasMode>(() =>
  resolveSessionMindMapCanvasMode(readEffectiveMindMapCanvasMode())
)
const sessionKey = computed(
  () =>
    `${trainingStepKey(props.step) || 'pos-x'}:${props.voteSide || 'main'}:${normalizedType.value}:${
      sessionMode.value
    }:${props.interactive ? 'edit' : 'ro'}:${props.publishBridge ? builderDiagramSpecEpoch.value : 0}`
)

function persistSession(step: TrainingCourseStep, session: DiagramSession): void {
  if (props.voteSide) writeVoteSideSpec(step, props.voteSide, session)
  else writeStepDiagramSpec(step, session)
}

function hydrateSpec(): Record<string, unknown> | null {
  const stored = props.voteSide
    ? readVoteSideSpec(props.step, props.voteSide)
    : readStepDiagramSpec(props.step)
  if (stored) return cloneShowcaseDiagramSpec(preferMindMapTreeIfRicher(stored))
  return defaultTemplateForUi(normalizedType.value, uiStore)
}

const collabOpen = ref(false)
const providerRef = ref<{ session: DiagramSession } | null>(null)
const owner = `TrainingCanvasPreview:${Math.random().toString(36).slice(2, 8)}`

watch(
  () => props.step,
  (step, previous) => {
    const session = providerRef.value?.session
    if (!props.publishBridge || !session) return
    if (previous && !sameBoundStep(previous, step)) {
      if (props.interactive && isBoundToStep(previous)) persistSession(previous, session)
      return
    }
    bindBuilderDiagramSession(session, step)
  }
)

watch(
  () => Boolean(props.voteSide && props.publishBridge),
  (on, was) => {
    if (!props.voteSide || !props.step) return
    const session = providerRef.value?.session
    if (!session) return
    if (was && !on) writeVoteSideSpec(props.step, props.voteSide, session)
    if (on) bindBuilderDiagramSession(session, props.step)
  }
)

watch(
  sessionKey,
  () => {
    spec.value = hydrateSpec()
  },
  { immediate: true }
)

const publishedNodeRecord = computed(() => {
  if (!props.publishBridge) return ''
  const nodes = providerRef.value?.session.data?.nodes ?? []
  return nodes.map((node) => `${node.id}\0${(node.text || '').trim()}`).join('|')
})

watch(
  () => (props.fullCanvas ? (providerRef.value?.session ?? null) : null),
  (session, _previous, onCleanup) => {
    if (!session) return
    const release = bindFullCanvasViewBridge(session)
    const unlistenZoom = session.viewBus.on('view:zoom_changed', ({ zoom }) => {
      canvasZoom.value = zoom ?? null
    })
    onCleanup(() => {
      release()
      unlistenZoom()
    })
  }
)

watch(
  () =>
    props.fullCanvas && providerRef.value?.session ? trainingStepKey(props.step) || 'full' : '',
  (key) => {
    if (!key) return
    void nextTick(() => {
      previewViewBus()?.emit('view:fit_to_canvas_requested', {
        animate: false,
        userInitiated: true,
      })
    })
  }
)

watch(
  () => props.fullCanvas && props.publishBridge && !previewing.value,
  (on, _previous, onCleanup) => {
    if (!on) return
    onCleanup(claimBuilderFullCanvas())
  },
  { immediate: true }
)

watch(
  () => providerRef.value?.session ?? null,
  (session) => {
    if (!props.publishBridge) return
    bindBuilderDiagramSession(session, props.step)
  }
)

watch(publishedNodeRecord, () => {
  if (!props.publishBridge) return
  const session = providerRef.value?.session
  if (!session || !isBoundToStep(props.step)) return
  const nodes = (session.data?.nodes ?? [])
    .filter((node) => node.id)
    .map((node) => ({ id: node.id, text: node.text.trim() || node.id }))
  builderDiagramNodes.value = nodes
  if (!props.interactive || !props.step || nodes.length === 0) return
  alignInteractWithDiagram(props.step, nodes)
})

watch(
  () => {
    const interact = props.step ? readInteract(props.step) : null
    return {
      drag: interact?.mode === 'drag',
      saved: interact?.sequence_saved === true,
      blankCount: interact?.mode === 'drag' ? interact.blanks.length : 0,
      authoring: props.publishBridge,
      playing: previewing.value,
    }
  },
  (surface) => {
    const playingSurface = !surface.authoring || surface.playing
    if (!surface.drag) {
      if (props.step) bindTrainingDragSurface(null)
      trainingDragDropActive.value = false
      return
    }
    bindTrainingDragSurface(props.step ?? null, playingSurface)
    trainingDragDropActive.value = playingSurface && surface.saved && surface.blankCount > 0
    if (
      surface.authoring &&
      surface.saved &&
      surface.blankCount > 0 &&
      props.step &&
      !readStepAnim(props.step, DRAG_PRACTICE_ANIM_ID)
    ) {
      ensureDragPracticeAnim(props.step)
      builder.wake()
    }
    if (!surface.playing) {
      closeTrainingDragHint()
      clearTrainingDragMarks()
      return
    }
    const ids = new Set(
      (props.step ? readInteract(props.step)?.blanks : [])?.map((row) => row.node_id) ?? []
    )
    trainingDragMarks.value = Object.fromEntries(
      Object.entries(trainingDragMarks.value).filter(([id]) => ids.has(id))
    )
    trainingDragFilledIds.value = trainingDragFilledIds.value.filter((id) => ids.has(id))
  },
  { immediate: true }
)

const releaseCollabLock = registerTrainingUiLock({
  key: 'online-collab',
  scope: lockScope,
  isOpen: () => collabOpen.value,
  setOpen: (open: boolean) => {
    collabOpen.value = open
  },
})

onMounted(() => {
  window.addEventListener('keydown', onDiagramDeleteKey)
  eventBus.onWithOwner('training:diagram_frame_command', onDiagramFrameCommand, owner)
  eventBus.onWithOwner('training:drag_practice_ready', onDragPracticeReady, owner)
  eventBus.onWithOwner(
    'training:topic_apply_requested',
    ({ option }) => {
      const session = providerRef.value?.session
      if (session) applyTrainingTopicToDiagram(session, option, props.step?.diagram_type)
    },
    owner
  )
  eventBus.onWithOwner(
    'training:modal_open_requested',
    ({ key }) => {
      if (key === 'online-collab') collabOpen.value = true
    },
    owner
  )
  eventBus.onWithOwner(
    'training:modal_close_requested',
    () => {
      collabOpen.value = false
    },
    owner
  )
})

function previewViewBus() {
  return providerRef.value?.session.viewBus ?? null
}

const canDeleteDiagram = computed(
  () => props.interactive && props.publishBridge && !previewing.value && Boolean(props.step)
)

function onDiagramFrameCommand(payload: {
  command: 'format' | 'fit' | 'delete' | 'interact'
}): void {
  const step = props.step
  if (!step || !canDeleteDiagram.value) return
  if (payload.command === 'fit') onFitSlide()
  else if (payload.command === 'delete') removeDiagram()
  else if (payload.command === 'interact') toggleInteractDiagram(step)
}

function toggleInteractDiagram(step: NonNullable<typeof props.step>): void {
  const type = step.diagram_type
  if (!type) return
  if (step.interact_diagram) {
    step.interact_diagram = null
  } else {
    step.interact_diagram = type === 'mind_map' ? 'mindmap' : type
  }
  builder.wake()
}

function onDragPracticeReady(payload: { blanks: { node_id: string; answer: string }[] }): void {
  const step = props.step
  if (!props.publishBridge || !step || !isBoundToStep(step) || payload.blanks.length === 0) return
  const current = readInteract(step) ?? emptyInteract()
  writeInteract(step, {
    ...current,
    mode: 'drag',
    blanks: payload.blanks.map((row) => ({ node_id: row.node_id, answer: row.answer })),
    sequence_saved: true,
  })
  ensureDragPracticeAnim(step)
  builder.wake()
}

function removeDiagram(): void {
  const step = props.step
  if (!step || !canDeleteDiagram.value) return
  builder.wake()
  applyBlankSlide(step)
  diagramFrameSelected.value = false
}

const { handleDeleteNode } = useNodeActions({ registerEventBusListeners: false })

function onDiagramDeleteKey(event: KeyboardEvent): void {
  if (event.defaultPrevented || event.repeat || !canDeleteDiagram.value) return
  if (event.ctrlKey || event.metaKey || event.altKey) return
  if (!isDiagramDeleteKey(event) || isTypingTarget(event.target)) return
  if (trainingMarkHasSelection.value) return
  if (diagramFrameSelected.value) {
    event.preventDefault()
    removeDiagram()
    return
  }
  const session = providerRef.value?.session
  if (!session || (session.selectedNodes.length === 0 && !session.selectedConnectionId)) return
  event.preventDefault()
  handleDeleteNode()
}

function onFitSlide(): void {
  const step = props.step
  const host = slideHost()
  const fitted = host && props.interactive && props.publishBridge ? fitDiagramToSlide(host) : null
  if (!step || !fitted) {
    previewViewBus()?.emit('view:fit_to_canvas_requested', { animate: true, userInitiated: true })
    return
  }
  holdDiagramFrame(160)
  assignTrainingStepField(step, 'diagram_box', fitted.box)
  const viewport = fitted.viewport
  void nextTick().then(() => {
    previewViewBus()?.emit('view:viewport_apply_requested', viewport)
  })
}

function refitDiagramFrame(): void {
  previewViewBus()?.emit('view:fit_to_canvas_requested', { animate: false })
}

const REFIT_DEBOUNCE_MS = 160
const rootEl = ref<HTMLElement | null>(null)
let refitTimer = 0
let lastHost = ''
const resizeWatch =
  typeof ResizeObserver === 'undefined'
    ? null
    : new ResizeObserver(() => {
        const host = rootEl.value?.closest('.live-shell__main')
        if (!(host instanceof HTMLElement)) return
        const size = `${Math.round(host.clientWidth)}x${Math.round(host.clientHeight)}`
        const first = !lastHost
        if (size === lastHost) return
        lastHost = size
        if (first || host.clientWidth < 1 || host.clientHeight < 1) return
        window.clearTimeout(refitTimer)
        refitTimer = window.setTimeout(() => {
          previewViewBus()?.emit('view:fit_to_canvas_requested', { animate: false })
        }, REFIT_DEBOUNCE_MS)
      })

watch(rootEl, (el, previous) => {
  if (previous) resizeWatch?.unobserve(previous)
  if (el) resizeWatch?.observe(el)
})

const frameOwnsCanvas = computed(
  () => props.interactive && props.publishBridge && !previewing.value && !props.fullCanvas
)
const frameSizeMark = computed(() =>
  frameOwnsCanvas.value ? { [DIAGRAM_FRAME_SIZED_ATTR]: '' } : {}
)

useTrainingDiagramFrame({
  active: () => frameOwnsCanvas.value,
  step: () => props.step,
  host: () => {
    const main = rootEl.value?.closest('.live-shell__main')
    return main instanceof HTMLElement ? main : null
  },
  session: () => providerRef.value?.session ?? null,
  refit: refitDiagramFrame,
})

function slideHost(): HTMLElement | null {
  const main = rootEl.value?.closest('.live-shell__main')
  return main instanceof HTMLElement ? main : null
}

const dragPracticeOpen = computed(
  () => props.interactive && (dragPracticeSetupOpen.value || isDragPracticeSplitOpen())
)

watch(
  () => trainingStepKey(props.step),
  (key, previous) => {
    if (!previous || key === previous || !dragPracticeOpen.value) return
    exitDragPractice()
  }
)

const toolHost = computed(() => slideHost())
const toolStyle = computed(() => diagramToolStyle(props.step?.diagram_type, diagramBox(props.step)))
const {
  begin: beginBoxDrag,
  move: moveBox,
  end: endBoxDrag,
} = useDiagramBoxPointer(() => props.step, slideHost)

onUnmounted(() => {
  window.removeEventListener('keydown', onDiagramDeleteKey)
  if (dragPracticeOpen.value) exitDragPractice()
  window.clearTimeout(refitTimer)
  resizeWatch?.disconnect()
  closeTrainingDragHint()
  bindTrainingDragSurface(null)
  trainingDragDropActive.value = false
  releaseCollabLock()
  eventBus.removeAllListenersForOwner(owner)
  if (!props.publishBridge) return
  const session = providerRef.value?.session
  if (session && props.step && props.interactive && isBoundToStep(props.step)) {
    persistSession(props.step, session)
  }
  releaseBuilderDiagramBinding(session ?? null, props.step)
})
</script>

<template>
  <div
    ref="rootEl"
    v-bind="frameSizeMark"
    class="canvas-preview"
    :class="{ 'canvas-preview--full': fullCanvas }"
  >
    <DiagramSessionProvider
      v-if="spec"
      ref="providerRef"
      :key="sessionKey"
      :mode="interactive ? 'edit' : 'readonly'"
      :mind-map-canvas-mode="sessionMode"
      :spec="spec"
      :diagram-type="normalizedType"
    >
      <CanvasChrome
        v-if="showFullCanvasBar || (publishBridge && !fullCanvas)"
        :class="{ 'is-merged-ribbon': mergedRibbon }"
      >
        <CanvasTopBar
          :preview-lock="!deckNav"
          :hide-back="fullCanvas"
          :inline-toolbar="fullCanvas"
        />
      </CanvasChrome>
      <div class="canvas-preview__body">
        <DiagramCanvasHost
          class="canvas-preview__host"
          :show-minimap="false"
          :show-background="fullCanvas"
          fit-view-on-init
          :tight-fit="!fullCanvas"
          :hand-tool-active="!interactive"
          :presentation-hand-pan-mode="!interactive"
        />
        <Teleport
          v-if="toolHost && !fullCanvas && !voteSide"
          :to="toolHost"
        >
          <ZoomControls
            class="canvas-preview__zoom"
            :style="toolStyle"
            minimal
            fit-key="training.builder.fitSlide"
            :hand-tool-active="!interactive"
            @fit-to-screen="onFitSlide"
          >
            <template
              v-if="interactive"
              #leading
            >
              <I18nTooltip
                k="training.builder.diagramBoxMove"
                placement="top"
              >
                <button
                  type="button"
                  class="zoom-btn zoom-drag"
                  @pointerdown="beginBoxDrag('move', $event)"
                  @pointermove="moveBox"
                  @pointerup="endBoxDrag"
                  @pointercancel="endBoxDrag"
                >
                  <Move
                    class="w-4 h-4"
                    aria-hidden="true"
                  />
                  <I18nText k="training.builder.diagramDrag" />
                </button>
              </I18nTooltip>
            </template>
            <template
              v-if="canDeleteDiagram"
              #trailing
            >
              <I18nTooltip
                k="training.builder.diagramDelete"
                placement="top"
              >
                <button
                  type="button"
                  class="zoom-btn zoom-delete"
                  :aria-label="t('training.builder.diagramDelete')"
                  @pointerdown.stop
                  @click.stop="removeDiagram"
                >
                  <Trash2
                    class="w-4 h-4"
                    aria-hidden="true"
                  />
                </button>
              </I18nTooltip>
            </template>
          </ZoomControls>
        </Teleport>
        <MindMapSidePanel
          v-if="publishBridge && !previewing && activeTool"
          class="canvas-preview__side"
          :tool="activeTool"
          @close="closeActiveTool"
        />
      </div>
      <MindMapStatusBar
        v-if="showFullCanvasBar"
        :zoom="canvasZoom"
      />
      <OnlineCollabModal
        :visible="collabOpen"
        :diagram-id="null"
        mode="organization"
        @update:visible="collabOpen = $event"
      />
    </DiagramSessionProvider>
  </div>
</template>

<style scoped>
.canvas-preview {
  display: flex;
  height: 100%;
  min-height: 8rem;
  flex-direction: column;
  background: transparent;
}
.canvas-preview--full {
  background: #f9fafb;
}
.canvas-preview :deep(.canvas-chrome.is-merged-ribbon) {
  display: none;
}
.canvas-preview__body {
  position: relative;
  min-height: 0;
  flex: 1;
}
.canvas-preview__host {
  height: 100%;
  min-height: 8rem;
}
.canvas-preview :deep(.diagram-canvas) {
  height: 100%;
  min-height: 8rem;
}
.canvas-preview__zoom {
  position: absolute;
  z-index: 30;
}
.canvas-preview__side {
  position: absolute;
  inset: 0;
  z-index: 8;
  pointer-events: none;
}
.canvas-preview__side :deep(.mind-map-side-panel),
.canvas-preview__side :deep(.mind-map-waterfall-panel),
.canvas-preview__side :deep(.ai-brainstorm-panel) {
  pointer-events: auto;
}
</style>
