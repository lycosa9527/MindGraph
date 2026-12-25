import { createPinia, setActivePinia } from 'pinia'

import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import {
  bindThinkingMapLayoutReader,
  readBraceMapLayout,
  thinkingMapLayoutKnobs,
} from '@/config/thinkingMapLayoutOverrides'
import { useDiagramStore } from '@/stores/diagram'
import { isBridgeMapPairNode } from '@/utils/bridgeMapIdentity'
import { readDoubleBubbleRole } from '@/utils/doubleBubbleMapIdentity'
import { isFlowMapStepNode } from '@/utils/flowMapIdentity'
import { isMultiFlowCauseNode } from '@/utils/multiFlowMapIdentity'

function bindEditorLayoutReader(): void {
  bindThinkingMapLayoutReader(() => {
    const session = useDiagramStore()
    return {
      type: session.type ?? null,
      layout: session.data?._diagram_layout,
    }
  })
}

const LONG =
  'This label is long enough that a narrower wrap cap has to break the line and change the box'
const SHORT = 'Hi'

type FlowNode = {
  id: string
  type?: string
  position: { x: number; y: number }
  data?: {
    style?: { size?: number; width?: number; height?: number }
    categoryIndex?: number
    leafIndex?: number
    stepIndex?: number
    pairIndex?: number
    position?: string
    groupIndex?: number
  }
  style?: { size?: number; width?: number; height?: number }
}

function nodes(): FlowNode[] {
  return useDiagramStore().vueFlowNodes as unknown as FlowNode[]
}

function nodeById(id: string): FlowNode {
  const found = nodes().find((node) => node.id === id)
  if (!found) throw new Error(`missing node ${id}`)
  return found
}

function box(node: FlowNode): { x: number; y: number; w: number; h: number } {
  const style = node.data?.style ?? node.style ?? {}
  return {
    x: node.position.x,
    y: node.position.y,
    w: Number(style.width ?? style.size ?? 0),
    h: Number(style.height ?? style.size ?? 0),
  }
}

function load(type: string, spec: Record<string, unknown>): void {
  useDiagramStore().loadFromSpec(spec, type as never)
}

function setKnob(key: string, value: number): void {
  useDiagramStore().setThinkingMapLayoutKnob(key, value)
}

function radialSpokes(): FlowNode[] {
  return nodes()
    .filter((node) => node.type === 'circle' && node.id !== 'topic')
    .sort((a, b) => (a.data?.groupIndex ?? 0) - (b.data?.groupIndex ?? 0))
}

function treeCats(): FlowNode[] {
  return nodes()
    .filter(
      (node) =>
        typeof node.data?.categoryIndex === 'number' && typeof node.data?.leafIndex !== 'number'
    )
    .sort((a, b) => (a.data?.categoryIndex ?? 0) - (b.data?.categoryIndex ?? 0))
}

function treeLeaves(): FlowNode[] {
  return nodes()
    .filter((node) => typeof node.data?.leafIndex === 'number')
    .sort((a, b) => (a.data?.leafIndex ?? 0) - (b.data?.leafIndex ?? 0))
}

function flowSteps(): FlowNode[] {
  return nodes()
    .filter((node) => isFlowMapStepNode(node))
    .sort((a, b) => (a.data?.stepIndex ?? 0) - (b.data?.stepIndex ?? 0))
}

function braceParts(): FlowNode[] {
  return nodes()
    .filter((node) => node.type === 'brace')
    .sort((a, b) => a.position.x - b.position.x || a.position.y - b.position.y)
}

function bridgeLefts(): FlowNode[] {
  return nodes()
    .filter((node) => isBridgeMapPairNode(node) && node.data?.position === 'left')
    .sort((a, b) => (a.data?.pairIndex ?? 0) - (b.data?.pairIndex ?? 0))
}

function bridgePair(index: number): { left: FlowNode; right: FlowNode } {
  const pair = nodes().filter((node) => isBridgeMapPairNode(node) && node.data?.pairIndex === index)
  const left = pair.find((node) => node.data?.position === 'left')
  const right = pair.find((node) => node.data?.position === 'right')
  if (!left || !right) throw new Error(`missing bridge pair ${index}`)
  return { left, right }
}

function requireNode(node: FlowNode | undefined, label: string): FlowNode {
  if (!node) throw new Error(`missing ${label}`)
  return node
}

