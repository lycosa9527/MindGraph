/**
 * WorkBuddy snapshots and edits stay pinpointed on every map type.
 */
import { createPinia, setActivePinia } from 'pinia'

import { beforeEach, describe, expect, it, vi } from 'vitest'

import { eventBus } from '@/composables/core/useEventBus'
import { executeWorkbuddyCanvasCommand } from '@/composables/workbuddy/workbuddyCanvasCommands'
import { workbuddyLiveSnapshot } from '@/composables/workbuddy/workbuddyCanvasSnapshot'
import { useDiagramStore } from '@/stores/diagram'
import type { DiagramType } from '@/types'

vi.mock('@/composables/mindMap/dragPracticeMode', () => ({
  isDragPracticeDiagramLocked: () => false,
}))

vi.mock('@/composables/mindMap/useDiagramSourceLock', () => ({
  peekDiagramSourceLock: () => ({
    lockedKind: null,
    lockMessage: '',
    isLocked: () => false,
    notifyLocked: vi.fn(),
  }),
}))

vi.mock('@/composables/core/notifications', () => ({
  notify: {
    successKey: vi.fn(),
    warningKey: vi.fn(),
    errorKey: vi.fn(),
    infoKey: vi.fn(),
  },
}))

vi.mock('@/composables/kitty/useDiagramWriteLock', () => ({
  isDiagramWriteLocked: () => false,
}))

type SnapshotNode = {
  id: string
  text: string
  role: string
  parent_id?: string
}

function stubMatchMedia(): void {
  vi.stubGlobal(
    'matchMedia',
    vi.fn(() => ({
      matches: false,
      media: '',
      addEventListener: vi.fn(),
      removeEventListener: vi.fn(),
      addListener: vi.fn(),
      removeListener: vi.fn(),
      dispatchEvent: vi.fn(),
    }))
  )
}

function load(
  type: DiagramType,
  spec: Record<string, unknown>
): ReturnType<typeof useDiagramStore> {
  const store = useDiagramStore()
  expect(store.loadFromSpec(spec, type, { emitLoaded: false })).toBe(true)
  return store
}

function snapshotNodes(): SnapshotNode[] {
  return workbuddyLiveSnapshot().nodes as SnapshotNode[]
}

function nodeByText(text: string): SnapshotNode {
  const found = snapshotNodes().find((node) => node.text === text)
  if (!found) throw new Error(`missing node ${text}`)
  return found
}

const MAPS: Array<{
  type: DiagramType
  spec: Record<string, unknown>
  roles: string[]
  groupKeys: string[]
}> = [
  {
    type: 'circle_map',
    spec: { topic: '苹果', context: ['红色', '圆形'] },
    roles: ['topic', 'boundary', 'context'],
    groupKeys: ['topic', 'boundary', 'contexts'],
  },
  {
    type: 'bubble_map',
    spec: { topic: '苹果', attributes: ['红色', '甜'] },
    roles: ['topic', 'attribute'],
    groupKeys: ['topic', 'attributes'],
  },
  {
    type: 'double_bubble_map',
    spec: {
      left: '咖啡',
      right: '茶叶',
      similarities: ['提神'],
      leftDifferences: ['烘焙'],
      rightDifferences: ['冲泡'],
    },
    roles: ['left_topic', 'right_topic', 'similarity', 'left_difference', 'right_difference'],
    groupKeys: [
      'left_topic',
      'right_topic',
      'similarities',
      'left_differences',
      'right_differences',
    ],
  },
  {
    type: 'tree_map',
    spec: {
      topic: '水果',
      children: [{ text: '浆果', children: [{ text: '草莓' }] }],
    },
    roles: ['topic', 'category', 'leaf'],
    groupKeys: ['topic', 'categories'],
  },
  {
    type: 'brace_map',
    spec: {
      whole: '汽车',
      parts: [{ name: '车轮', subparts: [{ name: '轮胎' }] }],
    },
    roles: ['whole', 'part', 'subpart'],
    groupKeys: ['whole', 'parts'],
  },
  {
    type: 'flow_map',
    spec: {
      title: '泡茶',
      steps: ['烧水', '冲泡'],
      substeps: [{ step: '烧水', stepIndex: 0, substeps: ['接水'] }],
    },
    roles: ['topic', 'step', 'substep'],
    groupKeys: ['topic', 'steps'],
  },
  {
    type: 'multi_flow_map',
    spec: { event: '下雨', causes: ['云层厚'], effects: ['地面湿'] },
    roles: ['event', 'cause', 'effect'],
    groupKeys: ['event', 'causes', 'effects'],
  },
  {
    type: 'bridge_map',
    spec: {
      relating_factor: '像',
      analogies: [{ left: '猫', right: '虎' }],
    },
    roles: ['dimension', 'pair_left', 'pair_right'],
    groupKeys: ['dimension', 'pairs'],
  },
  {
    type: 'mindmap',
    spec: {
      topic: '季节',
      children: [{ text: '春天', children: [{ text: '开花' }] }],
    },
    roles: ['topic', 'branch', 'child'],
    groupKeys: ['topic', 'branches'],
  },
  {
    type: 'concept_map',
    spec: {
      topic: '水循环',
      concepts: ['蒸发', '降水'],
      relationships: [{ from: '蒸发', to: '降水', label: '形成' }],
    },
    roles: ['topic', 'concept'],
    groupKeys: ['topic', 'concepts', 'relationships'],
  },
]

