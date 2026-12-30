/**
 * Remember the My library tab, search, and open folder so returning from a work
 * lands on the same library view.
 */
import {
  SEMINAR_LIBRARY_KINDS,
  type SeminarLibraryKind,
} from '@/composables/sidebar/librarySeminarPresentation'
import {
  CONVERSATION_LIBRARY_KINDS,
  type ConversationLibraryKind,
  DIAGRAM_SHEET_KINDS,
  type DiagramSheetKind,
  RESOURCE_FILTERS,
  type ResourceFilter,
} from '@/composables/sidebar/myResourceLibrary'

export const MY_LIBRARY_VIEW_STATE_KEY = 'mindgraph_my_library_view'

export interface MyLibraryViewState {
  filter: ResourceFilter
  sheetKind: DiagramSheetKind
  seminarKind: SeminarLibraryKind
  conversationKind: ConversationLibraryKind
  searchQuery: string
  diagramFolderId: string | null
  conversationFolderId: string | null
}

const DEFAULT_VIEW_STATE: MyLibraryViewState = {
  filter: 'all',
  sheetKind: 'all',
  seminarKind: 'all',
  conversationKind: 'all',
  searchQuery: '',
  diagramFolderId: null,
  conversationFolderId: null,
}

function isResourceFilter(value: unknown): value is ResourceFilter {
  return typeof value === 'string' && (RESOURCE_FILTERS as readonly string[]).includes(value)
}

function isDiagramSheetKind(value: unknown): value is DiagramSheetKind {
  return typeof value === 'string' && (DIAGRAM_SHEET_KINDS as readonly string[]).includes(value)
}

function isSeminarLibraryKind(value: unknown): value is SeminarLibraryKind {
  return typeof value === 'string' && (SEMINAR_LIBRARY_KINDS as readonly string[]).includes(value)
}

function isConversationLibraryKind(value: unknown): value is ConversationLibraryKind {
  return (
    typeof value === 'string' && (CONVERSATION_LIBRARY_KINDS as readonly string[]).includes(value)
  )
}

function folderId(value: unknown): string | null {
  return typeof value === 'string' && value.trim() ? value.trim() : null
}

export function readMyLibraryViewState(): MyLibraryViewState {
  if (typeof sessionStorage === 'undefined') {
    return { ...DEFAULT_VIEW_STATE }
  }
  try {
    const raw = sessionStorage.getItem(MY_LIBRARY_VIEW_STATE_KEY)
    if (!raw) {
      return { ...DEFAULT_VIEW_STATE }
    }
    const parsed = JSON.parse(raw) as Partial<MyLibraryViewState>
    return {
      filter: isResourceFilter(parsed.filter) ? parsed.filter : DEFAULT_VIEW_STATE.filter,
      sheetKind: isDiagramSheetKind(parsed.sheetKind)
        ? parsed.sheetKind
        : DEFAULT_VIEW_STATE.sheetKind,
      seminarKind: isSeminarLibraryKind(parsed.seminarKind)
        ? parsed.seminarKind
        : DEFAULT_VIEW_STATE.seminarKind,
      conversationKind: isConversationLibraryKind(parsed.conversationKind)
        ? parsed.conversationKind
        : DEFAULT_VIEW_STATE.conversationKind,
      searchQuery: typeof parsed.searchQuery === 'string' ? parsed.searchQuery : '',
      diagramFolderId: folderId(parsed.diagramFolderId),
      conversationFolderId: folderId(parsed.conversationFolderId),
    }
  } catch {
    return { ...DEFAULT_VIEW_STATE }
  }
}

export function patchMyLibraryViewState(patch: Partial<MyLibraryViewState>): void {
  if (typeof sessionStorage === 'undefined') {
    return
  }
  const next = { ...readMyLibraryViewState(), ...patch }
  sessionStorage.setItem(MY_LIBRARY_VIEW_STATE_KEY, JSON.stringify(next))
}
