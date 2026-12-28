<script setup lang="ts">
import { computed, onMounted, onScopeDispose, ref } from 'vue'

import { History, PanelRight, Pause, Play, RefreshCw, SkipBack, SkipForward } from '@lucide/vue'

import ExecutionGraph from './ExecutionGraph.vue'
import PromptInspector from './PromptInspector.vue'
import RunPath from './RunPath.vue'
import { getCluster } from './api'
import { useOpsLabels } from './labels'
import { type Cluster, type NodeId, phase } from './model'
import { useRuns } from './useRuns'
import { nodeState } from './workflow'

const { text, timestamp, nodeLabel, statusLabel, modeLabel } = useOpsLabels()
const {
  runs,
  runId,
  selected,
  active,
  loading,
  listError,
  refresh,
  traceState,
  trace,
  events,
  current,
  position,
  playing,
  seek,
  pause,
  togglePlayback,
  reconnect,
} = useRuns()
const panel = ref<'history' | 'inspector' | null>(null)
const cluster = ref<Cluster>()
const clusterError = ref(false)
const lifetime = new AbortController()
const mode = computed(() => {
  const decision = trace.value.decision
  if (!decision) return undefined
  const item = cluster.value?.agents[decision.responder].find((entry) => entry.id === decision.mode)
  return item ? modeLabel(item) : decision.mode
})

async function loadCluster() {
  clusterError.value = false
  try {
    cluster.value = await getCluster(lifetime.signal)
  } catch {
    if (!lifetime.signal.aborted) clusterError.value = true
  }
}

onMounted(loadCluster)
onScopeDispose(() => lifetime.abort())

function selectRun(id: string) {
  runId.value = id
  panel.value = null
}

function move(index: number) {
  pause()
  seek(index)
}

function inspect(node: NodeId) {
  pause()
  selected.value = node
  panel.value = 'inspector'
}
</script>

<template>
  <div class="mindagent-ops ma-controls">
    <header class="workflow-bar">
      <h2>{{ text.graph }}</h2>
      <small v-if="cluster">
        {{ Object.keys(cluster.agents).length }} {{ text.agents }} · {{ cluster.services.length }}
        {{ text.services }} · {{ cluster.model }}
      </small>
      <span
        v-else-if="clusterError"
        role="alert"
      >
        {{ text.clusterError }}
        <button
          type="button"
          class="ma-button ma-quiet"
          @click="loadCluster"
        >
          {{ text.retry }}
        </button>
      </span>
      <time
        v-if="active"
        :datetime="active.started_at"
      >
        {{ timestamp(active.started_at) }} · v{{ active.version }}
      </time>
      <span
        v-if="traceState === 'live'"
        class="status"
        data-phase="running"
        >{{ text.live }}</span
      >
      <span v-else-if="traceState === 'loading' || (loading && !active)">{{ text.loading }}</span>
      <span
        v-else-if="traceState === 'error' || listError"
        role="alert"
      >
        {{ listError ? text.loadError : text.traceError }}
        <button
          class="ma-button"
          type="button"
          @click="listError ? refresh() : reconnect()"
        >
          {{ text.retry }}
        </button>
      </span>
      <span v-else-if="!active">{{ text.empty }}</span>
      <div class="panels">
        <button
          class="ma-button"
          type="button"
          :aria-expanded="panel === 'history'"
          @click="panel = panel === 'history' ? null : 'history'"
        >
          <History :size="16" />{{ text.runs }}
        </button>
        <button
          class="ma-button"
          type="button"
          :aria-expanded="panel === 'inspector'"
          @click="panel = panel === 'inspector' ? null : 'inspector'"
        >
          <PanelRight :size="16" />{{ text.inspector }}
        </button>
      </div>
    </header>
    <div class="ops-layout">
      <section
        v-show="panel === 'history'"
        class="panel history"
      >
        <header>
          <h2>{{ text.runs }}</h2>
          <button
            class="ma-button ma-icon ma-quiet"
            type="button"
            :disabled="loading"
            :title="text.refresh"
            :aria-label="text.refresh"
            @click="refresh"
          >
            <RefreshCw :size="16" />
          </button>
        </header>
        <p
          v-if="listError"
          role="alert"
        >
          {{ text.loadError }}
        </p>
        <p v-else-if="!runs.length">{{ loading ? text.loading : text.empty }}</p>
        <div class="run-list">
          <button
            v-for="run in runs"
            :key="run.id"
            class="ma-button ma-row ma-quiet"
            type="button"
            :aria-pressed="run.id === runId"
            :title="run.id"
            @click="selectRun(run.id)"
          >
            <time :datetime="run.started_at">{{ timestamp(run.started_at) }}</time>
            <code>{{ run.id }}</code>
            <span
              class="status"
              :data-phase="phase(run.status)"
            >
              {{ statusLabel(run.status) }}
              <span>v{{ run.version }}</span>
            </span>
          </button>
        </div>
      </section>

      <section class="panel stage">
        <ExecutionGraph
          :trace="trace"
          :mode="mode"
          :selected="panel === 'inspector' ? selected : undefined"
          @select="inspect"
        />
        <div class="timeline">
          <RunPath
            v-if="trace.nodes.size"
            :trace="trace"
            :mode="mode"
            @select="inspect"
          />
          <div class="row">
            <strong>{{ text.timeline }}</strong>
            <span>{{ position }} / {{ events.length }}</span>
          </div>
          <input
            type="range"
            :aria-label="text.timeline"
            min="0"
            :max="events.length"
            :value="position"
            :disabled="!events.length"
            @input="move(($event.target as HTMLInputElement).valueAsNumber)"
          />
          <div class="row controls">
            <button
              class="ma-button ma-icon ma-quiet"
              type="button"
              :disabled="!position"
              :title="text.previous"
              :aria-label="text.previous"
              @click="move(position - 1)"
            >
              <SkipBack :size="16" />
            </button>
            <button
              type="button"
              class="ma-button ma-icon ma-primary"
              :disabled="!events.length"
              :title="playing ? text.pause : text.play"
              :aria-label="playing ? text.pause : text.play"
              @click="togglePlayback"
            >
              <component
                :is="playing ? Pause : Play"
                :size="16"
              />
            </button>
            <button
              class="ma-button ma-icon ma-quiet"
              type="button"
              :disabled="position >= events.length"
              :title="text.next"
              :aria-label="text.next"
              @click="move(position + 1)"
            >
              <SkipForward :size="16" />
            </button>
            <span v-if="current">
              {{ nodeLabel(current.node) }} ·
              {{ current.route ? text.routed : statusLabel(current.status) }}
            </span>
            <span v-else>{{ events.length ? text.start : text.noEvents }}</span>
            <button
              class="ma-button"
              type="button"
              :disabled="position === events.length"
              @click="move(events.length)"
            >
              {{ text.latest }}
            </button>
          </div>
        </div>
      </section>

      <PromptInspector
        v-show="panel === 'inspector'"
        class="panel details"
        :node="selected"
        :cluster="cluster"
        :decision="trace.decision"
        :state="nodeState(trace, selected)"
        :run-version="active?.version"
        :event="trace.nodes.get(selected)"
      />
    </div>
  </div>
