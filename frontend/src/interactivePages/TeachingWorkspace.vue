<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, ref, watch } from 'vue'

import {
  Check,
  History,
  LoaderCircle,
  MessageSquare,
  PanelRight,
  Plus,
  RefreshCw,
  Save,
  Search,
  Share2,
  Trash2,
  X,
} from '@lucide/vue'

import I18nText from '@/components/common/I18nText.vue'
import { useFeatureFlags } from '@/composables/core/useFeatureFlags'
import { useLanguage } from '@/composables/core/useLanguage'
import { useMobileDetect } from '@/composables/core/useMobileDetect'

import SkillEnvDialog from './SkillEnvDialog.vue'
import TeachingChat from './TeachingChat.vue'
import WorkspaceConnectors from './WorkspaceConnectors.vue'
import WorkspacePicker from './WorkspacePicker.vue'
import WorkspaceSidebar from './WorkspaceSidebar.vue'
import WorkspaceStatus from './WorkspaceStatus.vue'
import WorkspaceTokenUsage from './WorkspaceTokenUsage.vue'
import type { PageSource } from './deck'
import { useWorkspaceHistory } from './useWorkspaceHistory'
import { type WorkspaceSession, useTeachingWorkspaceStore } from './workspaceSessions'
import type { TaskEntry } from './workspaceState'

const props = defineProps<{
  session: WorkspaceSession
  initialSource?: () => PageSource | null
  modal?: boolean
}>()
const emit = defineEmits<{ close: [] }>()
const { t } = useLanguage()
const store = useTeachingWorkspaceStore()
const { featureAiCourseResource } = useFeatureFlags()
const { isMobile } = useMobileDetect()
const {
  state,
  current,
  problem,
  pane,
  busy,
  dirty,
  saving,
  hasDraft,
  player,
  pageHtml,
  flushDraft,
  attach,
  toggleSkill,
  restore,
  save,
  publish,
  generate,
  pendingSkillEnv,
} = props.session

const picker = ref<'market' | 'installed' | 'diagrams' | 'connectors' | 'connector-market' | null>(
  null
)
const sidebarOpen = ref(false)
const searchOpen = ref(false)
const chatSearch = ref('')
const searchTrigger = ref<HTMLButtonElement>()
const searchInput = ref<HTMLInputElement>()
const {
  rail,
  search,
  historyTrigger,
  historySearch,
  historyList,
  historyScroll,
  loadingList,
  listFailed,
  more,
  filtered,
  timestamp,
  refreshHistory,
  toggleHistory,
} = useWorkspaceHistory(props.session)
const saveLabel = computed(() =>
  saving.value
    ? 'editor.saving'
    : current.value && !dirty.value
      ? 'editor.savedSuccess'
      : 'canvas.web.saveTask'
)
const chat = ref<InstanceType<typeof TeachingChat>>()
const hasOutcome = computed(
  () => !!pageHtml.value || !!player.value || state.value.revisions.length > 0
)
const canInspect = computed(() => hasOutcome.value || busy.value === 'generate')
const activeUsage = computed(() => {
  const { active, messages } = state.value
  const turn = messages.find((row) => row.role === 'assistant' && row.revision === active)
  return turn?.role === 'assistant' ? turn.tokens : undefined
})

onBeforeUnmount(() => {
  rail.value = false
  void flushDraft()
})

async function resume(item: TaskEntry) {
  await store.open(item)
  rail.value = false
  chat.value?.focusPrompt()
}

async function remove(item: TaskEntry) {
  if (
    (await store.remove(item, props.initialSource)) &&
    rail.value &&
    store.active === props.session
  ) {
    await refreshHistory()
  }
}

function start() {
  store.start(props.initialSource?.() ?? null)
}

function toggleSearch() {
  searchOpen.value = !searchOpen.value
  if (!searchOpen.value) chatSearch.value = ''
  void nextTick(() => (searchOpen.value ? searchInput : searchTrigger).value?.focus())
}

function chooseDiagram(source: PageSource) {
  attach(source)
  picker.value = null
  chat.value?.focusPrompt()
}

function continueAfterSkillEnv() {
  pendingSkillEnv.value = []
  void generate()
}

function showOutput(index: number) {
  restore(index)
  pane.value = 'preview'
  sidebarOpen.value = true
}

