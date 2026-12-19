/**
 * Bind My library catalog state to card actions for the page shell.
 */
import { onUnmounted } from 'vue'

import { SEMINAR_LIBRARY_KINDS } from '@/composables/sidebar/librarySeminarPresentation'
import { DIAGRAM_SHEET_KINDS } from '@/composables/sidebar/myResourceLibrary'
import { useMyResourceLibraryActions } from '@/composables/sidebar/useMyResourceLibraryActions'
import { useMyResourceLibraryCatalog } from '@/composables/sidebar/useMyResourceLibraryCatalog'

export function useMyResourceLibraryPage() {
  const catalog = useMyResourceLibraryCatalog()
  const actions = useMyResourceLibraryActions({
    conversationsData: catalog.conversationsData,
    seminars: catalog.seminars,
    sheets: catalog.sheets,
    itemTitle: catalog.itemTitle,
    sheetOf: catalog.sheetOf,
    canCopyDiagram: catalog.canCopyDiagram,
  })

  onUnmounted(() => {
    actions.closeViewer()
  })

  return {
    t: catalog.t,
    DIAGRAM_SHEET_KINDS,
    SEMINAR_LIBRARY_KINDS,
    filters: catalog.filters,
    filter: catalog.filter,
    sheetKind: catalog.sheetKind,
    seminarKind: catalog.seminarKind,
    searchQuery: catalog.searchQuery,
    mixedResources: catalog.mixedResources,
    visibleGroups: catalog.visibleGroups,
    isLoading: catalog.isLoading,
    hasAny: catalog.hasAny,
    isSearching: catalog.isSearching,
    hasVisible: catalog.hasVisible,
    kindLabel: catalog.kindLabel,
    filterLabel: catalog.filterLabel,
    sheetKindLabel: catalog.sheetKindLabel,
    seminarKindLabel: catalog.seminarKindLabel,
    selectFilter: catalog.selectFilter,
    itemTitle: catalog.itemTitle,
    itemMeta: catalog.itemMeta,
    itemMembers: catalog.itemMembers,
    cardIconClass: catalog.cardIconClass,
    cardIconLabel: catalog.cardIconLabel,
    canManage: catalog.canManage,
    canCopyDiagram: catalog.canCopyDiagram,
    viewerTitle: actions.viewerTitle,
    viewerFormat: actions.viewerFormat,
    viewerBlob: actions.viewerBlob,
    onCardCommand: actions.onCardCommand,
    openItem: actions.openItem,
    closeViewer: actions.closeViewer,
    onViewerFailed: actions.onViewerFailed,
  }
}
