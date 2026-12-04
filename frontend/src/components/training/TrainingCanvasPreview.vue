<script setup lang="ts">
import { computed, inject, nextTick, onMounted, onUnmounted, ref, watch } from 'vue'
import { useRoute } from 'vue-router'

import { storeToRefs } from 'pinia'

import { Move, Trash2 } from '@lucide/vue'

import { CanvasChrome, CanvasTopBar, MindMapSidePanel, ZoomControls } from '@/components/canvas'
import DragPracticePanel from '@/components/canvas/DragPracticePanel.vue'
import DragPracticeSetupModal from '@/components/canvas/DragPracticeSetupModal.vue'
import I18nText from '@/components/common/I18nText.vue'
import I18nTooltip from '@/components/common/I18nTooltip.vue'
import DiagramCanvasHost from '@/components/diagram/DiagramCanvasHost.vue'
import DiagramSessionProvider from '@/components/diagram/DiagramSessionProvider.vue'
import { OnlineCollabModal } from '@/components/workshop'
import { normalizeDiagramTypeKey } from '@/composables/canvasPage/newCanvasBootstrap'
import { useMindMapSideToolbarState } from '@/composables/canvasToolbar/useMindMapSideToolbarState'
import { eventBus } from '@/composables/core/useEventBus'
import { useLanguage } from '@/composables/core/useLanguage'
import {
  dragPracticeSetupOpen,
  exitDragPractice,
  isDragPracticeSplitOpen,
} from '@/composables/mindMap/useDragPractice'
import {
  bindBuilderDiagramSession,
  builderDiagramNodes,
  frameDiagramSession,
  isBoundToStep,
  registerBuilderFrameTarget,
  sameBoundStep,
  trainingStepKey,
} from '@/composables/training/builderDiagramBridge'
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
  trainingDragHint,
  trainingDragKnockActive,
  trainingDragMarks,
  trainingDragPicking,
} from '@/composables/training/trainingDragKnock'
import { readFocusNodeId, readInteract } from '@/composables/training/trainingInteract'
import { alignInteractWithDiagram } from '@/composables/training/trainingInteractAlign'
import { applyTrainingTopicToDiagram } from '@/composables/training/trainingTopicApply'
import { TRAINING_LOCK_SCOPE, registerTrainingUiLock } from '@/composables/training/trainingUiLock'
import { useDiagramBoxPointer } from '@/composables/training/useDiagramBoxPointer'
import { useTrainingDiagramFrame } from '@/composables/training/useTrainingDiagramFrame'
import { diagramToolStyle } from '@/config/diagramToolPlacement'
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
    /** The builder canvas owns the walk list. Playback must not replace it. */
    publishBridge?: boolean
    /** Frame the guided-reading node instead of the whole diagram. */
    followWalk?: boolean
    step?: TrainingCourseStep | null
  }>(),
  { publishBridge: true, followWalk: false, step: null }
)

const route = useRoute()
const uiStore = useUIStore()
const builder = useTrainingBuilderStore()
const { previewing } = storeToRefs(builder)
const { t } = useLanguage()
const deckNav = useTrainingDeckNav()
const mergedRibbon = computed(() => isTrainingBuilderPath(route.path))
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
    `${trainingStepKey(props.step) || 'pos-x'}:${normalizedType.value}:${sessionMode.value}:${
      props.interactive ? 'edit' : 'ro'
    }`
)

function hydrateSpec(): Record<string, unknown> | null {
  const stored = readStepDiagramSpec(props.step)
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
      if (props.interactive && isBoundToStep(previous)) {
        writeStepDiagramSpec(previous, session)
      }
      return
    }
    bindBuilderDiagramSession(session, step)
  }
)

watch(
  sessionKey,
  () => {
    spec.value = hydrateSpec()
  },
  { immediate: true }
)

const walkNodeId = computed(() => (props.step ? readFocusNodeId(props.step) : null))

const publishedNodeRecord = computed(() => {
  if (!props.publishBridge) return ''
  const nodes = providerRef.value?.session.data?.nodes ?? []
  return nodes.map((node) => `${node.id}\0${(node.text || '').trim()}`).join('|')
})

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
  () => (props.followWalk ? (providerRef.value?.session ?? null) : null),
  (session, _previous, onCleanup) => {
    if (!session) return
    const release = registerBuilderFrameTarget(session)
    onCleanup(release)
    const nodeId = walkNodeId.value
    if (nodeId) frameDiagramSession(session, nodeId, 0)
  }
)