function toggleSidebar() {
  if (!canInspect.value) return
  sidebarOpen.value = !sidebarOpen.value
  if (sidebarOpen.value && pane.value !== 'outputs' && pane.value !== 'resources') {
    pane.value = hasOutcome.value ? 'outputs' : 'preview'
  }
}

function sharePage() {
  if (!pageHtml.value && !player.value) return
  void publish(featureAiCourseResource.value ? 'publish' : 'download')
}

function closeConnectors() {
  picker.value = null
  void chat.value?.refreshConnectors()
}

function closePreview() {
  sidebarOpen.value = false
  chat.value?.focusPrompt()
}

watch(
  [hasOutcome, () => busy.value === 'generate'],
  ([ready, generating], [wasReady]) => {
    if (generating || (ready && !wasReady)) sidebarOpen.value = true
    else if (!ready) sidebarOpen.value = false
  },
  { immediate: true }
)
</script>

<template>
  <section
    class="teaching"
    data-theme="Udacity"
  >
    <header class="top">
      <button
        v-if="isMobile"
        ref="historyTrigger"
        class="history-trigger"
        :aria-label="t('canvas.web.recent')"
        :title="t('canvas.web.recent')"
        :aria-expanded="rail"
        @click="toggleHistory"
      >
        <History :size="16" /><I18nText
          class="optional"
          k="canvas.web.recent"
        />
      </button>
      <div class="session">
        <strong
          class="title"
          :title="current?.title"
        >
          <template v-if="current">{{ current.title }}</template>
          <I18nText
            v-else
            :k="modal ? 'sidebar.resource.courseResource' : 'canvas.web.workspace'"
          />
        </strong>
        <button
          v-if="hasDraft"
          class="save-task"
          :class="{ saved: current && !dirty && !saving }"
          :disabled="!!busy || saving || (!!current && !dirty) || problem === 'conflict'"
          :title="t(saveLabel)"
          :aria-label="t(saveLabel)"
          @click="save()"
        >
          <LoaderCircle
            v-if="saving"
            class="spin"
            :size="16"
          />
          <Check
            v-else-if="current && !dirty"
            :size="16"
          />
          <Save
            v-else
            :size="16"
          />
          <I18nText
            class="optional"
            :k="saveLabel"
          />
        </button>
      </div>
      <button
        ref="searchTrigger"
        class="icon-action"
        :aria-label="t('canvas.web.searchChat')"
        :title="t('canvas.web.searchChat')"
        :aria-pressed="searchOpen"
        @click="toggleSearch"
      >
        <Search :size="18" />
      </button>
      <button
        class="icon-action"
        :aria-label="t('canvas.share.button')"
        :title="t('canvas.share.button')"
        :disabled="!!busy || (!pageHtml && !player)"
        @click="sharePage"
      >
        <Share2 :size="18" />
      </button>
      <WorkspaceTokenUsage
        v-if="state.active >= 0"
        :tokens="activeUsage"
        toolbar
      />
      <button
        v-if="canInspect"
        class="icon-action panel-toggle"
        :aria-label="t(sidebarOpen ? 'canvas.web.closeSidebar' : 'canvas.web.openSidebar')"
        :title="t(sidebarOpen ? 'canvas.web.closeSidebar' : 'canvas.web.openSidebar')"
        :aria-pressed="sidebarOpen"
        @click="toggleSidebar"
      >
        <PanelRight :size="18" />
      </button>
      <button
        class="new-task primary"
        :disabled="!!busy"
        :title="t('canvas.web.new')"
        :aria-label="t('canvas.web.new')"
        @click="start"
      >
        <Plus :size="16" /><I18nText
          class="optional"
          k="canvas.web.new"
        />
      </button>
      <button
        v-if="modal"
        class="close-workspace"
        :title="t('mindmate.faceChat.minimize')"
        :aria-label="t('common.close')"
        @click="emit('close')"
      >
        <X :size="16" />
      </button>
    </header>
    <label
      v-if="searchOpen"
      class="chat-search"
    >
      <Search :size="16" />
      <input
        ref="searchInput"
        v-model="chatSearch"
        type="search"
        maxlength="200"
        :placeholder="t('canvas.web.searchChat')"
        :aria-label="t('canvas.web.searchChat')"
        @keydown.esc.stop.prevent="toggleSearch"
      />
    </label>
    <WorkspaceStatus :session="props.session" />
    <div class="body">
      <div
        v-if="isMobile && rail"
        class="scrim"
        @click="toggleHistory"
      />
      <aside
        v-if="isMobile && rail"
        class="history"
        :aria-label="t('canvas.web.recent')"
        @keydown.esc.stop.prevent="toggleHistory"
      >
        <div class="line">
          <strong><I18nText k="canvas.web.recent" /></strong>
          <button
            :disabled="loadingList"
            :title="t('common.refresh')"
            :aria-label="t('common.refresh')"
            @click="refreshHistory()"
          >
            <RefreshCw
              :size="15"
              :class="{ spin: loadingList }"
            />
          </button>
          <button
            :aria-label="t('common.close')"
            @click="toggleHistory"
          >
            <X :size="16" />
          </button>
        </div>
        <label class="history-search">
          <Search :size="16" />
          <input
            ref="historySearch"
            v-model="search"
            maxlength="200"
            type="search"
            :placeholder="t('settings.models.search')"
            :aria-label="t('settings.models.search')"
          />
        </label>
        <p
          v-if="loadingList && !filtered.length"
          role="status"
        >
          <I18nText k="common.loading" />
        </p>
        <p
          v-else-if="listFailed"
          role="alert"
        >
          <I18nText k="canvas.web.loadFailed" />
        </p>
        <p v-else-if="!filtered.length">
          <I18nText :k="search.trim() ? 'canvas.web.noMatches' : 'canvas.web.noTasks'" />
        </p>
        <div
          v-else
          ref="historyList"
          class="task-list"
          @scroll="historyScroll = historyList?.scrollTop ?? 0"
        >
          <div
            v-for="item in filtered"
            :key="item.id"
            class="line task-row"
            :class="{ selected: current?.id === item.id }"
          >
            <button
              class="task-link"
              :title="item.title"
              :aria-current="current?.id === item.id"
              :disabled="!!busy"
              @click="resume(item)"
            >
              <MessageSquare :size="16" /><span
                >{{ item.title
                }}<time :datetime="item.updated_at">{{ timestamp(item.updated_at) }}</time></span
              >
            </button>
            <button
              class="delete"
              :disabled="!!busy || saving"
              :title="t('common.delete')"
              :aria-label="`${t('common.delete')} ${item.title}`"
              @click="remove(item)"
            >
              <Trash2 :size="14" />
            </button>
          </div>
          <button
            v-if="more"
            :disabled="loadingList"
            @click="refreshHistory(true)"
          >
            <I18nText :k="loadingList ? 'common.loading' : 'aiBrainstorm.loadMore'" />
          </button>
        </div>
      </aside>
      <div
        class="work"
        :inert="isMobile && rail"
        :class="{ split: sidebarOpen, generating: busy === 'generate' }"
      >
        <TeachingChat
          ref="chat"
          :session="props.session"
          :can-publish="featureAiCourseResource"
          :split="sidebarOpen"
          :query="chatSearch"
          @pick="picker = $event"
          @output="showOutput"
          @inspect="sidebarOpen = true"
        />
        <WorkspaceSidebar
          v-if="sidebarOpen && canInspect"
          :session="props.session"
          :can-publish="featureAiCourseResource"
          @output="showOutput"
          @attach="chat?.pickFile()"
          @close="closePreview"
        />
      </div>
    </div>
    <WorkspacePicker
      v-if="picker && picker !== 'connectors' && picker !== 'connector-market'"
      :initial="picker"
      :selection="state.selection"
      @close="picker = null"
      @select="toggleSkill"
      @diagram="chooseDiagram"
    />
    <WorkspaceConnectors
      v-if="picker === 'connectors' || picker === 'connector-market'"
      :initial="picker === 'connector-market' ? 'market' : 'installed'"
      @close="closeConnectors"
    />
    <SkillEnvDialog
      v-if="pendingSkillEnv.length"
      :missing="pendingSkillEnv"
      @close="pendingSkillEnv = []"
      @saved="continueAfterSkillEnv"
    />
  </section>
</template>

<style scoped src="./studio.css"></style>
