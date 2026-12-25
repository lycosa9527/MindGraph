import { createPinia, setActivePinia } from 'pinia'

import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import {
  DEFAULT_MIND_MAP_LAYOUT,
  bindMindMapLayoutReader,
  compactMindMapLayoutOverrides,
  readMindMapLayoutForMeasure,
  resolveMindMapLayout,
  sanitizeMindMapLayoutOverrides,
  withMindMapLayoutScope,
} from '@/config/mindMapLayoutOverrides'
import { useDiagramStore } from '@/stores/diagram'
import { loadMindMapSpec } from '@/stores/specLoader/mindMap'
import { estimateNodeWidthForCanvasMode } from '@/stores/specLoader/mindMapMeasurements'
import { loadTreeMapSpec } from '@/stores/specLoader/treeMap'
import { buildMindMapVectorSnapshot } from '@/utils/diagramMindMapVectorModel'
import { buildMindMapVectorSvg } from '@/utils/diagramMindMapVectorSvg'
import { resolveMindMapBranchTextMaxWidthPx } from '@/utils/mindMapTextWrap'
import { must } from '@/utils/must'

function bindEditorLayoutReader(): void {
  bindMindMapLayoutReader(() => {
    const session = useDiagramStore()
    return {
      type: session.type ?? null,
      mindMapCanvasMode: String(session.mindMapCanvasMode ?? 'v2'),
      layout: session.data?._mindmap_layout,
    }
  })
}

const SHORT = 'Hi'
const LONG = 'This label is long enough to wrap on the default branch column width'

function childWidth(spec: Record<string, unknown>, label: string): number {
  const { nodes } = loadMindMapSpec(spec, { canvasMode: 'v2' })
  const child = nodes.find((node) => node.text === label && node.id !== 'topic')
  return Number(child?.data?.estimatedWidth ?? 0)
}

