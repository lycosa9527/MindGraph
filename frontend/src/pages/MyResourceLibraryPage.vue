<script setup lang="ts">
/**
 * Personal library. All mixes every resource by time.
 * Category tabs keep chats, seminars, and diagrams in their own panes.
 */
import { computed, onMounted, onUnmounted, ref, watch } from 'vue'
import { useRouter } from 'vue-router'

import { ElInput, ElMessageBox } from 'element-plus'

import { Search } from '@lucide/vue'

import LibraryLearningSheetViewer from '@/components/library/LibraryLearningSheetViewer.vue'
import MyLibraryConversationPane from '@/components/library/MyLibraryConversationPane.vue'
import MyLibraryDiagramPane from '@/components/library/MyLibraryDiagramPane.vue'
import MyLibraryLearningSheetPane from '@/components/library/MyLibraryLearningSheetPane.vue'
import MyLibraryResourceCard from '@/components/library/MyLibraryResourceCard.vue'
import { useLanguage, useNotifications } from '@/composables'
import { useConversations, usePinnedConversations } from '@/composables/queries'
import {
  useDeleteConversation,
  usePinConversation,
  useRenameConversation,
} from '@/composables/queries/useDifyMutations'
import {
  SEMINAR_LIBRARY_KINDS,
  type SeminarLibraryKind,
  matchesSeminarKind,
  seminarIconClass,
  seminarIsCrossSchool,
  seminarMemberNames,
  seminarModeLabelKey,
} from '@/composables/sidebar/librarySeminarPresentation'
import { type LibrarySeminarRow, fetchLibrarySeminars } from '@/composables/sidebar/librarySeminars'
import {
  DIAGRAM_SHEET_KINDS,
  type DiagramSheetKind,
  type LibraryResource,
  RESOURCE_FILTERS,
  type ResourceFilter,
  type ResourceKind,
  groupResources,
  matchesSearchQuery,
  sortResourcesByTime,
} from '@/composables/sidebar/myResourceLibrary'
import { promptLibraryName } from '@/composables/sidebar/promptLibraryName'
import { useAuthStore, useMindMateStore } from '@/stores'
import { useSavedDiagramsStore } from '@/stores/savedDiagrams'
import { authFetch } from '@/utils/api'
import {
  type LibraryLearningSheet,
  deleteLibraryLearningSheet,
  downloadLibraryLearningSheet,
  fetchLibraryLearningSheetBlob,
  listLibraryLearningSheets,
} from '@/utils/libraryLearningSheets'
import {
  MINDMATE_COLLAB_LIBRARY_CHANGED_EVENT,
  openLibraryConversation,
  openLibraryMindmateSeminar,
  openSavedMindmateSeminar,
} from '@/utils/mindmateSeminarLibrarySave'

const KNOWN_DIAGRAM_TYPES = new Set([
  'circle_map',
  'bubble_map',
  'double_bubble_map',
  'tree_map',
  'brace_map',
  'flow_map',
  'multi_flow_map',
  'bridge_map',
  'mindmap',
  'mind_map',
  'concept_map',
])

const { t, currentLanguage } = useLanguage()
const notify = useNotifications()
const router = useRouter()
const authStore = useAuthStore()
const mindMateStore = useMindMateStore()
const savedDiagramsStore = useSavedDiagramsStore()
const { data: conversationsData, isLoading: conversationsLoading } = useConversations()
const { data: pinnedData } = usePinnedConversations()
const { mutate: pinConversation } = usePinConversation()
const { mutate: renameConversation } = useRenameConversation()
const { mutate: deleteConversation } = useDeleteConversation()

const filter = ref<ResourceFilter>('all')
const sheetKind = ref<DiagramSheetKind>('all')
const seminarKind = ref<SeminarLibraryKind>('all')
const searchQuery = ref('')
const seminars = ref<LibrarySeminarRow[]>([])
const seminarsLoading = ref(false)
const sheets = ref<LibraryLearningSheet[]>([])
const sheetsLoading = ref(false)
const viewerTitle = ref('')
const viewerFormat = ref<'pdf' | 'docx'>('pdf')
const viewerBlob = ref<Blob | null>(null)

