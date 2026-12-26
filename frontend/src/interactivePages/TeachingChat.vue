<script setup lang="ts">
import { computed, nextTick, onMounted, ref, watch } from 'vue'

import {
  ArrowUp,
  BookMarked,
  Bot,
  Check,
  CircleHelp,
  Columns2,
  FileText,
  GitFork,
  Library,
  LoaderCircle,
  PanelsTopLeft,
  Paperclip,
  Presentation,
  Puzzle,
  Store,
  X,
} from '@lucide/vue'

import I18nText from '@/components/common/I18nText.vue'
import { useLanguage } from '@/composables/core/useLanguage'

import PublicationLink from './PublicationLink.vue'
import TeachingModelSelect from './TeachingModelSelect.vue'
import type { WorkspaceSession } from './workspaceSessions'
import { conversation, revisionTitle, selectedSkills } from './workspaceState'

const props = defineProps<{ session: WorkspaceSession; split: boolean; canPublish: boolean }>()
const emit = defineEmits<{
  pick: [picker: 'market' | 'installed' | 'diagrams']
  output: [index: number]
}>()
const { t } = useLanguage()
const {
  state,
  busy,
  problem,
  pane,
  title,
  hasInput,
  skills,
  previewDraft,
  attach,
  attachText,
  detachText,
  toggleSkill,
  submit,
  publish,
  offerSave,
  savedLink,
  cancel,
} = props.session
const turns = computed(() => conversation(state.value))
const inTask = computed(() => props.split || !!turns.value.length)
const draft = computed({
  get: () => (busy.value === 'generate' ? '' : state.value.prompt),
  set: (value: string) => {
    state.value.prompt = value
  },
})
const suggestions = { lesson: Presentation, quiz: CircleHelp, compare: Columns2 }
const prompt = ref<HTMLTextAreaElement>()
const attachment = ref<HTMLInputElement>()
const chat = ref<HTMLElement>()
const selectedFiles = computed(() =>
  state.value.resources.filter((file) => state.value.selection.files.includes(file.id))
)

function focusPrompt() {
  void nextTick(() => prompt.value?.focus())
}

function scrollToLatest() {
  if (chat.value) chat.value.scrollTop = chat.value.scrollHeight
}

onMounted(() => {
  focusPrompt()
  scrollToLatest()
})

watch(savedLink, (receipt) => {
  if (!receipt) return
  void nextTick(() => {
    const link = chat.value?.querySelector<HTMLElement>(
      '.revision[aria-current="true"] ~ .publication'
    )
    link?.scrollIntoView?.({ block: 'nearest' })
  })
})

watch(
  () => {
    const last = turns.value[turns.value.length - 1]?.assistant
    return [turns.value.length, last?.tools.length, last?.status, last?.revision]
  },
  ([count], [previous]) => {
    const el = chat.value
    // Keep following a running turn unless the reader scrolled back to an earlier one.
    if (count !== previous || !el || el.scrollHeight - el.scrollTop - el.clientHeight < 48)
      void nextTick(scrollToLatest)
  }
)

function pickFile() {
  attachment.value?.click()
}
defineExpose({ focusPrompt, pickFile })

function showDiagram(tab: 'resources' | 'preview') {
  previewDraft.value = true
  pane.value = tab
}

function shortcut(key: string) {
  state.value.prompt = [state.value.prompt.trim(), t(`canvas.web.${key}Prompt`)]
    .filter(Boolean)
    .join('\n')
    .slice(0, 2000)
  focusPrompt()
}

function onKey(event: KeyboardEvent) {
  if (event.isComposing || busy.value || problem.value) return
  if (event.key === 'Enter' && (event.ctrlKey || event.metaKey)) {
    event.preventDefault()
    void submit(props.canPublish)
  } else if (event.key === '/' && !state.value.prompt) {
    event.preventDefault()
    emit('pick', 'installed')
  }
}
</script>

