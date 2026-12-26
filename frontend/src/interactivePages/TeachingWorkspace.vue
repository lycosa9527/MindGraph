<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, ref } from 'vue'

import {
  BookMarked,
  Check,
  Download,
  FolderOpen,
  GitFork,
  History,
  LoaderCircle,
  MessageSquare,
  PanelsTopLeft,
  Plus,
  Presentation,
  RefreshCw,
  Save,
  Search,
  Trash2,
  X,
} from '@lucide/vue'

import I18nText from '@/components/common/I18nText.vue'
import { useFeatureFlags } from '@/composables/core/useFeatureFlags'
import { useLanguage } from '@/composables/core/useLanguage'

import TeachingChat from './TeachingChat.vue'
import TeachingPagePreview from './TeachingPagePreview.vue'
import WorkspacePicker from './WorkspacePicker.vue'
import WorkspaceStatus from './WorkspaceStatus.vue'
import type { PageSource } from './deck'
import { useWorkspaceHistory } from './useWorkspaceHistory'
import { type WorkspaceSession, useTeachingWorkspaceStore } from './workspaceSessions'
import { type TaskEntry, revisionTitle } from './workspaceState'

const props = defineProps<{
  session: WorkspaceSession
  initialSource?: () => PageSource | null
  modal?: boolean
}>()
const emit = defineEmits<{ close: [] }>()
const { t } = useLanguage()
const store = useTeachingWorkspaceStore()
const { featureAiCourseResource } = useFeatureFlags()
const {
  state,
  current,
  problem,
  pane,
  playback,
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
} = props.session

const panes = { resources: FolderOpen, outputs: PanelsTopLeft, preview: Presentation }
const picker = ref<'market' | 'installed' | 'diagrams' | null>(null)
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
const work = ref<HTMLElement>()
const inTask = computed(
  () =>
    !!pageHtml.value ||
    !!player.value ||
    state.value.revisions.length > 0 ||
    busy.value === 'generate'
)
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

function chooseDiagram(source: PageSource) {
  attach(source)
  picker.value = null
  chat.value?.focusPrompt()
}

function showOutput(index: number) {
  restore(index)
  pane.value = 'preview'
  void nextTick(() => {
    if (work.value) work.value.scrollTop = 0
  })
}
</script>

<template>
  <section
    class="teaching"
    :class="{ embedded: modal }"
  >
    <header class="top">
      <button
        ref="historyTrigger"
        class="history-trigger"
        :aria-label="t('canvas.web.recent')"
        :title="t('canvas.web.recent')"
        :aria-expanded="rail"
        @click="toggleHistory"
      >
        <History :size="17" /><I18nText
          class="optional"
          k="canvas.web.recent"
        />
      </button>
      <button
        class="new-task"
        :disabled="!!busy"
        :title="t('canvas.web.new')"
        :aria-label="t('canvas.web.new')"
        @click="start"
      >
        <Plus :size="18" /><I18nText
          class="optional"
          k="canvas.web.new"
        />
      </button>
      <strong class="title">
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
      <button
        v-if="modal"
        class="close-workspace"
        :title="t('mindmate.faceChat.minimize')"
        :aria-label="t('common.close')"
        @click="emit('close')"
      >
        <X :size="19" />
      </button>
    </header>
    <WorkspaceStatus :session="props.session" />
    <div class="body">
      <div
        v-if="rail"
        class="scrim"
        @click="toggleHistory"
      />
      <aside
        v-if="rail"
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
        ref="work"
        class="work"
        :inert="rail"
        :class="{ split: inTask }"
      >
        <TeachingChat
          ref="chat"
          :session="props.session"
          :can-publish="featureAiCourseResource"
          :split="inTask"
          @pick="picker = $event"
          @output="showOutput"
        />
        <section
          v-if="inTask"
          class="inspector"
          :class="{ placeholder: !pageHtml && !player }"
        >
          <nav>
            <button
              v-for="(icon, tab) in panes"
              :key="tab"
              :aria-pressed="pane === tab"
              @click="pane = tab"
            >
              <component
                :is="icon"
                :size="15"
              /><I18nText :k="`canvas.web.${tab}`" />
            </button>
          </nav>
          <div
            v-if="pane === 'resources'"
            class="listing"
          >
            <details
              v-if="state.source"
              open
            >
              <summary>{{ state.source.title }}</summary>
              <p>{{ state.source.outline }}</p>
            </details>
            <p v-else>{{ state.topic || state.prompt }}</p>
            <div
              v-for="item in state.resources"
              :key="item.id"
            >
              <label
                ><input
                  v-model="state.selection.files"
                  :disabled="!!busy"
                  type="checkbox"
                  :value="item.id"
                />
                {{ item.name }}</label
              >
              <p>{{ item.text }}</p>
            </div>
            <button
              :disabled="!!busy"
              @click="chat?.pickFile()"
            >
              <Plus :size="16" /><I18nText k="canvas.web.textFiles" />
            </button>
          </div>
          <div
            v-else-if="pane === 'outputs'"
            class="listing"
          >
            <button
              v-if="state.source"
              :disabled="!!busy"
              @click="showOutput(-1)"
            >
              <GitFork :size="17" /><I18nText k="canvas.web.draft" />
            </button>
            <button
              v-for="(version, i) in state.revisions"
              :key="i"
              :disabled="!!busy"
              :aria-current="i === state.active"
              @click="showOutput(i)"
            >
              <PanelsTopLeft :size="17" /><span
                >{{ revisionTitle(version) }}.html<small
                  ><I18nText
                    v-if="version.deck"
                    k="canvas.web.version"
                    :params="{ n: i + 1, count: version.deck.slides.length + 1 }" /><I18nText
                    v-else
                    k="canvas.web.pageVersion"
                    :params="{ n: i + 1 }" /></small
              ></span>
            </button>
          </div>
          <template v-else-if="pageHtml || player">
            <TeachingPagePreview
              :page-html="pageHtml"
              :player="player"
              :playback="playback"
              :source="!!state.source"
              @playback="playback = $event"
            />
            <div class="actions">
              <button
                :disabled="!!busy"
                @click="publish('download')"
              >
                <LoaderCircle
                  v-if="busy === 'download'"
                  class="spin"
                  :size="16"
                /><Download
                  v-else
                  :size="16"
                /><I18nText k="canvas.web.download" />
              </button>
              <button
                v-if="featureAiCourseResource"
                class="primary"
                :disabled="!!busy"
                @click="publish('publish')"
              >
                <LoaderCircle
                  v-if="busy === 'publish'"
                  class="spin"
                  :size="16"
                /><BookMarked
                  v-else
                  :size="16"
                /><I18nText k="canvas.web.save" />
              </button>
            </div>
          </template>
          <div
            v-else
            class="waiting"
          >
            <LoaderCircle
              class="spin"
              :size="24"
            /><I18nText k="canvas.web.building" />
          </div>
        </section>
      </div>
    </div>
    <WorkspacePicker
      v-if="picker"
      :initial="picker"
      :selection="state.selection"
      @close="picker = null"
      @select="toggleSkill"
      @diagram="chooseDiagram"
    />
  </section>
</template>

<style scoped src="./studio.css"></style>
