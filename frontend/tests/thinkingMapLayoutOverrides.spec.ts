import { createPinia, setActivePinia } from 'pinia'

import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { diagramRibbonCapabilities } from '@/canvas-ribbon/diagramRibbonCapabilities'
import {
  bindThinkingMapLayoutReader,
  readCircleMapLayout,
  readTreeMapLayout,
  resolveCircleMapLayout,
  resolveTreeMapLayout,
  sanitizeThinkingMapLayoutOverrides,
  withThinkingMapLayoutScope,
} from '@/config/thinkingMapLayoutOverrides'
import { useDiagramStore } from '@/stores/diagram'
import { loadSpecForDiagramType } from '@/stores/specLoader'
import { readDoubleBubbleRole } from '@/utils/doubleBubbleMapIdentity'
import { measureTreeMapNodeBox } from '@/utils/treeMapNodeBox'

function bindEditorLayoutReader(): void {
  bindThinkingMapLayoutReader(() => {
    const session = useDiagramStore()
    return {
      type: session.type ?? null,
      layout: session.data?._diagram_layout,
    }
  })
}

const LONG = 'This category label is long enough to wrap on the default tree column width'

describe('thinking map layout overrides', () => {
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

  it('shows Advanced on every thinking map and keeps concept maps off', () => {
    expect(diagramRibbonCapabilities('circle_map', false).advancedLayout).toBe(true)
    expect(diagramRibbonCapabilities('bubble_map', false).advancedLayout).toBe(true)
    expect(diagramRibbonCapabilities('double_bubble_map', false).advancedLayout).toBe(true)
    expect(diagramRibbonCapabilities('tree_map', false).advancedLayout).toBe(true)
    expect(diagramRibbonCapabilities('brace_map', false).advancedLayout).toBe(true)
    expect(diagramRibbonCapabilities('flow_map', false).advancedLayout).toBe(true)
    expect(diagramRibbonCapabilities('multi_flow_map', false).advancedLayout).toBe(true)
    expect(diagramRibbonCapabilities('bridge_map', false).advancedLayout).toBe(true)
    expect(diagramRibbonCapabilities('concept_map', false).advancedLayout).toBe(false)
    expect(diagramRibbonCapabilities('mindmap', true).advancedLayout).toBe(true)
  })

  it('keeps today defaults when the spec has no layout extras', () => {
    expect(resolveTreeMapLayout(undefined).wrap).toBe(200)
    expect(resolveCircleMapLayout(undefined).contextWrap).toBe(140)
    expect(sanitizeThinkingMapLayoutOverrides('tree_map', { wrap: 12, unknown: 9 })).toEqual({
      wrap: 80,
    })
  })

  it('does not apply one thinking map’s knobs to another type', () => {
    bindThinkingMapLayoutReader(() => ({
      type: 'circle_map',
      layout: { wrap: 80, contextWrap: 80 },
    }))
    expect(readTreeMapLayout().wrap).toBe(200)
    expect(readCircleMapLayout().contextWrap).toBe(80)
    const treeWidth = measureTreeMapNodeBox(LONG, { role: 'category', fontSize: 16 }).width
    bindThinkingMapLayoutReader(() => ({
      type: 'tree_map',
      layout: { wrap: 80 },
    }))
    expect(readTreeMapLayout().wrap).toBe(80)
    expect(measureTreeMapNodeBox(LONG, { role: 'category', fontSize: 16 }).width).toBeLessThan(
      treeWidth
    )
  })

  it('narrows a tree category when wrap drops, and leaves the default golden size alone', () => {
    const spec = {
      topic: 'Topic',
      children: [{ text: LONG, children: [{ text: 'Leaf' }] }],
    }
    const plain = loadSpecForDiagramType(spec, 'tree_map')
    const tight = loadSpecForDiagramType({ ...spec, _diagram_layout: { wrap: 80 } }, 'tree_map')
    const plainWidth = Number(plain.nodes.find((node) => node.text === LONG)?.style?.width ?? 0)
    const tightWidth = Number(tight.nodes.find((node) => node.text === LONG)?.style?.width ?? 0)
    expect(plainWidth).toBeGreaterThan(0)
    expect(tightWidth).toBeLessThan(plainWidth)
    const again = loadSpecForDiagramType(spec, 'tree_map')
    expect(Number(again.nodes.find((node) => node.text === LONG)?.style?.width ?? 0)).toBe(
      plainWidth
    )
  })

  it('round-trips _diagram_layout through save and load', () => {
    const store = useDiagramStore()
    store.loadFromSpec(
      {
        topic: 'Topic',
        children: [{ text: 'Category', children: [{ text: 'Leaf' }] }],
        _diagram_layout: { wrap: 120, columnGap: 40 },
      },
      'tree_map'
    )
    expect(store.data?._diagram_layout).toEqual({ wrap: 120, columnGap: 40 })
    expect(store.getSpecForSave()?._diagram_layout).toEqual({ wrap: 120, columnGap: 40 })

    store.setThinkingMapLayoutKnob('leafGap', 4)
    const saved = store.getSpecForSave()
    expect(saved?._diagram_layout).toMatchObject({ wrap: 120, columnGap: 40, leafGap: 4 })

    store.loadFromSpec(saved ?? {}, 'tree_map')
    expect(store.data?._diagram_layout).toMatchObject({ leafGap: 4 })

    store.applyThinkingMapLayout(null)
    expect(store.getSpecForSave()?._diagram_layout).toBeUndefined()
  })

  it('does not write mind-map layout extras onto a thinking map save', () => {
    const store = useDiagramStore()
    store.loadFromSpec(
      {
        topic: 'Topic',
        context: ['A', 'B'],
        _diagram_layout: { contextWrap: 100 },
        _mindmap_layout: { branchWrap: 80 },
      },
      'circle_map'
    )
    const saved = store.getSpecForSave()
    expect(saved?._diagram_layout).toEqual({ contextWrap: 100 })
    expect(saved?._mindmap_layout).toBeUndefined()
  })

  it('restacks a double bubble map when column spacing or capsule height changes', () => {
    const store = useDiagramStore()
    store.loadFromSpec(
      {
        left: 'Apple',
        right: 'Banana',
        similarities: ['fruit', 'sweet'],
        leftDifferences: ['red'],
        rightDifferences: ['yellow'],
      },
      'double_bubble_map'
    )
    const leftTopic = store.data?.nodes.find((node) => node.id === 'left-topic')
    const similarity = store.data?.nodes.find((node) => readDoubleBubbleRole(node) === 'similarity')
    const defaultGap =
      (similarity?.position.x ?? 0) - ((leftTopic?.position.x ?? 0) + (leftTopic?.style?.size ?? 0))
    const defaultHeight = similarity?.style?.height ?? 0

    store.setThinkingMapLayoutKnob('columnSpacing', 20)
    const tightTopic = store.data?.nodes.find((node) => node.id === 'left-topic')
    const tightSim = store.data?.nodes.find((node) => readDoubleBubbleRole(node) === 'similarity')
    const tightGap =
      (tightSim?.position.x ?? 0) - ((tightTopic?.position.x ?? 0) + (tightTopic?.style?.size ?? 0))
    expect(tightGap).toBeLessThan(defaultGap)

    store.setThinkingMapLayoutKnob('capsuleHeightCap', 36)
    const capped = store.data?.nodes.find((node) => readDoubleBubbleRole(node) === 'similarity')
    expect(capped?.style?.height ?? 0).toBeLessThanOrEqual(36)
    expect(capped?.style?.height ?? 0).toBeLessThanOrEqual(defaultHeight)
  })

  it('uses load scope so a spec layout applies before the session is bound', () => {
    bindThinkingMapLayoutReader(() => null)
    const width = withThinkingMapLayoutScope(
      'tree_map',
      { wrap: 80 },
      () => measureTreeMapNodeBox(LONG, { role: 'category', fontSize: 16 }).width
    )
    const plain = measureTreeMapNodeBox(LONG, { role: 'category', fontSize: 16 }).width
    expect(width).toBeLessThan(plain)
  })
})
