<script setup lang="ts">
import { computed, nextTick, ref } from 'vue'

import { type Edge, Handle, MarkerType, Position, VueFlow, useVueFlow } from '@vue-flow/core'
import '@vue-flow/core/dist/style.css'
import { useResizeObserver } from '@vueuse/core'

import {
  BookOpen,
  Database,
  Layers,
  Maximize,
  MessageSquareText,
  Minus,
  Network,
  Plus,
  Search,
  Send,
  Workflow,
} from '@lucide/vue'

import { useOpsLabels } from './labels'
import { type NodeId, hasPrompt, isNode } from './model'
import { type Step, type Trace, isStep, nodeState, workflowAt, workflowLayout } from './workflow'

const props = defineProps<{ trace: Trace; selected?: NodeId; mode?: string }>()
const emit = defineEmits<{ select: [node: NodeId] }>()
const { text, statusLabel } = useOpsLabels()
const canvas = ref<HTMLElement>()
const { fitView, zoomIn, zoomOut } = useVueFlow('mindagent-ops')
const vertical = ref(false)
const nodes = computed(() => workflowLayout(vertical.value))
const workflow = computed(() => workflowAt(props.trace))
const icons = {
  userPrompt: MessageSquareText,
  coordinator: Workflow,
  memory: Database,
  retrieval: Search,
  teaching: BookOpen,
  diagram: Network,
  finalOutput: Send,
}
const ports = [
  { type: 'source', side: Position.Right, vertical: false },
  { type: 'target', side: Position.Left, vertical: false },
  { type: 'source', side: Position.Bottom, vertical: true },
  { type: 'target', side: Position.Top, vertical: true },
] as const

function status(id: Step) {
  if (id === 'userPrompt') return workflow.value.input
  if (id === 'finalOutput') return workflow.value.output
  return isNode(id) ? nodeState(props.trace, id) : 'unknown'
}

function role(id: NodeId) {
  if (props.trace.decision?.responder === id && props.mode) return props.mode
  return hasPrompt(id) ? text.value.agent : text.value.service
}

function caption(id: Exclude<Step, 'context'>) {
  const labels = text.value
  if (id === 'userPrompt' && workflow.value.input === 'succeeded') return labels.received
  if (id === 'finalOutput' && workflow.value.output === 'succeeded') {
    return workflow.value.response === 'diagram' ? labels.proposal : labels.answer
  }
  if (isNode(id)) {
    const event = props.trace.nodes.get(id)
    if (id === 'coordinator' && event?.route) return labels.routed
    if (event) return statusLabel(event.status)
    if (props.trace.decision?.responder === id) return labels.planned
  }
  return status(id) === 'unknown' ? labels.descriptions[id] : statusLabel(status(id))
}

const edges = computed<Edge[]>(() =>
  workflow.value.routes.map(({ source, target, state }) => {
    const inactive = state === 'unknown'
    const color = inactive
      ? '#94a3b8'
      : state === 'failed' || state === 'cancelled'
        ? '#dc5367'
        : '#3982f6'
    return {
      id: `${source}-${target}`,
      source,
      target,
      sourceHandle: vertical.value ? Position.Bottom : Position.Right,
      targetHandle: vertical.value ? Position.Top : Position.Left,
      type: 'default',
      animated: state === 'running',
      markerEnd: { type: MarkerType.ArrowClosed, color, width: 14, height: 14 },
      style: {
        stroke: color,
        strokeWidth: inactive ? 1.8 : 2.5,
        strokeDasharray: '6 5',
        opacity: inactive ? 0.72 : 1,
      },
    }
  })
)

function fit() {
  void fitView({ padding: 0.06, maxZoom: 1.2 })
}
useResizeObserver(canvas, ([entry]) => {
  if (!entry?.contentRect.width) return
  vertical.value = entry.contentRect.width < 920
  void nextTick(fit)
})
</script>

<template>
  <div
    ref="canvas"
    class="graph"
    :class="{ vertical }"
  >
    <VueFlow
      id="mindagent-ops"
      :nodes="nodes"
      :edges="edges"
      :nodes-draggable="false"
      :nodes-connectable="false"
      :edges-updatable="false"
      :elements-selectable="false"
      :nodes-focusable="false"
      :edges-focusable="false"
      :delete-key-code="null"
      :min-zoom="0.25"
      :max-zoom="2"
      @nodes-initialized="fit"
    >
      <template #node-trace="{ id }">
        <template v-if="isStep(id)">
          <template
            v-for="port in ports"
            :key="port.side"
          >
            <Handle
              v-if="port.type === 'source' ? id !== 'finalOutput' : id !== 'userPrompt'"
              :id="port.side"
              :type="port.type"
              :position="port.side"
              :class="{ unused: port.vertical !== vertical }"
              :connectable="false"
            />
          </template>
          <span
            v-if="id === 'context'"
            class="join"
            :title="text.context"
            :aria-label="text.context"
            role="img"
          >
            <Layers :size="15" />
          </span>
          <component
            :is="isNode(id) ? 'button' : 'div'"
            v-else
            :type="isNode(id) ? 'button' : undefined"
            class="node nodrag nopan"
            :class="{ 'ma-button': isNode(id) }"
            :data-step="id"
            :data-phase="status(id)"
            :aria-pressed="isNode(id) ? selected === id : undefined"
            @click="isNode(id) && emit('select', id)"
          >
            <span
              v-if="isNode(id)"
              class="role"
              :title="role(id)"
              >{{ role(id) }}</span
            >
            <strong>
              <span class="symbol"
                ><component
                  :is="icons[id]"
                  :size="17"
              /></span>
              {{ text[id] }}
            </strong>
            <span
              class="detail"
              :class="{ status: status(id) !== 'unknown' }"
              :data-phase="status(id)"
            >
              {{ caption(id) }}
              <span v-if="isNode(id) && trace.nodes.get(id)?.count != null">
                {{ trace.nodes.get(id)?.count }}
              </span>
              <span v-else-if="isNode(id) && trace.nodes.has(id) && status(id) !== 'running'"
                >{{ trace.nodes.get(id)?.elapsed_ms }} ms</span
              >
            </span>
          </component>
        </template>
      </template>
    </VueFlow>
    <div class="legend">
      <span>{{ text.available }}</span>
      <span>{{ text.traversed }}</span>
    </div>
    <div class="tools">
      <button
        class="ma-button ma-icon ma-quiet"
        type="button"
        :title="text.zoomOut"
        :aria-label="text.zoomOut"
        @click="zoomOut()"
      >
        <Minus :size="16" />
      </button>
      <button
        class="ma-button ma-icon ma-quiet"
        type="button"
        :title="text.zoomIn"
        :aria-label="text.zoomIn"
        @click="zoomIn()"
      >
        <Plus :size="16" />
      </button>
      <button
        class="ma-button ma-icon ma-quiet"
        type="button"
        :title="text.fit"
        :aria-label="text.fit"
        @click="fit"
      >
        <Maximize :size="16" />
      </button>
    </div>
  </div>
