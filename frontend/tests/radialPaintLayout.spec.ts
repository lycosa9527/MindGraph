import { createApp, h } from 'vue'

import { createPinia, setActivePinia } from 'pinia'

import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import CircleNode from '@/components/diagram/nodes/CircleNode.vue'
import { DEFAULT_CENTER_X, DEFAULT_CENTER_Y } from '@/composables/diagrams/layoutConfig'
import { useDiagramStore } from '@/stores/diagram'
import { loadBubbleMapSpec, recalculateBubbleMapLayout } from '@/stores/specLoader/bubbleMap'
import { loadCircleMapSpec, recalculateCircleMapLayout } from '@/stores/specLoader/circleMap'
import { loadDoubleBubbleMapSpec } from '@/stores/specLoader/doubleBubbleMap'
import { recalculateDoubleBubbleMapLayout } from '@/stores/specLoader/doubleBubbleMapMeasuredLayout'
import type { DiagramNode } from '@/types'
import { diagramNodeToVueFlowNode } from '@/types/vueflow'
import { writeMindMapAdornments } from '@/utils/mindMapAdornments'
import { must } from '@/utils/must'
import { CIRCLE_MAP_OVAL_WIDTH_RATIO } from '@/utils/nodeShapeStyle'

function position(node: DiagramNode) {
  if (!node.position) throw new Error(`Missing position for ${node.id}`)
  return node.position
}

describe('painted radial geometry', () => {
  it.each([
    ['bubble', loadBubbleMapSpec, recalculateBubbleMapLayout],
    ['circle', loadCircleMapSpec, recalculateCircleMapLayout],
  ] as const)(
    '%s map centers and reserves image disks before and after measurement',
    (_type, load, layout) => {
      const labels = Array.from({ length: 10 }, () => 'A')
      const { nodes } = load({ topic: 'B', attributes: labels, context: labels })
      const pictures = nodes.filter((node) => node.type === 'bubble')
      const images = Object.fromEntries(pictures.map(({ id }) => [id, { imageUrl: '/a.png' }]))
      for (const diameter of [184, 234]) {
        const dims =
          diameter === 184
            ? {}
            : Object.fromEntries(
                pictures.map(({ id }) => [id, { width: diameter, height: diameter }])
              )
        const placed = layout(nodes, dims, images)
        expect(layout(placed, dims, images)).toEqual(placed)
        const [first, second] = placed.filter((node) => node.type === 'bubble').map(position)
        expect(first.x + diameter / 2).toBe(DEFAULT_CENTER_X)
        expect(Math.hypot(first.x - second.x, first.y - second.y)).toBeGreaterThan(diameter)
        const boundary = placed.find((node) => node.type === 'boundary')
        if (boundary) expect(first.y).toBeGreaterThan(position(boundary).y)
      }
    }
  )

  it('centers the measured frame rather than multiplying an oval image width again', () => {
    const { nodes } = loadBubbleMapSpec({ topic: 'B', attributes: ['A'] })
    nodes[1].style = { ...nodes[1].style, nodeShape: 'oval' }
    const placed = recalculateBubbleMapLayout(
      nodes,
      { [nodes[1].id]: { width: 360, height: 160 } },
      { [nodes[1].id]: { imageUrl: '/a.png' } }
    )
    expect(position(placed[1]).x + 180).toBe(DEFAULT_CENTER_X)
    expect(position(placed[1]).y + 160).toBeLessThan(DEFAULT_CENTER_Y - 60)
  })

  it('normalizes a legacy child for the circle renderer while retaining its identity', () => {
    const { nodes } = loadBubbleMapSpec({ topic: 'B', attributes: ['A'] })
    const child = { ...nodes[1], type: 'child' as const }
    const [, placed] = recalculateBubbleMapLayout([nodes[0], child])
    expect(placed).toMatchObject({ id: child.id, type: 'bubble', data: child.data })
    expect(diagramNodeToVueFlowNode(placed, 'bubble_map').type).toBe('circle')
  })
})

const doubleSpec = {
  left: 'Left topic',
  right: 'Right topic',
  similarities: ['Both'],
  leftDifferences: ['Only left'],
  rightDifferences: ['Only right'],
}

