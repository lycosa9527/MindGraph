<script setup lang="ts">
import { computed, nextTick, ref, watch } from 'vue'

import { useTextareaAutosize } from '@vueuse/core'

import {
  ArrowUp,
  Layers,
  ListTree,
  Maximize2,
  MessageCircle,
  Minimize2,
  Network,
  NotebookPen,
  Square,
  Tag,
} from '@lucide/vue'

import { limits } from './chatApi'
import { useChatLabels } from './chatLabels'

const props = defineProps<{
  welcome: boolean
  streaming: boolean
  canSend: boolean
  loading: boolean
}>()
const emit = defineEmits<{ send: []; stop: [] }>()
const draft = defineModel<string>('draft', { required: true })
const subject = defineModel<string>('subject', { required: true })
const diagram = defineModel<boolean>('diagram', { required: true })
const labels = useChatLabels()
const expanded = ref(false)
const { textarea, triggerResize } = useTextareaAutosize({ input: draft })
const placeholder = computed(() => (diagram.value ? labels.value.mapPrompt : labels.value.ask))
const ideaIcons = [NotebookPen, Layers, ListTree]
const ideas = computed(() => (diagram.value ? labels.value.mapIdeas : labels.value.suggestions))

watch(
  () => props.welcome,
  () => {
    expanded.value = false
    void nextTick(triggerResize)
  }
)

function send() {
  if (!props.canSend) return
  expanded.value = false
  emit('send')
}

function onEnter(event: KeyboardEvent) {
  if (event.isComposing || event.keyCode === 229) return
  event.preventDefault()
  send()
}

function suggest(text: string) {
  draft.value = text
  textarea.value?.focus()
}
</script>

<template>
  <div
    class="composer"
    :class="{ welcome, expanded }"
  >
    <div class="entry">
      <div class="field">
        <textarea
          ref="textarea"
          v-model="draft"
          :placeholder="placeholder"
          :aria-label="placeholder"
          :maxlength="limits.message"
          :disabled="loading || (streaming && welcome)"
          rows="1"
          dir="auto"
          @keydown.enter.exact="onEnter"
        />
        <button
          type="button"
          class="ma-button ma-icon ma-quiet"
          :title="expanded ? labels.collapse : labels.expand"
          :aria-label="expanded ? labels.collapse : labels.expand"
          :aria-expanded="expanded"
          @click="expanded = !expanded"
        >
          <Minimize2
            v-if="expanded"
            :size="15"
          />
          <Maximize2
            v-else
            :size="15"
          />
        </button>
      </div>
      <div class="actions">
        <div
          v-if="welcome"
          class="modes"
          role="group"
          :aria-label="labels.mode"
        >
          <button
            class="ma-button ma-quiet"
            type="button"
            :aria-pressed="!diagram"
            :aria-label="labels.chat"
            :title="labels.chat"
            :disabled="streaming || loading"
            @click="diagram = false"
          >
            <MessageCircle :size="16" /><span>{{ labels.chat }}</span>
          </button>
          <button
            class="ma-button ma-quiet"
            type="button"
            :aria-pressed="diagram"
            :aria-label="labels.diagram"
            :title="labels.diagram"
            :disabled="streaming || loading"
            @click="diagram = true"
          >
            <Network :size="16" /><span>{{ labels.diagram }}</span>
          </button>
        </div>
        <label
          v-if="welcome"
          class="subject"
        >
          <Tag :size="15" />
          <input
            v-model="subject"
            :maxlength="limits.subject"
            :placeholder="labels.subjectShort"
            :aria-label="labels.subject"
            :title="labels.subject"
            :disabled="streaming || loading"
          />
        </label>
        <span
          v-if="draft.length > limits.message - 500"
          class="count"
          >{{ draft.length }}/{{ limits.message }}</span
        >
        <button
          v-if="!welcome"
          type="button"
          class="ma-button ma-icon ma-quiet"
          :disabled="streaming || loading"
          :aria-pressed="diagram"
          :aria-label="labels.diagram"
          :title="labels.diagram"
          @click="diagram = !diagram"
        >
          <Network :size="20" />
        </button>
        <button
          v-if="streaming"
          type="button"
          class="ma-button ma-icon ma-danger"
          :title="labels.stop"
          :aria-label="labels.stop"
          @click="emit('stop')"
        >
          <Square
            :size="16"
            fill="currentColor"
          />
        </button>
        <button
          v-else
          type="button"
          class="ma-button ma-icon ma-primary"
          :disabled="!canSend"
          :title="labels.send"
          :aria-label="labels.send"
          @click="send"
        >
          <ArrowUp
            :size="22"
            :stroke-width="2.3"
          />
        </button>
      </div>
    </div>
    <div
      v-if="welcome"
      class="ideas"
      :class="{ hidden: !!draft || streaming }"
    >
      <button
        v-for="(idea, index) in ideas"
        :key="idea.label"
        type="button"
        class="ma-button ma-glass"
        :title="idea.prompt"
        :disabled="loading"
        @click="suggest(idea.prompt)"
      >
        <component
          :is="ideaIcons[index]"
          :size="15"
        />
        <span>{{ idea.label }}</span>
      </button>
    </div>
  </div>
</template>