const filters: ResourceFilter[] = [...RESOURCE_FILTERS]

function kindLabel(kind: ResourceKind): string {
  if (kind === 'learning_sheet') {
    return t('sidebar.resource.learningSheetKind')
  }
  return t(`sidebar.resource.${kind}`)
}

function filterLabel(value: ResourceFilter): string {
  return value === 'all' ? t('sidebar.resource.all') : kindLabel(value)
}

function sheetKindLabel(value: DiagramSheetKind): string {
  if (value === 'all') {
    return t('sidebar.resource.all')
  }
  return value === 'learning_sheet'
    ? t('sidebar.resource.diagramLearningSheet')
    : t('sidebar.resource.diagramCanvas')
}

function seminarKindLabel(value: SeminarLibraryKind): string {
  if (value === 'all') {
    return t('sidebar.resource.all')
  }
  return value === 'live' ? t('sidebar.resource.seminarLive') : t('sidebar.resource.seminarEnded')
}

function selectFilter(value: ResourceFilter): void {
  filter.value = value
  if (value === 'diagram') {
    sheetKind.value = 'all'
  }
  if (value === 'seminar') {
    seminarKind.value = 'all'
  }
}

function seminarOf(item: LibraryResource): LibrarySeminarRow | undefined {
  if (item.kind !== 'seminar') {
    return undefined
  }
  return seminars.value.find((row) => row.session_id === item.id)
}

function stamp(value: string | null | undefined): number {
  if (!value) {
    return 0
  }
  const parsed = Date.parse(value)
  return Number.isNaN(parsed) ? 0 : parsed
}

const resources = computed((): LibraryResource[] => {
  const diagrams: LibraryResource[] = savedDiagramsStore.diagrams.map((diagram) => ({
    kind: 'diagram',
    id: String(diagram.id),
    title: diagram.title,
    updatedAt: Date.parse(diagram.updated_at) || 0,
    pinned: Boolean(diagram.is_pinned),
    diagramType: diagram.diagram_type,
  }))
  const pinnedIds = pinnedData.value?.ids
  const chats: LibraryResource[] = (conversationsData.value ?? []).map((conversation) => ({
    kind: 'conversation',
    id: conversation.id,
    title: conversation.name,
    updatedAt: conversation.updated_at * 1000,
    pinned:
      Boolean(conversation.is_pinned) ||
      (pinnedIds instanceof Set && pinnedIds.has(conversation.id)),
    diagramType: '',
  }))
  const rooms: LibraryResource[] = seminars.value.map((seminar) => ({
    kind: 'seminar',
    id: seminar.session_id,
    title: seminar.title,
    updatedAt:
      stamp(seminar.last_message_at) ||
      stamp(seminar.library_saved_at) ||
      stamp(seminar.ended_at) ||
      stamp(seminar.started_at),
    pinned: Boolean(seminar.pinned),
    diagramType: '',
  }))
  const sheetRows: LibraryResource[] = sheets.value.map((sheet) => ({
    kind: 'learning_sheet',
    id: sheet.id,
    title: sheet.title,
    updatedAt: Date.parse(sheet.updated_at) || Date.parse(sheet.created_at) || 0,
    pinned: false,
    diagramType: '',
  }))
  return diagrams.concat(chats, rooms, sheetRows)
})

function resourceHaystack(item: LibraryResource): string {
  const seminar = seminarOf(item)
  const sheet = sheetOf(item)
  return [
    itemTitle(item),
    kindLabel(item.kind),
    diagramTypeLabel(item),
    seminar ? seminarTypeLabel(seminar) : '',
    seminarMemberNames(seminar, currentLanguage.value),
    sheet?.filename ?? '',
  ].join(' ')
}

