/**
 * Personal resources shown on the right when My library is open.
 * Category tabs stay grouped; the All tab mixes every kind by time.
 */

export type ResourceKind =
  | 'conversation'
  | 'conversation_clip'
  | 'seminar'
  | 'diagram'
  | 'learning_sheet'
  | 'course_resource'
  | 'teaching_design'

export type ResourceFilter = ResourceKind | 'all'

export type DiagramSheetKind = 'all' | 'canvas' | 'learning_sheet'

export const DIAGRAM_SHEET_KINDS: readonly DiagramSheetKind[] = ['all', 'canvas', 'learning_sheet']

export type ConversationLibraryKind = 'all' | 'conversation' | 'conversation_clip'

export const CONVERSATION_LIBRARY_KINDS: readonly ConversationLibraryKind[] = [
  'all',
  'conversation',
  'conversation_clip',
]

export interface LibraryResource {
  kind: ResourceKind
  id: string
  title: string
  updatedAt: number
  pinned: boolean
  diagramType: string
}

export interface ResourceGroup {
  kind: ResourceKind
  items: LibraryResource[]
}

export const RESOURCE_KINDS: readonly ResourceKind[] = ['conversation', 'seminar', 'diagram']

/** Tabs on the library page. Teaching designs sit immediately after All. */
export const RESOURCE_FILTERS: readonly ResourceFilter[] = [
  'all',
  'teaching_design',
  'diagram',
  'course_resource',
  'conversation',
  'seminar',
]

/** Tabs shown when AI course resources are off. */
export const RESOURCE_FILTERS_WITHOUT_COURSES: readonly ResourceFilter[] = [
  'all',
  'teaching_design',
  'diagram',
  'conversation',
  'seminar',
]

function compactSearchText(value: string): string {
  return value.trim().toLowerCase().replace(/\s+/g, '')
}

function fuzzyIncludes(haystack: string, term: string): boolean {
  const hay = compactSearchText(haystack)
  const needle = compactSearchText(term)
  if (!needle) {
    return true
  }
  if (hay.includes(needle)) {
    return true
  }
  let index = 0
  for (const char of hay) {
    if (char === needle[index]) {
      index += 1
    }
    if (index >= needle.length) {
      return true
    }
  }
  return false
}

/** Match a resource name or keywords. Spaces split terms; each term is a partial or subsequence hit. */
export function matchesSearchQuery(haystack: string, query: string): boolean {
  const terms = query.trim().split(/\s+/).filter(Boolean)
  if (terms.length === 0) {
    return true
  }
  return terms.every((term) => fuzzyIncludes(haystack, term))
}

/** Pinned first, then newest. Ties keep a stable kind and id order. */
export function sortResourcesByTime(items: LibraryResource[]): LibraryResource[] {
  return [...items].sort((a, b) => {
    if (a.pinned !== b.pinned) {
      return a.pinned ? -1 : 1
    }
    if (a.updatedAt !== b.updatedAt) {
      return b.updatedAt - a.updatedAt
    }
    if (a.kind !== b.kind) {
      return a.kind.localeCompare(b.kind)
    }
    return a.id.localeCompare(b.id)
  })
}

export function groupResources(items: LibraryResource[], filter: ResourceFilter): ResourceGroup[] {
  const kinds = filter === 'all' ? RESOURCE_KINDS : [filter]
  return kinds.map((kind) => ({
    kind,
    items: items
      .filter((item) => item.kind === kind)
      .sort((a, b) => {
        if (a.pinned !== b.pinned) {
          return a.pinned ? -1 : 1
        }
        return b.updatedAt - a.updatedAt
      }),
  }))
}
