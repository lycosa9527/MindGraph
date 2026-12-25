/**
 * WorkBuddy canvas ops stay diagram- and node-specific.
 */
import { createPinia, setActivePinia } from 'pinia'

import { beforeEach, describe, expect, it, vi } from 'vitest'

import { executeWorkbuddyCanvasCommand } from '@/composables/workbuddy/workbuddyCanvasCommands'
import { workbuddyLiveSnapshot } from '@/composables/workbuddy/workbuddyCanvasSnapshot'
import { useDiagramStore } from '@/stores/diagram'
import { readDoubleBubbleRole } from '@/utils/doubleBubbleMapIdentity'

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

const spec = {
  left: '咖啡',
  right: '茶叶',
  similarities: ['都是提神饮品', '都含咖啡因'],
  leftDifferences: ['咖啡豆烘焙', '口感偏苦浓'],
  rightDifferences: ['茶叶冲泡', '口感清香回甘'],
}

function textsFor(
  store: ReturnType<typeof useDiagramStore>,
  role: 'similarity' | 'leftDiff' | 'rightDiff'
): string[] {
  return (store.data?.nodes ?? [])
    .filter((node) => readDoubleBubbleRole(node) === role)
    .map((node) => node.text)
}

describe('workbuddy diagram-specific canvas ops', () => {
  beforeEach(() => {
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
    setActivePinia(createPinia())
    const store = useDiagramStore()
    expect(store.loadFromSpec(spec, 'double_bubble_map', { emitLoaded: false })).toBe(true)
    store.setTitle('咖啡 vs 茶叶', true)
  })

  it('snapshots double-bubble roles and groups', () => {
    const snapshot = workbuddyLiveSnapshot()
    expect(snapshot.diagram_type).toBe('double_bubble_map')
    expect(snapshot.title).toBe('咖啡 vs 茶叶')
    const groups = snapshot.groups as {
      left_topic: { text: string }
      similarities: { text: string }[]
      left_differences: { text: string }[]
    }
    expect(groups.left_topic.text).toBe('咖啡')
    expect(groups.similarities.map((row) => row.text)).toEqual(['都是提神饮品', '都含咖啡因'])
    expect(groups.left_differences.map((row) => row.text)).toContain('咖啡豆烘焙')
    const nodes = snapshot.nodes as { id: string; role: string }[]
    expect(nodes.some((node) => node.role === 'left_difference')).toBe(true)
    expect(snapshot.node_ids).toEqual(nodes.map((node) => node.id))
  })

  it('keeps the compare title when the left topic is renamed', () => {
    const store = useDiagramStore()
    store.setTitle('咖啡 vs 茶叶', false)
    store.updateNode('left-topic', { text: '咖啡' })
    expect(store.effectiveTitle).toBe('咖啡 vs 茶叶')
  })

  it('requires an insert slot instead of defaulting to similarity', async () => {
    const result = await executeWorkbuddyCanvasCommand('add_node', { text: '西方咖啡馆' })
    expect(result.ok).toBe(false)
    expect(result.error).toBe('need_insert')
    expect(textsFor(useDiagramStore(), 'similarity')).toHaveLength(2)
  })

  it('adds a similarity only when insert is similarity', async () => {
    const result = await executeWorkbuddyCanvasCommand('insert_action', {
      insert: 'similarity',
      text: '都有深厚的历史渊源',
    })
    expect(result.ok).toBe(true)
    expect(textsFor(useDiagramStore(), 'similarity')).toContain('都有深厚的历史渊源')
    expect(textsFor(useDiagramStore(), 'leftDiff')).toHaveLength(2)
  })

  it('adds a difference pair on the left and right columns', async () => {
    const result = await executeWorkbuddyCanvasCommand('insert_action', {
      insert: 'difference',
      left: '西方：咖啡馆是启蒙思想聚集地',
      right: '东方：茶道与茶馆承载礼仪',
    })
    expect(result.ok).toBe(true)
    const store = useDiagramStore()
    expect(textsFor(store, 'leftDiff')).toContain('西方：咖啡馆是启蒙思想聚集地')
    expect(textsFor(store, 'rightDiff')).toContain('东方：茶道与茶馆承载礼仪')
    expect(textsFor(store, 'similarity')).toHaveLength(2)
    const created = result.result?.created as { role: string }[]
    expect(created.map((node) => node.role).sort()).toEqual(['left_difference', 'right_difference'])
  })

  it('adds a left-only difference without placing it in similarities', async () => {
    const result = await executeWorkbuddyCanvasCommand('add_node', {
      insert: 'left_difference',
      text: '西方：咖啡馆是启蒙思想聚集地',
      right: '东方：茶馆待客',
    })
    expect(result.ok).toBe(true)
    expect(textsFor(useDiagramStore(), 'leftDiff')).toContain('西方：咖啡馆是启蒙思想聚集地')
    expect(textsFor(useDiagramStore(), 'similarity')).not.toContain('西方：咖啡馆是启蒙思想聚集地')
  })

  it('updates a node by role when the spoken name is ambiguous', async () => {
    const store = useDiagramStore()
    const leftId = (store.data?.nodes ?? []).find(
      (node) => readDoubleBubbleRole(node) === 'leftDiff' && node.text === '口感偏苦浓'
    )?.id
    expect(leftId).toBeTruthy()
    const result = await executeWorkbuddyCanvasCommand('update_node', {
      node_id: leftId,
      new_text: '烘焙后偏苦',
    })
    expect(result.ok).toBe(true)
    expect(textsFor(store, 'leftDiff')).toContain('烘焙后偏苦')
  })
})