const visibleResources = computed(() =>
  resources.value.filter((item) => {
    if (filter.value === 'seminar' && item.kind === 'seminar') {
      const seminar = seminarOf(item)
      if (!seminar || !matchesSeminarKind(seminar, seminarKind.value)) {
        return false
      }
    }
    return matchesSearchQuery(resourceHaystack(item), searchQuery.value)
  })
)
const groups = computed(() => groupResources(visibleResources.value, filter.value))
const mixedResources = computed(() => sortResourcesByTime(visibleResources.value))
const isLoading = computed(
  () =>
    savedDiagramsStore.isLoading ||
    conversationsLoading.value ||
    seminarsLoading.value ||
    sheetsLoading.value
)
const hasAny = computed(() => resources.value.length > 0)
const isSearching = computed(() => searchQuery.value.trim().length > 0)
const visibleGroups = computed(() =>
  isSearching.value ? groups.value.filter((group) => group.items.length > 0) : groups.value
)
const hasVisible = computed(() =>
  filter.value === 'all'
    ? mixedResources.value.length > 0
    : visibleGroups.value.some((group) => group.items.length > 0)
)

function itemTitle(item: LibraryResource): string {
  const title = item.title.trim()
  return title || t('sidebar.history.untitled')
}

function pad(value: number): string {
  return String(value).padStart(2, '0')
}

