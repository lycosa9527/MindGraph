import { createPinia, setActivePinia } from 'pinia'

import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { useDiagramStore } from '@/stores/diagram'
import {
  loadSpecForDiagramType,
  recalculateBridgeMapLayout,
  recalculateTreeMapLayout,
} from '@/stores/specLoader'
import type { DiagramNode } from '@/types'
import {
  bridgeMapEditIds,
  findBridgePairSide,
  readBridgePairIndex,
} from '@/utils/bridgeMapIdentity'
import { treeMapColumnsOf } from '@/utils/treeMapIdentity'
import { measureTreeMapDimensionLabelBox } from '@/utils/treeMapLabelLayout'
import { measureTreeMapNodeBox } from '@/utils/treeMapNodeBox'

beforeEach(() => {
  vi.stubGlobal('matchMedia', () => ({ matches: false, addEventListener: vi.fn() }))
  setActivePinia(createPinia())
})
afterEach(() => {
  vi.unstubAllGlobals()
})

describe('tree migration and measured boxes', () => {
  it('resolves legacy leaf chains to their owning category before and after a second load', () => {
    const ids = ['tree-topic', 'tree-cat-1', 'tree-leaf-1-0', 'tree-leaf-1-1']
    const nodes = ids.map((id, index) => ({
      id,
      text: id,
      type: index ? 'branch' : 'topic',
      data: { nodeType: index > 1 ? 'leaf' : index ? 'branch' : 'topic' },
    }))
    const connections = ids.slice(1).map((target, i) => ({ id: `e${i}`, source: ids[i], target }))
    const first = loadSpecForDiagramType({ nodes, connections }, 'tree_map')
    const second = loadSpecForDiagramType(
      { nodes: first.nodes, connections: first.connections },
      'tree_map'
    )
    for (const loaded of [first, second]) {
      const [column] = treeMapColumnsOf(loaded.nodes)
      expect(column.leaves.map((leaf) => leaf.text)).toEqual(ids.slice(2))
      expect(column.leaves[1].data?.parentCategoryId).toBe(column.category.id)
      expect(loaded.connections[2].source).toBe(column.leaves[0].id)
      const layout = recalculateTreeMapLayout(loaded.nodes)
      expect(layout[3].position?.y).toBeGreaterThan(Number(layout[2].position?.y))
    }
  })

  it('repairs a migrated sibling parent without changing an explicit category', () => {
    const { nodes } = loadSpecForDiagramType(
      {
        nodes: [
          { id: 'a', type: 'branch', data: { nodeType: 'branch', categoryIndex: 0 } },
          { id: 'b', type: 'branch', data: { nodeType: 'branch', categoryIndex: 1 } },
          { id: 'x', type: 'branch', data: { nodeType: 'leaf', parentCategoryId: 'b' } },
          { id: 'y', type: 'branch', data: { nodeType: 'leaf', parentCategoryId: 'x' } },
        ],
        connections: [
          { id: '1', source: 'b', target: 'x' },
          { id: '2', source: 'x', target: 'y' },
        ],
      },
      'tree_map'
    )
    expect(treeMapColumnsOf(nodes)[1].leaves.map((leaf) => leaf.id)).toEqual(['x', 'y'])
  })

  it.each(['category', 'leaf'] as const)(
    'wraps a long %s gloss inside the primary column',
    (role) => {
      const measure = (secondary: string) =>
        measureTreeMapNodeBox('A', { role, fontSize: 16, secondary })
      const short = measure('short')
      const long = measure('multiple lines of translation '.repeat(12))
      expect(long.width).toBeLessThan(250)
      expect(long.height).toBeGreaterThan(short.height * 2)
      expect(measure('first\nsecond').height).toBeGreaterThan(short.height)
    }
  )

  it('reserves multiple gloss lines before the connector bus', () => {
    const short = measureTreeMapDimensionLabelBox('A', 'B')
    const long = measureTreeMapDimensionLabelBox('A', 'a long dimension '.repeat(16))
    expect(long.height).toBeGreaterThan(short.height)
    expect(long.width).toBeLessThan(300)
  })

  it('drops stale measurements on tree reload only when the painted box changes', () => {
    const store = useDiagramStore()
    const reload = (style: DiagramNode['style']) =>
      store.loadFromSpec(
        {
          nodes: [
            { id: 'tree-topic', type: 'topic', text: 'Root' },
            { id: 'x', type: 'branch', text: 'X', data: { nodeType: 'branch' }, style },
          ],
          connections: [{ id: 'edge', source: 'tree-topic', target: 'x' }],
        },
        'tree_map'
      )
    reload({ fontSize: 14 })
    store.setNodeDimensions('x', 120, 48)
    reload({ fontSize: 14, textColor: 'red' })
    expect(store.nodeDimensions.x).toEqual({ width: 120, height: 48 })
    for (const style of [
      { fontSize: 32 },
      { fontSize: 32, fontFamily: 'serif' },
      { fontSize: 32, fontFamily: 'serif', fontWeight: 'bold' as const },
    ]) {
      store.setNodeDimensions('x', 120, 48)
      reload(style)
      expect(store.nodeDimensions.x).toBeUndefined()
    }
  })
})

