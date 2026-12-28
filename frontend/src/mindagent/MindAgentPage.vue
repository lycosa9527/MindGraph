<script setup lang="ts">
import { computed, nextTick, ref, watch } from 'vue'
import { RouterLink } from 'vue-router'

import { usePreferredReducedMotion, useResizeObserver } from '@vueuse/core'

import { ArrowDown, BookOpen, BrainCircuit, History, Plus, Workflow, X } from '@lucide/vue'

import { useAdminAccess } from '@/composables/admin/useAdminAccess'
import { useAuthStore } from '@/stores/auth'

import ChatComposer from './ChatComposer.vue'
import ChatDrawer from './ChatDrawer.vue'
import ChatMessageRow from './ChatMessageRow.vue'
import DiagramReview from './DiagramReview.vue'
import MindAgentWordmark from './MindAgentWordmark.vue'
import SlitScanBackdrop from './SlitScanBackdrop.vue'
import type { Collection, Thread } from './chatApi'
import { useChatLabels } from './chatLabels'
import { useChat } from './useChat'

const auth = useAuthStore()
const { canViewTab, canViewSettingsSubtab } = useAdminAccess()
const opsRoute = { name: 'Admin', query: { tab: 'settings', subtab: 'mindagent_ops' } }
const canViewOps = computed(
  () =>
    auth.isManagementPanelUser &&
    canViewTab(opsRoute.query.tab) &&
    canViewSettingsSubtab(opsRoute.query.subtab)
)
const labels = useChatLabels()
const {
  active,
  messages,
  draft,
  subject,
  diagram,
  recall,
  reloadKey,
  streaming,
  loading,
  notice,
  canSend,
  open,
  reset,
  send,
  stop,
} = useChat()
const tools = [
  { key: 'threads', icon: History },
  { key: 'memories', icon: BrainCircuit },
  { key: 'sources', icon: BookOpen },
] as const
const drawer = ref<Collection | null>(null)
const motionPreference = usePreferredReducedMotion()
const motionPaused = computed(() => motionPreference.value === 'reduce' || !!drawer.value)
const viewport = ref<HTMLElement>()
const transcript = ref<HTMLElement>()
const following = ref(true)
const greeting = computed(() => {
  const hour = new Date().getHours()
  const period = labels.value.welcome[hour < 12 ? 0 : hour < 18 ? 1 : 2]
  const name = auth.user?.username
  if (!name) return period
  return `${period}${labels.value.separator}${name}`
})

function jump() {
  following.value = true
  if (viewport.value) viewport.value.scrollTop = viewport.value.scrollHeight
}

function onScroll() {
  const el = viewport.value
  if (el) following.value = el.scrollHeight - el.scrollTop - el.clientHeight < 60
}

useResizeObserver([transcript, viewport], () => {
  if (following.value) jump()
})

function submit() {
  following.value = true
  void send()
  void nextTick(jump)
}

async function select(thread: Thread) {
  drawer.value = null
  await open(thread)
  await nextTick()
  jump()
}

watch([() => auth.user?.id, () => auth.user?.schoolId], () => {
  drawer.value = null
  recall.value = true
  reset()
})
</script>

<template>
  <section
    class="agent ma-controls"
    :class="{ landing: !active }"
    aria-label="MindAgent"
  >
    <SlitScanBackdrop
      v-if="!active"
      :paused="motionPaused"
    />
    <header>
      <h1
        v-if="active"
        :title="active.title"
      >
        {{ active.title }}
      </h1>
      <span
        v-if="active?.subject"
        class="subject"
        :title="active.subject"
        >{{ active.subject }}</span
      >
      <div class="tools ma-glass">
        <button
          v-for="tool in tools"
          :key="tool.key"
          class="ma-button ma-quiet"
          type="button"
          :title="labels[tool.key]"
          :aria-label="labels[tool.key]"
          :aria-expanded="drawer === tool.key"
          :disabled="tool.key === 'threads' && (streaming || loading)"
          @click="drawer = tool.key"
        >
          <component
            :is="tool.icon"
            :size="17"
          />
          <span class="label">{{ labels[tool.key] }}</span>
        </button>
      </div>
      <RouterLink
        v-if="canViewOps"
        :to="opsRoute"
        target="_blank"
        rel="noopener noreferrer"
        class="ma-button ma-glass backend"
        :aria-label="labels.backendTitle"
        :title="labels.backendTitle"
      >
        <Workflow :size="16" /><span>{{ labels.backend }}</span>
      </RouterLink>
      <button
        type="button"
        class="ma-button ma-glass new"
        :title="labels.newChat"
        :aria-label="labels.newChat"
        @click="reset()"
      >
        <Plus :size="16" /><span>{{ labels.newChat }}</span>
      </button>
    </header>
    <div class="stage">
      <div
        v-if="!active"
        class="greeting"
      >
        <MindAgentWordmark :paused="motionPaused" />
        <p :title="greeting">{{ greeting }}</p>
      </div>
      <div
        v-else
        class="conversation"
      >
        <div
          ref="viewport"
          class="viewport"
          @scroll.passive="onScroll"
        >
          <div
            ref="transcript"
            class="transcript"
          >
            <ChatMessageRow
              v-for="(message, index) in messages"
              :key="message.id"
              :message="message"
              :pending="streaming && index === messages.length - 1 && message.role === 'assistant'"
            />
            <DiagramReview
              :key="active.id"
              :thread-id="active.id"
              :reload-key="reloadKey"
            />
          </div>
        </div>
        <button
          v-if="!following"
          type="button"
          class="ma-button ma-icon jump"
          :aria-label="labels.latest"
          :title="labels.latest"
          @click="jump"
        >
          <ArrowDown :size="17" />
        </button>
      </div>
      <div
        v-if="loading || notice"
        class="feedback"
        role="status"
      >
        {{ loading ? labels.loading : notice }}
        <button
          v-if="notice"
          class="ma-button ma-icon ma-quiet"
          type="button"
          :aria-label="labels.close"
          @click="notice = ''"
        >
          <X :size="15" />
        </button>
      </div>
      <ChatComposer
        v-model:draft="draft"
        v-model:subject="subject"
        v-model:diagram="diagram"
        :welcome="!active"
        :streaming="streaming"
        :loading="loading"
        :can-send="canSend"
        @send="submit"
        @stop="stop"
      />
    </div>
    <ChatDrawer
      v-if="drawer"
      v-model:recall="recall"
      :collection="drawer"
      :subject="subject"
      :active-id="active?.id"
      @select="select"
      @deleted="reset()"
      @close="drawer = null"
    />
  </section>
