<script setup lang="ts">
import { computed, nextTick, onMounted, onScopeDispose, ref, watch } from 'vue'

import {
  ArrowUp,
  BookMarked,
  Bot,
  Cable,
  Check,
  FileText,
  GitFork,
  Info,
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
import { CANVAS_LLM_MENU, canonicalCanvasLlmModel } from '@/config/canvasLlmMenu'
import { authFetch } from '@/utils/api'

import AgentOutcome from './AgentOutcome.vue'
import AgentThinking from './AgentThinking.vue'
import ComposerPlus from './ComposerPlus.vue'
import PublicationLink from './PublicationLink.vue'
import TeachingModelSelect from './TeachingModelSelect.vue'
import WorkspaceWelcome from './WorkspaceWelcome.vue'
import { readSkill } from './useSkillBrowser'
import type { WorkspaceSession } from './workspaceSessions'
import { conversation, revisionTitle, selectedSkills } from './workspaceState'

const props = defineProps<{
  session: WorkspaceSession
  split: boolean
  canPublish: boolean
  query?: string
}>()
const emit = defineEmits<{
  pick: [picker: 'market' | 'installed' | 'diagrams' | 'connectors' | 'connector-market']
  output: [index: number]
  inspect: []
}>()
const { t } = useLanguage()
const {
  state,
  busy,
  generationStartedAt,
  problem,
  error,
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
  restore,
  offerSave,
  savedLink,
  cancel,
} = props.session
const turns = computed(() => {
  const rows = conversation(state.value).map((turn, index) => ({ ...turn, index }))
  const term = props.query?.trim().toLocaleLowerCase()
  if (!term) return rows
  return rows.filter(({ user, version }) => {
    const title = version ? revisionTitle(version) : ''
    return `${user.text} ${title}`.toLocaleLowerCase().includes(term)
  })
})
const running = computed(() => {
  const { messages } = state.value
  return busy.value === 'generate' ? messages[messages.length - 1] : undefined
})
const compact = computed(() => state.value.messages.length > 0)
const inTask = computed(() => props.split || compact.value || !!props.query?.trim())
const draft = computed({
  get: () => (busy.value === 'generate' ? '' : state.value.prompt),
  set: (value: string) => {
    state.value.prompt = value
  },
})
const prompt = ref<HTMLTextAreaElement>()
const attachment = ref<HTMLInputElement>()
const chat = ref<HTMLElement>()
const selectedFiles = computed(() =>
  state.value.resources.filter((file) => state.value.selection.files.includes(file.id))
)
const connectors = ref<{ id: string; name: string }[]>([])
const selectedIds = computed(() => state.value.selection.skills.map((item) => item.id))
let connectorRequest: AbortController | undefined
const lifetime = new AbortController()
onScopeDispose(() => {
  lifetime.abort()
  connectorRequest?.abort()
})

async function refreshConnectors() {
  connectorRequest?.abort()
  const request = new AbortController()
  connectorRequest = request
  try {
    const response = await authFetch('/api/teaching-workspace/connectors?limit=8&offset=0', {
      signal: request.signal,
    })
    const body = response.ok ? await response.json() : { items: [] }
    if (request.signal.aborted) return
    connectors.value = Array.isArray(body?.items)
      ? body.items.filter(
          (item: { id?: string; name?: string }) =>
            typeof item?.id === 'string' && typeof item?.name === 'string'
        )
      : []
  } catch {
    if (!request.signal.aborted) connectors.value = []
  }
}

async function chooseSkill(id: string) {
  const current = state.value.packages.find((item) => item.id === id)
  if (current) {
    toggleSkill(current)
    return
  }
  try {
    const skill = await readSkill(lifetime.signal, id)
    if (!busy.value) toggleSkill(skill)
  } catch {
    if (!lifetime.signal.aborted) error.value = t('canvas.web.loadFailed')
  }
}

function focusPrompt() {
  void nextTick(() => prompt.value?.focus())
}

function scrollToLatest() {
  if (chat.value) chat.value.scrollTop = chat.value.scrollHeight
}

onMounted(() => {
  focusPrompt()
  scrollToLatest()
  void refreshConnectors()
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
defineExpose({ focusPrompt, pickFile, refreshConnectors })

function showDiagram(tab: 'resources' | 'preview') {
  previewDraft.value = true
  pane.value = tab
  emit('inspect')
}

function modelLabel(id?: string) {
  const canonical = id ? canonicalCanvasLlmModel(id) : ''
  const row = CANVAS_LLM_MENU.find((item) => item.id === canonical)
  return row ? t(row.labelKey) : ''
}

function useRevision(index: number, action: 'download' | 'publish') {
  restore(index)
  void publish(action)
}

function showOutputs() {
  pane.value = 'outputs'
  emit('inspect')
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
    <WorkspaceWelcome
      v-if="!inTask"
      :disabled="!!busy"
      @choose="shortcut"
    />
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
      <p
        v-if="query?.trim() && !turns.length"
        class="hint"
        role="status"
      >
        <I18nText k="canvas.web.noChatMatches" />
      </p>
      <article
        v-for="{ user, assistant, version, index } in turns"
        :key="index"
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
          <AgentThinking
            :tools="assistant.tools"
            :started-at="assistant === running ? generationStartedAt : undefined"
            :elapsed-ms="assistant.elapsedMs"
          />
          <p
            v-if="assistant.tokens && !version?.html"
            class="usage"
          >
            <I18nText
              k="canvas.web.tokensUsed"
              :params="{ n: assistant.tokens }"
            />
          </p>
          <p
            class="reply"
            :class="{
              failed: assistant.status === 'failed',
              progress: assistant === running,
            }"
          >
            <I18nText
              v-if="assistant.total && assistant === running && assistant.status !== 'ready'"
              :k="assistant.page ? 'canvas.web.agent.page' : 'canvas.web.agent.planned'"
              :params="{ n: assistant.page || 0, total: assistant.total }"
            />
            <I18nText
              v-else
              :k="
                assistant.status === 'failed'
                  ? 'canvas.web.failed'
                  : `canvas.web.agent.${assistant.status}`
              "
            />
          </p>
          <button
            v-if="version && assistant.revision !== undefined && !version.html"
            class="revision"
            :aria-current="assistant.revision === state.active"
            :disabled="!!busy"
            @click="emit('output', assistant.revision)"
          >
            <PanelsTopLeft :size="16" />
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
          <AgentOutcome
            v-else-if="version?.html && assistant.revision !== undefined"
            :html="version.html"
            :title="revisionTitle(version)"
            :current="assistant.revision === state.active"
            :disabled="!!busy"
            :count="state.revisions.length"
            :model="modelLabel(version.selection.model)"
            :tokens="assistant.tokens"
            :can-share="canPublish"
            @open="emit('output', assistant.revision)"
            @outputs="showOutputs"
            @copy-failed="error = t('canvas.share.copyFailed')"
            @share="useRevision(assistant.revision, 'publish')"
            @download="useRevision(assistant.revision, 'download')"
          />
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
    <div
      class="composer"
      :class="{ compact }"
    >
      <div
        v-if="state.source || skills.length || selectedFiles.length || connectors.length"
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
          v-for="item in connectors"
          :key="item.id"
          class="chip connector"
        >
          <Cable :size="14" /><span>{{ item.name }}</span>
          <Check
            class="loaded"
            :size="13"
          />
        </span>
        <span
          v-for="(item, i) in skills"
          :key="item.id"
          class="chip skill"
        >
          <Puzzle :size="14" /><span>{{ item.name }}</span>
          <Check
            class="loaded"
            :size="13"
          />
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
        :placeholder="t(compact ? 'canvas.web.prompt' : 'canvas.web.intro')"
        :aria-label="t('canvas.web.intro')"
        maxlength="2000"
        :rows="compact ? 2 : 3"
        @keydown="onKey"
      />
      <div class="tools">
        <input
          ref="attachment"
          type="file"
          hidden
          accept=".txt,.md"
          @change="attachText($event.target as HTMLInputElement)"
        />
        <ComposerPlus
          v-if="compact"
          :disabled="!!busy"
          :diagram="!state.revisions.length"
          :selected="selectedIds"
          :connectors="connectors"
          @diagrams="emit('pick', 'diagrams')"
          @attach="attachment?.click()"
          @skill="chooseSkill"
          @manage="emit('pick', $event)"
        />
        <template v-else>
          <button
            v-if="!state.revisions.length"
            :disabled="!!busy"
            :aria-label="t('canvas.web.addDiagram')"
            :title="t('canvas.web.addDiagram')"
            @click="emit('pick', 'diagrams')"
          >
            <Library :size="16" /><I18nText
              class="tool-label"
              k="canvas.web.addDiagram"
            />
          </button>
          <button
            :disabled="!!busy"
            :aria-label="t('canvas.web.attach')"
            :title="t('canvas.web.textFiles')"
            @click="attachment?.click()"
          >
            <Paperclip :size="16" /><I18nText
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
            <Puzzle :size="16" /><I18nText
              class="tool-label"
              k="canvas.web.skill"
            />
            <Check
              v-if="skills.length"
              class="loaded"
              :size="14"
            />
          </button>
          <button
            :disabled="!!busy"
            :aria-label="t('canvas.web.connectors')"
            :title="t('canvas.web.connectors')"
            @click="emit('pick', 'connectors')"
          >
            <Cable :size="16" /><I18nText
              class="tool-label"
              k="canvas.web.connectors"
            />
            <Check
              v-if="connectors.length"
              class="loaded"
              :size="14"
            />
          </button>
        </template>
        <div class="submit-group">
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
            <I18nText
              v-if="!compact"
              class="send-label"
              k="canvas.web.generate"
            />
            <ArrowUp :size="18" />
          </button>
        </div>
      </div>
    </div>
    <div
      v-if="!compact"
      class="below"
    >
      <button
        :disabled="!!busy"
        @click="emit('pick', 'market')"
      >
        <Store :size="15" /><I18nText k="canvas.web.market" />
      </button>
      <button
        :disabled="!!busy"
        @click="emit('pick', 'connector-market')"
      >
        <Cable :size="15" /><I18nText k="canvas.web.connectorMarket" />
      </button>
      <button
        v-if="state.source"
        :disabled="!!busy"
        @click="showDiagram('preview')"
      >
        <Presentation :size="15" /><I18nText k="canvas.web.draft" />
      </button>
    </div>
    <p
      v-if="!compact"
      class="hint"
    >
      <Info
        :size="15"
        aria-hidden="true"
      />
      <I18nText k="canvas.web.generationNotice" />
    </p>
  </main>
</template>

<style scoped src="./studio.css"></style>

<style scoped>
.chat {
  overscroll-behavior: contain;
  scrollbar-width: thin;
  scrollbar-color: #c8d3e2 transparent;
  gap: 28px;
}
.chat:focus-visible {
  outline: 2px solid var(--focus);
  border-radius: 10px;
}
.bubble {
  background: var(--wash);
  font-size: 15px;
  line-height: 1.6;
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
.usage {
  color: var(--muted);
  font-size: 12px;
}
.reply {
  font-size: 14px;
  line-height: 1.6;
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
.hint :deep(.i18n-label) {
  line-height: 1.55;
}
.hint svg {
  flex: none;
  margin-top: 3px;
}
.loaded {
  color: #1f8a4c;
  flex-shrink: 0;
}
.chip.connector {
  color: #1f6b45;
  background: #eef8f2;
}
@media (prefers-reduced-motion: reduce) {
  .spin {
    animation: none;
  }
}
</style>
