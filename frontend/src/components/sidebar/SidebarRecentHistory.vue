<script setup lang="ts">
/**
 * Recent MindGraph canvases, MindMate chats, seminars, and AI工作坊 tasks under the sidebar modules.
 * Leading marks match My library. Filed items stay in this flat list; filing happens in the library.
 * The title toggles the list. The filter icon narrows by product and diagram type.
 * My library sits just left of that filter.
 */
import { computed, inject, onMounted, onUnmounted, reactive, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'

import { ElDropdown, ElDropdownItem, ElDropdownMenu } from 'element-plus'

import { ChevronDown, ListFilter } from '@lucide/vue'

import { useLanguage } from '@/composables'
import { useSeminarUnreadSummary } from '@/composables/mindmate/useSeminarUnreadSummary'
import { useConversations, usePinnedConversations } from '@/composables/queries'
import {
  seminarIconClass,
  seminarIsLive,
  seminarModeLabelKey,
} from '@/composables/sidebar/librarySeminarPresentation'
import { type LibrarySeminarRow, fetchLibrarySeminars } from '@/composables/sidebar/librarySeminars'
import {
  RECENT_DIAGRAM_FILTER_TYPES,
  type RecentCategory,
  type RecentHistoryRecord,
  recentCategoryForModulePath,
  recentHistoryFilter,
  selectRecentHistory,
} from '@/composables/sidebar/recentHistory'
import { appSidebarInjectionKey } from '@/composables/sidebar/useAppSidebar'
import { useLibraryConversationMembership } from '@/composables/sidebar/useLibraryConversationMembership'
import { useRecentTeachingTasks } from '@/composables/sidebar/useRecentTeachingTasks'
import { useSidebarRecentHistoryActions } from '@/composables/sidebar/useSidebarRecentHistoryActions'
import { teachingWorkspacePath } from '@/interactivePages/workspaceRoute'
import { useTeachingWorkspaceStore } from '@/interactivePages/workspaceSessions'
import { useAuthStore, useMindMateStore } from '@/stores'
import { useSavedDiagramsStore } from '@/stores/savedDiagrams'
import type { DiagramType } from '@/types'
import { diagramInMyLibrary, seminarInMyLibrary } from '@/utils/libraryMembership'
import {
  MINDMATE_COLLAB_LIBRARY_CHANGED_EVENT,
  openLibraryConversation,
  openLibraryMindmateSeminar,
  openSavedMindmateSeminar,
} from '@/utils/mindmateSeminarLibrarySave'

import FrostedFolderIcon from './FrostedFolderIcon.vue'
import SidebarRecentHistoryRow from './SidebarRecentHistoryRow.vue'

const KNOWN_DIAGRAM_TYPES = new Set<DiagramType>([
  'circle_map',
  'bubble_map',
  'double_bubble_map',
  'tree_map',
  'brace_map',
  'flow_map',
  'multi_flow_map',
  'bridge_map',
  'concept_map',
  'mindmap',
  'mind_map',
])

const RECENT_LIMIT = 12

const props = defineProps<{
  showMindmate: boolean
  showTasks: boolean
}>()

const rawSidebar = inject(appSidebarInjectionKey)
if (!rawSidebar) {
  throw new Error('SidebarRecentHistory must be used inside AppSidebar')
}
const sidebar = reactive(rawSidebar)

const { t } = useLanguage()
const router = useRouter()
const route = useRoute()
const authStore = useAuthStore()
const mindMateStore = useMindMateStore()
const savedDiagramsStore = useSavedDiagramsStore()
const { data: conversationsData, isLoading: conversationsLoading } = useConversations()
const { data: pinnedData } = usePinnedConversations()
const { unreadForSession, refreshSeminarUnread } = useSeminarUnreadSummary()
const seminars = ref<LibrarySeminarRow[]>([])
const seminarsLoading = ref(false)
const workspace = useTeachingWorkspaceStore()
const teachingTasks = useRecentTeachingTasks(
  computed(() => (props.showTasks ? workspace.owner : ''))
)

const libraryOpen = computed(() => router.currentRoute.value.path === '/my-library')

function openLibrary(): void {
  if (libraryOpen.value) {
    return
  }
  void router.push('/my-library')
}

const category = ref<RecentCategory>('all')
const diagramType = ref('')
const showAll = ref(false)
const listCollapsed = ref(false)
const recentScrolling = ref(false)
let recentScrollTimer = 0

function onRecentScroll(): void {
  recentScrolling.value = true
  window.clearTimeout(recentScrollTimer)
  recentScrollTimer = window.setTimeout(() => {
    recentScrolling.value = false
  }, 700)
}
const filterActive = computed(() => category.value !== 'all' || diagramType.value !== '')
const filterPopperOptions = {
  strategy: 'fixed' as const,
  modifiers: [
    { name: 'offset', options: { offset: [0, 6] } },
    {
      name: 'preventOverflow',
      options: { padding: 8, boundary: 'viewport', altAxis: true },
    },
  ],
}

function keepPageStill(open: boolean): void {
  if (!open) return
  const top = window.scrollY
  const left = window.scrollX
  const restore = (): void => {
    if (window.scrollY !== top || window.scrollX !== left) {
      window.scrollTo(left, top)
    }
  }
  requestAnimationFrame(() => {
    restore()
    requestAnimationFrame(restore)
  })
}

const records = computed((): RecentHistoryRecord[] => {
  // History stays a flat timeline. Library folders do not hide these rows.
  const diagrams: RecentHistoryRecord[] = savedDiagramsStore.diagrams.map((diagram) => ({
    kind: 'diagram',
    id: String(diagram.id),
    title: diagram.title,
    updatedAt: Date.parse(diagram.updated_at) || 0,
    pinned: Boolean(diagram.is_pinned),
    diagramType: diagram.diagram_type,
  }))
  const tasks: RecentHistoryRecord[] = props.showTasks
    ? teachingTasks.tasks.value.map((task) => ({
        kind: 'task',
        id: task.id,
        title: task.title,
        updatedAt: Date.parse(task.updated_at) || 0,
        pinned: false,
        version: task.version,
      }))
    : []
  if (!props.showMindmate) {
    return diagrams.concat(tasks)
  }
  const pinnedIds = pinnedData.value?.ids
  const chats: RecentHistoryRecord[] = (conversationsData.value ?? []).map((conversation) => ({
    kind: 'conversation',
    id: conversation.id,
    title: conversation.name,
    updatedAt: conversation.updated_at * 1000,
    pinned:
      Boolean(conversation.is_pinned) ||
      (pinnedIds instanceof Set && pinnedIds.has(conversation.id)),
  }))
  const rooms: RecentHistoryRecord[] = seminars.value.map((seminar) => ({
    kind: 'seminar',
    id: seminar.session_id,
    title: seminar.title,
    updatedAt:
      Date.parse(seminar.library_saved_at || seminar.ended_at || seminar.started_at || '') || 0,
    pinned: Boolean(seminar.pinned),
  }))
  return diagrams.concat(chats, rooms, tasks)
})

const filtered = computed(() =>
  selectRecentHistory(records.value, category.value, diagramType.value)
)
const visible = computed(() =>
  showAll.value ? filtered.value : filtered.value.slice(0, RECENT_LIMIT)
)
const hiddenCount = computed(() => Math.max(0, filtered.value.length - visible.value.length))
const isLoading = computed(
  () =>
    savedDiagramsStore.isLoading ||
    (props.showMindmate && (conversationsLoading.value || seminarsLoading.value)) ||
    (props.showTasks && teachingTasks.loading.value)
)

function chooseFilter(command: string): void {
  const next = recentHistoryFilter(category.value, diagramType.value, command)
  category.value = next.category
  diagramType.value = next.diagramType
  showAll.value = false
}

function itemTitle(item: RecentHistoryRecord): string {
  const title = item.title.trim()
  return title || t('sidebar.history.untitled')
}

const { conversationKeptInLibrary } = useLibraryConversationMembership()
const { itemIsRecipient, onRowCommand, saveHistoryItemToLibrary } = useSidebarRecentHistoryActions({
  seminars,
  conversations: conversationsData,
  route,
  loadSeminars: () => loadSeminars(),
  itemTitle,
})

function seminarOf(item: RecentHistoryRecord): LibrarySeminarRow | undefined {
  if (item.kind !== 'seminar') {
    return undefined
  }
  return seminars.value.find((row) => row.session_id === item.id)
}

function itemMarkClass(item: RecentHistoryRecord): string {
  if (item.kind === 'seminar') {
    return seminarIconClass(seminarOf(item))
  }
  if (item.kind === 'conversation') {
    return 'is-conversation'
  }
  if (item.kind === 'task') {
    return 'is-task'
  }
  return 'is-diagram'
}

function seminarModeLabel(item: RecentHistoryRecord): string {
  return t(seminarModeLabelKey(seminarOf(item)))
}

function diagramPreviewType(item: RecentHistoryRecord): DiagramType {
  if (item.kind !== 'diagram') {
    return 'mindmap'
  }
  const mapped = item.diagramType === 'mind_map' ? 'mindmap' : item.diagramType
  return KNOWN_DIAGRAM_TYPES.has(mapped as DiagramType) ? (mapped as DiagramType) : 'mindmap'
}

function isActive(item: RecentHistoryRecord): boolean {
  if (item.kind === 'diagram') {
    return String(savedDiagramsStore.currentDiagramId ?? '') === item.id
  }
  if (item.kind === 'seminar') {
    return route.query.saved_seminar === item.id
  }
  if (item.kind === 'task') {
    return (
      route.params.taskId === item.id && recentCategoryForModulePath(route.path) === 'workspace'
    )
  }
  return mindMateStore.currentConversationId === item.id
}

function openItem(item: RecentHistoryRecord): void {
  if (item.kind === 'diagram') {
    const diagram = savedDiagramsStore.diagrams.find((row) => String(row.id) === item.id)
    if (diagram) {
      sidebar.handleDiagramSelect(diagram)
      return
    }
    void router.push({ path: '/canvas', query: { diagramId: item.id } })
    return
  }
  if (item.kind === 'seminar') {
    const seminar = seminars.value.find((row) => row.session_id === item.id)
    if (seminar) {
      openLibraryMindmateSeminar(seminar)
    } else {
      openSavedMindmateSeminar(item.id)
    }
    void refreshSeminarUnread()
    return
  }
  if (item.kind === 'task') {
    const path = teachingWorkspacePath(item.id, route.path.startsWith('/m/'))
    if (route.path !== path) {
      void router.push(path)
      return
    }
    if (workspace.active?.current.value?.id !== item.id) workspace.requestOpen(item.id)
    return
  }
  openLibraryConversation(item.id, item.title)
}

function diagramOf(item: RecentHistoryRecord) {
  if (item.kind !== 'diagram') {
    return undefined
  }
  return savedDiagramsStore.diagrams.find((row) => String(row.id) === item.id)
}

function itemCanSaveToLibrary(item: RecentHistoryRecord): boolean {
  if (item.kind === 'task') {
    return false
  }
  if (item.kind === 'seminar') {
    const seminar = seminarOf(item)
    return Boolean(
      seminar && seminar.owned !== false && !seminarIsLive(seminar) && !seminarInMyLibrary(seminar)
    )
  }
  if (item.kind === 'diagram') {
    const diagram = diagramOf(item)
    return diagram != null && !diagramInMyLibrary(diagram)
  }
  return !conversationKeptInLibrary(item.id)
}

function itemSeminarInLibrary(item: RecentHistoryRecord): boolean {
  const seminar = seminarOf(item)
  return Boolean(seminar && seminarInMyLibrary(seminar))
}

function itemCanRemoveFromLibrary(item: RecentHistoryRecord): boolean {
  if (item.kind === 'task') {
    return false
  }
  if (item.kind === 'seminar') {
    const seminar = seminarOf(item)
    return Boolean(
      seminar && seminar.owned !== false && !seminarIsLive(seminar) && seminarInMyLibrary(seminar)
    )
  }
  if (item.kind === 'diagram') {
    const diagram = diagramOf(item)
    return diagram != null && diagram.share_role !== 'recipient' && diagramInMyLibrary(diagram)
  }
  return conversationKeptInLibrary(item.id)
}

function itemCollabLive(item: RecentHistoryRecord): boolean {
  if (item.kind === 'seminar') {
    const seminar = seminarOf(item)
    return Boolean(seminar && seminarIsLive(seminar))
  }
  return Boolean(diagramOf(item)?.workshop_active)
}

function itemSeminarLive(item: RecentHistoryRecord): boolean {
  const seminar = seminarOf(item)
  return Boolean(seminar && seminarIsLive(seminar))
}

function itemSeminarOwned(item: RecentHistoryRecord): boolean {
  const seminar = seminarOf(item)
  return Boolean(seminar && seminar.owned !== false)
}

function itemCanShare(item: RecentHistoryRecord): boolean {
  const diagram = diagramOf(item)
  return Boolean(diagram && authStore.user?.schoolId && diagram.share_role !== 'recipient')
}

async function loadSeminars(): Promise<void> {
  if (!authStore.isAuthenticated || !props.showMindmate) {
    seminars.value = []
    return
  }
  seminarsLoading.value = true
  try {
    for (let attempt = 0; attempt < 3; attempt += 1) {
      try {
        seminars.value = await fetchLibrarySeminars()
        void refreshSeminarUnread()
        return
      } catch {
        if (attempt === 2) {
          return
        }
        await new Promise((resolve) => {
          window.setTimeout(resolve, 400)
        })
      }
    }
  } finally {
    seminarsLoading.value = false
  }
}

function refreshRecent(): void {
  if (document.visibilityState !== 'visible' || !authStore.isAuthenticated) {
    return
  }
  void savedDiagramsStore.fetchDiagrams(1, 50, { force: true })
  void loadSeminars()
  void teachingTasks.load()
  void refreshSeminarUnread()
}

onMounted(() => {
  if (authStore.isAuthenticated) {
    void savedDiagramsStore.fetchDiagrams()
    void loadSeminars()
  }
  document.addEventListener('visibilitychange', refreshRecent)
  window.addEventListener(MINDMATE_COLLAB_LIBRARY_CHANGED_EVENT, refreshRecent)
})

onUnmounted(() => {
  document.removeEventListener('visibilitychange', refreshRecent)
  window.removeEventListener(MINDMATE_COLLAB_LIBRARY_CHANGED_EVENT, refreshRecent)
  window.clearTimeout(recentScrollTimer)
})

watch(
  () => authStore.isAuthenticated,
  (isAuth) => {
    if (isAuth) {
      void savedDiagramsStore.fetchDiagrams()
      void loadSeminars()
      return
    }
    seminars.value = []
    savedDiagramsStore.reset()
  }
)

watch(
  () => props.showMindmate,
  (show) => {
    if (show) {
      void loadSeminars()
    } else if (category.value === 'mindmate') {
      category.value = 'all'
    }
  }
)

watch(
  () => props.showTasks,
  (show) => {
    if (!show && category.value === 'workspace') {
      category.value = 'all'
    }
  }
)

watch(
  () => route.path,
  (path) => {
    category.value = recentCategoryForModulePath(path) ?? 'all'
    if (category.value !== 'mindgraph') diagramType.value = ''
    showAll.value = false
  },
  { immediate: true }
)
</script>

<template>
  <section
    class="sidebar-recent"
    :class="{ 'sidebar-recent--collapsed': listCollapsed }"
    :aria-label="t('sidebar.recent.title')"
  >
    <div class="sidebar-recent-head">
      <button
        type="button"
        class="sidebar-recent-menu"
        :aria-expanded="!listCollapsed"
        @click="listCollapsed = !listCollapsed"
      >
        <span><I18nText k="sidebar.recent.title" /></span>
        <ChevronDown
          class="sidebar-recent-chevron"
          :class="{ 'sidebar-recent-chevron--closed': listCollapsed }"
          :size="14"
        />
      </button>

      <div class="sidebar-recent-tools">
        <button
          type="button"
          class="sidebar-recent-library"
          :class="{ 'is-on': libraryOpen }"
          :aria-pressed="libraryOpen"
          @click="openLibrary"
        >
          <FrostedFolderIcon :size="20" />
          <span><I18nText k="sidebar.recent.myLibrary" /></span>
        </button>
        <ElDropdown
          trigger="click"
          placement="bottom-end"
          popper-class="sidebar-recent-filter-popper"
          :popper-options="filterPopperOptions"
          @command="chooseFilter"
          @visible-change="keepPageStill"
        >
          <button
            type="button"
            class="sidebar-recent-filter"
            :class="{ 'is-on': filterActive }"
            :aria-label="t('sidebar.recent.filterType')"
            @click.stop
          >
            <ListFilter :size="16" />
          </button>
          <template #dropdown>
            <ElDropdownMenu>
              <ElDropdownItem command="cat:all">
                <I18nText k="sidebar.recent.all" />
              </ElDropdownItem>
              <ElDropdownItem command="cat:mindgraph">
                <I18nText k="sidebar.mindGraph" />
              </ElDropdownItem>
              <ElDropdownItem
                v-if="showMindmate"
                command="cat:mindmate"
              >
                <I18nText k="sidebar.mindMate" />
              </ElDropdownItem>
              <ElDropdownItem
                v-if="showTasks"
                command="cat:workspace"
              >
                <I18nText k="canvas.web.workspace" />
              </ElDropdownItem>
              <ElDropdownItem
                divided
                command="type:all"
              >
                <I18nText k="sidebar.recent.allTypes" />
              </ElDropdownItem>
              <ElDropdownItem
                v-for="type in RECENT_DIAGRAM_FILTER_TYPES"
                :key="type"
                :command="`type:${type}`"
              >
                <I18nText :k="`sidebar.diagramType.${type}`" />
              </ElDropdownItem>
            </ElDropdownMenu>
          </template>
        </ElDropdown>
      </div>
    </div>

    <div
      v-show="!listCollapsed"
      class="sidebar-recent-list"
      :class="{ 'is-scrolling': recentScrolling }"
      @scroll.passive="onRecentScroll"
    >
      <p
        v-if="!authStore.isAuthenticated"
        class="sidebar-recent-empty"
      >
        <I18nText k="sidebar.recent.loginPrompt" />
      </p>
      <p
        v-else-if="isLoading && filtered.length === 0"
        class="sidebar-recent-empty"
      >
        <I18nText k="common.loading" />
      </p>
      <p
        v-else-if="filtered.length === 0"
        class="sidebar-recent-empty"
      >
        <I18nText k="sidebar.recent.empty" />
      </p>
      <template v-else>
        <SidebarRecentHistoryRow
          v-for="item in visible"
          :key="`${item.kind}:${item.id}`"
          :item="item"
          :title="itemTitle(item)"
          :active="isActive(item)"
          :mark-class="itemMarkClass(item)"
          :mode-label="item.kind === 'seminar' ? seminarModeLabel(item) : ''"
          :diagram-type="diagramPreviewType(item)"
          :collab-live="itemCollabLive(item)"
          :can-share="itemCanShare(item)"
          :recipient="itemIsRecipient(item)"
          :seminar-live="itemSeminarLive(item)"
          :seminar-owned="itemSeminarOwned(item)"
          :seminar-in-library="itemSeminarInLibrary(item)"
          :unread-count="item.kind === 'seminar' ? unreadForSession(item.id) : 0"
          :can-save-to-library="itemCanSaveToLibrary(item)"
          :can-remove-from-library="itemCanRemoveFromLibrary(item)"
          @open="openItem(item)"
          @command="(command: string) => onRowCommand(item, command)"
          @save-library="saveHistoryItemToLibrary(item)"
        />
        <button
          v-if="hiddenCount > 0"
          type="button"
          class="sidebar-recent-more"
          @click="showAll = true"
        >
          <I18nText
            k="sidebar.actions.showMore"
            :params="{ n: hiddenCount }"
          />
        </button>
      </template>
    </div>
  </section>
</template>

<style scoped src="./SidebarRecentHistory.scoped.css"></style>
<style src="./SidebarRecentHistory.css"></style>
