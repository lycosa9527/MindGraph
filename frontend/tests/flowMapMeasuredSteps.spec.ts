import { describe, expect, it } from 'vitest'

import {
  DEFAULT_CENTER_X,
  FLOW_MIN_STEP_SPACING,
  FLOW_SUBSTEP_OFFSET_X,
} from '@/composables/diagrams/layoutConfig'
import { loadFlowMapSpec, recalculateFlowMapLayout } from '@/stores/specLoader/flowMap'
import type { DiagramNode } from '@/types'

function position(nodes: DiagramNode[], id: string) {
  const point = nodes.find((node) => node.id === id)?.position
  if (!point) throw new Error(`Missing position for ${id}`)
  return point
}

describe('flow image steps', () => {
  const dimensions = { a: { width: 180, height: 144 }, child: { width: 80, height: 32 } }
  const adornments = { a: { imageUrl: '/a.png' } }

  function load(orientation: string, children = ['child']) {
    return loadFlowMapSpec({
      title: 'Trip',
      orientation,
      substepArrangement: 'row',
      steps: [
        { id: 'a', text: 'A' },
        { id: 'b', text: 'B' },
      ],
      substeps: [{ stepId: 'a', substeps: children.map((id) => ({ id, text: id })) }],
    }).nodes
  }

  it('keeps a measured image clear of the next step and centered above a short row', () => {
    const nodes = recalculateFlowMapLayout(load('horizontal'), dimensions, adornments)
    const step = position(nodes, 'a')
    expect(position(nodes, 'b').x - step.x - 180).toBe(FLOW_MIN_STEP_SPACING)
    expect(position(nodes, 'child').x + 40).toBe(step.x + 90)
    expect(recalculateFlowMapLayout(nodes, dimensions, adornments)).toEqual(nodes)
  })

  it('centers the actual image box even when the child row is wider', () => {
    const nodes = recalculateFlowMapLayout(
      load('horizontal', ['child', 'other']),
      { ...dimensions, other: { width: 160, height: 32 } },
      adornments
    )
    const edges = position(nodes, 'child').x + position(nodes, 'other').x + 160
    expect(position(nodes, 'a').x + 90).toBeCloseTo(edges / 2, 0)
  })

  it('places the child beyond the measured right edge on a vertical spine', () => {
    const nodes = recalculateFlowMapLayout(load('vertical'), dimensions, adornments)
    const step = position(nodes, 'a')
    expect(step.x + 90).toBe(DEFAULT_CENTER_X)
    expect(position(nodes, 'child').x - step.x - 180).toBe(FLOW_SUBSTEP_OFFSET_X)
  })

  it.each(['horizontal', 'vertical'])('ignores stale stretch in a plain %s step', (orientation) => {
    const nodes = load(orientation)
    const plain = recalculateFlowMapLayout(nodes, { child: dimensions.child })
    const stretched = recalculateFlowMapLayout(nodes, {
      child: dimensions.child,
      a: { width: 400, height: 48 },
    })
    for (const id of ['a', 'b', 'child']) {
      expect(position(stretched, id).x).toBe(position(plain, id).x)
    }
  })
})

describe('legacy flow substep pins', () => {
  it.each([
    { steps: ['A', 'A'], expected: 1 },
    {
      steps: [
        { id: 'flow-step-0', text: 'A' },
        { id: 'flow-step-1', text: 'A' },
      ],
      expected: 1,
    },
    {
      steps: [
        { id: 'flow-step-1', text: 'A' },
        { id: 'flow-step-0', text: 'A' },
      ],
      expected: 0,
    },
  ])(
    'matches the original step ID before reminting, then its address: $expected',
    ({ steps, expected }) => {
      const { nodes, connections } = loadFlowMapSpec({
        steps,
        substeps: [{ step: 'A', stepId: 'flow-step-1', substeps: ['detail'] }],
      })
      const step = nodes.filter((node) => node.type === 'flow')[expected]
      const child = nodes.find((node) => node.type === 'flowSubstep')
      expect(step.id).not.toMatch(/^flow-step-/)
      expect(child?.data?.parentStepId).toBe(step.id)
      expect(connections.find((edge) => edge.target === child?.id)?.source).toBe(step.id)
    }
  )
})
