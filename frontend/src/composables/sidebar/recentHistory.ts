/**
 * Flat recent-work list under the sidebar modules.
 * Canvases, conversations, saved seminars and teaching tasks share one
 * timeline and can be narrowed by product or diagram type.
 * Folder membership from My library does not hide or group these records.
 */
import { isTeachingWorkspacePath } from '@/interactivePages/workspaceRoute'

export type RecentCategory = 'all' | 'mindgraph' | 'mindmate' | 'workspace'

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

export interface RecentTaskRecord {
  kind: 'task'
  id: string
  title: string
  updatedAt: number
  pinned: boolean
  version: number
}

export type RecentHistoryRecord =
  RecentDiagramRecord | RecentConversationRecord | RecentSeminarRecord | RecentTaskRecord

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

/** Opening a module pins the recent list to that product. */
export function recentCategoryForModulePath(path: string): RecentCategory | null {
  if (path.startsWith('/mindmate')) {
    return 'mindmate'
  }
  if (path.startsWith('/mindgraph') || path.startsWith('/canvas')) {
    return 'mindgraph'
  }
  if (isTeachingWorkspacePath(path)) {
    return 'workspace'
  }
  return null
}

export function recentHistoryFilter(
  category: RecentCategory,
  diagramType: string,
  command: string
) {
  if (command.startsWith('cat:')) {
    const next = command.slice(4)
    if (next === 'mindmate' || next === 'workspace') {
      category = next
      diagramType = ''
    } else if (next === 'all' || next === 'mindgraph') {
      category = next
    }
  } else if (command.startsWith('type:')) {
    diagramType = command === 'type:all' ? '' : command.slice(5)
    if (diagramType && (category === 'mindmate' || category === 'workspace')) category = 'mindgraph'
  }
  return { category, diagramType }
}

export function selectRecentHistory(
  items: RecentHistoryRecord[],
  category: RecentCategory,
  diagramType: string
): RecentHistoryRecord[] {
  const filtered = items.filter((item) => {
    if (category === 'mindmate' && item.kind !== 'conversation' && item.kind !== 'seminar') {
      return false
    }
    if (category === 'mindgraph' && item.kind !== 'diagram') {
      return false
    }
    if (category === 'workspace' && item.kind !== 'task') {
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
