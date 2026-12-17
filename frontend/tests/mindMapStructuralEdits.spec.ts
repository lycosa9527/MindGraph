import { createPinia, setActivePinia } from 'pinia'

import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { useDiagramStore } from '@/stores/diagram'
import { recalculateMindMapV2ColumnPositions } from '@/stores/diagram/mindMapLayout'
import { insertMindMapSiblingInPlace } from '@/stores/diagram/mindMapSiblingInsert'
import { createMindMapBoxMeasurer } from '@/stores/diagram/mindMapTextEditSize'
import { loadMindMapSpec } from '@/stores/specLoader/mindMap'
import { useUIStore } from '@/stores/ui'
import type { DiagramNode } from '@/types'
import { buildMindMapTreeChildrenMap, mindMapLocationPathKey } from '@/utils/mindMapLocation'
import { must } from '@/utils/must'

const selectOnly = { openInlineEdit: false }

function graph() {
  return {
    topic: 'Root',
    preserveLeftRight: true,
    rightBranches: [
      { text: 'A', uid: 'a' },
      { text: 'B', uid: 'b', children: [{ text: 'Child', uid: 'child' }] },
    ],
    leftBranches: [{ text: 'L', uid: 'left' }],
  }
}

function at(nodes: DiagramNode[], id: string) {
  return must(nodes.find((node) => node.id === id))
}

function y(nodes: DiagramNode[], id: string) {
  return must(at(nodes, id).position).y
}

