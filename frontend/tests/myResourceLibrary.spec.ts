import { describe, expect, it } from 'vitest'

import {
  CONVERSATION_LIBRARY_KINDS,
  DIAGRAM_SHEET_KINDS,
  type LibraryResource,
  RESOURCE_FILTERS,
  groupResources,
  matchesSearchQuery,
  sortResourcesByTime,
} from '@/composables/sidebar/myResourceLibrary'

const items: LibraryResource[] = [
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
    diagramType: '',
  },
  {
    kind: 'seminar',
    id: 's1',
    title: '教研',
    updatedAt: 200,
    pinned: true,
    diagramType: '',
  },
  {
    kind: 'diagram',
    id: 'd2',
    title: '导图',
    updatedAt: 100,
    pinned: true,
    diagramType: 'mind_map',
  },
]

describe('RESOURCE_FILTERS', () => {
  it('puts teaching designs immediately after all', () => {
    expect(RESOURCE_FILTERS.slice(0, 3)).toEqual(['all', 'teaching_design', 'diagram'])
  })

  it('puts AI course resources immediately after diagrams', () => {
    expect(RESOURCE_FILTERS[3]).toBe('course_resource')
  })
})

describe('sortResourcesByTime', () => {
  it('mixes kinds with pinned items first, then newest', () => {
    expect(sortResourcesByTime(items).map((item) => item.id)).toEqual(['s1', 'd2', 'c1', 'd1'])
  })
})

describe('groupResources', () => {
  it('keeps chats, seminars, and diagrams in that order', () => {
    const groups = groupResources(items, 'all')
    expect(groups.map((group) => group.kind)).toEqual(['conversation', 'seminar', 'diagram'])
    expect(groups[2]?.items.map((item) => item.id)).toEqual(['d2', 'd1'])
  })

  it('returns one kind when a category is selected', () => {
    const groups = groupResources(items, 'seminar')
    expect(groups).toHaveLength(1)
    expect(groups[0]?.items.map((item) => item.id)).toEqual(['s1'])
  })
})

describe('DIAGRAM_SHEET_KINDS', () => {
  it('puts all immediately before canvas and learning sheets', () => {
    expect(DIAGRAM_SHEET_KINDS).toEqual(['all', 'canvas', 'learning_sheet'])
  })
})

describe('CONVERSATION_LIBRARY_KINDS', () => {
  it('puts all immediately before chats and conversation excerpts', () => {
    expect(CONVERSATION_LIBRARY_KINDS).toEqual(['all', 'conversation', 'conversation_clip'])
  })
})

describe('matchesSearchQuery', () => {
  it('matches a partial name and ignores spaces', () => {
    expect(matchesSearchQuery('光合作用 圆圈图', '光合')).toBe(true)
    expect(matchesSearchQuery('圆圈图', '圆 圈')).toBe(true)
  })

  it('requires every keyword and allows subsequence hits', () => {
    expect(matchesSearchQuery('Mind map lesson', 'mind lesson')).toBe(true)
    expect(matchesSearchQuery('Mind map lesson', 'mndl')).toBe(true)
    expect(matchesSearchQuery('光合作用', '电路')).toBe(false)
  })
})