describe('workbuddy all-map node ids', () => {
  beforeEach(() => {
    stubMatchMedia()
    setActivePinia(createPinia())
  })

  it.each(MAPS)('loads ids, roles, and groups for $type', ({ type, spec, roles, groupKeys }) => {
    load(type, spec)
    const snapshot = workbuddyLiveSnapshot()
    const nodes = snapshot.nodes as SnapshotNode[]
    const ids = snapshot.node_ids as string[]
    expect(typeof snapshot.rev).toBe('string')
    expect(String(snapshot.rev).length).toBeGreaterThan(0)
    expect(ids.length).toBe(nodes.length)
    expect(ids.every((id) => typeof id === 'string' && id.length > 0)).toBe(true)
    expect(new Set(ids).size).toBe(ids.length)
    for (const role of roles) {
      expect(nodes.some((node) => node.role === role)).toBe(true)
    }
    const groups = snapshot.groups as Record<string, unknown>
    for (const key of groupKeys) {
      expect(groups[key]).toBeTruthy()
    }
  })

  it('updates a tree leaf by id and keeps the category parent', async () => {
    load('tree_map', {
      topic: '水果',
      children: [{ text: '浆果', children: [{ text: '草莓' }] }],
    })
    const leaf = nodeByText('草莓')
    const category = nodeByText('浆果')
    expect(leaf.parent_id).toBe(category.id)
    const result = await executeWorkbuddyCanvasCommand('update_node', {
      node: leaf.id,
      new_text: '蓝莓',
    })
    expect(result.ok).toBe(true)
    expect(result.snapshot?.node_ids).toContain(leaf.id)
    expect(nodeByText('蓝莓').id).toBe(leaf.id)
  })

  it('inserts a tree leaf under the category id', async () => {
    load('tree_map', {
      topic: '水果',
      children: [{ text: '浆果', children: [{ text: '草莓' }] }],
    })
    const category = nodeByText('浆果')
    const result = await executeWorkbuddyCanvasCommand('insert_action', {
      insert: 'leaf',
      parent_id: category.id,
      text: '蓝莓',
    })
    expect(result.ok).toBe(true)
    const created = nodeByText('蓝莓')
    expect(created.role).toBe('leaf')
    expect(created.parent_id).toBe(category.id)
  })

  it('inserts a flow substep by step id', async () => {
    load('flow_map', {
      title: '泡茶',
      steps: ['烧水', '冲泡'],
      substeps: [{ step: '烧水', stepIndex: 0, substeps: ['接水'] }],
    })
    const step = nodeByText('冲泡')
    const result = await executeWorkbuddyCanvasCommand('add_node', {
      insert: 'substep',
      parent_id: step.id,
      text: '倒水',
    })
    expect(result.ok).toBe(true)
    const created = nodeByText('倒水')
    expect(created.role).toBe('substep')
    expect(created.parent_id).toBe(step.id)
  })

  it('inserts a brace subpart under the part id', async () => {
    load('brace_map', {
      whole: '汽车',
      parts: [{ name: '车轮', subparts: [{ name: '轮胎' }] }],
    })
    const part = nodeByText('车轮')
    const result = await executeWorkbuddyCanvasCommand('insert_action', {
      insert: 'subpart',
      parent_id: part.id,
      text: '轮毂',
    })
    expect(result.ok).toBe(true)
    const created = nodeByText('轮毂')
    expect(created.role).toBe('subpart')
    expect(created.parent_id).toBe(part.id)
  })

  it('keeps mind-map tree parents when an association exists', async () => {
    const store = load('mindmap', {
      topic: '季节',
      children: [
        { text: '春天', children: [{ text: '开花' }] },
        { text: '夏天', children: [] },
      ],
    })
    const spring = nodeByText('春天')
    const summer = nodeByText('夏天')
    const bloom = nodeByText('开花')
    expect(bloom.parent_id).toBe(spring.id)
    store.addConnection(spring.id, summer.id, '对照', { edgeType: 'association' })
    expect(nodeByText('开花').parent_id).toBe(spring.id)
    const result = await executeWorkbuddyCanvasCommand('insert_action', {
      insert: 'child',
      parent_id: spring.id,
      text: '下雨',
    })
    expect(result.ok).toBe(true)
    expect(nodeByText('下雨').parent_id).toBe(spring.id)
  })

  it('returns candidate ids when a spoken label is ambiguous', async () => {
    load('bubble_map', { topic: '苹果', attributes: ['红色', '红色'] })
    const result = await executeWorkbuddyCanvasCommand('update_node', {
      node: '红色',
      new_text: '深红',
    })
    expect(result.ok).toBe(false)
    expect(result.error).toBe('node_ambiguous')
    expect(result.message).toContain('node_id')
    const ids = snapshotNodes()
      .filter((node) => node.text === '红色')
      .map((node) => node.id)
    expect(ids).toHaveLength(2)
    const retry = await executeWorkbuddyCanvasCommand('update_node', {
      node_id: ids[0],
      new_text: '深红',
    })
    expect(retry.ok).toBe(true)
    expect(nodeByText('深红').id).toBe(ids[0])
  })

  it('updates the reserved center for tree, brace, flow, and multi-flow', async () => {
    load('tree_map', { topic: '水果', children: [{ text: '浆果', children: [] }] })
    expect((await executeWorkbuddyCanvasCommand('update_center', { new_text: '干果' })).ok).toBe(
      true
    )
    expect(nodeByText('干果').id).toBe('tree-topic')

    load('brace_map', { whole: '汽车', parts: [{ name: '车轮', subparts: [] }] })
    expect((await executeWorkbuddyCanvasCommand('update_center', { new_text: '自行车' })).ok).toBe(
      true
    )
    expect(nodeByText('自行车').id).toBe('brace-whole')

    load('flow_map', { title: '泡茶', steps: ['烧水'], substeps: [] })
    expect((await executeWorkbuddyCanvasCommand('update_center', { new_text: '冲咖啡' })).ok).toBe(
      true
    )
    expect(nodeByText('冲咖啡').id).toBe('flow-topic')

    load('multi_flow_map', { event: '下雨', causes: ['云'], effects: ['湿'] })
    expect((await executeWorkbuddyCanvasCommand('update_center', { new_text: '下雪' })).ok).toBe(
      true
    )
    expect(nodeByText('下雪').id).toBe('event')
  })

  it('accepts a matching rev and refuses a stale write', async () => {
    const store = load('bubble_map', { topic: '苹果', attributes: ['红色', '甜'] })
    const first = workbuddyLiveSnapshot()
    const attr = nodeByText('红色')
    const ok = await executeWorkbuddyCanvasCommand('update_node', {
      node_id: attr.id,
      new_text: '深红',
      expected_rev: first.rev,
    })
    expect(ok.ok).toBe(true)
    expect(ok.snapshot?.rev).not.toBe(first.rev)

    store.updateNode(attr.id, { text: '浅红' })
    const stale = await executeWorkbuddyCanvasCommand('update_node', {
      node_id: attr.id,
      new_text: '粉红',
      expected_rev: ok.snapshot?.rev,
    })
    expect(stale.ok).toBe(false)
    expect(stale.error).toBe('stale_snapshot')
    expect(stale.snapshot?.rev).toBeTruthy()
    expect(nodeByText('浅红').id).toBe(attr.id)

    const retry = await executeWorkbuddyCanvasCommand('update_node', {
      node_id: attr.id,
      new_text: '粉红',
      expected_rev: stale.snapshot?.rev,
    })
    expect(retry.ok).toBe(true)
    expect(nodeByText('粉红').id).toBe(attr.id)
  })

  it('lists concept-map relationships with node ids', () => {
    load('concept_map', {
      topic: '水循环',
      concepts: ['蒸发', '降水'],
      relationships: [{ from: '蒸发', to: '降水', label: '形成' }],
    })
    const snapshot = workbuddyLiveSnapshot()
    const groups = snapshot.groups as {
      relationships: Array<{ from_id: string; to_id: string; label: string }>
    }
    expect(groups.relationships.length).toBeGreaterThan(0)
    const ids = new Set(snapshot.node_ids as string[])
    for (const row of groups.relationships) {
      expect(ids.has(row.from_id)).toBe(true)
      expect(ids.has(row.to_id)).toBe(true)
    }
  })

  it('flushes Hub after a painted node edit', async () => {
    load('bubble_map', { topic: '苹果', attributes: ['红色'] })
    const attr = nodeByText('红色')
    const flushed = vi.fn()
    eventBus.onWithOwner('kitty:hub_flush_requested', flushed, 'WorkbuddyHubFlushSpec')
    const result = await executeWorkbuddyCanvasCommand('update_node', {
      node: attr.id,
      new_text: '粉红',
    })
    eventBus.removeAllListenersForOwner('WorkbuddyHubFlushSpec')
    expect(result.ok).toBe(true)
    expect(nodeByText('粉红').id).toBe(attr.id)
    expect(flushed).toHaveBeenCalled()
  })
})
