<script setup lang="ts">
/**
 * Dashed frame around the diagram. A click selects the whole diagram.
 * Drag moves it. Ctrl+drag, or the corner, resizes it.
 */
import { nextTick, onUnmounted, ref, watch } from 'vue'

import { useLanguage } from '@/composables'
import { eventBus } from '@/composables/core/useEventBus'
import { builderDiagramSession } from '@/composables/training/builderDiagramBridge'
import {
  diagramBoxPick,
  diagramBoxPicking,
  diagramBoxSelected,
  diagramFrameSelected,
} from '@/composables/training/diagramBoxPick'
import { useDiagramBoxPointer } from '@/composables/training/useDiagramBoxPointer'
import { deselectTrainingMarks } from '@/composables/training/useStepMarkEditor'
import type { TrainingCourseStep } from '@/types/training'

const EDGES = ['n', 'e', 's', 'w'] as const

const props = defineProps<{
  step: TrainingCourseStep
  /** The page area the box percentages are measured against. */
  host: HTMLElement | null
}>()

const { t } = useLanguage()
const menu = ref<{ x: number; y: number } | null>(null)
const menuRef = ref<HTMLElement | null>(null)

function selectFrame(): void {
  deselectTrainingMarks()
  const session = builderDiagramSession.value
  if (session && (session.selectedNodes.length > 0 || session.selectedConnectionId)) {
    session.clearSelection()
  }
  diagramFrameSelected.value = true
}

function openProperties(): void {
  if (diagramBoxPicking.value) return
  eventBus.emit('training:diagram_frame_command', { command: 'format' })
}

function onEdge(event: PointerEvent): void {
  if (event.button !== 0) return
  menu.value = null
  selectFrame()
  if (diagramBoxPicking.value) {
    diagramBoxPick.value += 1
    return
  }
  openProperties()
  begin(event.ctrlKey || event.metaKey ? 'size' : 'move', event)
}

function onSize(event: PointerEvent): void {
  if (event.button !== 0) return
  menu.value = null
  selectFrame()
  openProperties()
  begin('size', event)
}

function placeMenu(x: number, y: number): void {
  const pad = 8
  const width = menuRef.value?.offsetWidth ?? 0
  const height = menuRef.value?.offsetHeight ?? 0
  const maxX = width > 0 ? window.innerWidth - width - pad : x
  const maxY = height > 0 ? window.innerHeight - height - pad : y
  menu.value = {
    x: Math.min(Math.max(pad, x), Math.max(pad, maxX)),
    y: Math.min(Math.max(pad, y), Math.max(pad, maxY)),
  }
}

function onMenu(event: MouseEvent): void {
  event.preventDefault()
  event.stopPropagation()
  selectFrame()
  menu.value = { x: event.clientX, y: event.clientY }
  void nextTick(() => {
    if (menu.value) placeMenu(event.clientX, event.clientY)
  })
}

function runMenu(command: 'format' | 'fit' | 'delete' | 'interact'): void {
  menu.value = null
  eventBus.emit('training:diagram_frame_command', { command })
}

function onMenuKey(event: KeyboardEvent): void {
  if (event.key === 'Escape') menu.value = null
}

function onMenuPointer(event: PointerEvent): void {
  const target = event.target
  if (target instanceof Element && target.closest('.diagram-frame-menu')) return
  menu.value = null
}

const { begin, move, end } = useDiagramBoxPointer(
  () => props.step,
  () => props.host
)

watch(
  () => {
    const session = builderDiagramSession.value
    if (!session) return ''
    return `${session.selectedNodes.join(',')}|${session.selectedConnectionId || ''}`
  },
  (picked) => {
    if (picked.replace('|', '')) diagramFrameSelected.value = false
  }
)

watch(menu, (shown, _previous, onCleanup) => {
  if (!shown) return
  document.addEventListener('pointerdown', onMenuPointer, true)
  window.addEventListener('keydown', onMenuKey)
  onCleanup(() => {
    document.removeEventListener('pointerdown', onMenuPointer, true)
    window.removeEventListener('keydown', onMenuKey)
  })
})