describe('bridge pair editing', () => {
  function openBridge() {
    const store = useDiagramStore()
    store.loadFromSpec(
      {
        dimension: 'relates to',
        analogies: [
          { left: 'A', right: 'B', left_secondary: 'Alpha' },
          { left: 'C', right: 'D' },
        ],
      },
      'bridge_map'
    )
    const nodes = store.data?.nodes
    if (!nodes) throw new Error('missing bridge data')
    return { store, nodes }
  }

  it('targets a full pair from either word while protecting the dimension', () => {
    const { nodes } = openBridge()
    const ids = nodes.filter((n) => readBridgePairIndex(n) === 0).map((n) => n.id)
    for (const id of ids) expect(new Set(bridgeMapEditIds(nodes, id))).toEqual(new Set(ids))
    expect(bridgeMapEditIds(nodes, 'dimension-label')).toEqual([])
  })

  it('recovers the pair address after replacing legacy ids without stamps', () => {
    const { nodes } = loadSpecForDiagramType(
      {
        nodes: [
          { id: 'pair-7-left', type: 'branch', text: 'A' },
          { id: 'pair-7-right', type: 'branch', text: 'B' },
        ],
      },
      'bridge_map'
    )
    expect(findBridgePairSide(nodes, 7, 'left')?.text).toBe('A')
    expect(findBridgePairSide(nodes, 7, 'right')?.text).toBe('B')
    expect(bridgeMapEditIds(nodes, nodes[1].id)).toEqual([nodes[1].id, nodes[0].id])
  })

  it('gives keyboard and pointer pastes new identities and unique slots after sparse deletion', () => {
    const { store, nodes } = openBridge()
    const pair = nodes.filter((n) => readBridgePairIndex(n) === 0)
    pair[0].data = { ...pair[0].data, bridgeMapLegacyId: 'pair-0-left' }
    expect(store.copySelectedNodes(pair.map((n) => n.id))).toBe(true)
    for (const node of pair) store.removeNode(node.id)
    expect(store.pasteClipboardAt({})).toBe(true)
    expect(store.pasteClipboardAt({ flowPosition: { x: 0, y: 0 } })).toBe(true)
    const result = store.data?.nodes ?? []
    expect(new Set(result.map((n) => n.id)).size).toBe(7)
    for (const index of [2, 3]) {
      const left = findBridgePairSide(result, index, 'left')
      const right = findBridgePairSide(result, index, 'right')
      expect(left).toMatchObject({ text: 'A', textSecondary: 'Alpha' })
      expect(right?.text).toBe('B')
      expect(left?.data?.bridgeMapUid).toBe(left?.id)
      expect(left?.data?.bridgeMapLegacyId).toBeUndefined()
      expect(left?.position?.x).toBe(right?.position?.x)
      expect(left?.position?.x).toBeGreaterThan(
        Number(findBridgePairSide(result, index - 1, 'left')?.position?.x)
      )
    }
  })

  it('keeps a single pasted lower word in a fresh pair with an editable partner', () => {
    const { store, nodes } = openBridge()
    const lower = findBridgePairSide(nodes, 0, 'right')
    if (!lower) throw new Error('missing lower word')
    expect(store.copySelectedNodes([lower.id])).toBe(true)
    expect(store.pasteClipboardAt({ anchorNodeId: lower.id })).toBe(true)
    const result = store.data?.nodes ?? []
    expect(findBridgePairSide(result, 2, 'right')?.text).toBe('B')
    expect(findBridgePairSide(result, 2, 'left')?.text).toBeTruthy()
  })

  it('packs overlapping loose words outside complete pairs, including a duplicate slot', () => {
    const { nodes } = openBridge()
    const partial = nodes.filter((node) => node.text !== 'B')
    const duplicate = { ...partial[1], id: 'duplicate' }
    const input = [...partial, duplicate]
    const boxes = Object.fromEntries(input.map((n) => [n.id, { width: 170, height: 48 }]))
    const laid = recalculateBridgeMapLayout(input, boxes)
    expect(laid.map((n) => n.id)).toEqual(input.map((n) => n.id))
    const uppers = laid
      .filter((n) => n.data?.position === 'left')
      .map((n) => Number(n.position?.x))
      .sort((a, b) => a - b)
    expect(uppers).toHaveLength(3)
    expect(uppers[1] - uppers[0]).toBeGreaterThanOrEqual(170)
    expect(uppers[2] - uppers[1]).toBeGreaterThanOrEqual(170)
    expect(recalculateBridgeMapLayout(laid, boxes)).toEqual(laid)
  })
})
