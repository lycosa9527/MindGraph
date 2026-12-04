<script setup lang="ts">
/**
 * Dashed frame around the diagram. The corner scales it.
 * Moving the diagram lives on the zoom bar.
 */
import { useLanguage } from '@/composables'
import {
  diagramBoxPick,
  diagramBoxPicking,
  diagramBoxSelected,
} from '@/composables/training/diagramBoxPick'
import { useDiagramBoxPointer } from '@/composables/training/useDiagramBoxPointer'
import type { TrainingCourseStep } from '@/types/training'

const EDGES = ['n', 'e', 's', 'w'] as const

const props = defineProps<{
  step: TrainingCourseStep
  /** The page area the box percentages are measured against. */
  host: HTMLElement | null
}>()

const { t } = useLanguage()

function pick(): void {
  diagramBoxPick.value += 1
}

const { begin, move, end } = useDiagramBoxPointer(
  () => props.step,
  () => props.host
)
</script>

<template>
  <div
    class="diagram-box"
    :class="{ 'is-picking': diagramBoxPicking, 'is-anim-picked': diagramBoxSelected }"
  >
    <button
      v-for="edge in EDGES"
      v-show="diagramBoxPicking"
      :key="edge"
      type="button"
      class="diagram-box__hit"
      :class="`diagram-box__hit--${edge}`"
      :aria-label="edge === 'n' ? t('training.builder.animDiagram') : undefined"
      :aria-hidden="edge === 'n' ? undefined : true"
      :tabindex="edge === 'n' ? 0 : -1"
      @pointerdown.stop="pick"
    />
    <span
      class="diagram-box__size"
      :title="t('training.builder.diagramBoxResize')"
      @pointerdown="begin('size', $event)"
      @pointermove="move"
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
.diagram-box.is-picking {
  border-color: #78716c;
}
.diagram-box.is-anim-picked {
  border-color: #1c1917;
  border-style: solid;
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