</template>

<style scoped>
.graph {
  min-height: 460px;
  min-width: 0;
  position: relative;
  background-color: color-mix(in srgb, var(--ops-tint) 60%, var(--ops-panel));
  background-image: radial-gradient(
    color-mix(in srgb, var(--ops-muted) 25%, transparent) 1px,
    transparent 1px
  );
  background-size: 18px 18px;
}
.graph.vertical {
  min-height: 730px;
}
.graph :deep(.vue-flow__handle) {
  width: 9px;
  height: 9px;
  background: var(--ops-panel);
  border: 2px solid #6696ed;
  border-radius: 50%;
  pointer-events: none;
  z-index: 1;
}
.graph :deep(.vue-flow__handle.unused) {
  opacity: 0;
}
.graph :deep(.vue-flow) {
  position: absolute;
  inset: 0;
}
.join {
  width: 28px;
  height: 28px;
  display: grid;
  place-items: center;
  background: var(--ops-panel);
  color: var(--ops-primary);
  border-radius: 50%;
  border: 1px solid var(--ops-border);
}
.graph .node {
  --symbol: #4864de;
  display: flex;
  flex-direction: column;
  align-items: stretch;
  justify-content: center;
  pointer-events: auto;
  gap: 6px;
  width: 176px;
  height: 96px;
  max-width: none;
  padding: 12px 14px;
  border: 1px solid var(--ops-border);
  border-radius: 13px;
  background: var(--ops-panel);
  box-shadow:
    0 3px 10px #193e6910,
    0 1px 2px #193e6914;
}
.graph .node[data-step='userPrompt'] {
  --symbol: #246beb;
}
.graph .node[data-step='memory'] {
  --symbol: #8850dd;
}
.graph .node[data-step='retrieval'] {
  --symbol: #078887;
}
.graph .node[data-step='teaching'] {
  --symbol: #365ee8;
}
.graph .node[data-step='diagram'] {
  --symbol: #bf5a21;
}
.graph .node[data-step='finalOutput'] {
  --symbol: #0c9770;
}
.graph .node:is(:hover, [aria-pressed='true'], [data-phase='running']) {
  border-color: var(--ops-primary);
  box-shadow:
    0 0 0 3px var(--ops-focus),
    0 5px 20px #193e691a;
}
.graph .node[data-phase='failed'] {
  border-color: var(--ops-danger);
}
.node strong,
.detail,
.legend,
.legend span,
.tools {
  display: flex;
  align-items: center;
  gap: 8px;
}
.node strong {
  font-size: 15px;
  font-weight: 650;
  line-height: 1.2;
}
.symbol {
  display: grid;
  place-items: center;
  width: 26px;
  height: 26px;
  color: white;
  background: var(--symbol);
  border-radius: 7px;
}
.role {
  font-size: 12px;
  line-height: 16px;
  text-align: start;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  color: var(--ops-primary);
}
.node[data-phase='skipped'] {
  border-style: dashed;
  box-shadow: none;
}
.node[data-phase='skipped'] .role {
  color: var(--ops-muted);
}
.detail {
  color: var(--ops-muted);
  font-size: 12px;
  font-weight: 450;
  line-height: 1.25;
  white-space: nowrap;
}
.status span {
  margin-left: auto;
  color: var(--ops-muted);
}
.legend {
  position: absolute;
  top: 12px;
  left: 16px;
  font-size: 12px;
  color: var(--ops-muted);
  gap: 16px;
  pointer-events: none;
}
.legend span::before {
  content: '';
  width: 24px;
  border-top: 2px dashed #94a3b8;
}
.legend span + span::before {
  border-color: #3982f6;
}
.tools {
  position: absolute;
  bottom: 10px;
  left: 10px;
  gap: 2px;
  background: var(--ops-panel);
  border-radius: calc(var(--ma-radius) + 3px);
  border: 1px solid var(--ops-border);
  padding: 2px;
}
@media (prefers-reduced-motion: reduce) {
  .graph :deep(.vue-flow__edge.animated path) {
    animation: none;
  }
}
</style>
