<script setup lang="ts">
import { computed } from 'vue'

import { ChevronRight } from '@lucide/vue'

import { useOpsLabels } from './labels'
import { type NodeId, phase } from './model'
import type { Trace } from './workflow'

const props = defineProps<{ trace: Trace; mode?: string }>()
defineEmits<{ select: [node: NodeId] }>()
const { text, statusLabel } = useOpsLabels()
const decision = computed(() => props.trace.decision)
// Updating the latest event for a node preserves its first appearance in the Map.
const calls = computed(() =>
  [...props.trace.nodes]
    .filter(([, event]) => phase(event.status) !== 'skipped')
    .map(([id, event]) => ({
      id,
      count: event.count,
      state: id === 'coordinator' && decision.value ? 'succeeded' : phase(event.status),
    }))
)
</script>

<template>
  <div class="run-path">
    <div
      v-if="decision"
      class="decision"
    >
      <strong>{{ text.planned }} · {{ text[decision.responder] }} / {{ mode }}</strong>
      <span>{{ text.reason[decision.reason] }} · {{ decision.elapsed }} ms</span>
    </div>
    <div class="calls">
      <span>{{ text.order }}</span>
      <ol>
        <li
          v-for="({ id, count, state }, index) in calls"
          :key="id"
        >
          <ChevronRight
            v-if="index"
            :size="14"
            aria-hidden="true"
          />
          <button
            class="ma-button ma-quiet"
            type="button"
            @click="$emit('select', id)"
          >
            <span
              class="status"
              :data-phase="state"
            >
              {{ text[id] }}
              <span v-if="count != null">· {{ count }}</span>
              <span v-if="['failed', 'cancelled'].includes(state)">
                · {{ statusLabel(state) }}
              </span>
            </span>
          </button>
        </li>
      </ol>
    </div>
  </div>
</template>

<style scoped>
.run-path {
  font-size: 13px;
  color: var(--ops-muted);
  padding-bottom: 10px;
  margin-bottom: 10px;
  border-bottom: 1px solid var(--ops-border);
}
.decision,
.calls,
ol,
li {
  display: flex;
  align-items: center;
}
.decision,
.calls,
ol {
  flex-wrap: wrap;
  gap: 4px 8px;
}
.decision {
  justify-content: space-between;
  margin-bottom: 4px;
}
.decision strong {
  color: var(--ops-primary);
  font-size: 14px;
}
ol {
  list-style: none;
  padding: 0;
  margin: 0;
  gap: 0;
}
.calls .ma-button {
  padding: 4px 7px;
  min-height: 32px;
}
</style>