watch(
  () => {
    const interact = props.step ? readInteract(props.step) : null
    return {
      drag: interact?.mode === 'drag',
      saved: interact?.sequence_saved === true,
      blankCount: interact?.mode === 'drag' ? interact.blanks.length : 0,
      authoring: props.publishBridge,
      playing: previewing.value,
      picking: trainingDragPicking.value,
    }
  },
  (surface) => {
    const playingSurface = !surface.authoring || surface.playing
    if (!surface.drag) {
      if (props.step) bindTrainingDragSurface(null)
      trainingDragKnockActive.value = false
      trainingDragDropActive.value = false
      return
    }
    bindTrainingDragSurface(props.step ?? null, playingSurface)
    trainingDragKnockActive.value = surface.authoring && !surface.playing && surface.picking
    trainingDragDropActive.value = playingSurface && surface.saved && surface.blankCount > 0
    if (!surface.playing) {
      if (trainingDragHint.value && !trainingDragHint.value.editable) closeTrainingDragHint()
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

watch(walkNodeId, (nodeId) => {
  const session = props.followWalk ? providerRef.value?.session : null
  if (!session || !nodeId) return
  frameDiagramSession(session, nodeId, 0)
})

const releaseCollabLock = registerTrainingUiLock({
  key: 'online-collab',
  scope: lockScope,
  isOpen: () => collabOpen.value,
  setOpen: (open: boolean) => {
    collabOpen.value = open
  },
})

onMounted(() => {
  eventBus.onWithOwner(
    'training:topic_apply_requested',
    ({ option }) => {
      const session = providerRef.value?.session
      if (session) applyTrainingTopicToDiagram(session, option)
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

function removeDiagram(): void {
  const step = props.step
  if (!step || !canDeleteDiagram.value) return
  builder.wake()
  applyBlankSlide(step)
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
        if (props.followWalk) return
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

useTrainingDiagramFrame({
  active: () => props.interactive && props.publishBridge && !previewing.value,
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
  if (dragPracticeOpen.value) exitDragPractice()
  window.clearTimeout(refitTimer)
  resizeWatch?.disconnect()
  if (trainingDragHint.value && !trainingDragHint.value.editable) closeTrainingDragHint()
  bindTrainingDragSurface(null)
  trainingDragKnockActive.value = false
  trainingDragDropActive.value = false
  releaseCollabLock()
  eventBus.removeAllListenersForOwner(owner)
  if (!props.publishBridge) return
  const session = providerRef.value?.session
  if (session && props.step && props.interactive && isBoundToStep(props.step)) {
    writeStepDiagramSpec(props.step, session)
  }
  releaseBuilderDiagramBinding(session ?? null, props.step)
})
</script>

<template>
  <div
    ref="rootEl"
    class="canvas-preview"
    :class="{ 'canvas-page--drag-practice': interactive && isDragPracticeSplitOpen() }"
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
        v-if="publishBridge"
        :class="{ 'is-merged-ribbon': mergedRibbon }"
      >
        <CanvasTopBar :preview-lock="!deckNav" />
      </CanvasChrome>
      <div
        class="canvas-preview__body"
        :class="{ 'is-drag-practice': interactive && isDragPracticeSplitOpen() }"
      >
        <DiagramCanvasHost
          class="canvas-preview__host"
          :show-minimap="false"
          :show-background="false"
          :fit-view-on-init="!followWalk"
          tight-fit
          :hand-tool-active="!interactive"
          :presentation-hand-pan-mode="!interactive"
        />
        <Teleport
          v-if="toolHost"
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
        <DragPracticePanel v-if="interactive && isDragPracticeSplitOpen()" />
        <DragPracticeSetupModal v-if="interactive" />
        <MindMapSidePanel
          v-if="publishBridge && activeTool"
          class="canvas-preview__side"
          :tool="activeTool"
          @close="closeActiveTool"
        />
      </div>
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
.canvas-preview :deep(.canvas-chrome.is-merged-ribbon) {
  display: none;
}
.canvas-preview__body {
  position: relative;
  min-height: 0;
  flex: 1;
}
.canvas-preview__body.is-drag-practice {
  display: grid;
  grid-template-columns: minmax(0, 1fr) min(320px, 42%);
  grid-template-rows: minmax(0, 1fr);
  min-height: 0;
  overflow: hidden;
}
.canvas-preview__body.is-drag-practice .canvas-preview__host {
  min-width: 0;
  min-height: 0;
  height: 100%;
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
