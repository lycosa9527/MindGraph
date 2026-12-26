<script setup lang="ts">
import { computed, ref, watch } from 'vue'

import { Check, ChevronRight, CircleAlert, LoaderCircle } from '@lucide/vue'

import I18nText from '@/components/common/I18nText.vue'

import type { AgentTool } from './workspaceState'

const props = defineProps<{ tools: AgentTool[]; startedAt?: number; elapsedMs?: number }>()
const live = computed(() => props.startedAt !== undefined)
const open = ref(false)
const now = ref(0)

watch(
  () => props.startedAt,
  (start, _, cleanup) => {
    open.value = false
    if (start === undefined) return
    now.value = performance.now()
    const timer = window.setInterval(() => {
      now.value = performance.now()
    }, 1000)
    cleanup(() => window.clearInterval(timer))
  },
  { immediate: true }
)

const elapsed = computed(() => {
  const ms = props.startedAt === undefined ? props.elapsedMs : now.value - props.startedAt
  if (ms === undefined) return
  const seconds = Math.max(0, Math.floor(ms / 1000))
  const parts = [Math.floor(seconds / 60) % 60, seconds % 60]
  if (seconds >= 3600) parts.unshift(Math.floor(seconds / 3600))
  return parts.map((part) => String(part).padStart(2, '0')).join(':')
})
</script>

<template>
  <div
    v-if="tools.length || elapsed"
    class="thinking"
    :class="{ live }"
  >
    <button
      type="button"
      class="thinking-toggle"
      :disabled="!tools.length"
      :aria-expanded="tools.length ? open : undefined"
      @click="open = !open"
    >
      <LoaderCircle
        v-if="live"
        class="spinner"
        :size="17"
      />
      <I18nText
        class="thinking-label"
        k="canvas.web.thinking"
        primary-only
      />
      <span
        v-if="elapsed"
        class="elapsed"
        role="timer"
        dir="ltr"
      >
        {{ elapsed }}
      </span>
      <ChevronRight
        v-if="tools.length"
        :size="15"
        class="chevron"
      />
    </button>
    <ol
      v-if="tools.length && open"
      class="steps"
      tabindex="0"
    >
      <li
        v-for="tool in tools"
        :key="tool"
      >
        <CircleAlert
          v-if="tool === 'mindmate_unavailable' || tool === 'skill_install_unavailable'"
          class="warning"
          :size="18"
        />
        <Check
          v-else
          :size="18"
          :stroke-width="2.5"
        />
        <I18nText
          :k="`canvas.web.agent.${tool}`"
          primary-only
        />
      </li>
    </ol>
  </div>
</template>

<style scoped>
.thinking {
  display: flex;
  align-items: center;
  min-width: 0;
  white-space: nowrap;
}
.thinking-toggle {
  display: flex;
  align-items: center;
  flex: none;
  max-width: 100%;
  min-height: 32px;
  gap: 6px;
  margin-inline-start: -8px;
  padding: 4px 8px;
  border: 0;
  border-radius: 9px;
  background: transparent;
  color: var(--muted);
  font: inherit;
  font-weight: 600;
}
.thinking-toggle:enabled {
  cursor: pointer;
}
.live .thinking-toggle,
.thinking-toggle[aria-expanded='true'],
.thinking-toggle:enabled:hover {
  color: var(--focus);
}
.thinking-toggle:enabled:hover {
  background: var(--wash);
}
.thinking-toggle:focus-visible,
.steps:focus-visible {
  outline: 3px solid var(--ring);
  outline-offset: 2px;
}
.thinking-toggle svg {
  flex: none;
}
.thinking-label {
  min-width: 0;
  overflow: hidden;
}
.thinking-label :deep(.i18n-label__primary) {
  overflow: hidden;
  text-overflow: ellipsis;
}
.elapsed {
  flex: none;
  font-size: 13px;
  font-weight: 500;
  font-variant-numeric: tabular-nums;
  color: var(--muted);
}
.thinking-toggle[aria-expanded='true'] {
  max-width: 65%;
}
.thinking-toggle[aria-expanded='true'] .chevron {
  transform: rotate(180deg);
}
.steps {
  display: flex;
  align-items: center;
  gap: 16px;
  min-width: 0;
  overflow-x: auto;
  scrollbar-width: thin;
  list-style: none;
  color: var(--muted);
  margin: 0;
  padding: 4px;
  font-size: 13px;
}
.steps li {
  display: flex;
  flex: none;
  align-items: center;
  gap: 6px;
}
.steps svg {
  flex: none;
  border-radius: 50%;
  padding: 3px;
  background: #d9f3eb;
  color: #26745e;
}
.steps .warning {
  padding: 1px;
  background: #fff2d7;
  color: #995400;
}
@media (prefers-reduced-motion: no-preference) {
  .spinner {
    animation: spin 1s linear infinite;
  }
  .chevron {
    transition: transform 150ms;
  }
}
@keyframes spin {
  to {
    transform: rotate(360deg);
  }
}
</style>
