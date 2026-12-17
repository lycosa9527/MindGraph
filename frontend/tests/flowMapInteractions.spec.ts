import { createApp, defineComponent, h } from 'vue'

import type { GraphNode } from '@vue-flow/core'

import { createPinia, setActivePinia } from 'pinia'

import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { getDropTargetStyle } from '@/composables/diagramCanvas/diagramCanvasZoomPaneStyles'
import { useBranchMoveDrag } from '@/composables/editor/useBranchMoveDrag'
import { useDiagramStore } from '@/stores/diagram'
import { orderFlowStepNodes } from '@/stores/specLoader/flowMapSubsteps'
import { layoutFlowMapAddHandles, resolveFlowMapAddSelectionKind } from '@/utils/flowMapAddHandles'

const graphNodes: GraphNode[] = []
vi.mock('@vue-flow/core', async (importOriginal) => ({
  ...(await importOriginal<typeof import('@vue-flow/core')>()),
  useVueFlow: () => ({
    getNodes: { value: graphNodes },
    getViewport: () => ({ zoom: 1 }),
    screenToFlowCoordinate: (point: { x: number; y: number }) => point,
  }),
}))

beforeEach(() => {
  vi.stubGlobal('matchMedia', () => ({ matches: false, addEventListener: vi.fn() }))
  setActivePinia(createPinia())
})

afterEach(() => {
  vi.unstubAllGlobals()
  graphNodes.length = 0
})

describe('flow moves keep the secondary text with its node', () => {
  function setup() {
    const store = useDiagramStore()
    store.loadFromSpec(
      {
        title: 'Trip',
        steps: ['A', 'B', 'C'],
        substeps: [
          { step: 'A', substeps: ['a1', 'a2'] },
          { step: 'B', substeps: ['b1'] },
        ],
        secondary: {
          steps: ['甲', '乙', '丙'],
          substeps: [{ substeps: ['甲一', ''] }, { substeps: ['乙一'] }, { substeps: [] }],
        },
      },
      'flow_map'
    )
    const byText = (text: string) => {
      const node = store.data?.nodes.find((n) => n.text === text)
      if (!node) throw new Error(`Missing ${text}`)
      return node
    }
    return { store, byText }
  }

  it.each([
    ['a1', 'a2'],
    ['a1', 'b1'],
    ['a1', 'B'],
    ['a1', 'C'],
    ['A', 'B'],
  ])('moves %s onto %s without shifting glosses', (from, to) => {
    const { store, byText } = setup()
    const original = store.data?.nodes.map(({ id, text, textSecondary }) => ({
      id,
      text,
      textSecondary,
    }))
    expect(store.moveNodeBySwap(byText(from).id, byText(to).id)).toBe(true)
    for (const entry of original ?? []) {
      expect(byText(entry.text ?? '')).toMatchObject({ id: entry.id })
      expect(byText(entry.text ?? '').textSecondary).toBe(entry.textSecondary)
    }
    if (from === 'A') expect(byText('A').data?.stepIndex).toBe(1)
    else if (to === 'a2') expect(byText(from).data?.substepIndex).toBe(1)
    else expect(byText(from).data?.parentStepId).toBe(byText(to === 'b1' ? 'B' : to).id)
  })
})

describe('flow insertion sides', () => {
  const rect = { left: 100, top: 200, width: 120, height: 50, right: 220, bottom: 250 }
  it.each([4, 5, 6, 7, 8, 9, 10, 15])('uses the visual sides of index %i', (stepIndex) => {
    const kind = resolveFlowMapAddSelectionKind({ type: 'flow', data: { stepIndex } })
    if (!kind) throw new Error('Missing step handles')
    const handles = layoutFlowMapAddHandles(kind, 'horizontal', rect)
    const rtl = (stepIndex >= 5 && stepIndex <= 9) || stepIndex === 15
    expect(handles.find((item) => item.left === 100)?.action).toBe(
      rtl ? 'step-after' : 'step-before'
    )
    expect(handles.find((item) => item.left === 220)?.action).toBe(
      rtl ? 'step-before' : 'step-after'
    )
    expect(layoutFlowMapAddHandles(kind, 'vertical', rect)[0]).toMatchObject({
      action: 'step-before',
      top: rect.top,
    })
  })

  it.each([
    { x: 110, type: 'after', preview: '98px', inserted: 5 },
    { x: 210, type: 'before', preview: '218px', inserted: 4 },
  ])('previews and applies the $type drop on a return row', ({ x, type, preview, inserted }) => {
    const store = useDiagramStore()
    store.loadFromSpec(
      { steps: ['A', 'B', 'C', 'D', 'E', 'F', 'G'], substeps: [{ step: 'F', substeps: ['f1'] }] },
      'flow_map'
    )
    const steps = orderFlowStepNodes(store.data?.nodes ?? [])
    const source = steps[0].id
    const target = steps[5].id
    const child = store.data?.nodes.find((n) => n.text === 'f1')
    if (!child) throw new Error('Missing substep')
    // The touch hit padding overlaps the preceding row and the smaller child.
    graphNodes.push(
      { id: source, position: { x: 0, y: 0 } } as GraphNode,
      {
        id: steps[4].id,
        position: { x: 100, y: 110 },
        dimensions: { width: 120, height: 50 },
      } as GraphNode,
      {
        id: child.id,
        position: { x: 120, y: 290 },
        dimensions: { width: 80, height: 32 },
      } as GraphNode,
      {
        id: target,
        position: { x: 100, y: 200 },
        dimensions: { width: 120, height: 50 },
      } as GraphNode
    )
    const Probe = defineComponent({
      setup() {
        const drag = useBranchMoveDrag()
        const previewStyle = () => {
          const drop = drag.state.value.dropTarget
          return drop ? getDropTargetStyle(() => graphNodes, drop) : null
        }
        return { drag, previewStyle }
      },
      render: () => h('div'),
    })
    const app = createApp(Probe)
    const probe = app.mount(document.createElement('div')) as InstanceType<typeof Probe>
    try {
      probe.drag.onBranchMovePointerDown(source, false, 0, 0, false, 0)
      document.dispatchEvent(new MouseEvent('mousemove', { clientX: x, clientY: 225 }))
      expect(probe.drag.state.value.dropTarget).toEqual({ type, nodeId: target })
      expect(probe.previewStyle()?.left).toBe(preview)
      document.dispatchEvent(new MouseEvent('mouseup'))
      expect(orderFlowStepNodes(store.data?.nodes ?? [])[inserted].id).toBe(source)
    } finally {
      app.unmount()
    }
  })
})