function formatStamp(ms: number): string {
  if (!ms) {
    return ''
  }
  const date = new Date(ms)
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())} ${pad(date.getHours())}:${pad(date.getMinutes())}:${pad(date.getSeconds())}`
}

function diagramTypeLabel(item: LibraryResource): string {
  if (item.kind !== 'diagram' || !KNOWN_DIAGRAM_TYPES.has(item.diagramType)) {
    return ''
  }
  return t(`sidebar.diagramType.${item.diagramType}`)
}

function seminarTypeLabel(seminar: LibrarySeminarRow): string {
  return seminarIsCrossSchool(seminar)
    ? t('mindmate.collabSeminarPublic')
    : t('mindmate.collabSeminarOrg')
}

function itemMeta(item: LibraryResource): string {
  const seminar = seminarOf(item)
  const source = seminar
    ? seminarTypeLabel(seminar)
    : diagramTypeLabel(item) || kindLabel(item.kind)
  const time = formatStamp(item.updatedAt)
  return time ? `${source} | ${time}` : source
}

function itemMembers(item: LibraryResource): string {
  return seminarMemberNames(seminarOf(item), currentLanguage.value)
}

function cardIconClass(item: LibraryResource): string {
  if (item.kind === 'seminar') {
    return seminarIconClass(seminarOf(item))
  }
  return `is-${item.kind}`
}

function sheetOf(item: LibraryResource): LibraryLearningSheet | undefined {
  if (item.kind !== 'learning_sheet') {
    return undefined
  }
  return sheets.value.find((sheet) => sheet.id === item.id)
}

function cardIconLabel(item: LibraryResource): string {
  if (item.kind !== 'seminar') {
    return ''
  }
  return t(seminarModeLabelKey(seminarOf(item)))
}

function canCopyDiagram(item: LibraryResource): boolean {
  if (item.kind !== 'diagram') {
    return false
  }
  const diagram = savedDiagramsStore.diagrams.find((row) => String(row.id) === item.id)
  return diagram?.share_role !== 'recipient'
}

async function copyDiagramItem(item: LibraryResource): Promise<void> {
  if (!canCopyDiagram(item)) {
    return
  }
  const previousError = savedDiagramsStore.error
  const copied = await savedDiagramsStore.duplicateDiagram(item.id)
  if (copied) {
    notify.successKey('sidebar.diagramHistory.duplicated')
    return
  }
  if (savedDiagramsStore.error && savedDiagramsStore.error !== previousError) {
    return
  }
  notify.errorKey('sidebar.diagramHistory.duplicateFailed')
}

function canManage(item: LibraryResource): boolean {
  if (item.kind === 'learning_sheet') {
    return true
  }
  if (item.kind !== 'seminar') {
    return true
  }
  const seminar = seminars.value.find((row) => row.session_id === item.id)
  if (!seminar || seminar.owned === false) {
    return false
  }
  return Boolean(seminar.ended_at) && Boolean(seminar.library_saved_at)
}

function conversationRoute(id: string): {
  difyUser?: string
  server?: number
  mindbotConfigId?: number | null
} {
  const conversation = (conversationsData.value ?? []).find((row) => row.id === id)
  return {
    difyUser: conversation?.dify_user,
    server: conversation?.server,
    mindbotConfigId: conversation?.mindbot_config_id,
  }
}

async function renameItem(item: LibraryResource): Promise<void> {
  const currentName = item.title.trim()
  const name = await promptLibraryName(
    t,
    t('sidebar.actions.rename'),
    t('sidebar.diagramHistory.renamePrompt'),
    currentName
  )
  if (!name || name === currentName) {
    return
  }
  if (item.kind === 'diagram') {
    await savedDiagramsStore.updateDiagram(item.id, { title: name })
    return
  }
  if (item.kind === 'seminar') {
    const response = await authFetch(
      `/api/mindmate/seminar/my/library/${encodeURIComponent(item.id)}`,
      {
        method: 'PATCH',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ title: name }),
      }
    )
    if (response.ok) {
      seminars.value = seminars.value.map((row) =>
        row.session_id === item.id ? { ...row, title: name } : row
      )
    }
    return
  }
  mindMateStore.renameConversation(item.id, name)
  renameConversation({ convId: item.id, name, ...conversationRoute(item.id) })
}

async function pinItem(item: LibraryResource): Promise<void> {
  if (item.kind === 'diagram') {
    await savedDiagramsStore.pinDiagram(item.id, !item.pinned)
    return
  }
  if (item.kind === 'seminar') {
    const response = await authFetch(
      `/api/mindmate/seminar/my/library/${encodeURIComponent(item.id)}`,
      {
        method: 'PATCH',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ pinned: !item.pinned }),
      }
    )
    if (response.ok) {
      seminars.value = seminars.value.map((row) =>
        row.session_id === item.id ? { ...row, pinned: !item.pinned } : row
      )
    }
    return
  }
  pinConversation({ convId: item.id, ...conversationRoute(item.id) })
}

function closeViewer(): void {
  viewerTitle.value = ''
  viewerBlob.value = null
}

function onViewerFailed(): void {
  closeViewer()
  notify.errorKey('sidebar.resource.learningSheetOpenFailed')
}

async function openSheet(sheet: LibraryLearningSheet): Promise<void> {
  try {
    const blob = await fetchLibraryLearningSheetBlob(sheet.id)
    if (!blob) {
      notify.errorKey('sidebar.resource.learningSheetOpenFailed')
      return
    }
    closeViewer()
    viewerTitle.value = sheet.title
    viewerFormat.value = sheet.file_format
    viewerBlob.value = blob
  } catch {
    notify.errorKey('sidebar.resource.learningSheetOpenFailed')
  }
}

async function downloadSheet(sheet: LibraryLearningSheet): Promise<void> {
  const ok = await downloadLibraryLearningSheet(sheet)
  if (!ok) {
    notify.errorKey('sidebar.resource.learningSheetDownloadFailed')
  }
}

async function deleteSheet(sheet: LibraryLearningSheet): Promise<void> {
  try {
    await ElMessageBox.confirm(
      t('sidebar.resource.learningSheetDeleteConfirm'),
      t('sidebar.resource.learningSheetDeleteTitle'),
      {
        confirmButtonText: t('common.ok'),
        cancelButtonText: t('common.cancel'),
        type: 'warning',
      }
    )
  } catch {
    return
  }
  const ok = await deleteLibraryLearningSheet(sheet.id)
  if (!ok) {
    notify.errorKey('sidebar.resource.learningSheetDeleteFailed')
    return
  }
  sheets.value = sheets.value.filter((item) => item.id !== sheet.id)
  notify.successKey('sidebar.resource.learningSheetDeleted')
}

async function deleteItem(item: LibraryResource): Promise<void> {
  const sheet = sheetOf(item)
  if (sheet) {
    await deleteSheet(sheet)
    return
  }
  try {
    await ElMessageBox.confirm(itemTitle(item), t('sidebar.actions.delete'), {
      confirmButtonText: t('common.delete'),
      cancelButtonText: t('common.cancel'),
      type: 'warning',
    })
  } catch {
    return
  }
  if (item.kind === 'diagram') {
    const ok = await savedDiagramsStore.deleteDiagram(item.id)
    if (ok) {
      notify.successKey('sidebar.diagramHistory.deleted')
    } else {
      notify.errorKey('sidebar.diagramHistory.deleteFailed')
    }
    return
  }
  if (item.kind === 'seminar') {
    const response = await authFetch(
      `/api/mindmate/seminar/my/library/${encodeURIComponent(item.id)}`,
      { method: 'DELETE' }
    )
    if (!response.ok) {
      notify.errorKey('mindmate.collabSavedDeleteFailed')
      return
    }
    seminars.value = seminars.value.filter((row) => row.session_id !== item.id)
    notify.successKey('mindmate.collabSavedDeleted')
    return
  }
  mindMateStore.deleteConversation(item.id)
  deleteConversation({ convId: item.id, ...conversationRoute(item.id) })
}

function onCardCommand(item: LibraryResource, command: string): void {
  const sheet = sheetOf(item)
  if (sheet) {
    if (command === 'download') {
      void downloadSheet(sheet)
      return
    }
    if (command === 'delete') {
      void deleteSheet(sheet)
    }
    return
  }
  if (command === 'copy') {
    void copyDiagramItem(item)
    return
  }
  if (command === 'pin') {
    void pinItem(item)
    return
  }
  if (command === 'rename') {
    void renameItem(item)
    return
  }
  if (command === 'delete') {
    void deleteItem(item)
  }
}

function openItem(item: LibraryResource): void {
  const sheet = sheetOf(item)
  if (sheet) {
    void openSheet(sheet)
    return
  }
  if (item.kind === 'diagram') {
    void router.push({ path: '/canvas', query: { diagramId: item.id } })
    return
  }
  if (item.kind === 'seminar') {
    const seminar = seminars.value.find((row) => row.session_id === item.id)
    if (seminar) {
      openLibraryMindmateSeminar(seminar)
      return
    }
    openSavedMindmateSeminar(item.id)
    return
  }
  openLibraryConversation(item.id, item.title)
}

async function loadSheets(): Promise<void> {
  if (!authStore.isAuthenticated) {
    sheets.value = []
    return
  }
  sheetsLoading.value = true
  try {
    sheets.value = await listLibraryLearningSheets()
  } catch {
    sheets.value = []
  } finally {
    sheetsLoading.value = false
  }
}

async function loadSeminars(): Promise<void> {
  if (!authStore.isAuthenticated) {
    seminars.value = []
    return
  }
  seminarsLoading.value = true
  try {
    for (let attempt = 0; attempt < 3; attempt += 1) {
      try {
        seminars.value = await fetchLibrarySeminars(Number(authStore.user?.id) || 0)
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

function refreshLibrary(): void {
  if (!authStore.isAuthenticated) {
    seminars.value = []
    sheets.value = []
    return
  }
  void savedDiagramsStore.fetchDiagrams()
  void loadSeminars()
  void loadSheets()
}

function onLibraryVisibility(): void {
  if (document.visibilityState !== 'visible') {
    return
  }
  refreshLibrary()
}

onMounted(() => {
  refreshLibrary()
  window.addEventListener(MINDMATE_COLLAB_LIBRARY_CHANGED_EVENT, refreshLibrary)
  document.addEventListener('visibilitychange', onLibraryVisibility)
})

onUnmounted(() => {
  window.removeEventListener(MINDMATE_COLLAB_LIBRARY_CHANGED_EVENT, refreshLibrary)
  document.removeEventListener('visibilitychange', onLibraryVisibility)
  closeViewer()
})

watch(
  () => authStore.isAuthenticated,
  () => {
    refreshLibrary()
  }
)
</script>

<template>
  <div class="my-library">
    <header class="my-library-head">
      <h1><I18nText k="sidebar.recent.myLibrary" /></h1>
      <p><I18nText k="sidebar.recent.myLibraryLead" /></p>
    </header>

    <div
      class="my-library-filters"
      role="tablist"
    >
      <button
        v-for="value in filters"
        :key="value"
        type="button"
        role="tab"
        class="my-library-filter"
        :class="{ 'is-on': filter === value }"
        :aria-selected="filter === value"
        @click="selectFilter(value)"
      >
        {{ filterLabel(value) }}
      </button>
      <ElInput
        v-model="searchQuery"
        class="my-library-search"
        clearable
        :placeholder="t('sidebar.resource.searchPlaceholder')"
      >
        <template #prefix>
          <Search :size="16" />
        </template>
      </ElInput>
    </div>

    <div
      v-if="filter === 'diagram'"
      class="my-library-subfilters"
      role="tablist"
    >
      <button
        v-for="value in DIAGRAM_SHEET_KINDS"
        :key="value"
        type="button"
        role="tab"
        class="my-library-subfilter"
        :class="{ 'is-on': sheetKind === value }"
        :aria-selected="sheetKind === value"
        @click="sheetKind = value"
      >
        {{ sheetKindLabel(value) }}
      </button>
    </div>
    <div
      v-else-if="filter === 'seminar'"
      class="my-library-subfilters"
      role="tablist"
    >
      <button
        v-for="value in SEMINAR_LIBRARY_KINDS"
        :key="value"
        type="button"
        role="tab"
        class="my-library-subfilter"
        :class="{ 'is-on': seminarKind === value }"
        :aria-selected="seminarKind === value"
        @click="seminarKind = value"
      >
        {{ seminarKindLabel(value) }}
      </button>
    </div>

    <div class="my-library-body">
      <MyLibraryDiagramPane
        v-if="filter === 'diagram' && sheetKind !== 'learning_sheet'"
        :search-query="searchQuery"
      />
      <MyLibraryLearningSheetPane
        v-if="filter === 'diagram' && sheetKind !== 'canvas'"
        :search-query="searchQuery"
        :show-heading="sheetKind === 'all'"
      />
      <MyLibraryConversationPane
        v-if="filter === 'conversation'"
        :search-query="searchQuery"
      />
      <template v-if="filter === 'all'">
        <p
          v-if="isLoading && !hasAny"
          class="my-library-empty"
        >
          <I18nText k="common.loading" />
        </p>
        <p
          v-else-if="!hasAny"
          class="my-library-empty"
        >
          <I18nText k="sidebar.resource.empty" />
        </p>
        <p
          v-else-if="isSearching && !hasVisible"
          class="my-library-empty"
        >
          <I18nText k="sidebar.resource.searchEmpty" />
        </p>
        <div
          v-else
          class="my-library-grid my-library-grid--all"
        >
          <MyLibraryResourceCard
            v-for="item in mixedResources"
            :key="`${item.kind}:${item.id}`"
            :kind="item.kind"
            :title="itemTitle(item)"
            :meta="itemMeta(item)"
            :members="itemMembers(item)"
            :icon-class="cardIconClass(item)"
            :icon-label="cardIconLabel(item)"
            :can-manage="canManage(item)"
            :pinned="item.pinned"
            :sheet-actions="item.kind === 'learning_sheet'"
            :diagram-type="item.diagramType"
            :show-copy="canCopyDiagram(item)"
            @open="openItem(item)"
            @command="(command: string) => onCardCommand(item, command)"
          />
        </div>
      </template>
      <template v-else-if="filter === 'seminar'">
        <p
          v-if="isLoading && !hasAny"
          class="my-library-empty"
        >
          <I18nText k="common.loading" />
        </p>
        <p
          v-else-if="!hasAny"
          class="my-library-empty"
        >
          <I18nText k="sidebar.resource.empty" />
        </p>
        <p
          v-else-if="isSearching && !hasVisible"
          class="my-library-empty"
        >
          <I18nText k="sidebar.resource.searchEmpty" />
        </p>

        <section
          v-for="group in visibleGroups"
          v-else-if="!isSearching || hasVisible"
          :key="group.kind"
          class="my-library-section"
        >
          <h2>
            {{ kindLabel(group.kind) }}
            <span>{{ group.items.length }}</span>
          </h2>
          <p
            v-if="group.items.length === 0"
            class="my-library-section-empty"
          >
            <I18nText k="sidebar.resource.sectionEmpty" />
          </p>
          <div
            v-else
            class="my-library-grid"
          >
            <MyLibraryResourceCard
              v-for="item in group.items"
              :key="`${item.kind}:${item.id}`"
              :kind="item.kind"
              :title="itemTitle(item)"
              :meta="itemMeta(item)"
              :members="itemMembers(item)"
              :icon-class="cardIconClass(item)"
              :icon-label="cardIconLabel(item)"
              :can-manage="canManage(item)"
              :pinned="item.pinned"
              @open="openItem(item)"
              @command="(command: string) => onCardCommand(item, command)"
            />
          </div>
        </section>
      </template>
    </div>
    <LibraryLearningSheetViewer
      v-if="viewerBlob"
      :title="viewerTitle"
      :format="viewerFormat"
      :blob="viewerBlob"
      @close="closeViewer"
      @failed="onViewerFailed"
    />
  </div>
</template>

<style scoped>
.my-library {
  display: flex;
  flex: 1 1 0;
  flex-direction: column;
  min-height: 0;
  overflow: hidden;
  background: #fff;
  padding: 28px 32px 0;
}

.my-library-body {
  flex: 1 1 0;
  min-height: 0;
  overflow-x: hidden;
  overflow-y: auto;
  scrollbar-gutter: stable;
  padding-right: 12px;
  padding-bottom: 48px;
}

.my-library-head h1 {
  margin: 0;
  color: #111827;
  font-size: 28px;
  font-weight: 600;
  line-height: 1.3;
}

.my-library-head p {
  margin: 8px 0 0;
  color: #6b7280;
  font-size: 14px;
  font-weight: 400;
  line-height: 1.5;
}

.my-library-filters {
  display: flex;
  align-items: center;
  gap: 28px;
  margin-top: 22px;
  padding-bottom: 8px;
  border-bottom: 1px solid #f3f4f6;
}

.my-library-search {
  width: min(280px, 42%);
  margin-left: auto;
  flex-shrink: 0;
}

.my-library-filter {
  position: relative;
  border: 0;
  background: transparent;
  color: #111827;
  font-size: 18px;
  font-weight: 500;
  line-height: 1.2;
  padding: 4px 0 8px;
  cursor: pointer;
}

.my-library-filter:hover {
  color: #2563eb;
}

.my-library-filter.is-on,
.my-library-filter.is-on:hover {
  color: #3b82f6;
}

.my-library-filter.is-on::after {
  content: '';
  position: absolute;
  right: 0;
  bottom: -1px;
  left: 0;
  height: 2px;
  background: #3b82f6;
  border-radius: 999px;
}

.my-library-subfilters {
  display: flex;
  align-items: center;
  gap: 16px;
  margin-top: 12px;
}

.my-library-subfilter {
  border: 0;
  background: transparent;
  color: #6b7280;
  font-size: 16px;
  font-weight: 500;
  line-height: 1.2;
  padding: 2px 0;
  cursor: pointer;
}

.my-library-subfilter:hover,
.my-library-subfilter.is-on {
  color: #2563eb;
}

.my-library-empty,
.my-library-section-empty {
  margin: 18px 0 0;
  color: #a8a29e;
  font-size: 13px;
}

.my-library-section {
  margin-top: 28px;
}

.my-library-section h2 {
  display: flex;
  align-items: baseline;
  gap: 8px;
  margin: 0 0 12px;
  color: #111827;
  font-size: 15px;
  font-weight: 600;
}

.my-library-section h2 span {
  color: #9ca3af;
  font-size: 12px;
  font-weight: 500;
}

.my-library-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(280px, 1fr));
  gap: 14px;
}

.my-library-grid--all {
  margin-top: 20px;
}
</style>