describe('mind-map tree edits', () => {
  beforeEach(() => {
    vi.stubGlobal('matchMedia', () => ({
      matches: false,
      addEventListener: vi.fn(),
      removeEventListener: vi.fn(),
    }))
    setActivePinia(createPinia())
    useUIStore().mindMapCanvasMode = 'v2'
  })

  afterEach(() => {
    vi.unstubAllGlobals()
  })

  function setup(spec = graph()) {
    const store = useDiagramStore()
    expect(store.loadFromSpec(spec, 'mindmap')).toBe(true)
    return store
  }

  it('keeps collapse, adornments and summaries with the same branches after Enter', () => {
    const store = setup()
    const data = must(store.data)
    expect(store.toggleMindMapCollapse('b')).toBe(true)
    data._mindmap_adornments = { 'r/1/0': { icon: '⭐' }, 'l/2': { icon: '🌙' } }
    data._mindmap_summaries = [{ id: 'note', text: 'B only', coveredPaths: ['r/1'] }]
    expect(store.addMindMapSibling('a', 'NEW', 'below', selectOnly)).toBe(true)
    expect(mindMapLocationPathKey('b', data.connections)).toBe('r/2')
    expect(data._collapsed_paths).toEqual(['r/2'])
    expect(data._mindmap_adornments).toEqual({ 'r/2/0': { icon: '⭐' }, 'l/3': { icon: '🌙' } })
    expect(data._mindmap_summaries?.[0]?.coveredPaths).toEqual(['r/2'])
    expect(data.nodes.some((node) => node.type === 'summary')).toBe(true)
  })

  it.each(['left', 'clockwise'] as const)('selects the new %s branch by identity', (mode) => {
    const store = setup()
    const oldIds = new Set(store.data?.nodes.map((node) => node.id))
    const side = mode === 'left' ? mode : undefined
    expect(store.addMindMapBranch(side, 'L', undefined, selectOnly)).toBe(true)
    const added = must(store.data?.nodes.find((node) => !oldIds.has(node.id)))
    expect(store.selectedNodes).toEqual([added.id])
    expect(store.mindMapPendingEditNodeId).toBeNull()
  })

  it('opens only collapsed ancestors of an added child', () => {
    const spec = graph()
    spec.rightBranches[0].children = [{ text: 'X', uid: 'x' }]
    const store = setup(spec)
    expect(store.toggleMindMapCollapse('a')).toBe(true)
    expect(store.toggleMindMapCollapse('b')).toBe(true)
    expect(store.addMindMapChild('b', 'New', selectOnly)).toBe(true)
    expect(store.data?._collapsed_paths).toEqual(['r/0'])
    expect(store.selectedNodes).toEqual([must(store.data?.nodes.find((n) => n.text === 'New')).id])
  })

  it('reveals and selects a voice-inserted first child without opening an editor', () => {
    const store = setup()
    expect(store.toggleMindMapCollapse('b')).toBe(true)
    expect(
      store.addMindMapSibling('b', 'First', 'below', {
        parentId: 'b',
        insertIndex: 0,
        ...selectOnly,
      })
    ).toBe(true)
    const data = must(store.data)
    const added = must(data.nodes.find((node) => node.text === 'First'))
    expect(data._collapsed_paths).toBeUndefined()
    expect(store.selectedNodes).toEqual([added.id])
    expect(store.mindMapPendingEditNodeId).toBeNull()
    expect(y(data.nodes, added.id)).toBeLessThan(y(data.nodes, 'child'))
  })

  it('does not transfer a deleted duplicate’s style or dimensions to the survivor', () => {
    const spec = graph()
    spec.rightBranches[1].text = 'A'
    const store = setup(spec)
    store.updateNode('a', { style: { fontSize: 16, textColor: '#123456' } })
    store.updateNode('b', { style: { fontSize: 36, textColor: '#abcdef' } })
    const height = store.mindMapNodeHeights.a
    expect(store.removeMindMapNodes(['b'])).toBe(1)
    expect(at(must(store.data).nodes, 'a').style).toMatchObject({
      fontSize: 16,
      textColor: '#123456',
    })
    expect(store.mindMapNodeHeights.a).toBe(height)
  })

  it('lays out a new child beyond the restored 36px parent box before a DOM report', () => {
    const store = setup()
    store.updateNode('a', { text: '明亮的太阳', style: { fontSize: 36 } })
    expect(store.addMindMapChild('a', 'New', selectOnly)).toBe(true)
    const data = must(store.data)
    const parent = at(data.nodes, 'a')
    const child = at(data.nodes, store.selectedNodes[0])
    const box = createMindMapBoxMeasurer(data)(parent)
    expect(parent.data?.estimatedWidth).toBe(box.width)
    expect(parent.data?.estimatedHeight).toBe(box.height)
    expect(must(child.position).x).toBeGreaterThan(must(parent.position).x + box.width)
  })

  it('measures the inserted label, secondary line and inherited font instead of copying a sibling', () => {
    const store = setup()
    store.updateNode('a', { style: { fontSize: 24 } })
    const text = 'A much longer label than the anchor'
    const textSecondary = 'A second line'
    expect(store.addMindMapSibling('a', { text, textSecondary }, 'below', selectOnly)).toBe(true)
    const data = must(store.data)
    const added = must(data.nodes.find((node) => node.text === text))
    const box = createMindMapBoxMeasurer(data)(added)
    expect(added.data?.estimatedWidth).toBe(box.width)
    expect(added.data?.estimatedHeight).toBe(box.height)
    expect(store.mindMapNodeWidths[added.id]).toBe(box.width)
    expect(store.mindMapNodeHeights[added.id]).toBe(box.height)
  })

  it('uses insertIndex ahead of the default below direction and any distant anchor', () => {
    const { nodes, connections } = loadMindMapSpec(graph(), { canvasMode: 'v2' })
    const result = must(
      insertMindMapSiblingInPlace(nodes, connections, {
        parentId: 'topic',
        anchorNodeId: 'b',
        insertIndex: 0,
        position: 'below',
        text: 'First',
      })
    )
    expect(buildMindMapTreeChildrenMap(result.connections).get('topic')?.[0]).toBe(result.newNodeId)
    expect(y(result.nodes, result.newNodeId)).toBeLessThan(y(result.nodes, 'a'))
  })

  it('ignores hidden descendants when placing an L1 sibling', () => {
    const { nodes, connections } = loadMindMapSpec(graph(), { canvasMode: 'v2' })
    const hidden = must(at(nodes, 'child').position)
    const insert = () => {
      const result = must(
        insertMindMapSiblingInPlace(nodes, connections, {
          anchorNodeId: 'b',
          text: 'C',
          collapsedNodeIds: new Set(['b']),
        })
      )
      return y(result.nodes, result.newNodeId) - y(result.nodes, 'b')
    }
    const gap = insert()
    hidden.y += 1000
    expect(insert()).toBe(gap)
  })

  it('does not accumulate a side-centering offset on hidden descendants', () => {
    const spec = graph()
    spec.rightBranches[0].children = Array.from({ length: 5 }, (_, i) => ({
      text: `Item ${i}`,
      uid: `item-${i}`,
    }))
    const { nodes, connections } = loadMindMapSpec(spec, { canvasMode: 'v2' })
    const layout = (items: DiagramNode[]) =>
      recalculateMindMapV2ColumnPositions(items, null, {}, {}, connections, new Set(['b'])).nodes
    const first = layout(nodes)
    expect(layout(first)).toEqual(first)
  })
})
