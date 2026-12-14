import { createPinia, setActivePinia } from 'pinia'

import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { MIND_MAP_DIAGRAM_STYLES } from '@/config/mindMapDiagramStyles'
import { useDiagramStore } from '@/stores/diagram'
import { recalculateMindMapV2ColumnPositions } from '@/stores/diagram/mindMapLayout'
import { loadMindMapSpec, measureMindMapNodeBox } from '@/stores/specLoader/mindMap'
import { estimateMindMapBranchSizes } from '@/stores/specLoader/mindMapNumberingEstimate'
import { useUIStore } from '@/stores/ui'
import type { DiagramNode } from '@/types'
import { createMindMapBranchPaintIndex } from '@/utils/mindMapBranchPaintBox'
import {
  buildMindMapTreeChildrenMap,
  mindMapLocationPathKey,
  mindMapNodeDepthFromConnections,
} from '@/utils/mindMapLocation'

const gloss = 'A wide secondary line that needs room beside the number prefix and wraps twice'

function expectDisjointBoxes(nodes: DiagramNode[]): void {
  const boxes = nodes.map((node) => {
    if (!node.position) throw new Error(`Missing position for ${node.id}`)
    const { x, y } = node.position
    const width = Number(node.data?.estimatedWidth)
    const height = Number(node.data?.estimatedHeight)
    expect([x, y, width, height].every(Number.isFinite)).toBe(true)
    expect(Math.min(width, height)).toBeGreaterThan(0)
    return { id: node.id, x, y, right: x + width, bottom: y + height }
  })
  for (const [index, a] of boxes.entries()) {
    for (const b of boxes.slice(index + 1)) {
      const dx = Math.min(a.right, b.right) - Math.max(a.x, b.x)
      const dy = Math.min(a.bottom, b.bottom) - Math.max(a.y, b.y)
      if (dx > 0 && dy > 0) throw new Error(`${a.id} overlaps ${b.id} by ${dx} × ${dy}`)
    }
  }
}