describe('mind map layout overrides', () => {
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

  it('keeps today defaults when the spec has no layout extras', () => {
    expect(resolveMindMapLayout(undefined)).toEqual(DEFAULT_MIND_MAP_LAYOUT)
    expect(sanitizeMindMapLayoutOverrides({ branchWrap: 12, unknown: 9 })).toEqual({
      branchWrap: 80,
    })
    expect(compactMindMapLayoutOverrides(DEFAULT_MIND_MAP_LAYOUT)).toBeUndefined()
  })

  it('does not apply mind-map knobs while a thinking map is open', () => {
    bindMindMapLayoutReader(() => ({
      type: 'tree_map',
      mindMapCanvasMode: 'v2',
      layout: { branchWrap: 80, minWidth: 48 },
    }))
    expect(readMindMapLayoutForMeasure()).toEqual(DEFAULT_MIND_MAP_LAYOUT)
    const treeWrap = resolveMindMapBranchTextMaxWidthPx('汉字汉字汉字汉字汉字汉字', 14)
    expect(treeWrap).toBeGreaterThan(80)
    bindMindMapLayoutReader(() => ({
      type: 'mindmap',
      mindMapCanvasMode: 'v2',
      layout: { branchWrap: 80 },
    }))
    expect(readMindMapLayoutForMeasure().branchWrap).toBe(80)
    expect(resolveMindMapBranchTextMaxWidthPx('汉字汉字汉字汉字汉字汉字', 14)).toBeLessThan(
      treeWrap
    )
  })

  it('shrinks short underline children when min width, pad, or wrap drop', () => {
    const base = {
      topic: 'Topic',
      children: [{ text: 'Branch', children: [{ text: SHORT }] }],
      _mindmap_diagram_style: 'classic',
    }
    const defaultWidth = childWidth(base, SHORT)
    expect(defaultWidth).toBeGreaterThanOrEqual(DEFAULT_MIND_MAP_LAYOUT.minWidth)

    const narrower = childWidth(
      {
        ...base,
        _mindmap_layout: { minWidth: 48, paddingX: 4 },
      },
      SHORT
    )
    expect(narrower).toBeLessThan(defaultWidth)

    const wrapped = childWidth(
      {
        topic: 'Topic',
        children: [{ text: 'Branch', children: [{ text: LONG }] }],
        _mindmap_diagram_style: 'classic',
      },
      LONG
    )
    const tighterWrap = childWidth(
      {
        topic: 'Topic',
        children: [{ text: 'Branch', children: [{ text: LONG }] }],
        _mindmap_diagram_style: 'classic',
        _mindmap_layout: { branchWrap: 80 },
      },
      LONG
    )
    expect(tighterWrap).toBeLessThan(wrapped)
  })

  it('round-trips _mindmap_layout through save and load, and keeps it on structural reload', () => {
    const store = useDiagramStore()
    store.loadFromSpec(
      {
        topic: 'Topic',
        children: [{ text: 'Branch', children: [{ text: SHORT }] }],
        _mindmap_layout: { minWidth: 60, branchWrap: 120 },
      },
      'mindmap'
    )
    expect(store.data?._mindmap_layout).toEqual({ minWidth: 60, branchWrap: 120 })
    expect(store.getSpecForSave()?._mindmap_layout).toEqual({ minWidth: 60, branchWrap: 120 })

    store.setMindMapLayoutKnob('paddingX', 6)
    const saved = store.getSpecForSave()
    expect(saved?._mindmap_layout).toMatchObject({ minWidth: 60, branchWrap: 120, paddingX: 6 })

    store.loadFromSpec(saved ?? {}, 'mindmap')
    expect(store.data?._mindmap_layout).toMatchObject({ paddingX: 6 })

    store.applyMindMapLayout(null)
    expect(store.getSpecForSave()?._mindmap_layout).toBeUndefined()
  })

  it('remeasures a live mind map after a wrap change', () => {
    const store = useDiagramStore()
    store.loadFromSpec(
      {
        topic: 'Topic',
        children: [{ text: LONG }],
      },
      'mindmap'
    )
    const before = store.data?.nodes.find((node) => node.text === LONG)?.data?.estimatedWidth
    store.setMindMapLayoutKnob('branchWrap', 80)
    const after = store.data?.nodes.find((node) => node.text === LONG)?.data?.estimatedWidth
    expect(Number(after)).toBeLessThan(Number(before))
  })

  it('scopes load-time measure so a saved wrap is used before the session is assigned', () => {
    const scoped = withMindMapLayoutScope(resolveMindMapLayout({ branchWrap: 80 }), () =>
      estimateNodeWidthForCanvasMode(LONG, 'branch-0', 'v2', 'underline')
    )
    const fallback = estimateNodeWidthForCanvasMode(LONG, 'branch-0', 'v2', 'underline')
    expect(scoped).toBeLessThan(fallback)
  })

  it('keeps layout overrides after a structural add, and a fresh mind map stays on defaults', () => {
    const store = useDiagramStore()
    store.loadFromSpec(
      {
        topic: 'Topic',
        children: [{ text: 'Branch', children: [{ text: SHORT }] }],
        _mindmap_layout: { minWidth: 60, branchWrap: 120 },
      },
      'mindmap'
    )
    const branchId = store.data?.nodes.find((node) => node.text === 'Branch')?.id
    expect(branchId).toBeTruthy()
    expect(store.addMindMapChild(branchId as string, 'New', { openInlineEdit: false })).toBe(true)
    expect(store.data?._mindmap_layout).toEqual({ minWidth: 60, branchWrap: 120 })

    store.loadFromSpec(
      {
        topic: 'Other',
        children: [{ text: 'Plain' }],
      },
      'mindmap'
    )
    expect(store.data?._mindmap_layout).toBeUndefined()
    expect(readMindMapLayoutForMeasure()).toEqual(DEFAULT_MIND_MAP_LAYOUT)
  })

  it('moves L1 columns when rank separation changes', () => {
    const spec = {
      topic: 'Topic',
      children: [{ text: 'Branch' }],
    }
    const defaultNodes = loadMindMapSpec(spec, { canvasMode: 'v2' }).nodes
    const wideNodes = loadMindMapSpec(
      { ...spec, _mindmap_layout: { rankSeparation: 80 } },
      { canvasMode: 'v2' }
    ).nodes
    const defaultTopic = defaultNodes.find((node) => node.id === 'topic')
    const defaultBranch = defaultNodes.find((node) => node.text === 'Branch')
    const wideTopic = wideNodes.find((node) => node.id === 'topic')
    const wideBranch = wideNodes.find((node) => node.text === 'Branch')
    const defaultGap = Math.abs((defaultBranch?.position.x ?? 0) - (defaultTopic?.position.x ?? 0))
    const wideGap = Math.abs((wideBranch?.position.x ?? 0) - (wideTopic?.position.x ?? 0))
    expect(wideGap).toBeGreaterThan(defaultGap)
  })

  it('does not change tree-map boxes when a leftover mind-map layout is present', () => {
    bindMindMapLayoutReader(() => ({
      type: 'tree_map',
      mindMapCanvasMode: 'v2',
      layout: { branchWrap: 80, minWidth: 48, paddingX: 4 },
    }))
    const treeSpec = {
      root: {
        text: 'Topic',
        children: [{ text: 'Category', children: [{ text: 'Leaf' }] }],
      },
    }
    const plain = loadTreeMapSpec(treeSpec)
    const leftover = loadTreeMapSpec({
      ...treeSpec,
      _mindmap_layout: { branchWrap: 80, minWidth: 48, paddingX: 4 },
    })
    const plainLeaf = plain.nodes.find((node) => node.text === 'Leaf')
    const leftoverLeaf = leftover.nodes.find((node) => node.text === 'Leaf')
    expect(leftoverLeaf?.data?.estimatedWidth ?? leftoverLeaf?.style?.width).toBe(
      plainLeaf?.data?.estimatedWidth ?? plainLeaf?.style?.width
    )
    expect(readMindMapLayoutForMeasure()).toEqual(DEFAULT_MIND_MAP_LAYOUT)
  })

  it('paints vector connectors with the layout stroke', () => {
    const store = useDiagramStore()
    store.loadFromSpec(
      {
        topic: 'Topic',
        children: [{ text: 'Branch' }],
      },
      'mindmap'
    )
    store.setMindMapLayoutKnob('edgeStrokeWidth', 5)
    const snapshot = buildMindMapVectorSnapshot({
      canvasMode: 'v2',
      outlineWireframe: false,
      store: {
        type: store.type,
        data: store.data,
        mindMapNodeWidths: store.mindMapNodeWidths,
        mindMapNodeHeights: store.mindMapNodeHeights,
        nodeDimensions: store.nodeDimensions,
        mindMapTopicActualWidth: store.mindMapTopicActualWidth,
      },
    })
    const { svg } = buildMindMapVectorSvg(must(snapshot))
    expect(svg).toContain('stroke-width="5"')
  })
})