</template>

<style src="./buttons.css"></style>

<style scoped>
.agent {
  --panel: #fff;
  --stage: #f7f8fa;
  --ink: #1c1917;
  --muted: #625f67;
  --tint: #ede9fe;
  --line: #e7e5e4;
  --edge: #e9e5ff;
  --accent: #5b21b6;
  container-type: inline-size;
  min-height: 0;
  min-width: 0;
  background: var(--panel);
  color: var(--ink);
  display: flex;
  flex: 1;
  flex-direction: column;
}
.dark .agent {
  --panel: #1f2937;
  --stage: #111827;
  --ink: #f9fafb;
  --muted: #d1d5db;
  --tint: #373679;
  --line: #4b5563;
  --edge: #494474;
  --accent: #ddd6fe;
}
.agent.landing {
  --panel: #101321;
  --stage: #030511;
  --ink: #f3f7ff;
  --muted: #b6bfd3;
  --tint: #d4e5ff18;
  --line: #d4e5ff2b;
  --edge: #8ddcff70;
  --accent: #a4edff;
  position: relative;
  isolation: isolate;
  color-scheme: dark;
  background: var(--stage);
}
.agent :deep(:is(input, select):focus-visible) {
  outline: 2px solid var(--ma-ring);
  outline-offset: 2px;
}
.agent :deep(.agent-icon) {
  flex: none;
  display: grid;
  place-items: center;
  width: 36px;
  height: 36px;
  border-radius: 50%;
  background: linear-gradient(145deg, #b59afa, #6d5efc 70%, #5277f6);
  color: white;
}
header,
.tools,
.feedback {
  display: flex;
  align-items: center;
  gap: 6px;
  font-size: 13px;
}
header {
  flex: 0 0 48px;
  padding-inline: 12px;
  border-bottom: 1px solid var(--line);
}
.landing header {
  flex: none;
  padding: clamp(14px, 2.1cqi, 26px) clamp(14px, 3cqi, 40px);
  gap: 10px;
  border: none;
}
header h1,
.subject {
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}
header h1 {
  flex: 1;
  min-width: 0;
  font-weight: 600;
}
.subject {
  max-width: 20%;
  color: var(--muted);
}
header .ma-button {
  flex: none;
}
.backend {
  text-decoration: none;
}
.landing .tools {
  margin-inline-end: auto;
  gap: 2px;
  padding: 3px;
}
.landing .tools button {
  min-height: calc(var(--ma-size) - 8px);
  border-radius: calc(var(--ma-radius) - 4px);
}
:is(.new, .backend) :deep(svg) {
  color: var(--ma-accent);
}
.stage {
  --chat-width: 80%;
  flex: 1;
  display: flex;
  flex-direction: column;
  background: var(--stage);
  min-height: 0;
}
.landing .stage {
  background: transparent;
  padding: 16px max(16px, calc(50% - 22rem)) clamp(80px, 18dvh, 154px);
  overflow: hidden auto;
}
.greeting {
  flex: none;
  margin-block: auto 26px;
  text-align: center;
}
.greeting p {
  font-size: clamp(15px, 2.3cqi, 18px);
  line-height: 1.5;
  margin-top: 4px;
  color: #d3def7;
  overflow: hidden;
  white-space: nowrap;
  text-overflow: ellipsis;
  text-shadow:
    0 1px 5px #030511,
    0 1px 14px #030511;
}
.landing .feedback {
  background: var(--panel);
  border-radius: 12px;
  margin-bottom: 12px;
  padding-block: 6px;
}
.conversation {
  position: relative;
  min-height: 0;
  flex: 1;
}
.viewport {
  height: 100%;
  overflow: hidden auto;
  overscroll-behavior: contain;
}
.transcript {
  width: var(--chat-width);
  margin-inline: auto;
  padding-block: 20px 28px;
  display: flex;
  flex-direction: column;
  gap: 8px;
}
.jump {
  position: absolute;
  bottom: 6px;
  left: 50%;
  transform: translateX(-50%);
}
.feedback {
  justify-content: center;
  color: var(--muted);
  overflow-wrap: anywhere;
  padding-inline: 14px;
}
@container (max-width: 740px) {
  .stage {
    --chat-width: calc(100% - 28px);
  }
  .label,
  .backend span {
    display: none;
  }
  .agent .tools button,
  .agent header .backend {
    width: var(--ma-size);
    padding: 0;
  }
  .subject {
    display: none;
  }
}
@container (max-width: 380px) {
  .new span {
    display: none;
  }
  .agent header .new {
    width: var(--ma-size);
    padding: 0;
  }
}
@media (max-height: 560px) {
  .greeting {
    margin-bottom: 14px;
  }
  .greeting p {
    display: none;
  }
  .landing .stage {
    padding-block: 8px 24px;
  }
}
</style>