<template>
  <main :class="{ start: !inTask, narrow: split }">
    <div
      v-if="!inTask"
      class="welcome"
    >
      <h1><I18nText k="canvas.web.start" /></h1>
      <div class="suggestions">
        <button
          v-for="(icon, key) in suggestions"
          :key="key"
          :disabled="!!busy"
          @click="shortcut(key)"
        >
          <component
            :is="icon"
            :size="15"
          /><I18nText :k="`canvas.web.${key}`" />
        </button>
      </div>
    </div>
    <div
      v-else
      ref="chat"
      class="chat"
      role="log"
      :aria-label="t('canvas.web.workspace')"
      aria-relevant="additions text"
      tabindex="0"
    >
      <h2 v-if="state.source || !turns.length">{{ title }}</h2>
      <button
        v-if="state.source"
        class="revision draft"
        :aria-current="state.active === -1"
        :disabled="!!busy"
        @click="emit('output', -1)"
      >
        <GitFork :size="16" /><I18nText k="canvas.web.draft" />
      </button>
      <article
        v-for="({ user, assistant, version }, i) in turns"
        :key="i"
        class="turn"
      >
        <div class="bubble">
          <p dir="auto">{{ user.text }}</p>
          <small v-if="user.parent >= 0">
            <I18nText
              k="canvas.web.parent"
              :params="{ n: user.parent + 1 }"
            />
          </small>
          <template v-if="version">
            <small
              v-for="item in selectedSkills(state, version.selection)"
              :key="item.id"
            >
              {{ item.name }} {{ item.style?.name }}
            </small>
          </template>
        </div>
        <div class="agent">
          <span class="avatar"><Bot :size="17" /></span>
          <strong><I18nText k="canvas.web.agent.name" /></strong>
          <ol
            v-if="assistant.tools.length"
            class="steps"
          >
            <li
              v-for="tool in assistant.tools"
              :key="tool"
            >
              <CircleHelp
                v-if="tool === 'mindmate_unavailable'"
                :size="14"
              />
              <Check
                v-else
                :size="14"
              />
              <I18nText :k="`canvas.web.agent.${tool}`" />
            </li>
          </ol>
          <p
            class="reply"
            :class="{
              failed: assistant.status === 'failed',
              progress: busy === 'generate' && i === turns.length - 1,
            }"
          >
            <LoaderCircle
              v-if="busy === 'generate' && i === turns.length - 1"
              :size="15"
              class="spin"
            />
            <I18nText
              :k="
                assistant.status === 'failed'
                  ? 'canvas.web.failed'
                  : `canvas.web.agent.${assistant.status}`
              "
            />
          </p>
          <button
            v-if="version && assistant.revision !== undefined"
            class="revision"
            :aria-current="assistant.revision === state.active"
            :disabled="!!busy"
            @click="emit('output', assistant.revision)"
          >
            <PanelsTopLeft :size="19" />
            <span
              >{{ revisionTitle(version)
              }}<small>
                <I18nText
                  v-if="version.deck"
                  k="canvas.web.version"
                  :params="{ n: assistant.revision + 1, count: version.deck.slides.length + 1 }"
                />
                <I18nText
                  v-else
                  k="canvas.web.pageVersion"
                  :params="{ n: assistant.revision + 1 }"
                /> </small
            ></span>
            <Check
              v-if="assistant.revision === state.active"
              :size="16"
            />
          </button>
          <template v-if="canPublish && version?.publication">
            <p><I18nText k="canvas.web.saved" /></p>
            <PublicationLink
              :key="version.publication.path"
              :receipt="version.publication"
            />
          </template>
          <template
            v-else-if="canPublish && offerSave && version && assistant.revision === state.active"
          >
            <p class="reply"><I18nText k="canvas.web.askSave" /></p>
            <div class="save-offer">
              <button
                class="primary"
                :disabled="!!busy"
                @click="publish('publish')"
              >
                <LoaderCircle
                  v-if="busy === 'publish'"
                  class="spin"
                  :size="15"
                />
                <BookMarked
                  v-else
                  :size="15"
                />
                <I18nText k="canvas.web.save" />
              </button>
              <button
                :disabled="!!busy"
                @click="version.publication = null"
              >
                <I18nText k="canvas.web.notNow" />
              </button>
            </div>
          </template>
        </div>
      </article>
    </div>
    <div class="composer">
      <div
        v-if="state.source || skills.length || selectedFiles.length"
        class="chips"
      >
        <span
          v-if="state.source"
          class="chip"
        >
          <button
            :disabled="!!busy"
            :title="t('canvas.web.resources')"
            @click="showDiagram('resources')"
          >
            <GitFork :size="15" /><span>{{ state.source.title }}</span>
          </button>
          <button
            v-if="!state.revisions.length"
            :disabled="!!busy"
            :aria-label="t('common.delete')"
            @click="attach(null)"
          >
            <X :size="13" />
          </button>
        </span>
        <button
          v-for="item in selectedFiles"
          :key="item.id"
          class="chip"
          :disabled="!!busy"
          @click="detachText(item.id)"
        >
          <FileText :size="14" />{{ item.name }}<X :size="13" />
        </button>
        <span
          v-for="(item, i) in skills"
          :key="item.id"
          class="chip skill"
        >
          <Puzzle :size="14" /><span>{{ item.name }}</span>
          <select
            v-if="item.skill.styles.length"
            v-model="state.selection.skills[i].preset"
            :disabled="!!busy"
            :aria-label="t('canvas.web.style')"
          >
            <option
              v-for="(style, index) in item.skill.styles"
              :key="index"
              :value="index"
            >
              {{ style.name }}
            </option>
          </select>
          <button
            :disabled="!!busy"
            :aria-label="t('common.delete')"
            @click="toggleSkill(item)"
          >
            <X :size="13" />
          </button>
        </span>
      </div>
      <textarea
        ref="prompt"
        v-model="draft"
        :disabled="!!busy"
        :placeholder="t(inTask ? 'canvas.web.prompt' : 'canvas.web.intro')"
        :aria-label="t('canvas.web.intro')"
        maxlength="2000"
        rows="3"
        @keydown="onKey"
      />
      <div class="tools">
        <button
          v-if="!state.revisions.length"
          :disabled="!!busy"
          :aria-label="t('canvas.web.addDiagram')"
          :title="t('canvas.web.addDiagram')"
          @click="emit('pick', 'diagrams')"
        >
          <Library :size="18" /><I18nText
            class="tool-label"
            k="canvas.web.addDiagram"
          />
        </button>
        <input
          ref="attachment"
          type="file"
          hidden
          accept=".txt,.md"
          @change="attachText($event.target as HTMLInputElement)"
        />
        <button
          :disabled="!!busy"
          :aria-label="t('canvas.web.attach')"
          :title="t('canvas.web.textFiles')"
          @click="attachment?.click()"
        >
          <Paperclip :size="17" /><I18nText
            class="tool-label"
            k="canvas.web.attach"
          />
        </button>
        <button
          :disabled="!!busy"
          :aria-label="t('canvas.web.installed')"
          :title="t('canvas.web.installed')"
          @click="emit('pick', 'installed')"
        >
          <Puzzle :size="17" /><I18nText
            class="optional"
            k="canvas.web.skill"
          />
        </button>
        <TeachingModelSelect
          :selection="state.selection"
          :disabled="!!busy"
          @change="state.selection.model = $event"
        />
        <button
          v-if="busy === 'generate'"
          class="stop"
          :title="t('common.cancel')"
          :aria-label="t('common.cancel')"
          @click="cancel"
        >
          <X :size="18" />
        </button>
        <button
          v-else
          class="primary send"
          :title="t(state.active >= 0 ? 'canvas.web.revise' : 'canvas.web.generate')"
          :aria-label="t(state.active >= 0 ? 'canvas.web.revise' : 'canvas.web.generate')"
          :disabled="!!busy || !hasInput || !!problem"
          @click="submit(canPublish)"
        >
          <ArrowUp :size="19" />
        </button>
      </div>
    </div>
    <div class="below">
      <button
        :disabled="!!busy"
        @click="emit('pick', 'market')"
      >
        <Store :size="15" /><I18nText k="canvas.web.market" />
      </button>
      <button
        v-if="state.source && !inTask"
        :disabled="!!busy"
        @click="showDiagram('preview')"
      >
        <Presentation :size="15" /><I18nText k="canvas.web.draft" />
      </button>
    </div>
    <p class="hint"><I18nText k="canvas.web.context" /></p>
  </main>
