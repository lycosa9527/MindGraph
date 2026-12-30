/**
 * Load and filter the mixed My library catalog.
 * All mixes every resource by time; seminar tabs keep live and ended rooms apart.
 */
import { computed, onMounted, onUnmounted, ref, watch } from 'vue'

import { useQueryClient } from '@tanstack/vue-query'

import { useLanguage } from '@/composables'
import { useConversations, usePinnedConversations } from '@/composables/queries'
import { difyKeys } from '@/composables/queries/difyKeys'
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
  patchMyLibraryViewState,
  readMyLibraryViewState,
} from '@/composables/sidebar/myLibraryViewState'
import {
  type ConversationLibraryKind,
  type DiagramSheetKind,
  type LibraryResource,
  RESOURCE_FILTERS,
  RESOURCE_FILTERS_WITHOUT_COURSES,
  type ResourceFilter,
  type ResourceKind,
  groupResources,
  matchesSearchQuery,
  sortResourcesByTime,
} from '@/composables/sidebar/myResourceLibrary'
import { useLibraryConversationMembership } from '@/composables/sidebar/useLibraryConversationMembership'
import { useLibraryConversationPreview } from '@/composables/sidebar/useLibraryConversationPreview'
import { useLibraryCourseResources } from '@/composables/sidebar/useLibraryCourseResources'
import { useLibraryTeachingDesigns } from '@/composables/sidebar/useLibraryTeachingDesigns'
import { useAuthStore } from '@/stores'
import { useSavedDiagramsStore } from '@/stores/savedDiagrams'
import { learningSheetLibraryMeta } from '@/utils/learningSheetLibraryMeta'
import {
  type LibraryConversationClip,
  MINDMATE_LIBRARY_CLIPS_CHANGED_EVENT,
  listLibraryConversationClips,
} from '@/utils/libraryConversationClips'
import { type LibraryCourseResource } from '@/utils/libraryCourseResources'
import { type LibraryLearningSheet, listLibraryLearningSheets } from '@/utils/libraryLearningSheets'
import { diagramInMyLibrary, seminarInMyLibrary } from '@/utils/libraryMembership'
import { type LibraryTeachingDesign } from '@/utils/libraryTeachingDesigns'
import { clearLibraryWorkReturn } from '@/utils/libraryWorkReturn'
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
  const queryClient = useQueryClient()
  const savedDiagramsStore = useSavedDiagramsStore()
  const {
    data: fullConversations,
    isLoading: conversationsLoading,
    isError: conversationsLoadFailed,
  } = useConversations()
  const {
    preview: previewConversations,
    ensurePreview,
    clearPreview,
  } = useLibraryConversationPreview()
  const conversationsData = computed(() => fullConversations.value ?? previewConversations.value)
  const { data: pinnedData } = usePinnedConversations()
  const { data: conversationFolders, isError: conversationFoldersLoadFailed } = useMindmateFolders()
  const { conversationKeptInLibrary } = useLibraryConversationMembership()

  const storedView = readMyLibraryViewState()
  const filter = ref<ResourceFilter>(storedView.filter)
  const sheetKind = ref<DiagramSheetKind>(storedView.sheetKind)
  const seminarKind = ref<SeminarLibraryKind>(storedView.seminarKind)
  const conversationKind = ref<ConversationLibraryKind>(storedView.conversationKind)
  const searchQuery = ref(storedView.searchQuery)
  const seminars = ref<LibrarySeminarRow[]>([])
  const seminarsLoading = ref(false)
  const seminarsLoadFailed = ref(false)
  const sheets = ref<LibraryLearningSheet[]>([])
  const sheetsLoading = ref(false)
  const sheetsLoadFailed = ref(false)
  const clips = ref<LibraryConversationClip[]>([])
  const clipsLoading = ref(false)
  const clipsLoadFailed = ref(false)
  const {
    courses,
    coursesLoading,
    coursesLoadFailed,
    courseFeatureOn,
    courseOfId,
    removeCourse,
    upsertCourse,
    loadCourses,
  } = useLibraryCourseResources()
  const {
    designs,
    designsLoading,
    designsLoadFailed,
    designOfId,
    removeDesign,
    upsertDesign,
    loadDesigns,
  } = useLibraryTeachingDesigns()
  const filters = computed((): ResourceFilter[] =>
    courseFeatureOn.value ? [...RESOURCE_FILTERS] : [...RESOURCE_FILTERS_WITHOUT_COURSES]
  )

  function kindLabel(kind: ResourceKind): string {
    if (kind === 'learning_sheet') {
      return t('sidebar.resource.learningSheetKind')
    }
    if (kind === 'conversation_clip') {
      return t('sidebar.resource.conversationClip')
    }
    if (kind === 'course_resource') {
      return t('sidebar.resource.courseResource')
    }
    if (kind === 'teaching_design') {
      return t('sidebar.resource.teachingDesign')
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

  function conversationKindLabel(value: ConversationLibraryKind): string {
    if (value === 'all') {
      return t('sidebar.resource.all')
    }
    return value === 'conversation_clip'
      ? t('sidebar.resource.conversationClip')
      : t('sidebar.resource.conversation')
  }

  function selectFilter(value: ResourceFilter): void {
    filter.value = value
    if (value === 'diagram') {
      sheetKind.value = 'all'
    }
    if (value === 'seminar') {
      seminarKind.value = 'all'
    }
    if (value === 'conversation') {
      conversationKind.value = 'all'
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
    const diagrams: LibraryResource[] = savedDiagramsStore.diagrams
      .filter((diagram) => diagramInMyLibrary(diagram))
      .map((diagram) => ({
        kind: 'diagram',
        id: String(diagram.id),
        title: diagram.title,
        updatedAt: Date.parse(diagram.updated_at) || 0,
        pinned: Boolean(diagram.is_pinned),
        diagramType: diagram.diagram_type,
      }))
    const pinnedIds = pinnedData.value?.ids
    const chats: LibraryResource[] = (conversationsData.value ?? [])
      .filter((conversation) => conversationKeptInLibrary(conversation.id))
      .map((conversation) => ({
        kind: 'conversation',
        id: conversation.id,
        title: conversation.name,
        updatedAt: conversation.updated_at * 1000,
        pinned:
          Boolean(conversation.is_pinned) ||
          (pinnedIds instanceof Set && pinnedIds.has(conversation.id)),
        diagramType: '',
      }))
    const rooms: LibraryResource[] = seminars.value
      .filter((seminar) => seminarInMyLibrary(seminar))
      .map((seminar) => ({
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
    const clipRows: LibraryResource[] = clips.value.map((clip) => ({
      kind: 'conversation_clip',
      id: clip.id,
      title: clip.title,
      updatedAt: Date.parse(clip.updated_at) || Date.parse(clip.created_at) || 0,
      pinned: false,
      diagramType: '',
    }))
    const courseRows: LibraryResource[] = courseFeatureOn.value
      ? courses.value.map((course) => ({
          kind: 'course_resource',
          id: course.id,
          title: course.title,
          updatedAt: Date.parse(course.updated_at) || Date.parse(course.created_at) || 0,
          pinned: false,
          diagramType: '',
        }))
      : []
    const designRows: LibraryResource[] = designs.value.map((design) => ({
      kind: 'teaching_design',
      id: design.id,
      title: design.title,
      updatedAt: Date.parse(design.updated_at) || Date.parse(design.created_at) || 0,
      pinned: false,
      diagramType: '',
    }))
    return diagrams.concat(chats, clipRows, rooms, sheetRows, courseRows, designRows)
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

  function itemType(item: LibraryResource): string {
    const seminar = seminarOf(item)
    if (seminar) {
      return seminarTypeLabel(seminar)
    }
    return diagramTypeLabel(item) || kindLabel(item.kind)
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

  function clipOf(item: LibraryResource): LibraryConversationClip | undefined {
    if (item.kind !== 'conversation_clip') {
      return undefined
    }
    return clips.value.find((clip) => clip.id === item.id)
  }

  function courseOf(item: LibraryResource): LibraryCourseResource | undefined {
    if (item.kind !== 'course_resource') {
      return undefined
    }
    return courseOfId(item.id)
  }

  function designOf(item: LibraryResource): LibraryTeachingDesign | undefined {
    if (item.kind !== 'teaching_design') {
      return undefined
    }
    return designOfId(item.id)
  }

  function removeSheet(sheetId: string): void {
    sheets.value = sheets.value.filter((sheet) => sheet.id !== sheetId)
  }

  function resourceHaystack(item: LibraryResource): string {
    const seminar = seminarOf(item)
    const sheet = sheetOf(item)
    const course = courseOf(item)
    const design = designOf(item)
    return [
      itemTitle(item),
      kindLabel(item.kind),
      diagramTypeLabel(item),
      folderNameOf(item),
      seminar ? seminarTypeLabel(seminar) : '',
      seminarMemberNames(seminar, currentLanguage.value),
      sheet?.filename ?? '',
      course?.filename ?? '',
      design?.filename ?? '',
    ].join(' ')
  }

  const catalogComplete = computed(
    () =>
      !savedDiagramsStore.isLoading &&
      !conversationsLoading.value &&
      !seminarsLoading.value &&
      !sheetsLoading.value &&
      !clipsLoading.value &&
      !coursesLoading.value &&
      !designsLoading.value
  )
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
      (savedDiagramsStore.isLoading && savedDiagramsStore.diagrams.length === 0) ||
      (conversationsLoading.value && (conversationsData.value?.length ?? 0) === 0) ||
      seminarsLoading.value ||
      sheetsLoading.value ||
      clipsLoading.value ||
      coursesLoading.value ||
      designsLoading.value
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
    const time = formatStamp(item.updatedAt)
    if (item.kind === 'learning_sheet') {
      const sheet = sheetOf(item)
      return learningSheetLibraryMeta(kindLabel(item.kind), sheet?.file_format ?? 'pdf', time)
    }
    if (item.kind === 'course_resource' || item.kind === 'teaching_design') {
      const source = kindLabel(item.kind)
      return time ? `${source} | ${time}` : source
    }
    const source = seminar
      ? seminarTypeLabel(seminar)
      : diagramTypeLabel(item) || kindLabel(item.kind)
    return time ? `${source} | ${time}` : source
  }

  function itemMembers(item: LibraryResource): string {
    return seminarMemberNames(seminarOf(item), currentLanguage.value)
  }

  function cardIconClass(item: LibraryResource): string {
    if (item.kind === 'seminar') {
      return seminarIconClass(seminarOf(item))
    }
    if (item.kind === 'conversation_clip') {
      return 'is-conversation'
    }
    return `is-${item.kind}`
  }

  function cardIconLabel(item: LibraryResource): string {
    if (item.kind !== 'seminar') {
      return ''
    }
    return t(seminarModeLabelKey(seminarOf(item)))
  }

  function diagramOf(item: LibraryResource) {
    if (item.kind !== 'diagram') {
      return undefined
    }
    return savedDiagramsStore.diagrams.find((row) => String(row.id) === item.id)
  }

  function diagramMenuList(item: LibraryResource) {
    const diagram = diagramOf(item)
    return diagram ? [diagram] : []
  }

  function conversationFiled(item: LibraryResource): boolean {
    if (item.kind !== 'conversation') {
      return false
    }
    return Boolean(
      conversationFolders.value?.assignments.some((row) => row.conversation_id === item.id)
    )
  }

  function canCopyDiagram(item: LibraryResource): boolean {
    if (item.kind !== 'diagram') {
      return false
    }
    return diagramOf(item)?.share_role !== 'recipient'
  }

  function canManage(item: LibraryResource): boolean {
    if (
      item.kind === 'learning_sheet' ||
      item.kind === 'conversation_clip' ||
      item.kind === 'course_resource' ||
      item.kind === 'teaching_design'
    ) {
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

  async function loadClips(): Promise<void> {
    if (!authStore.isAuthenticated) {
      clips.value = []
      clipsLoadFailed.value = false
      return
    }
    const keepVisible = clips.value.length > 0
    if (!keepVisible) {
      clipsLoading.value = true
    }
    clipsLoadFailed.value = false
    try {
      clips.value = await listLibraryConversationClips()
    } catch {
      if (!keepVisible) {
        clips.value = []
      }
      clipsLoadFailed.value = true
    } finally {
      clipsLoading.value = false
    }
  }

  async function loadSheets(): Promise<void> {
    if (!authStore.isAuthenticated) {
      sheets.value = []
      sheetsLoadFailed.value = false
      return
    }
    const keepVisible = sheets.value.length > 0
    if (!keepVisible) {
      sheetsLoading.value = true
    }
    sheetsLoadFailed.value = false
    try {
      sheets.value = await listLibraryLearningSheets()
    } catch {
      if (!keepVisible) {
        sheets.value = []
      }
      sheetsLoadFailed.value = true
    } finally {
      sheetsLoading.value = false
    }
  }

  async function loadSeminars(): Promise<void> {
    if (!authStore.isAuthenticated) {
      seminars.value = []
      seminarsLoadFailed.value = false
      return
    }
    seminarsLoading.value = true
    seminarsLoadFailed.value = false
    try {
      for (let attempt = 0; attempt < 3; attempt += 1) {
        try {
          seminars.value = await fetchLibrarySeminars()
          return
        } catch {
          if (attempt === 2) {
            seminarsLoadFailed.value = true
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
      clips.value = []
      courses.value = []
      designs.value = []
      seminarsLoadFailed.value = false
      sheetsLoadFailed.value = false
      clipsLoadFailed.value = false
      coursesLoadFailed.value = false
      designsLoadFailed.value = false
      clearPreview()
      return
    }
    if (!fullConversations.value) {
      void ensurePreview()
    }
    void savedDiagramsStore.fetchDiagrams()
    void loadSeminars()
    void loadSheets()
    void loadClips()
    void loadCourses()
    void loadDesigns()
    void queryClient.invalidateQueries({ queryKey: difyKeys.conversations() })
    void queryClient.invalidateQueries({ queryKey: difyKeys.pinned() })
    void queryClient.invalidateQueries({ queryKey: difyKeys.mindmateFolders() })
  }

  function onLibraryVisibility(): void {
    if (document.visibilityState !== 'visible') {
      return
    }
    refreshLibrary()
  }

  onMounted(() => {
    clearLibraryWorkReturn()
    refreshLibrary()
    window.addEventListener(MINDMATE_COLLAB_LIBRARY_CHANGED_EVENT, refreshLibrary)
    window.addEventListener(MINDMATE_LIBRARY_CLIPS_CHANGED_EVENT, refreshLibrary)
    document.addEventListener('visibilitychange', onLibraryVisibility)
  })

  onUnmounted(() => {
    window.removeEventListener(MINDMATE_COLLAB_LIBRARY_CHANGED_EVENT, refreshLibrary)
    window.removeEventListener(MINDMATE_LIBRARY_CLIPS_CHANGED_EVENT, refreshLibrary)
    document.removeEventListener('visibilitychange', onLibraryVisibility)
  })

  watch(
    () => authStore.isAuthenticated,
    () => {
      refreshLibrary()
    }
  )

  watch(courseFeatureOn, (enabled) => {
    if (!enabled && filter.value === 'course_resource') {
      filter.value = 'all'
    }
    void loadCourses()
  })

  watch([filter, sheetKind, seminarKind, conversationKind, searchQuery], () => {
    patchMyLibraryViewState({
      filter: filter.value,
      sheetKind: sheetKind.value,
      seminarKind: seminarKind.value,
      conversationKind: conversationKind.value,
      searchQuery: searchQuery.value,
    })
  })

  return {
    t,
    conversationsData,
    conversationsLoadFailed,
    conversationFolders,
    conversationFoldersLoadFailed,
    seminars,
    seminarsLoading,
    seminarsLoadFailed,
    diagramsLoadFailed: computed(() => Boolean(savedDiagramsStore.error)),
    diagramFoldersLoadFailed: computed(() => savedDiagramsStore.foldersLoadFailed),
    sheets,
    sheetsLoading,
    sheetsLoadFailed,
    clips,
    clipsLoading,
    clipsLoadFailed,
    courses,
    coursesLoading,
    coursesLoadFailed,
    courseFeatureOn,
    designs,
    designsLoading,
    designsLoadFailed,
    filter,
    sheetKind,
    seminarKind,
    conversationKind,
    searchQuery,
    filters,
    mixedResources,
    visibleGroups,
    isLoading,
    catalogComplete,
    hasAny,
    isSearching,
    hasVisible,
    kindLabel,
    filterLabel,
    sheetKindLabel,
    seminarKindLabel,
    conversationKindLabel,
    selectFilter,
    itemTitle,
    itemType,
    itemMeta,
    itemMembers,
    cardIconClass,
    cardIconLabel,
    canCopyDiagram,
    canManage,
    sheetOf,
    clipOf,
    courseOf,
    designOf,
    removeCourse,
    upsertCourse,
    removeDesign,
    upsertDesign,
    diagramMenuList,
    conversationFiled,
    removeSheet,
    removeClip: (clipId: string) => {
      clips.value = clips.value.filter((clip) => clip.id !== clipId)
    },
    reloadClips: loadClips,
  }
}
