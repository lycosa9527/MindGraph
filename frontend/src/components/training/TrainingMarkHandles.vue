<script setup lang="ts">
import { TEXT_BOX_EDGES, type TextBoxEdge } from '@/config/trainingTextBubbles'

withDefaults(
  defineProps<{
    edges?: readonly TextBoxEdge[]
    crop?: boolean
    rotatable?: boolean
  }>(),
  { edges: () => TEXT_BOX_EDGES, crop: false, rotatable: false }
)

const emit = defineEmits<{
  pick: [event: PointerEvent, edge: TextBoxEdge]
  turn: [event: PointerEvent]
}>()

function onTurn(event: PointerEvent): void {
  event.stopPropagation()
  emit('turn', event)
}

function onPointer(event: PointerEvent, edge: TextBoxEdge): void {
  event.stopPropagation()
  emit('pick', event, edge)
}
</script>

<template>
  <span
    v-for="edge in edges"
    :key="edge"
    class="mark-handle"
    :class="[`mark-handle--${edge}`, { 'mark-handle--crop': crop }]"
    @pointerdown="onPointer($event, edge)"
  />
  <span
    v-if="rotatable && !crop"
    class="mark-handle mark-handle--turn"
    @pointerdown="onTurn"
  />
</template>

<style scoped>
.mark-handle {
  position: absolute;
  z-index: 3;
  width: 9px;
  height: 9px;
  box-sizing: border-box;
  border: 1px solid #78716c;
  border-radius: 999px;
  background: #fff;
  box-shadow: 0 1px 2px rgb(28 25 23 / 0.18);
  transform: translate(-50%, -50%);
  pointer-events: auto;
}
.mark-handle--turn {
  top: -22px;
  left: 50%;
  width: 11px;
  height: 11px;
  cursor: grab;
}
.mark-handle--turn::after {
  content: '';
  position: absolute;
  top: 100%;
  left: 50%;
  width: 1px;
  height: 12px;
  background: #78716c;
  transform: translateX(-50%);
}
.mark-handle--crop {
  border: 0;
  border-radius: 1px;
  background: #1c1917;
  box-shadow: 0 0 0 1px #fff;
}
.mark-handle--crop.mark-handle--n,
.mark-handle--crop.mark-handle--s {
  width: 16px;
  height: 4px;
}
.mark-handle--crop.mark-handle--e,
.mark-handle--crop.mark-handle--w {
  width: 4px;
  height: 16px;
}
.mark-handle--crop.mark-handle--nw,
.mark-handle--crop.mark-handle--ne,
.mark-handle--crop.mark-handle--sw,
.mark-handle--crop.mark-handle--se {
  width: 10px;
  height: 10px;
}
.mark-handle--nw,
.mark-handle--w,
.mark-handle--sw {
  left: 0;
}
.mark-handle--n,
.mark-handle--s {
  left: 50%;
}
.mark-handle--ne,
.mark-handle--e,
.mark-handle--se {
  left: 100%;
}
.mark-handle--nw,
.mark-handle--n,
.mark-handle--ne {
  top: 0;
}
.mark-handle--w,
.mark-handle--e {
  top: 50%;
}
.mark-handle--sw,
.mark-handle--s,
.mark-handle--se {
  top: 100%;
}
.mark-handle--n,
.mark-handle--s {
  cursor: ns-resize;
}
.mark-handle--e,
.mark-handle--w {
  cursor: ew-resize;
}
.mark-handle--nw,
.mark-handle--se {
  cursor: nwse-resize;
}
.mark-handle--ne,
.mark-handle--sw {
  cursor: nesw-resize;
}
</style>
