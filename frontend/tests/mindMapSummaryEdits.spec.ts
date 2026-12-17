import { createPinia, setActivePinia } from 'pinia'

import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { MIND_MAP_GEOMETRY } from '@/config/mindMapGeometry'
import { useDiagramStore } from '@/stores/diagram'
import {
  MINDMAP_SUMMARY_CHILD_GAP_Y,
  placeMindMapSummaryNodes,
} from '@/stores/diagram/mindMapSummaryLayout'
import { mindMapSummaryChildNodeId } from '@/utils/mindMapSummary'
import { must } from '@/utils/must'

describe('mind-map summary layout and history', () => {
  beforeEach(() => {
    vi.stubGlobal('matchMedia', () => ({
      matches: false,
      addEventListener: vi.fn(),
      removeEventListener: vi.fn(),
    }))
    setActivePinia(createPinia())
  })

  afterEach(() => {
    vi.unstubAllGlobals()
  })

  function setup() {
    const store = useDiagramStore()
    store.loadFromSpec(
      {
        topic: 'Root',
        preserveLeftRight: true,
        leftBranches: [],
        rightBranches: [
          { uid: 'a', text: 'A' },
          { uid: 'b', text: 'B' },
        ],
      },
      'mindmap'
    )
    store.seedHistoryBaseline()
    return store
  }

  it('reserves each nested summary subtree including measured grandchild height', () => {
    const { nodes, connections } = must(setup().data)
    const id = 'note'
    const children = ['C', 'D'].map((text) => ({
      text,
      children: [{ text: `${text}1` }, { text: `${text}2` }],
    }))
    const heights = { [mindMapSummaryChildNodeId(id, [0, 1])]: 87 }
    const layout = placeMindMapSummaryNodes(
      nodes,
      connections,
      [{ id, text: 'Note', coveredPaths: ['r/0', 'r/1'], children }],
      null,
      {},
      heights
    )
    const leaves = layout.filter((node) => node.text.length === 2)
    expect(leaves).toHaveLength(4)
    for (const [index, node] of leaves.slice(1).entries()) {
      const previous = leaves[index]
      const height = heights[previous.id] ?? MIND_MAP_GEOMETRY.minHeight
      expect(must(node.position).y - must(previous.position).y).toBeGreaterThanOrEqual(
        height + MINDMAP_SUMMARY_CHILD_GAP_Y - 0.01
      )
    }
  })

  it('restores icons and their removal in both history directions', () => {
    const store = setup()
    const icon = () => store.data?._mindmap_adornments?.['r/0']?.icon
    expect(store.setMindMapNodeIcon('a', '⭐')).toBe(true)
    expect(store.undo()).toBe(true)
    expect(icon()).toBeUndefined()
    expect(store.redo()).toBe(true)
    expect(icon()).toBe('⭐')
    expect(store.clearMindMapNodeAdornments(['a'])).toBe(1)
    expect(store.undo()).toBe(true)
    expect(icon()).toBe('⭐')
    expect(store.redo()).toBe(true)
    expect(icon()).toBeUndefined()
  })

  it('restores summary roots and children together with the saved spec', () => {
    const store = setup()
    store.selectNodes(['a', 'b'])
    expect(store.insertMindMapSummary('Note')).toBe(true)
    const root = store.selectedNodes[0]
    const summaryNodes = () => store.data?.nodes.filter((node) => node.type === 'summary')
    expect(store.undo()).toBe(true)
    expect(summaryNodes()).toHaveLength(0)
    expect(store.redo()).toBe(true)
    expect(summaryNodes()).toHaveLength(1)
    expect(store.addMindMapSummaryChild(root)).toBe(true)
    expect(store.undo()).toBe(true)
    expect(summaryNodes()).toHaveLength(1)
    expect(store.redo()).toBe(true)
    expect(summaryNodes()).toHaveLength(2)
    expect(store.data?._mindmap_summaries?.[0].children).toHaveLength(1)
  })
})