<style scoped>
.composer {
  padding-block: 12px max(20px, env(safe-area-inset-bottom));
  flex: none;
  margin-inline: auto;
  width: var(--chat-width);
}
.welcome {
  margin-block-end: auto;
  width: 100%;
  padding-block: 0;
}
.actions,
.modes,
.ideas {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 8px;
}
.modes {
  flex: none;
  gap: 4px;
  color: var(--muted);
}
.entry {
  display: flex;
  align-items: flex-end;
  gap: 8px;
  border-radius: 18px;
  background: var(--panel);
  padding: 12px 16px;
  border: 1px solid var(--edge);
  box-shadow: 0 8px 24px #6d5efc14;
}
.entry:focus-within {
  border-color: var(--ma-ring);
}
.welcome .entry {
  position: relative;
  flex-direction: column;
  align-items: stretch;
  gap: 0;
  background: linear-gradient(108deg, #419aff12, transparent 34% 66%, #ff73b412), #090c19e8;
  backdrop-filter: blur(22px);
  border: 1px solid #d3deff45;
  border-radius: calc(var(--ma-radius) + 10px);
  padding: 0;
  height: 160px;
  box-shadow:
    0 16px 52px #020411a8,
    inset 0 1px 0 #ffffff12,
    -8px 0 34px #4fbfff13,
    8px 0 34px #ff629813;
  transition:
    box-shadow 200ms,
    border-color 200ms;
}
.welcome .entry:focus-within {
  border-color: #b7eeff99;
  box-shadow:
    0 16px 52px #020411a8,
    inset 0 1px 0 #ffffff26,
    -10px 0 44px #41caff35,
    10px 0 44px #ff62bc2e;
}
.field {
  flex: 1;
  display: flex;
  align-items: flex-start;
  gap: 6px;
  min-width: 0;
  min-height: 0;
}
.welcome .field {
  padding: 12px 12px 10px 22px;
}
textarea {
  flex: 1;
  min-width: 0;
  font-size: 15px;
  line-height: 1.5;
  min-height: 42px;
  max-height: min(30dvh, 240px);
  resize: none;
  padding: 9px 0;
  outline: none;
  overflow-y: auto;
}
.welcome textarea {
  min-height: 100%;
  max-height: 100%;
  font-size: clamp(16px, 2.1cqi, 18px);
  padding: 7px 0;
  background: transparent;
  color: var(--ink);
  caret-color: var(--accent);
}
.welcome :is(input, textarea)::placeholder {
  color: var(--muted);
  opacity: 1;
}
.expanded .entry {
  height: min(42dvh, 296px);
  min-height: 184px;
}
.expanded .field {
  height: 100%;
}
.expanded textarea {
  min-height: 100%;
  max-height: 100%;
}
.actions {
  justify-content: flex-end;
}
.welcome .actions {
  padding: 10px;
  border-top: 1px solid #d4e5ff1c;
  background: #d4e5ff06;
  border-radius: 0 0 calc(var(--ma-radius) + 9px) calc(var(--ma-radius) + 9px);
}
.subject {
  display: flex;
  align-items: center;
  gap: 7px;
  min-width: 0;
  margin-inline-end: auto;
  color: var(--muted);
  padding-inline: 8px;
  cursor: text;
}
.subject::before {
  content: '';
  height: 18px;
  flex: 0 0 1px;
  margin-inline-end: 8px;
  background: var(--line);
}
.subject:focus-within {
  color: var(--accent);
}
.subject svg {
  flex: none;
}
.subject input {
  width: 100%;
  max-width: 220px;
  min-width: 0;
  border-radius: 6px;
  height: var(--ma-size);
  padding-inline: 3px;
  color: var(--ink);
  background: transparent;
  font-size: 14px;
}
.count {
  color: var(--muted);
  font-size: 12px;
}
.ideas {
  margin: 16px auto 0;
  gap: 10px;
}
.ideas.hidden {
  display: flex;
  visibility: hidden;
}
.ideas button {
  padding-inline: 16px;
}
.ideas button :deep(svg) {
  flex: none;
  color: var(--ma-accent);
}
@container (max-width: 540px) {
  .composer:not(.welcome) .entry {
    flex-direction: column;
    align-items: stretch;
    padding: 10px 12px;
  }
  .composer:not(.welcome) .field {
    flex: auto;
  }
  .welcome .field {
    padding-inline: 16px 8px;
  }
  .modes button {
    width: var(--ma-size);
    padding: 0;
  }
  .modes button span {
    display: none;
  }
  textarea,
  .subject input {
    font-size: 16px;
  }
  .subject {
    padding-inline: 4px;
  }
  .subject::before {
    margin-inline-end: 0;
  }
  .welcome .count {
    position: absolute;
    right: 16px;
    bottom: 64px;
  }
  .welcome:has(.count) .field {
    padding-bottom: 24px;
  }
  .ideas {
    gap: 6px;
    margin-top: 14px;
  }
  .ideas button {
    flex: 1;
    padding: 9px 4px;
  }
  .actions {
    gap: 4px;
  }
  .composer:not(.welcome) .count {
    margin-inline-end: auto;
  }
}
@container (max-width: 440px) {
  .ideas button {
    flex-direction: column;
  }
}
</style>
