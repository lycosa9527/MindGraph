/**
 * Load and filter the mixed My library catalog.
 * All mixes every resource by time; seminar tabs keep live and ended rooms apart.
 */
import { computed, onMounted, onUnmounted, ref, watch } from 'vue'

import { useLanguage } from '@/composables'
import { useConversations, usePinnedConversations } from '@/composables/queries'
import { useMindmateFolders } from '@/composables/queries/useMindmateFolderQueries'
import {
  type SeminarLibraryKind,
  matchesSeminarKind,
  seminarIconClass,
  seminarIsCrossSchool,
  seminarMemberNames,
  seminarModeLabelKey,
} from '@/composables/sidebar/librarySeminarPresentation'
import { type LibrarySeminarRow, fetchLibrarySeminars } from '@/composables/sidebar/librarySeminars'
import {
  type DiagramSheetKind,
  type LibraryResource,
  RESOURCE_FILTERS,
  type ResourceFilter,
  type ResourceKind,
  groupResources,
  matchesSearchQuery,
  sortResourcesByTime,
} from '@/composables/sidebar/myResourceLibrary'
import { useAuthStore } from '@/stores'
import { useSavedDiagramsStore } from '@/stores/savedDiagrams'
import { type LibraryLearningSheet, listLibraryLearningSheets } from '@/utils/libraryLearningSheets'
import { MINDMATE_COLLAB_LIBRARY_CHANGED_EVENT } from '@/utils/mindmateSeminarLibrarySave'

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

export function useMyResourceLibraryCatalog() {
  const { t, currentLanguage } = useLanguage()
  const authStore = useAuthStore()
  const savedDiagramsStore = useSavedDiagramsStore()
  const { data: conversationsData, isLoading: conversationsLoading } = useConversations()
  const { data: pinnedData } = usePinnedConversations()
  const { data: conversationFolders } = useMindmateFolders()

  const filter = ref<ResourceFilter>('all')
  const sheetKind = ref<DiagramSheetKind>('all')
  const seminarKind = ref<SeminarLibraryKind>('all')
  const searchQuery = ref('')
  const seminars = ref<LibrarySeminarRow[]>([])
  const seminarsLoading = ref(false)
  const sheets = ref<LibraryLearningSheet[]>([])
  const sheetsLoading = ref(false)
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

  function folderNameOf(item: LibraryResource): string {
    if (item.kind === 'diagram') {
      const diagram = savedDiagramsStore.diagrams.find((row) => String(row.id) === item.id)
      const folder = savedDiagramsStore.folders.find((row) => row.id === diagram?.folder_id)
      return folder?.name ?? ''
    }
    if (item.kind === 'conversation') {
      const assignment = conversationFolders.value?.assignments.find(
        (row) => row.conversation_id === item.id
      )
      const folder = conversationFolders.value?.folders.find(
        (row) => row.id === assignment?.folder_id
      )
      return folder?.name ?? ''
    }
    return ''
  }

  function itemTitle(item: LibraryResource): string {
    const title = item.title.trim()
    return title || t('sidebar.history.untitled')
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

  function sheetOf(item: LibraryResource): LibraryLearningSheet | undefined {
    if (item.kind !== 'learning_sheet') {
      return undefined
    }
    return sheets.value.find((sheet) => sheet.id === item.id)
  }

  function resourceHaystack(item: LibraryResource): string {
    const seminar = seminarOf(item)
    const sheet = sheetOf(item)
    return [
      itemTitle(item),
      kindLabel(item.kind),
      diagramTypeLabel(item),
      folderNameOf(item),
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
  })

  watch(
    () => authStore.isAuthenticated,
    () => {
      refreshLibrary()
    }
  )

  return {
    t,
    conversationsData,
    seminars,
    sheets,
    filter,
    sheetKind,
    seminarKind,
    searchQuery,
    filters,
    mixedResources,
    visibleGroups,
    isLoading,
    hasAny,
    isSearching,
    hasVisible,
    kindLabel,
    filterLabel,
    sheetKindLabel,
    seminarKindLabel,
    selectFilter,
    itemTitle,
    itemMeta,
    itemMembers,
    cardIconClass,
    cardIconLabel,
    canCopyDiagram,
    canManage,
    sheetOf,
  }
}
