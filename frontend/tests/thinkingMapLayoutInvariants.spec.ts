import { createPinia, setActivePinia } from 'pinia'

import { afterEach, describe, expect, it, vi } from 'vitest'

import { useDiagramStore } from '@/stores/diagram'
import {
  loadSpecForDiagramType,
  recalculateBraceMapLayout,
  recalculateBridgeMapLayout,
  recalculateBubbleMapLayout,
  recalculateCircleMapLayout,
  recalculateFlowMapLayout,
  recalculateMultiFlowMapLayout,
  recalculateTreeMapLayout,
} from '@/stores/specLoader'
import { recalculateDoubleBubbleMapLayout } from '@/stores/specLoader/doubleBubbleMapMeasuredLayout'
import type { DiagramNode } from '@/types'
import { minRadiusForNoOverlap } from '@/utils/layout/radial'
import { writeMindMapAdornments } from '@/utils/mindMapAdornments'

function blank(node: DiagramNode): DiagramNode {
  return {
    ...node,
    text: '',
    textSecondary: '',
    data: {
      ...node.data,
      hidden: true,
      hiddenAnswer: node.text,
      hiddenAnswerSecondary: node.textSecondary,
    },
  }
}

describe('thinking-map layout invariants', () => {
  afterEach(() => {
    vi.unstubAllGlobals()
  })

  it('only enforces an adjacency constraint for two or more ring nodes', () => {
    expect(minRadiusForNoOverlap(0, 40)).toBe(0)
    expect(minRadiusForNoOverlap(1, 40)).toBe(0)
    expect(minRadiusForNoOverlap(2, 40)).toBe(44)
  })

  it.each(['circle_map', 'bubble_map'] as const)('%s stays on canvas with one child', (type) => {
    const { nodes } = loadSpecForDiagramType(
      { topic: 'Water', context: ['Rain'], attributes: ['Wet'] },
      type
    )
    const recalc = type === 'circle_map' ? recalculateCircleMapLayout : recalculateBubbleMapLayout
    for (const layout of [nodes, recalc(nodes)]) {
      const child = layout.find((node) => node.type === 'bubble')
      if (!child?.position) throw new Error('Missing radial child')
      expect(child.position.y).toBeGreaterThan(0)
      expect(child.position.y + Number(child.style?.size)).toBeLessThan(240)
      const boundary = layout.find((node) => node.type === 'boundary')
      if (boundary) expect(Number(boundary.style?.width)).toBeLessThan(600)
    }
  })

  it('multi-flow never copies the answer or an icon into the event label', () => {
    const { nodes } = loadSpecForDiagramType(
      { event: 'Rain', causes: ['Clouds'], effects: ['Puddles'] },
      'multi_flow_map'
    )
    const event = blank({ ...nodes[0], textSecondary: '下雨' })
    const recalc = (items: DiagramNode[]) =>
      recalculateMultiFlowMapLayout(items, null, {}, new Set(), { event: { icon: '🌧️' } })
    const first = recalc([event, ...nodes.slice(1)])
    expect(first[0]).toMatchObject({ text: '', textSecondary: '', data: event.data })
    expect(recalc(first)).toEqual(first)
  })

  it('preserves the pictured cause footprint when adding and removing a sibling', () => {
    vi.stubGlobal('matchMedia', () => ({ matches: false, addEventListener: vi.fn() }))
    setActivePinia(createPinia())
    const store = useDiagramStore()
    store.loadFromSpec(
      { event: 'Rain', causes: ['Clouds'], effects: ['Puddles'] },
      'multi_flow_map'
    )
    const data = store.data
    const cause = data?.nodes.find((node) => node.text === 'Clouds')
    if (!data || !cause) throw new Error('Missing cause')
    const adornments = { [cause.id]: { imageUrl: '/cloud.png' } }
    writeMindMapAdornments(data, adornments)
    const checkPlacement = () => {
      const expected = recalculateMultiFlowMapLayout(
        data.nodes,
        null,
        {},
        new Set([cause.id]),
        adornments
      )
      expect(data.nodes.map((node) => node.position)).toEqual(expected.map((node) => node.position))
    }
    store.addNode({
      id: 'new-cause',
      type: 'flow',
      text: 'Cold',
      position: { x: 0, y: 0 },
      data: { multiFlowRole: 'cause' },
    })
    checkPlacement()
    expect(store.removeNode('new-cause')).toBe(true)
    checkPlacement()
  })

  it('bridge retains an incomplete pair, and blanks reserve the answer height', () => {
    const { nodes } = loadSpecForDiagramType(
      { dimension: 'is to', analogies: [{ left: '水'.repeat(65), right: 'Rain' }] },
      'bridge_map'
    )
    const upper = nodes.find((node) => node.data?.position === 'left')
    if (!upper) throw new Error('Missing upper word')
    const full = recalculateBridgeMapLayout(nodes)
    const hidden = recalculateBridgeMapLayout(nodes.map((n) => (n === upper ? blank(n) : n)))
    expect(hidden.map((n) => n.position)).toEqual(full.map((n) => n.position))
    const partial = nodes.filter((n) => n.data?.position !== 'right')
    expect(recalculateBridgeMapLayout(partial).map((n) => n.id)).toEqual(partial.map((n) => n.id))
  })

  it('tree blanking keeps the topic gloss height and child row', () => {
    const { nodes } = loadSpecForDiagramType(
      { topic: '水', children: [{ text: '雨' }] },
      'tree_map'
    )
    const topic = { ...nodes[0], textSecondary: 'Water', style: { fontSize: 52 } }
    const layout = (root: DiagramNode) => recalculateTreeMapLayout([root, ...nodes.slice(1)])
    expect(layout(blank(topic))[1].position).toEqual(layout(topic)[1].position)
  })

  it('brace ignores duplicate and backward links when packing a saved tree', () => {
    const { nodes, connections } = loadSpecForDiagramType(
      { whole: 'Car', parts: [{ name: 'Door' }, { name: 'Wheel' }] },
      'brace_map'
    )
    const first = connections[0]
    const back = { id: 'back', source: first.target, target: first.source }
    expect(recalculateBraceMapLayout(nodes, [...connections, first, back])).toEqual(
      recalculateBraceMapLayout(nodes, connections)
    )
  })

  it('vertical flow ignores a transient zero width during mounting', () => {
    const { nodes } = loadSpecForDiagramType(
      { title: 'Process', orientation: 'vertical', steps: ['One', 'Two'] },
      'flow_map'
    )
    const step = nodes.find((n) => n.type === 'flow')
    if (!step?.position) throw new Error('Missing flow step')
    const measured = recalculateFlowMapLayout(nodes, { [step.id]: { width: 0, height: 45 } })
    expect(measured.find((n) => n.id === step.id)?.position?.x).toBe(step.position.x)
  })

  it('uses the same fallback font hint to measure and paint a UUID double-bubble item', () => {
    const sizeWithHint = (hint: Record<string, unknown>) =>
      loadSpecForDiagramType(
        {
          left: 'A',
          right: 'B',
          similarities: [{ id: 'shared-id', text: 'Shared attribute' }],
          _doubleBubbleMeasureHints: { 'similarity-0': hint },
        },
        'double_bubble_map'
      ).nodes.find((node) => node.id === 'shared-id')?.style
    const normal = sizeWithHint({})
    const large = sizeWithHint({ fontSize: 32, fontFamily: 'serif' })
    expect(large?.size).toBeGreaterThan(Number(normal?.size))
    expect(large?.fontFamily).toBe('serif')
    expect(sizeWithHint({ fontSize: 'bad' })).toEqual(normal)
  })

  it('double-bubble keeps live ids and is stable when restacking a picture', () => {
    const { nodes } = loadSpecForDiagramType(
      { left: 'A', right: 'B', similarities: ['C', 'D'], left_differences: ['E'] },
      'double_bubble_map'
    )
    const image = new Set([nodes[2].id])
    const first = recalculateDoubleBubbleMapLayout(nodes, {}, image)
    expect(first.map((n) => n.id)).toEqual(nodes.map((n) => n.id))
    expect(recalculateDoubleBubbleMapLayout(first, {}, image)).toEqual(first)
  })
})
