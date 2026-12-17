<script setup lang="ts">
import { computed, ref, useId, watch } from 'vue'

import { useVueFlow } from '@vue-flow/core'

import { MapPin, Maximize, Minus, Plus } from '@lucide/vue'

import I18nText from '@/components/common/I18nText.vue'
import DiagramCanvasHost from '@/components/diagram/DiagramCanvasHost.vue'
import DiagramSessionProvider from '@/components/diagram/DiagramSessionProvider.vue'
import { useLanguage } from '@/composables/core/useLanguage'
import { videoTime } from '@/utils/trainingCenterProgress'
import type { LessonMap, StudyBranch } from '@/utils/trainingCenterStudy'

const props = defineProps<{
  map: LessonMap
  currentMs: number
  busy: boolean
  quizRequired?: boolean
}>()
const emit = defineEmits<{ jump: [nodeId: string] }>()
const { t } = useLanguage()
const provider = ref<InstanceType<typeof DiagramSessionProvider>>()
const flowId = `lesson-map-${useId()}`
const { zoomIn, zoomOut, fitView } = useVueFlow(flowId)

// Keep the spec stable during playback so zoom, pan and node identities survive.
const diagram = computed(() => {
  const { anchors, spec } = props.map
  const points: { id: string; ms: number; label: string }[] = []
  function label(id: string, text: string) {
    const ms = anchors[id]
    const value = `${videoTime(ms)} · ${text}`
    points.push({ id, ms, label: value })
    return value
  }
  function timed(node: StudyBranch): StudyBranch {
    return {
      uid: node.uid,
      text: label(node.uid, node.text),
      children: node.children?.map(timed),
    }
  }
  const display = {
    ...spec,
    topic: label('topic', spec.topic),
    children: spec.children.map(timed),
  }
  return { display, points: points.sort((a, b) => a.ms - b.ms) }
})
const active = computed(() => {
  const { points } = diagram.value
  const next = points.findIndex((point) => point.ms > props.currentMs)
  return points[(next === -1 ? points.length : next) - 1]
})
watch(
  [provider, active],
  ([host, point]) => {
    if (host && point) host.session.selectNodes(point.id)
  },
  { flush: 'post' }
)

function jump(id: string) {
  if (!props.busy && Number.isFinite(props.map.anchors[id])) emit('jump', id)
}
</script>

<template>
  <div
    class="map"
    :aria-busy="busy"
  >
    <div class="canvas">
      <DiagramSessionProvider
        ref="provider"
        mode="readonly"
        :vue-flow-id="flowId"
        diagram-type="mind_map"
        :spec="diagram.display"
      >
        <DiagramCanvasHost
          browse-mode
          tight-fit
          fit-view-on-init
          :show-minimap="false"
          @node-click="jump($event.id)"
        />
      </DiagramSessionProvider>
      <div class="zoom">
        <button
          type="button"
          :aria-label="t('editor.zoomOut')"
          @click="zoomOut()"
        >
          <Minus :size="16" />
        </button>
        <button
          type="button"
          :aria-label="t('editor.zoomIn')"
          @click="zoomIn()"
        >
          <Plus :size="16" />
        </button>
        <button
          type="button"
          :aria-label="t('editor.fitToScreen')"
          @click="fitView({ padding: 0.08 })"
        >
          <Maximize :size="16" />
        </button>
      </div>
    </div>
    <div class="legend">
      <label>
        <MapPin :size="16" />
        <select
          :aria-label="t('trainingCenter.study.map')"
          :value="active?.id"
          :disabled="busy"
          @change="jump(($event.target as HTMLSelectElement).value)"
        >
          <option
            v-for="point in diagram.points"
            :key="point.id"
            :value="point.id"
          >
            {{ point.label }}
          </option>
        </select>
      </label>
      <span
        ><I18nText
          :k="
            quizRequired ? 'trainingCenter.study.mapQuizHint' : 'trainingCenter.study.mapWatchHint'
          "
      /></span>
    </div>
  </div>
</template>

<style scoped>
.canvas {
  height: clamp(320px, 48cqi, 480px);
  position: relative;
  overflow: hidden;
}
.zoom {
  position: absolute;
  inset-inline-end: 10px;
  bottom: 10px;
  z-index: 5;
  display: flex;
  background: white;
  border: 1px solid var(--line);
  border-radius: 10px;
  box-shadow: 0 2px 10px #162e5d12;
}
.zoom button {
  display: grid;
  place-items: center;
  background: transparent;
  color: var(--muted);
  border: 0;
  width: 36px;
  height: 36px;
}
.zoom button:hover {
  color: var(--accent);
}
.legend,
label {
  display: flex;
  align-items: center;
  gap: 8px;
}
.legend {
  flex-wrap: wrap;
  justify-content: space-between;
  border-top: 1px solid var(--line);
  color: var(--muted);
  padding: 12px 16px;
  font-size: 13px;
}
label {
  max-width: 100%;
  color: var(--accent);
}
select {
  border: 0;
  min-width: 0;
  background: transparent;
  color: inherit;
  font: inherit;
  font-weight: 600;
  padding-block: 6px;
  text-overflow: ellipsis;
}
</style>
