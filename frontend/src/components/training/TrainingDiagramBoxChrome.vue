<script setup lang="ts">
/**
 * Builder frame around the diagram: drag the tab to move it, the corner to resize it.
 * The diagram inside stays live, so nodes can still be picked and edited.
 */
import { Move } from '@lucide/vue'

import { useLanguage } from '@/composables'
import { clampDiagramBox, diagramBox } from '@/config/trainingSlideLayouts'
import type { TrainingBox, TrainingCourseStep } from '@/types/training'
import { assignTrainingStepField } from '@/utils/trainingStepPatch'

const props = defineProps<{
  step: TrainingCourseStep
  /** The page area the box percentages are measured against. */
  host: HTMLElement | null
}>()

const { t } = useLanguage()

let drag: {
  mode: 'move' | 'size'
  id: number
  x: number
  y: number
  box: TrainingBox
} | null = null

function begin(mode: 'move' | 'size', event: PointerEvent): void {
  if (!props.host) return
  event.preventDefault()
  event.stopPropagation()
  drag = {
    mode,
    id: event.pointerId,
    x: event.clientX,
    y: event.clientY,
    box: diagramBox(props.step),
  }
  if (event.currentTarget instanceof HTMLElement) {
    event.currentTarget.setPointerCapture(event.pointerId)
  }
}

function resized(box: TrainingBox, dx: number, dy: number): TrainingBox {
  const left = box.x - box.w / 2
  const top = box.y - box.h / 2
  const w = Math.min(100 - left, box.w + dx)
  const h = Math.min(100 - top, box.h + dy)
  return { x: left + w / 2, y: top + h / 2, w, h }
}

function onMove(event: PointerEvent): void {
  if (!drag || event.pointerId !== drag.id || !props.host) return
  const rect = props.host.getBoundingClientRect()
  const dx = ((event.clientX - drag.x) / (rect.width || 1)) * 100
  const dy = ((event.clientY - drag.y) / (rect.height || 1)) * 100
  const { box } = drag
  const next =
    drag.mode === 'move' ? { ...box, x: box.x + dx, y: box.y + dy } : resized(box, dx, dy)
  assignTrainingStepField(props.step, 'diagram_box', clampDiagramBox(next))
}

function end(event: PointerEvent): void {
  if (drag && event.pointerId === drag.id) drag = null
}
</script>

<template>
  <div class="diagram-box">
    <button
      type="button"
      class="diagram-box__grip"
      :title="t('training.builder.diagramBoxMove')"
      :aria-label="t('training.builder.diagramBoxMove')"
      @pointerdown="begin('move', $event)"
      @pointermove="onMove"
      @pointerup="end"
      @pointercancel="end"
    >
      <Move
        :size="12"
        aria-hidden="true"
      />
      <I18nText k="training.builder.diagramBox" />
    </button>
    <span
      class="diagram-box__size"
      :title="t('training.builder.diagramBoxResize')"
      @pointerdown="begin('size', $event)"
      @pointermove="onMove"
      @pointerup="end"
      @pointercancel="end"
    />
  </div>
</template>

<style scoped>
.diagram-box {
  position: absolute;
  inset: 0;
  z-index: 20;
  border: 1px dashed #a8a29e;
  pointer-events: none;
}
.diagram-box__grip {
  position: absolute;
  top: 0;
  left: 50%;
  display: inline-flex;
  align-items: center;
  gap: 0.25rem;
  padding: 0.12rem 0.5rem;
  transform: translateX(-50%);
  border: 1px solid #d6d3d1;
  border-top: 0;
  border-radius: 0 0 0.4rem 0.4rem;
  background: rgb(255 255 255 / 0.92);
  color: #57534e;
  font-size: 0.68rem;
  font-weight: 600;
  cursor: move;
  opacity: 0.7;
  pointer-events: auto;
  touch-action: none;
}
.diagram-box__grip:hover {
  color: #1c1917;
  opacity: 1;
}
.diagram-box__size {
  position: absolute;
  right: 0;
  bottom: 0;
  width: 0.8rem;
  height: 0.8rem;
  border-right: 2px solid #78716c;
  border-bottom: 2px solid #78716c;
  cursor: nwse-resize;
  pointer-events: auto;
  touch-action: none;
}
</style>