describe('mind-map layout on load and live edits', () => {
  afterEach(() => {
    vi.unstubAllGlobals()
  })

  beforeEach(() => {
    vi.stubGlobal('matchMedia', () => ({
      matches: false,
      addEventListener: vi.fn(),
      removeEventListener: vi.fn(),
    }))
    setActivePinia(createPinia())
    useUIStore().mindMapCanvasMode = 'v2'
  })

  function setup() {
    const store = useDiagramStore()
    store.loadFromSpec({ topic: '水', children: [{ text: '雨' }] }, 'mindmap')
    const id = store.data?.nodes.find((node) => node.type === 'branch')?.id
    if (!id) throw new Error('Missing branch')
    const height = (nodeId = id) =>
      Number(store.data?.nodes.find((node) => node.id === nodeId)?.data?.estimatedHeight)
    return { store, id, height }
  }

  it.each(MIND_MAP_DIAGRAM_STYLES)('keeps mixed-depth bilingual boxes apart in $id', ({ id }) => {
    const children = Array.from({ length: 7 }, (_, index) => ({
      text: `分支 ${index}`,
      textSecondary: index % 2 ? gloss : 'Branch',
      children: Array.from({ length: 1 + (index % 3) }, (_, child) => ({
        text: `子项 ${child}`,
        textSecondary: child ? gloss : 'Item',
        children: child ? [] : [{ text: '叶子', textSecondary: gloss }],
      })),
    }))
    const { nodes, connections } = loadMindMapSpec(
      { topic: '水', topicSecondary: 'Water', children, _mindmap_diagram_style: id },
      { canvasMode: 'v2' }
    )
    expect(nodes).toHaveLength(28)
    expectDisjointBoxes(nodes)
    const restack = (items: DiagramNode[]) =>
      recalculateMindMapV2ColumnPositions(items, null, {}, {}, connections, new Set(), id).nodes
    const laidOut = restack(nodes)
    expectDisjointBoxes(laidOut)
    expect(restack(laidOut)).toEqual(laidOut)
  })

  it.each(['', '1.'])('reserves wrapped lines without DOM measurements (prefix "%s")', (prefix) => {
    const text = '水蒸气冷却后在空气中凝结成细小的水滴'.repeat(3)
    const label: DiagramNode = { id: 'branch-r-0', type: 'branch', text, position: { x: 0, y: 0 } }
    const style = { fontSize: 16 }
    const box = measureMindMapNodeBox(label, prefix, style, 'rectangle')
    const line = measureMindMapNodeBox(label, prefix, style, 'underline')
    const single = measureMindMapNodeBox({ ...label, text: '水' }, prefix, style, 'underline')
    expect(line.height).toBeGreaterThan(single.height * 2)
    expect(box.height).toBeGreaterThan(line.height)
    if (!prefix) {
      const { nodes } = loadMindMapSpec(
        { topic: '水', children: [{ text }], _mindmap_diagram_style: 'formal' },
        { canvasMode: 'v2' }
      )
      expect(nodes[1].data?.estimatedHeight).toEqual(box.height)
    }
  })

  it('does not carry a fractional offset into a full side-pack alignment', () => {
    const { nodes, connections } = loadMindMapSpec(
      { topic: 'Root', children: [{ text: 'A' }, { text: 'B' }, { text: 'C' }] },
      { canvasMode: 'v2' }
    )
    const stack = (items: DiagramNode[]) =>
      recalculateMindMapV2ColumnPositions(items, null, {}, {}, connections).nodes
    const placed = stack(nodes)
    const saved = structuredClone(placed)
    if (!saved[1].position) throw new Error('Missing first branch position')
    saved[1].position.y += 0.25
    expect(stack(saved).map((n) => n.position)).toEqual(placed.map((n) => n.position))
  })

  it('uses the child font for UUID descendants on the first layout, before any DOM reports', () => {
    const { nodes, connections } = loadMindMapSpec(
      {
        topic: '水',
        children: [{ text: '雨', children: [{ text: '水蒸气凝结形成降水' }] }],
      },
      { canvasMode: 'v2' }
    )
    const leaf = nodes[2]
    const painted = estimateMindMapBranchSizes(nodes, new Map(), connections)
    expect(leaf.data?.estimatedWidth).toBe(painted.get(leaf.id)?.width)
  })

  it('anchors UUID descendants by preset depth when a saved node omits the explicit shape', () => {
    const { nodes, connections } = loadMindMapSpec(
      { topic: 'A', children: [{ text: 'B', children: [{ text: 'C' }, { text: 'D' }] }] },
      { canvasMode: 'v2' }
    )
    const positions = (items: typeof nodes) =>
      recalculateMindMapV2ColumnPositions(items, null, {}, {}, connections).nodes.map(
        (node) => node.position
      )
    const implicit = nodes.map((node) => (node.type === 'branch' ? { ...node, style: {} } : node))
    expect(positions(implicit)).toEqual(positions(nodes))
  })

  it('ignores duplicate edges and backlinks without changing tree order', () => {
    const { nodes, connections } = loadMindMapSpec(
      { topic: 'A', children: [{ text: 'B', children: [{ text: 'C' }] }] },
      { canvasMode: 'v2' }
    )
    const [first, second] = connections
    const back = { id: 'back', source: second.target, target: first.target }
    const layout = (edges: typeof connections) =>
      recalculateMindMapV2ColumnPositions(nodes, null, {}, {}, edges)
    expect(layout([back, first, first, second])).toEqual(layout(connections))
    const detached = [back, second]
    expect(mindMapNodeDepthFromConnections(second.target, detached)).toBeNull()
    expect(mindMapLocationPathKey(second.target, detached, { nodes })).toBeNull()
    expect(buildMindMapTreeChildrenMap(detached).size).toBe(0)
  })

  it('keeps the rooted parent for an out-of-order cycle below the first level', () => {
    const edges = [
      { source: 'C', target: 'B' },
      { source: 'B', target: 'C' },
      { source: 'A', target: 'B' },
      { source: 'topic', target: 'A' },
    ]
    expect(mindMapNodeDepthFromConnections('C', edges)).toBe(3)
    expect(buildMindMapTreeChildrenMap(edges).get('C')).toBeUndefined()
    expect(createMindMapBranchPaintIndex(edges.reverse())({ id: 'C' }).depth).toBe(3)
  })

  it.each(['topic', 'branch'])(
    'resizes the %s after adding and clearing only the gloss',
    (role) => {
      const { store, id, height } = setup()
      const target = role === 'topic' ? 'topic' : id
      store.updateNode(target, { text: '水' })
      const plain = height(target)
      store.updateNode(target, { textSecondary: gloss })
      expect(height(target)).toBeGreaterThan(plain)
      store.updateNode(target, { textSecondary: '' })
      expect(height(target)).toBe(plain)
    }
  )

  it.each(['numbering', 'font', 'shape'])('keeps the gloss box after changing %s', (change) => {
    const { store, id, height } = setup()
    store.updateNode(id, { text: '雨', textSecondary: gloss })
    if (change === 'numbering') store.setMindMapBranchNumbering(true)
    if (change === 'font') store.updateNode(id, { style: { fontSize: 22 } })
    if (change === 'shape') store.updateNode(id, { style: { nodeShape: 'underline' } })
    const afterChange = height()
    store.updateNode(id, { text: '雨' })
    expect(afterChange).toBe(height())
    store.updateNode(id, { text: '雨', textSecondary: '' })
    expect(afterChange).toBeGreaterThan(height())
  })
})