</template>

<style scoped src="./studio.css"></style>

<style scoped>
.chat {
  overscroll-behavior: contain;
  scrollbar-width: thin;
  scrollbar-color: #ced7e6 transparent;
  gap: 20px;
}
.chat:focus-visible {
  outline: 2px solid var(--focus);
  border-radius: 10px;
}
.bubble {
  background: var(--wash);
  line-height: 1.65;
}
.bubble p {
  white-space: pre-wrap;
}
.agent {
  display: grid;
  grid-template-columns: 28px minmax(0, 1fr);
  gap: 8px 10px;
  align-items: center;
  overflow-wrap: anywhere;
}
.agent > :not(.avatar) {
  grid-column: 2;
}
.avatar {
  display: grid;
  place-items: center;
  width: 28px;
  height: 28px;
  color: white;
  background: var(--focus);
  border-radius: 9px;
}
.agent strong {
  font-size: 14px;
  font-weight: 600;
}
.steps {
  list-style: none;
  color: var(--muted);
  padding-inline-start: 12px;
  border-inline-start: 2px solid var(--line);
  font-size: 13px;
}
.steps li {
  display: flex;
  align-items: center;
  gap: 6px;
  padding-block: 3px;
}
.steps svg {
  flex-shrink: 0;
  color: #26745e;
}
.reply {
  line-height: 1.65;
}
.reply.failed {
  color: #a73523;
}
.reply.progress {
  color: var(--focus);
}
.save-offer {
  display: flex;
  gap: 8px;
  flex-wrap: wrap;
}
.revision span {
  flex: 1;
  min-width: 0;
}
.revision:hover:not(:disabled) {
  background: var(--wash);
  border-color: #99b7ec;
  color: var(--focus);
}
.draft {
  font-size: 13px;
  padding: 7px 12px;
}
@media (prefers-reduced-motion: reduce) {
  .spin {
    animation: none;
  }
}
</style>