</template>

<style src="../buttons.css"></style>
<style src="./workspace.css"></style>

<style scoped>
.mindagent-ops .workflow-bar {
  padding: 0 0 12px;
  justify-content: flex-start;
  gap: 12px;
  border: none;
}
.workflow-bar time {
  font-size: 13px;
  font-weight: 400;
  color: var(--ops-muted);
}
.panels {
  display: flex;
  gap: 8px;
  margin-inline-start: auto;
}
.ops-layout {
  display: flex;
  gap: 12px;
  min-height: clamp(600px, calc(100dvh - 190px), 980px);
}
.panel {
  background: var(--ops-panel);
  border: 1px solid var(--ops-border);
  border-radius: 14px;
  min-width: 0;
  min-height: 0;
  overflow: hidden;
}
.history {
  display: flex;
  flex-direction: column;
  flex: 0 0 228px;
}
.details {
  flex: 0 0 clamp(310px, 30cqi, 410px);
}
.details,
.history {
  max-height: clamp(600px, calc(100dvh - 190px), 980px);
}
.history p {
  color: var(--ops-muted);
  padding: 16px;
}
.run-list {
  overflow-y: auto;
  padding: 6px;
}
.run-list button {
  width: 100%;
}
time {
  font-weight: 600;
}
code {
  color: var(--ops-muted);
  font-size: 12px;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}
.status span {
  margin-left: auto;
  color: var(--ops-muted);
}
.stage {
  flex: 1;
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  grid-template-rows: 1fr auto;
}
.timeline {
  border-top: 1px solid var(--ops-border);
  padding: 14px;
}
input {
  width: 100%;
  margin: 10px 0;
  accent-color: var(--ops-primary);
}
.row {
  display: flex;
  gap: 4px;
  align-items: center;
  justify-content: space-between;
}
.row span {
  font-size: 13px;
  color: var(--ops-muted);
}
.controls span {
  flex: 1;
  padding-left: 6px;
  overflow-wrap: anywhere;
}
@container (max-width: 780px) {
  .ops-layout {
    flex-direction: column;
  }
  .history {
    flex-basis: auto;
  }
  .details {
    flex-basis: auto;
    max-height: 65dvh;
    order: -1;
  }
  .run-list {
    display: flex;
    gap: 4px;
    overflow-x: auto;
  }
  .run-list button {
    flex: 0 0 190px;
    min-width: 0;
  }
  .controls {
    flex-wrap: wrap;
  }
  .controls span {
    flex-basis: 100%;
    order: 1;
  }
}
</style>