describe('double-bubble column clearance', () => {
  it.each([1, 2])('clears the topics for %i very wide similarities', (count) => {
    const { nodes } = loadDoubleBubbleMapSpec({
      ...doubleSpec,
      similarities: Array.from({ length: count }, () => '共同特征'.repeat(20)),
    })
    const [left, right, sim] = nodes
    expect(position(sim).x).toBeGreaterThan(position(left).x + Number(left.style?.size))
    expect(position(sim).x + Number(sim.style?.width)).toBeLessThan(position(right).x)
    expect(recalculateDoubleBubbleMapLayout(nodes)).toEqual(nodes)
  })

  it('does not shrink fixed-size ovals to the text measurement when restacking an image', () => {
    const { nodes } = loadDoubleBubbleMapSpec(doubleSpec)
    const [left, right, sim] = nodes
    left.style = { ...left.style, nodeShape: 'oval' }
    right.style = { ...right.style, nodeShape: 'oval' }
    const placed = recalculateDoubleBubbleMapLayout(
      nodes,
      {
        [sim.id]: { width: 260, height: 180 },
        [left.id]: { width: 44, height: 44 },
        [right.id]: { width: 44, height: 44 },
      },
      new Set([sim.id])
    )
    const width = Number(left.style.size) * CIRCLE_MAP_OVAL_WIDTH_RATIO
    expect(position(placed[0]).x + width).toBeLessThan(position(placed[2]).x)
    expect(position(placed[1]).x + width).toBeLessThan(position(placed[4]).x)
  })

  it('keeps large ovals apart without a middle column and does not drift on relayout', () => {
    const { nodes } = loadDoubleBubbleMapSpec({
      ...doubleSpec,
      similarities: [],
      left: 'Long title '.repeat(12),
    })
    nodes[0].style = { ...nodes[0].style, nodeShape: 'oval' }
    const placed = recalculateDoubleBubbleMapLayout(nodes)
    const width = Number(nodes[0].style.size) * CIRCLE_MAP_OVAL_WIDTH_RATIO
    expect(position(placed[0]).x + width).toBeLessThan(position(placed[1]).x)
    expect(recalculateDoubleBubbleMapLayout(placed)).toEqual(placed)
  })
})

describe('radial Vue Flow integration', () => {
  beforeEach(() => {
    vi.stubGlobal('matchMedia', () => ({ matches: false, addEventListener: vi.fn() }))
    vi.stubGlobal('requestAnimationFrame', vi.fn())
    setActivePinia(createPinia())
  })

  afterEach(() => {
    vi.unstubAllGlobals()
  })

  it('keeps oval topics clear of both outer columns and the center on screen', () => {
    const store = useDiagramStore()
    store.loadFromSpec(doubleSpec, 'double_bubble_map')
    for (const node of store.data?.nodes ?? []) {
      if (node.type === 'topic') node.style = { ...node.style, nodeShape: 'oval' }
    }
    const ordered = [...store.vueFlowNodes].sort((a, b) => a.position.x - b.position.x)
    expect(ordered).toHaveLength(5)
    ordered.slice(0, -1).forEach((node, index) => {
      const style = node.data?.style
      const width = style?.width ?? Number(style?.size) * CIRCLE_MAP_OVAL_WIDTH_RATIO
      expect(node.position.x + width).toBeLessThan(ordered[index + 1].position.x)
    })
  })

  it.each(['bubble_map', 'circle_map'] as const)(
    '%s forwards a live UUID to long-press handling but excludes the topic',
    (type) => {
      const store = useDiagramStore()
      store.loadFromSpec({ topic: 'B', attributes: ['A'], context: ['A'] }, type)
      const child = store.data?.nodes.find((node) => node.type === 'bubble')
      if (!child || !store.data) throw new Error('Missing radial child')
      writeMindMapAdornments(store.data, { [child.id]: { imageUrl: '/a.png' } })
      const down = vi.fn()
      const host = document.createElement('div')
      const nodes = store.vueFlowNodes.filter((node) => node.type === 'circle')
      const subscribe = () => ({ off: vi.fn() })
      const app = createApp({
        render: () =>
          nodes.map((node) =>
            h(CircleNode, {
              id: node.id,
              type: 'circle',
              position: node.position,
              data: must(node.data),
              selected: Boolean(node.selected),
              key: node.id,
              connectable: false,
              dimensions: { width: 0, height: 0 },
              dragging: false,
              resizing: false,
              zIndex: 1,
              events: {
                click: subscribe,
                doubleClick: subscribe,
                mouseEnter: subscribe,
                mouseMove: subscribe,
                mouseLeave: subscribe,
                contextMenu: subscribe,
                dragStart: subscribe,
                drag: subscribe,
                dragStop: subscribe,
              },
            })
          ),
      })
      app.provide('branchMove', { onBranchMovePointerDown: down, onBranchMovePointerUp: vi.fn() })
      app.mount(host)
      try {
        const displayed = nodes.find((node) => node.id === child.id)
        expect(displayed?.data?.nodeType).toBe('circle')
        expect(child.id).not.toMatch(/^(bubble|context)-\d+$/)
        const image = host.querySelector<HTMLElement>('.context-circle')
        expect(image?.style.minWidth).toBe('184px')
        expect(image?.style.minHeight).toBe('184px')
        expect(displayed?.position.x).toBe(DEFAULT_CENTER_X - 92)
        for (const disk of host.querySelectorAll('.circle-node')) {
          disk.dispatchEvent(new MouseEvent('mousedown', { clientX: 12, clientY: 20 }))
        }
        expect(down).toHaveBeenCalledTimes(1)
        expect(down).toHaveBeenCalledWith(child.id, false, 12, 20, false, 0)
      } finally {
        app.unmount()
      }
    }
  )
})
