/**
 * Bind My library catalog state to card actions for the page shell.
 */
import { computed, onUnmounted } from 'vue'

import { SEMINAR_LIBRARY_KINDS } from '@/composables/sidebar/librarySeminarPresentation'
import {
  CONVERSATION_LIBRARY_KINDS,
  DIAGRAM_SHEET_KINDS,
} from '@/composables/sidebar/myResourceLibrary'
import { useMyResourceLibraryActions } from '@/composables/sidebar/useMyResourceLibraryActions'
import { useMyResourceLibraryCatalog } from '@/composables/sidebar/useMyResourceLibraryCatalog'
import { useSavedDiagramsStore } from '@/stores/savedDiagrams'

export function useMyResourceLibraryPage() {
  const catalog = useMyResourceLibraryCatalog()
  const savedDiagramsStore = useSavedDiagramsStore()
  const conversationFolderOptions = computed(() =>
    (catalog.conversationFolders.value?.folders ?? []).map((folder) => ({
      id: folder.id,
      name: folder.name,
    }))
  )
  const actions = useMyResourceLibraryActions({
    conversationsData: catalog.conversationsData,
    seminars: catalog.seminars,
    sheets: catalog.sheets,
    clips: catalog.clips,
    itemTitle: catalog.itemTitle,
    sheetOf: catalog.sheetOf,
    clipOf: catalog.clipOf,
    courseOf: catalog.courseOf,
    designOf: catalog.designOf,
    canCopyDiagram: catalog.canCopyDiagram,
    onCourseSaved: catalog.upsertCourse,
    onCourseDeleted: catalog.removeCourse,
    onDesignSaved: catalog.upsertDesign,
    onDesignDeleted: catalog.removeDesign,
  })

  onUnmounted(() => {
    actions.closeViewer()
  })

  return {
    t: catalog.t,
    DIAGRAM_SHEET_KINDS,
    SEMINAR_LIBRARY_KINDS,
    CONVERSATION_LIBRARY_KINDS,
    filters: catalog.filters,
    filter: catalog.filter,
    sheetKind: catalog.sheetKind,
    seminarKind: catalog.seminarKind,
    conversationKind: catalog.conversationKind,
    searchQuery: catalog.searchQuery,
    mixedResources: catalog.mixedResources,
    visibleGroups: catalog.visibleGroups,
    isLoading: catalog.isLoading,
    catalogComplete: catalog.catalogComplete,
    hasAny: catalog.hasAny,
    isSearching: catalog.isSearching,
    hasVisible: catalog.hasVisible,
    kindLabel: catalog.kindLabel,
    filterLabel: catalog.filterLabel,
    sheetKindLabel: catalog.sheetKindLabel,
    seminarKindLabel: catalog.seminarKindLabel,
    conversationKindLabel: catalog.conversationKindLabel,
    selectFilter: catalog.selectFilter,
    itemTitle: catalog.itemTitle,
    itemType: catalog.itemType,
    itemMeta: catalog.itemMeta,
    itemMembers: catalog.itemMembers,
    cardIconClass: catalog.cardIconClass,
    cardIconLabel: catalog.cardIconLabel,
    canManage: catalog.canManage,
    canCopyDiagram: catalog.canCopyDiagram,
    diagramMenuList: catalog.diagramMenuList,
    conversationFiled: catalog.conversationFiled,
    conversationFolderOptions,
    diagramFolders: computed(() => savedDiagramsStore.folders),
    sheets: catalog.sheets,
    sheetsLoading: catalog.sheetsLoading,
    sheetsLoadFailed: catalog.sheetsLoadFailed,
    clipsLoadFailed: catalog.clipsLoadFailed,
    courses: catalog.courses,
    coursesLoading: catalog.coursesLoading,
    coursesLoadFailed: catalog.coursesLoadFailed,
    courseFeatureOn: catalog.courseFeatureOn,
    designs: catalog.designs,
    designsLoading: catalog.designsLoading,
    designsLoadFailed: catalog.designsLoadFailed,
    removeDesign: catalog.removeDesign,
    upsertDesign: catalog.upsertDesign,
    upsertCourse: catalog.upsertCourse,
    removeCourse: catalog.removeCourse,
    seminarsLoading: catalog.seminarsLoading,
    seminarsLoadFailed: catalog.seminarsLoadFailed,
    diagramsLoadFailed: catalog.diagramsLoadFailed,
    conversationsLoadFailed: catalog.conversationsLoadFailed,
    conversationFoldersLoadFailed: catalog.conversationFoldersLoadFailed,
    diagramFoldersLoadFailed: catalog.diagramFoldersLoadFailed,
    removeSheet: catalog.removeSheet,
    viewerTitle: actions.viewerTitle,
    viewerFormat: actions.viewerFormat,
    viewerBlob: actions.viewerBlob,
    viewerDesign: actions.viewerDesign,
    exportingDesign: actions.exportingDesign,
    exportOpenDesign: actions.exportOpenDesign,
    clipViewer: actions.clipViewer,
    onCardCommand: actions.onCardCommand,
    openItem: actions.openItem,
    closeViewer: actions.closeViewer,
    onViewerFailed: actions.onViewerFailed,
    replaceCourseId: actions.replaceCourseId,
    replaceCourseFolderId: actions.replaceCourseFolderId,
    shareCourse: actions.shareCourse,
    shareOpen: actions.shareOpen,
  }
}
