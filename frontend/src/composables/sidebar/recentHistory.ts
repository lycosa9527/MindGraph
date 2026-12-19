/**
 * Flat recent-work list under the sidebar modules.
 * MindGraph canvases, MindMate conversations, and saved seminars share one
 * timeline and can be narrowed by product or diagram type.
 * Folder membership from My library does not hide or group these records.
 * Opening MindMate or MindGraph pins the list to that module.
 */

export type RecentCategory = 'all' | 'mindgraph' | 'mindmate'

export interface RecentDiagramRecord {
  kind: 'diagram'
  id: string
  title: string
  updatedAt: number
  pinned: boolean
  diagramType: string
}

export interface RecentConversationRecord {
  kind: 'conversation'
  id: string
  title: string
  updatedAt: number
  pinned: boolean
}

export interface RecentSeminarRecord {
  kind: 'seminar'
  id: string
  title: string
  updatedAt: number
  pinned: boolean
}

export type RecentHistoryRecord =
  RecentDiagramRecord | RecentConversationRecord | RecentSeminarRecord

const MIND_MAP_TYPES = new Set(['mindmap', 'mind_map'])

export const RECENT_DIAGRAM_FILTER_TYPES = [
  'circle_map',
  'bubble_map',
  'double_bubble_map',
  'tree_map',
  'brace_map',
  'flow_map',
  'multi_flow_map',
  'bridge_map',
  'mindmap',
  'concept_map',
] as const

export function diagramTypeMatches(diagramType: string, filterType: string): boolean {
  if (!filterType) {
    return true
  }
  if (filterType === 'mindmap' || filterType === 'mind_map') {
    return MIND_MAP_TYPES.has(diagramType)
  }
  return diagramType === filterType
}

/** MindMate and MindGraph pages pin the recent list to that module. */
export function recentCategoryForModulePath(path: string): RecentCategory | null {
  if (path.startsWith('/mindmate')) {
    return 'mindmate'
  }
  if (path.startsWith('/mindgraph') || path.startsWith('/canvas')) {
    return 'mindgraph'
  }
  return null
}

export function selectRecentHistory(
  items: RecentHistoryRecord[],
  category: RecentCategory,
  diagramType: string
): RecentHistoryRecord[] {
  const filtered = items.filter((item) => {
    if (category === 'mindmate' && item.kind === 'diagram') {
      return false
    }
    if (category === 'mindgraph' && item.kind !== 'diagram') {
      return false
    }
    if (item.kind !== 'diagram') {
      return !diagramType
    }
    return diagramTypeMatches(item.diagramType, diagramType)
  })
  return filtered.sort((a, b) => {
    if (a.pinned !== b.pinned) {
      return a.pinned ? -1 : 1
    }
    return b.updatedAt - a.updatedAt
  })
}
