import { createPinia, setActivePinia } from 'pinia'

import { beforeEach, describe, expect, it, vi } from 'vitest'

import { loadMindMapSpec, nodesAndConnectionsToMindMapSpec } from '@/stores/specLoader/mindMap'
import { useUIStore } from '@/stores/ui'
import type { DiagramData } from '@/types'
import {
  buildMindMapBranchAsDiagramSpec,
  canSaveMindMapNodeAsDiagram,
} from '@/utils/mindMapBranchAsDiagramSpec'
import { mindMapLocationPathKey } from '@/utils/mindMapLocation'

function diagramFromSpec(spec: Record<string, unknown>): DiagramData {
  const loaded = loadMindMapSpec(spec, { canvasMode: 'v2' })
  return {
    type: 'mind_map',
    nodes: loaded.nodes,
    connections: loaded.connections,
  }
}

function branchIdByText(data: DiagramData, text: string): string {
  const node = data.nodes.find((item) => item.text === text && item.id !== 'topic')
  if (!node) throw new Error(`missing branch ${text}`)
  return node.id
}

describe('mind map branch as diagram spec', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
    vi.stubGlobal('localStorage', {
      getItem: vi.fn(() => null),
      setItem: vi.fn(),
      removeItem: vi.fn(),
      clear: vi.fn(),
      length: 0,
      key: vi.fn(() => null),
    })
    vi.stubGlobal(
      'matchMedia',
      vi.fn(() => ({
        matches: false,
        media: '',
        onchange: null,
        addListener: vi.fn(),
        removeListener: vi.fn(),
        addEventListener: vi.fn(),
        removeEventListener: vi.fn(),
        dispatchEvent: vi.fn(),
      }))
    )
    useUIStore().mindMapCanvasMode = 'v2'
  })

  it('allows topic and branch nodes, and skips summary nodes', () => {
    expect(canSaveMindMapNodeAsDiagram({ id: 'topic', type: 'topic' })).toBe(true)
    expect(canSaveMindMapNodeAsDiagram({ id: 'branch-1', type: 'branch' })).toBe(true)
    expect(canSaveMindMapNodeAsDiagram({ id: 'uuid-node', data: { nodeType: 'branch' } })).toBe(
      true
    )
    expect(canSaveMindMapNodeAsDiagram({ id: 'smry:1', type: 'summary' })).toBe(false)
    expect(canSaveMindMapNodeAsDiagram({ id: 'ring', type: 'boundary' })).toBe(false)
  })

  it('promotes a branch and its children into a new mind map', () => {
    const data = diagramFromSpec({
      topic: '整图',
      children: [
        {
          text: '教学设计',
          children: [{ text: '目标' }, { text: '活动', children: [{ text: '导入' }] }],
        },
        { text: '评价' },
      ],
    })
    const branchId = branchIdByText(data, '教学设计')
    const extracted = buildMindMapBranchAsDiagramSpec(data, branchId)
    expect(extracted).not.toBeNull()
    if (!extracted) return

    expect(extracted.title).toBe('教学设计')
    const tree = nodesAndConnectionsToMindMapSpec(
      extracted.spec.nodes as DiagramData['nodes'],
      extracted.spec.connections as DiagramData['connections']
    )
    expect(tree.topic).toBe('教学设计')
    const childTexts = [...tree.rightBranches, ...tree.leftBranches].map((branch) => branch.text)
    expect(childTexts.sort()).toEqual(['目标', '活动'].sort())
    const activity = [...tree.rightBranches, ...tree.leftBranches].find(
      (branch) => branch.text === '活动'
    )
    expect(activity?.children?.map((child) => child.text)).toEqual(['导入'])
    expect(data.nodes.some((node) => node.text === '评价')).toBe(true)
    expect(extracted.spec.topic).toBeUndefined()
    expect(extracted.spec.children).toBeUndefined()
    expect(extracted.spec.leftBranches).toBeUndefined()
    expect(extracted.spec.rightBranches).toBeUndefined()
  })

  it('saves a leaf node as a topic-only mind map', () => {
    const data = diagramFromSpec({
      topic: '整图',
      children: [{ text: '叶子' }],
    })
    const extracted = buildMindMapBranchAsDiagramSpec(data, branchIdByText(data, '叶子'))
    expect(extracted?.title).toBe('叶子')
    const tree = nodesAndConnectionsToMindMapSpec(
      extracted?.spec.nodes as DiagramData['nodes'],
      extracted?.spec.connections as DiagramData['connections']
    )
    expect(tree.topic).toBe('叶子')
    expect(tree.leftBranches).toEqual([])
    expect(tree.rightBranches).toEqual([])
  })

  it('copies the whole map when the topic is chosen', () => {
    const data = diagramFromSpec({
      topic: '整图',
      children: [{ text: '分支甲' }, { text: '分支乙' }],
    })
    const extracted = buildMindMapBranchAsDiagramSpec(data, 'topic')
    expect(extracted?.title).toBe('整图')
    const tree = nodesAndConnectionsToMindMapSpec(
      extracted?.spec.nodes as DiagramData['nodes'],
      extracted?.spec.connections as DiagramData['connections']
    )
    expect(tree.topic).toBe('整图')
    const childTexts = [...tree.rightBranches, ...tree.leftBranches].map((branch) => branch.text)
    expect(childTexts.sort()).toEqual(['分支甲', '分支乙'].sort())
  })

  it('remaps adornments from the extracted branch onto the new topic path', () => {
    const data = diagramFromSpec({
      topic: '整图',
      children: [{ text: '带图标', children: [{ text: '子项' }] }],
    })
    const branchId = branchIdByText(data, '带图标')
    const oldPath = mindMapLocationPathKey(branchId, data.connections, { nodes: data.nodes })
    expect(oldPath).toBeTruthy()
    if (!oldPath) return
    data._mindmap_adornments = { [oldPath]: { icon: '★' } }

    const extracted = buildMindMapBranchAsDiagramSpec(data, branchId)
    expect(extracted?.spec._mindmap_adornments).toEqual({ topic: { icon: '★' } })
  })

  it('remaps adornments from leftover positional ids onto the new topic', () => {
    const data: DiagramData = {
      type: 'mind_map',
      nodes: [
        { id: 'topic', text: '整图', type: 'topic', position: { x: 0, y: 0 } },
        {
          id: 'branch-r-1-0',
          text: '教学设计',
          type: 'branch',
          position: { x: 0, y: 0 },
          data: { mindMapSide: 'right', mindMapDepth: 1 },
        },
        {
          id: 'branch-r-2-0',
          text: '目标',
          type: 'branch',
          position: { x: 0, y: 0 },
          data: { mindMapSide: 'right', mindMapDepth: 2 },
        },
      ],
      connections: [
        { id: 'e1', source: 'topic', target: 'branch-r-1-0' },
        { id: 'e2', source: 'branch-r-1-0', target: 'branch-r-2-0' },
      ],
      _mindmap_adornments: { 'r/0': { icon: '★' } },
    }

    const extracted = buildMindMapBranchAsDiagramSpec(data, 'branch-r-1-0')
    expect(extracted?.spec._mindmap_adornments).toEqual({ topic: { icon: '★' } })
    expect(extracted?.spec.learning_sheet_baseline).toBeUndefined()
  })

  it('remaps a leftover child adornment onto the promoted subtree', () => {
    const data: DiagramData = {
      type: 'mind_map',
      nodes: [
        { id: 'topic', text: '整图', type: 'topic', position: { x: 0, y: 0 } },
        {
          id: 'branch-r-1-0',
          text: '教学设计',
          type: 'branch',
          position: { x: 0, y: 0 },
          data: { mindMapSide: 'right', mindMapDepth: 1 },
        },
        {
          id: 'branch-r-2-0',
          text: '目标',
          type: 'branch',
          position: { x: 0, y: 0 },
          data: { mindMapSide: 'right', mindMapDepth: 2 },
        },
      ],
      connections: [
        { id: 'e1', source: 'topic', target: 'branch-r-1-0' },
        { id: 'e2', source: 'branch-r-1-0', target: 'branch-r-2-0' },
      ],
      _mindmap_adornments: { 'r/0/0': { icon: '●' } },
    }

    const extracted = buildMindMapBranchAsDiagramSpec(data, 'branch-r-1-0')
    const nodes = extracted?.spec.nodes as DiagramData['nodes']
    const connections = extracted?.spec.connections as DiagramData['connections']
    const child = nodes.find((node) => node.text === '目标')
    expect(child).toBeTruthy()
    if (!child) return
    const childPath = mindMapLocationPathKey(child.id, connections, { nodes })
    expect(childPath).toBeTruthy()
    expect(extracted?.spec._mindmap_adornments).toEqual({ [childPath as string]: { icon: '●' } })
  })

  it('remaps collapsed descendants and paints default rainbow branch colors', () => {
    const data = diagramFromSpec({
      topic: '整图',
      _mindmap_theme: 'vibrantRose',
      children: [
        {
          text: '教学设计',
          children: [{ text: '目标' }, { text: '活动', children: [{ text: '导入' }] }],
        },
      ],
    })
    const branchId = branchIdByText(data, '教学设计')
    const activityId = branchIdByText(data, '活动')
    const activityPath = mindMapLocationPathKey(activityId, data.connections, { nodes: data.nodes })
    expect(activityPath).toBeTruthy()
    if (!activityPath) return
    data._collapsed_paths = [activityPath]
    data._mindmap_theme = 'vibrantRose'
    for (const node of data.nodes) {
      node.style = { ...(node.style ?? {}), backgroundColor: '#fecdd3', borderColor: '#e11d48' }
    }

    const extracted = buildMindMapBranchAsDiagramSpec(data, branchId)
    expect(extracted).not.toBeNull()
    if (!extracted) return
    expect(extracted.spec._mindmap_theme).toBe('rainbow')
    expect(extracted.spec._node_styles).toBeUndefined()
    expect(extracted.spec._mindmap_canvas).toBeUndefined()
    const collapsed = extracted.spec._collapsed_paths as string[]
    expect(collapsed).toHaveLength(1)
    expect(collapsed[0]).not.toBe(activityPath)

    const nodes = extracted.spec.nodes as DiagramData['nodes']
    const goal = nodes.find((node) => node.text === '目标')
    const activity = nodes.find((node) => node.text === '活动')
    expect(goal?.style?.borderColor).toBeTruthy()
    expect(activity?.style?.borderColor).toBeTruthy()
    expect(goal?.style?.borderColor).not.toBe(activity?.style?.borderColor)
    expect(goal?.style?.borderColor).not.toBe('#e11d48')
  })

  it('keeps a hidden learning-sheet child blank in the extracted diagram', () => {
    const data = diagramFromSpec({
      topic: '整图',
      children: [{ text: '教学设计', children: [{ text: '目标' }] }],
    })
    data.is_learning_sheet = true
    const child = data.nodes.find((node) => node.text === '目标')
    expect(child).toBeTruthy()
    if (!child) return
    child.data = { ...(child.data ?? {}), hidden: true, hiddenAnswer: '目标' }
    child.text = ''

    const extracted = buildMindMapBranchAsDiagramSpec(data, branchIdByText(data, '教学设计'))
    expect(extracted?.spec.is_learning_sheet).toBe(true)
    const extractedChild = (extracted?.spec.nodes as DiagramData['nodes']).find(
      (node) => node.data?.hiddenAnswer === '目标'
    )
    expect(extractedChild?.text).toBe('')
    expect(extracted?.spec.hiddenAnswers).toEqual(['目标'])
  })

  it('keeps a blanked branch blank after it becomes the new topic', () => {
    const data = diagramFromSpec({
      topic: '整图',
      children: [{ text: '教学设计', children: [{ text: '目标' }] }],
    })
    data.is_learning_sheet = true
    const branch = data.nodes.find((node) => node.text === '教学设计')
    expect(branch).toBeTruthy()
    if (!branch) return
    branch.data = { ...(branch.data ?? {}), hidden: true, hiddenAnswer: '教学设计' }
    branch.text = ''

    const extracted = buildMindMapBranchAsDiagramSpec(data, branch.id)
    expect(extracted?.title).toBe('教学设计')
    const topic = (extracted?.spec.nodes as DiagramData['nodes']).find(
      (node) => node.id === 'topic'
    )
    expect(topic?.text).toBe('')
    expect(topic?.data?.hiddenAnswer).toBe('教学设计')
    expect(extracted?.spec.hiddenAnswers).toEqual(['教学设计'])
  })

  it('returns null for summary nodes', () => {
    const data = diagramFromSpec({
      topic: '整图',
      children: [{ text: '分支' }],
    })
    data.nodes.push({
      id: 'smry:1',
      text: '概要',
      type: 'summary',
      position: { x: 0, y: 0 },
    })
    expect(buildMindMapBranchAsDiagramSpec(data, 'smry:1')).toBeNull()
  })
})