describe('thinking map layout knobs take effect', () => {
  beforeEach(() => {
    vi.stubGlobal('matchMedia', () => ({
      matches: false,
      addEventListener: vi.fn(),
      removeEventListener: vi.fn(),
    }))
    setActivePinia(createPinia())
    bindEditorLayoutReader()
  })

  afterEach(() => {
    bindEditorLayoutReader()
    vi.unstubAllGlobals()
  })

  it('exposes a knob list for every thinking map', () => {
    expect(thinkingMapLayoutKnobs('circle_map').map((knob) => knob.key)).toEqual([
      'contextWrap',
      'minContextDiameter',
      'topicWrap',
      'topicContextGap',
      'outerMargin',
    ])
    expect(thinkingMapLayoutKnobs('bubble_map')).toHaveLength(4)
    expect(thinkingMapLayoutKnobs('double_bubble_map')).toHaveLength(4)
    expect(thinkingMapLayoutKnobs('tree_map')).toHaveLength(4)
    expect(thinkingMapLayoutKnobs('brace_map')).toHaveLength(6)
    expect(thinkingMapLayoutKnobs('flow_map')).toHaveLength(5)
    expect(thinkingMapLayoutKnobs('multi_flow_map')).toHaveLength(5)
    expect(thinkingMapLayoutKnobs('bridge_map')).toHaveLength(5)
  })

  it('applies every circle-map knob on the live canvas nodes', () => {
    load('circle_map', { topic: LONG, context: [LONG, SHORT, 'C'] })
    const topic0 = box(nodeById('topic'))
    const context0 = box(radialSpokes()[0])
    const ring0 = Math.hypot(context0.x - topic0.x, context0.y - topic0.y)
    const outer0 = box(nodeById('outer-boundary')).w

    setKnob('topicWrap', 120)
    expect(box(nodeById('topic')).w).not.toBe(topic0.w)

    setKnob('contextWrap', 80)
    expect(box(radialSpokes()[0]).w).not.toBe(context0.w)

    load('circle_map', { topic: 'T', context: ['A', 'B', 'C'] })
    const short0 = box(radialSpokes()[0]).w
    setKnob('minContextDiameter', 48)
    expect(box(radialSpokes()[0]).w).toBeLessThan(short0)

    load('circle_map', { topic: 'T', context: ['A', 'B', 'C'] })
    const t1 = box(nodeById('topic'))
    const c1 = box(radialSpokes()[0])
    const ring1 = Math.hypot(
      c1.x + c1.w / 2 - (t1.x + t1.w / 2),
      c1.y + c1.h / 2 - (t1.y + t1.h / 2)
    )
    const outer1 = box(nodeById('outer-boundary')).w
    setKnob('topicContextGap', 16)
    const t2 = box(nodeById('topic'))
    const c2 = box(radialSpokes()[0])
    const ring2 = Math.hypot(
      c2.x + c2.w / 2 - (t2.x + t2.w / 2),
      c2.y + c2.h / 2 - (t2.y + t2.h / 2)
    )
    expect(ring2).toBeLessThan(ring1)

    setKnob('outerMargin', 6)
    expect(box(nodeById('outer-boundary')).w).toBeLessThan(outer1)
    expect(ring0).toBeGreaterThan(0)
    expect(outer0).toBeGreaterThan(0)
  })

  it('applies every bubble-map knob on the live canvas nodes', () => {
    load('bubble_map', { topic: 'T', attributes: [LONG, 'B', 'C'] })
    const attr0 = box(radialSpokes()[0]).w
    setKnob('attributeWrap', 80)
    expect(box(radialSpokes()[0]).w).not.toBe(attr0)

    load('bubble_map', { topic: 'T', attributes: [SHORT, 'B'] })
    const short0 = box(radialSpokes()[0]).w
    setKnob('minAttributeRadius', 20)
    expect(box(radialSpokes()[0]).w).toBeLessThan(short0)

    load('bubble_map', { topic: 'Topic', attributes: ['A', 'B'] })
    const topic = box(nodeById('topic'))
    const attr = box(radialSpokes()[0])
    const gap0 = Math.hypot(
      attr.x + attr.w / 2 - (topic.x + topic.w / 2),
      attr.y + attr.h / 2 - (topic.y + topic.h / 2)
    )
    setKnob('topicRingGap', 16)
    const topic2 = box(nodeById('topic'))
    const attr2 = box(radialSpokes()[0])
    const gap1 = Math.hypot(
      attr2.x + attr2.w / 2 - (topic2.x + topic2.w / 2),
      attr2.y + attr2.h / 2 - (topic2.y + topic2.h / 2)
    )
    expect(gap1).toBeLessThan(gap0)

    load('bubble_map', {
      topic: 'T',
      attributes: ['A', 'B', 'C', 'D', 'E', 'F', 'G', 'H', 'I', 'J', 'K', 'L'],
    })
    const ringAttrs = radialSpokes()
    const a = box(ringAttrs[0])
    const b = box(ringAttrs[1])
    const sep0 = Math.hypot(a.x - b.x, a.y - b.y)
    setKnob('ringGap', 2)
    const ringAttrs2 = radialSpokes()
    const a2 = box(ringAttrs2[0])
    const b2 = box(ringAttrs2[1])
    expect(Math.hypot(a2.x - b2.x, a2.y - b2.y)).toBeLessThan(sep0)
  })

  it('applies every double-bubble knob on the live canvas nodes', () => {
    load('double_bubble_map', {
      left: 'Apple',
      right: 'Banana',
      similarities: ['fruit', 'sweet'],
      leftDifferences: ['red', 'crisp'],
      rightDifferences: ['yellow', 'soft'],
    })
    const leftTopic = box(nodeById('left-topic'))
    const sim = requireNode(
      nodes().find((node) => readDoubleBubbleRole(node) === 'similarity'),
      'similarity'
    )
    const gap0 = box(sim).x - (leftTopic.x + leftTopic.w)
    setKnob('columnSpacing', 16)
    const leftTopic2 = box(nodeById('left-topic'))
    const sim2 = requireNode(
      nodes().find((node) => readDoubleBubbleRole(node) === 'similarity'),
      'similarity'
    )
    expect(box(sim2).x - (leftTopic2.x + leftTopic2.w)).toBeLessThan(gap0)

    const sims = nodes().filter((node) => readDoubleBubbleRole(node) === 'similarity')
    const simPitch0 = Math.abs(box(sims[1]).y - box(sims[0]).y)
    setKnob('similarityGap', 4)
    const sims2 = nodes().filter((node) => readDoubleBubbleRole(node) === 'similarity')
    expect(Math.abs(box(sims2[1]).y - box(sims2[0]).y)).toBeLessThan(simPitch0)

    const diffs = nodes().filter((node) => readDoubleBubbleRole(node) === 'leftDiff')
    const diffPitch0 = Math.abs(box(diffs[1]).y - box(diffs[0]).y)
    setKnob('differenceGap', 4)
    const diffs2 = nodes().filter((node) => readDoubleBubbleRole(node) === 'leftDiff')
    expect(Math.abs(box(diffs2[1]).y - box(diffs2[0]).y)).toBeLessThan(diffPitch0)

    load('double_bubble_map', {
      left: LONG,
      right: LONG,
      similarities: [LONG],
      leftDifferences: [LONG],
      rightDifferences: [LONG],
    })
    const tall = requireNode(
      nodes().find((node) => readDoubleBubbleRole(node) === 'similarity'),
      'similarity'
    )
    const height0 = box(tall).h
    setKnob('capsuleHeightCap', 36)
    const capped = requireNode(
      nodes().find((node) => readDoubleBubbleRole(node) === 'similarity'),
      'similarity'
    )
    expect(box(capped).h).toBeLessThan(height0)
  })

  it('applies every tree-map knob on the live canvas nodes', () => {
    load('tree_map', {
      topic: 'Topic',
      children: [
        { text: LONG, children: [{ text: 'Leaf A' }, { text: 'Leaf B' }] },
        { text: 'Cat B', children: [{ text: 'Leaf C' }] },
      ],
    })
    const catNode = treeCats()[0]
    const width0 = box(catNode).w
    setKnob('wrap', 80)
    expect(box(treeCats()[0]).w).toBeLessThan(width0)

    load('tree_map', {
      topic: 'Topic',
      children: [{ text: 'Category', children: [{ text: 'Leaf' }] }],
    })
    const pad0 = box(treeCats()[0]).w
    setKnob('padX', 8)
    expect(box(treeCats()[0]).w).toBeLessThan(pad0)

    load('tree_map', {
      topic: 'Topic',
      children: [
        { text: 'Cat A', children: [{ text: 'Leaf A' }] },
        { text: 'Cat B', children: [{ text: 'Leaf B' }] },
      ],
    })
    const col0 = Math.abs(box(treeCats()[1]).x - box(treeCats()[0]).x)
    setKnob('columnGap', 16)
    expect(Math.abs(box(treeCats()[1]).x - box(treeCats()[0]).x)).toBeLessThan(col0)

    load('tree_map', {
      topic: 'Topic',
      children: [{ text: 'Cat A', children: [{ text: 'Leaf A' }, { text: 'Leaf B' }] }],
    })
    const leaf0 = Math.abs(box(treeLeaves()[1]).y - box(treeLeaves()[0]).y)
    setKnob('leafGap', 2)
    expect(Math.abs(box(treeLeaves()[1]).y - box(treeLeaves()[0]).y)).toBeLessThan(leaf0)
  })

  it('applies every brace-map knob on the live canvas nodes', () => {
    load('brace_map', {
      whole: 'Whole',
      parts: [{ name: LONG, subparts: [{ name: 'Sub A' }, { name: 'Sub B' }] }, { name: 'Part B' }],
    })
    const whole = () => nodeById('brace-whole')
    const subpartX = () => Math.max(...braceParts().map((node) => node.position.x))
    const partGap0 = subpartX()
    setKnob('partWrap', 120)
    expect(subpartX()).toBeLessThan(partGap0)

    load('brace_map', {
      whole: 'Whole',
      parts: [{ name: LONG, subparts: [{ name: 'Sub A' }] }, { name: 'Part B' }],
    })
    const maxGap0 = subpartX()
    setKnob('pillMaxWidth', 160)
    expect(subpartX()).toBeLessThan(maxGap0)

    load('brace_map', {
      whole: 'Whole',
      parts: [{ name: 'Part name', subparts: [{ name: 'Sub A' }] }, { name: 'Part B' }],
    })
    const padGap0 = subpartX()
    setKnob('padX', 6)
    expect(subpartX()).toBeLessThan(padGap0)

    load('brace_map', {
      whole: 'Whole',
      parts: [{ name: 'Part A' }, { name: 'Part B' }],
    })
    const col0 = box(braceParts()[0]).x - box(whole()).x
    setKnob('columnGap', 16)
    expect(box(braceParts()[0]).x - box(whole()).x).toBeLessThan(col0)

    load('brace_map', {
      whole: 'Whole',
      parts: [{ name: 'Part A' }, { name: 'Part B' }],
    })
    const sib0 = Math.abs(box(braceParts()[1]).y - box(braceParts()[0]).y)
    setKnob('siblingGap', 4)
    expect(Math.abs(box(braceParts()[1]).y - box(braceParts()[0]).y)).toBeLessThan(sib0)

    setKnob('braceStroke', 6)
    expect(readBraceMapLayout().braceStroke).toBe(6)
  })

  it('applies every flow-map knob on the live canvas nodes', () => {
    load('flow_map', {
      title: 'Flow',
      steps: ['One', 'Two', 'Three', 'Four', 'Five', 'Six'],
    })
    const wrapY0 = box(flowSteps()[5]).y
    setKnob('stepsPerRow', 2)
    expect(box(flowSteps()[2]).y).toBeGreaterThan(box(flowSteps()[0]).y)
    expect(wrapY0).toBeGreaterThan(0)

    load('flow_map', {
      title: 'Flow',
      steps: ['One', 'Two', 'Three', 'Four', 'Five', 'Six'],
    })
    setKnob('stepsPerRow', 3)
    const rowGap0 = box(flowSteps()[3]).y - box(flowSteps()[0]).y
    setKnob('rowGap', 24)
    expect(box(flowSteps()[3]).y - box(flowSteps()[0]).y).toBeLessThan(rowGap0)

    load('flow_map', { title: 'Flow', steps: ['One', 'Two', 'Three'] })
    const stepGap0 = box(flowSteps()[1]).x - box(flowSteps()[0]).x
    setKnob('stepGap', 12)
    expect(box(flowSteps()[1]).x - box(flowSteps()[0]).x).toBeLessThan(stepGap0)

    load('flow_map', { title: 'Flow', steps: [LONG, 'Two'] })
    const wrapGap0 = box(flowSteps()[1]).x - box(flowSteps()[0]).x
    setKnob('stepWrap', 100)
    expect(box(flowSteps()[1]).x - box(flowSteps()[0]).x).toBeLessThan(wrapGap0)

    load('flow_map', { title: 'Flow', steps: [LONG, 'Two'] })
    const maxGap0 = box(flowSteps()[1]).x - box(flowSteps()[0]).x
    setKnob('stepMaxWidth', 120)
    expect(box(flowSteps()[1]).x - box(flowSteps()[0]).x).toBeLessThan(maxGap0)

    load('flow_map', {
      title: 'Flow',
      steps: ['Go'],
      substepArrangement: 'row',
      substeps: [{ stepIndex: 0, substeps: ['Alpha', 'Bravo', 'Charlie', 'Delta', 'Echo'] }],
    })
    const stretched0 = box(flowSteps()[0]).w
    expect(stretched0).toBeGreaterThan(120)
    setKnob('stepMaxWidth', 120)
    expect(box(flowSteps()[0]).w).toBeLessThanOrEqual(120)
  })

  it('applies every multi-flow knob on the live canvas nodes', () => {
    load('multi_flow_map', {
      event: LONG,
      causes: [LONG, 'Cause B'],
      effects: ['Effect A'],
    })
    const cause = () =>
      requireNode(
        nodes().find((node) => isMultiFlowCauseNode(node)),
        'cause'
      )
    const event = () => nodeById('event')
    const causeW0 = box(cause()).w
    setKnob('causeEffectWrap', 100)
    expect(box(cause()).w).toBeLessThan(causeW0)

    load('multi_flow_map', {
      event: LONG,
      causes: ['Cause A'],
      effects: ['Effect A'],
    })
    const eventX0 = box(event()).x
    setKnob('eventWrap', 120)
    expect(box(event()).x).toBeGreaterThan(eventX0)

    load('multi_flow_map', {
      event: 'Event',
      causes: [SHORT],
      effects: [SHORT],
    })
    const minW0 = box(cause()).w
    setKnob('columnMinWidth', 200)
    expect(box(cause()).w).toBeGreaterThan(minW0)

    load('multi_flow_map', {
      event: 'Event',
      causes: ['Cause A'],
      effects: ['Effect A'],
    })
    const side0 = box(event()).x - box(cause()).x
    setKnob('sideSpacing', 80)
    expect(box(event()).x - box(cause()).x).toBeLessThan(side0)

    load('multi_flow_map', {
      event: 'Event',
      causes: ['Cause A', 'Cause B'],
      effects: ['Effect A'],
    })
    const causes = () => nodes().filter((node) => isMultiFlowCauseNode(node))
    const vert0 = Math.abs(box(causes()[1]).y - box(causes()[0]).y)
    setKnob('verticalGap', 4)
    expect(Math.abs(box(causes()[1]).y - box(causes()[0]).y)).toBeLessThan(vert0)
  })

  it('applies every bridge-map knob on the live canvas nodes', () => {
    load('bridge_map', {
      dimension: 'As',
      analogies: [
        { left: 'A1', right: 'B1' },
        { left: 'A2', right: 'B2' },
        { left: 'A3', right: 'B3' },
        { left: 'A4', right: 'B4' },
        { left: 'A5', right: 'B5' },
        { left: 'A6', right: 'B6' },
      ],
    })
    setKnob('pairsPerRow', 2)
    expect(box(bridgeLefts()[2]).y).toBeGreaterThan(box(bridgeLefts()[0]).y)

    load('bridge_map', {
      dimension: 'As',
      analogies: [
        { left: 'A1', right: 'B1' },
        { left: 'A2', right: 'B2' },
      ],
    })
    const pairGap0 = box(bridgeLefts()[1]).x - box(bridgeLefts()[0]).x
    setKnob('pairGap', 16)
    expect(box(bridgeLefts()[1]).x - box(bridgeLefts()[0]).x).toBeLessThan(pairGap0)

    load('bridge_map', {
      dimension: 'As',
      analogies: [
        { left: LONG, right: 'B1' },
        { left: 'A2', right: 'B2' },
      ],
    })
    const wrapGap0 = box(bridgeLefts()[1]).x - box(bridgeLefts()[0]).x
    setKnob('pairWrap', 160)
    expect(box(bridgeLefts()[1]).x - box(bridgeLefts()[0]).x).toBeLessThan(wrapGap0)

    load('bridge_map', {
      dimension: 'As',
      analogies: [{ left: 'A1', right: 'B1' }],
    })
    const first = bridgePair(0)
    const vert0 = box(first.right).y - box(first.left).y
    setKnob('pairVerticalGap', 2)
    const first2 = bridgePair(0)
    expect(box(first2.right).y - box(first2.left).y).toBeLessThan(vert0)

    load('bridge_map', {
      dimension: 'As',
      analogies: [
        { left: 'A1', right: 'B1' },
        { left: 'A2', right: 'B2' },
        { left: 'A3', right: 'B3' },
        { left: 'A4', right: 'B4' },
        { left: 'A5', right: 'B5' },
        { left: 'A6', right: 'B6' },
      ],
    })
    const row0 = box(bridgeLefts()[5]).y - box(bridgeLefts()[0]).y
    setKnob('rowGap', 24)
    expect(box(bridgeLefts()[5]).y - box(bridgeLefts()[0]).y).toBeLessThan(row0)
  })
})
