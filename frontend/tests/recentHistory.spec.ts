import { describe, expect, it } from 'vitest'

import {
  type RecentHistoryRecord,
  diagramTypeMatches,
  recentCategoryForModulePath,
  recentHistoryFilter,
  selectRecentHistory,
} from '@/composables/sidebar/recentHistory'

const items: RecentHistoryRecord[] = [
  {
    kind: 'diagram',
    id: 'd1',
    title: '圆圈',
    updatedAt: 300,
    pinned: false,
    diagramType: 'circle_map',
  },
  {
    kind: 'conversation',
    id: 'c1',
    title: '对话',
    updatedAt: 400,
    pinned: false,
  },
  {
    kind: 'seminar',
    id: 's1',
    title: '教研',
    updatedAt: 250,
    pinned: false,
  },
  {
    kind: 'diagram',
    id: 'd2',
    title: '导图',
    updatedAt: 100,
    pinned: true,
    diagramType: 'mind_map',
  },
  {
    kind: 'task',
    id: 't1',
    title: '课堂网页',
    updatedAt: 350,
    pinned: false,
    version: 2,
  },
]

describe('selectRecentHistory', () => {
  it('mixes all products with pinned items first', () => {
    expect(selectRecentHistory(items, 'all', '').map((item) => item.id)).toEqual([
      'd2',
      'c1',
      't1',
      'd1',
      's1',
    ])
  })

  it('keeps only MindGraph, MindMate, or AI workshop tasks', () => {
    expect(selectRecentHistory(items, 'mindgraph', '').map((item) => item.id)).toEqual(['d2', 'd1'])
    expect(selectRecentHistory(items, 'mindmate', '').map((item) => item.id)).toEqual(['c1', 's1'])
    expect(selectRecentHistory(items, 'workspace', '').map((item) => item.id)).toEqual(['t1'])
  })

  it('pins the recent list to the open module', () => {
    expect(recentCategoryForModulePath('/mindmate')).toBe('mindmate')
    expect(recentCategoryForModulePath('/mindmate/seminar')).toBe('mindmate')
    expect(recentCategoryForModulePath('/mindgraph')).toBe('mindgraph')
    expect(recentCategoryForModulePath('/canvas')).toBe('mindgraph')
    expect(recentCategoryForModulePath('/teaching-workspace')).toBe('workspace')
    expect(recentCategoryForModulePath('/teaching-workspace/task-1')).toBe('workspace')
    expect(recentCategoryForModulePath('/m/teaching-workspace/task-1')).toBe('workspace')
    expect(recentCategoryForModulePath('/teaching-workspace-other')).toBeNull()
    expect(recentCategoryForModulePath('/my-library')).toBeNull()
  })

  it('clears incompatible filters when switching between tasks and diagram types', () => {
    expect(recentHistoryFilter('mindgraph', 'mindmap', 'cat:workspace')).toEqual({
      category: 'workspace',
      diagramType: '',
    })
    expect(recentHistoryFilter('workspace', '', 'type:mindmap')).toEqual({
      category: 'mindgraph',
      diagramType: 'mindmap',
    })
  })

  it('filters diagrams by type and drops chats when a type is selected', () => {
    expect(diagramTypeMatches('mind_map', 'mindmap')).toBe(true)
    expect(selectRecentHistory(items, 'all', 'circle_map').map((item) => item.id)).toEqual(['d1'])
    expect(selectRecentHistory(items, 'mindgraph', 'mindmap').map((item) => item.id)).toEqual([
      'd2',
    ])
  })
})
