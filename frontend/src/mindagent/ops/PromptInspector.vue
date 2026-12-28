<script setup lang="ts">
import { computed, ref, toRef } from 'vue'

import { useOpsLabels } from './labels'
import { type Cluster, type NodeId, type RunEvent, hasPrompt } from './model'
import { usePrompts } from './usePrompts'
import type { Trace } from './workflow'

const props = defineProps<{
  node: NodeId
  event?: RunEvent
  runVersion?: number
  cluster?: Cluster
  decision?: Trace['decision']
  state: string
}>()
const { text, statusLabel, timestamp, nodeLabel, modeLabel } = useOpsLabels()
const modes = computed(() =>
  hasPrompt(props.node) ? (props.cluster?.agents[props.node] ?? []) : []
)
const history = ref(false)
const {
  releases,
  active,
  loading,
  loadError,
  load,
  template,
  dirty,
  original,
  sample,
  focus,
  reason,
  restoring,
  restore,
  testing,
  result,
  compare,
  canTest,
  publishing,
  published,
  canPublish,
  save,
  error,
  conflict,
} = usePrompts(toRef(props, 'node'))

const pinned = computed(
  () =>
    releases.value.find((release) => release.version === props.runVersion)?.templates[props.node]
)

function switchView(showHistory: boolean) {
  if (history.value === showHistory) return
  history.value = showHistory
  restore()
}
</script>

<template>
  <section class="inspector">
    <header>
      <h2>{{ text[node] }}</h2>
      <span
        class="status"
        :data-phase="state"
      >
        {{ event?.route ? text.routed : statusLabel(state === 'unknown' ? undefined : state) }}
      </span>
    </header>
    <div class="body">
      <p>{{ text.roles[node] }}</p>
      <div
        v-if="modes.length"
        class="mode-list"
      >
        <strong>{{ text.modes }}</strong>
        <span
          v-for="item in modes"
          :key="item.id"
          :class="{ chosen: decision?.responder === node && decision.mode === item.id }"
        >
          {{ modeLabel(item) }}
        </span>
      </div>
      <dl>
        <div v-if="node === 'coordinator' && decision">
          <dt>{{ text.routing }}</dt>
          <dd>{{ decision.elapsed }} ms</dd>
        </div>
        <div>
          <dt>{{ text.elapsed }}</dt>
          <dd>{{ event ? `${event.elapsed_ms} ms` : '—' }}</dd>
        </div>
        <div v-if="!hasPrompt(node)">
          <dt>{{ text.count }}</dt>
          <dd>{{ event?.count ?? '—' }}</dd>
        </div>
        <div v-if="hasPrompt(node)">
          <dt>{{ text.input }}</dt>
          <dd>{{ event?.input_tokens ?? '—' }}</dd>
        </div>
        <div v-if="hasPrompt(node)">
          <dt>{{ text.output }}</dt>
          <dd>{{ event?.output_tokens ?? '—' }}</dd>
        </div>
      </dl>

      <div class="segments">
        <button
          class="ma-button ma-quiet"
          type="button"
          :aria-pressed="!history"
          :disabled="publishing"
          @click="switchView(false)"
        >
          {{ text.editor }}
        </button>
        <button
          class="ma-button ma-quiet"
          type="button"
          :aria-pressed="history"
          :disabled="publishing"
          @click="switchView(true)"
        >
          {{ text.releases }}
        </button>
      </div>

      <p v-if="loading">{{ text.loading }}</p>
      <p
        v-else-if="loadError"
        role="alert"
      >
        {{ text.releaseError }}
        <button
          class="ma-button"
          type="button"
          @click="load"
        >
          {{ text.retry }}
        </button>
      </p>
      <p v-else-if="!active">{{ text.noReleases }}</p>
      <template v-else>
        <p
          v-if="published"
          class="success"
          role="status"
        >
          {{ text.published }} v{{ published }}
        </p>
        <template v-if="!history">
          <template v-if="hasPrompt(node)">
            <details v-if="event && pinned">
              <summary>{{ text.graph }} · {{ text.editor }} v{{ runVersion }}</summary>
              <p style="white-space: pre-wrap; overflow-wrap: anywhere">{{ pinned }}</p>
            </details>
            <div class="row">
              <strong>{{ text.active }} v{{ active.version }}</strong>
              <button
                class="ma-button ma-quiet"
                type="button"
                :disabled="!dirty || publishing"
                @click="template = original"
              >
                {{ text.discard }}
              </button>
            </div>
            <label>
              {{ text.draft }} · {{ text[node] }}
              <textarea
                v-model="template"
                rows="6"
                maxlength="12000"
                :disabled="publishing"
              />
              <small>{{ text.plain }}</small>
            </label>
            <label v-if="node === 'teaching' && modes.length">
              {{ text.modeTest }}
              <select v-model="focus">
                <option
                  v-for="item in modes"
                  :key="item.id"
                  :value="item.id"
                >
                  {{ modeLabel(item) }}
                </option>
              </select>
            </label>
            <small v-if="node === 'diagram'">{{ text.mapTest }}</small>
            <label>
              {{ text.sample }}
              <textarea
                v-model="sample"
                :placeholder="text.example"
                rows="3"
                maxlength="2000"
              />
            </label>
            <div class="row">
              <small>{{ sample.length }} / 2000</small>
              <button
                type="button"
                class="ma-button"
                :disabled="!canTest"
                @click="compare"
              >
                {{ testing ? text.testing : text.test }}
              </button>
            </div>
            <div
              v-if="result"
              class="comparison"
              aria-live="polite"
            >
              <article
                v-for="key in ['active', 'draft'] as const"
                :key="key"
              >
                <strong>{{ text[key] }}</strong>
                <p>{{ result[key] }}</p>
              </article>
            </div>
          </template>
          <p v-else>{{ text.readOnly }}</p>
        </template>
        <template v-else-if="restoring">
          <strong>{{ text.rollback }} v{{ restoring.version }}</strong>
          <p>{{ text.rollbackNote }}</p>
          <details
            v-for="(value, key) in restoring.templates"
            :key="key"
          >
            <summary>{{ nodeLabel(key) }}</summary>
            <p>{{ value }}</p>
          </details>
        </template>
        <template v-else>
          <article
            v-for="release in releases"
            :key="release.version"
          >
            <div class="row">
              <strong>
                v{{ release.version }}
                <span
                  v-if="release.version === active.version"
                  class="success"
                  >{{ text.active }}</span
                >
              </strong>
              <small>{{ timestamp(release.created_at) }}</small>
            </div>
            <p>{{ release.reason }}</p>
            <button
              v-if="release.version < active.version"
              type="button"
              class="ma-button"
              :disabled="conflict"
              @click="restore(release)"
            >
              {{ text.rollback }} v{{ release.version }}
            </button>
          </article>
        </template>
        <form
          v-if="restoring || (!history && hasPrompt(node))"
          @submit.prevent="save"
        >
          <label>
            {{ text.change }}
            <input
              v-model="reason"
              type="text"
              required
              :disabled="publishing"
            />
          </label>
          <div class="row">
            <button
              v-if="restoring"
              class="ma-button ma-quiet"
              type="button"
              :disabled="publishing"
              @click="restore()"
            >
              {{ text.cancel }}
            </button>
            <button
              type="submit"
              class="ma-button ma-primary"
              :disabled="!canPublish"
            >
              {{ publishing ? text.publishing : restoring ? text.confirm : text.publish }}
            </button>
          </div>
        </form>
        <p
          v-if="error"
          role="alert"
        >
          {{ text.requestError }} {{ error }}
        </p>
        <p
          v-if="conflict"
          role="alert"
        >
          {{ text.conflict }}
          <button
            type="button"
            class="ma-button"
            @click="load"
          >
            {{ text.reload }}
          </button>
        </p>
      </template>
    </div>
  </section>