onUnmounted(() => {
  diagramFrameSelected.value = false
  menu.value = null
})
</script>

<template>
  <div
    class="diagram-box"
    :class="{
      'is-picking': diagramBoxPicking,
      'is-selected': diagramFrameSelected || diagramBoxSelected,
      'is-anim-picked': diagramBoxSelected,
    }"
  >
    <button
      v-for="edge in EDGES"
      :key="edge"
      type="button"
      class="diagram-box__hit"
      :class="`diagram-box__hit--${edge}`"
      :title="edge === 'n' ? t('training.builder.diagramBoxMove') : undefined"
      :aria-label="edge === 'n' ? t('training.builder.diagramBox') : undefined"
      :aria-hidden="edge === 'n' ? undefined : true"
      :tabindex="edge === 'n' ? 0 : -1"
      @pointerdown.stop="onEdge"
      @contextmenu.stop.prevent="onMenu"
      @pointermove="move"
      @pointerup="end"
      @pointercancel="end"
    />
    <span
      class="diagram-box__size"
      :title="t('training.builder.diagramBoxResize')"
      @pointerdown.stop="onSize"
      @contextmenu.stop.prevent="onMenu"
      @pointermove="move"
      @pointerup="end"
      @pointercancel="end"
    />
  </div>
  <Teleport to="body">
    <div
      v-if="menu"
      ref="menuRef"
      class="training-stone-menu diagram-frame-menu"
      :style="{ left: `${menu.x}px`, top: `${menu.y}px` }"
      @contextmenu.prevent
    >
      <button
        type="button"
        class="training-stone-menu__row"
        @click="runMenu('format')"
      >
        <span><I18nText k="training.builder.markFormat" /></span>
      </button>
      <button
        type="button"
        class="training-stone-menu__row"
        @click="runMenu('fit')"
      >
        <span><I18nText k="training.builder.fitSlide" /></span>
      </button>
      <button
        v-if="step.diagram_type"
        type="button"
        class="training-stone-menu__row"
        @click="runMenu('interact')"
      >
        <span>
          <I18nText
            :k="
              step.interact_diagram
                ? 'training.builder.interactRemove'
                : 'training.builder.interactAdd'
            "
          />
        </span>
      </button>
      <hr class="training-stone-menu__rule" />
      <button
        type="button"
        class="training-stone-menu__row training-stone-menu__row--danger"
        @click="runMenu('delete')"
      >
        <span><I18nText k="training.builder.diagramDelete" /></span>
      </button>
    </div>
  </Teleport>
</template>

<style scoped>
.diagram-box {
  position: absolute;
  inset: 0;
  z-index: 20;
  border: 1px dashed #a8a29e;
  pointer-events: none;
}
.diagram-box.is-picking {
  border-color: #78716c;
}
.diagram-box.is-selected {
  border-width: 3px;
  border-style: dashed;
  border-color: #1c1917;
}
.diagram-box.is-anim-picked {
  border-color: #1c1917;
}
.diagram-box__hit {
  position: absolute;
  z-index: 1;
  padding: 0;
  border: 0;
  background: transparent;
  cursor: pointer;
  pointer-events: auto;
}
.diagram-box__hit--n,
.diagram-box__hit--s {
  left: 0;
  right: 0;
  height: 12px;
}
.diagram-box__hit--n {
  top: 0;
}
.diagram-box__hit--s {
  bottom: 0;
}
.diagram-box__hit--e,
.diagram-box__hit--w {
  top: 0;
  bottom: 0;
  width: 12px;
}
.diagram-box__hit--w {
  left: 0;
}
.diagram-box__hit--e {
  right: 0;
}
.diagram-box__size {
  position: absolute;
  right: 0;
  bottom: 0;
  width: 0.8rem;
  height: 0.8rem;
  border-right: 2px solid #78716c;
  border-bottom: 2px solid #78716c;
  z-index: 2;
  cursor: nwse-resize;
  pointer-events: auto;
  touch-action: none;
}
</style>