</template>

<style scoped>
.inspector {
  display: flex;
  flex-direction: column;
}
.body {
  padding: 14px;
  overflow-y: auto;
  overflow-wrap: anywhere;
}
.body,
form,
.comparison {
  display: flex;
  flex-direction: column;
  gap: 12px;
}
.body > * {
  flex-shrink: 0;
}
.mode-list {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 6px;
  font-size: 13px;
}
.mode-list span {
  padding: 2px 7px;
  background: var(--ops-tint);
  border-radius: 6px;
}
.mode-list .chosen {
  color: var(--ops-primary);
  outline: 1px solid currentColor;
  font-weight: 600;
}
dl {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 10px;
}
dt {
  color: var(--ops-muted);
  font-size: 12px;
}
dd {
  font-size: 16px;
  font-weight: 600;
}
.row,
.segments {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 6px;
}
.segments {
  padding: 4px;
  background: var(--ops-tint);
  border-radius: calc(var(--ma-radius) + 4px);
}
.segments button,
.ma-primary {
  flex: 1;
}
label {
  display: grid;
  gap: 6px;
  font-weight: 500;
}
select,
textarea,
input {
  font-size: 14px;
  font-weight: 400;
  background: var(--ops-panel);
  border: 1px solid var(--ops-border);
  border-radius: 8px;
  padding: 8px 10px;
  width: 100%;
  min-width: 0;
  resize: vertical;
}

form {
  border-top: 1px solid var(--ops-border);
  padding-top: 12px;
}
article,
details {
  background: var(--ops-tint);
  border-radius: 8px;
  padding: 12px;
}
summary {
  cursor: pointer;
}
article p,
details p {
  margin-top: 6px;
  white-space: pre-wrap;
}
p + button {
  margin-top: 8px;
}
.success {
  color: var(--ops-success);
}
</style>
