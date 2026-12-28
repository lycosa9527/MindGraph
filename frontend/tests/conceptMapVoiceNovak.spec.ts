/**
 * Voice, Kitty, and WorkBuddy concept-map edits write Novak nodes.
 */
import { createPinia, setActivePinia } from 'pinia'

import { beforeEach, describe, expect, it, vi } from 'vitest'

import {
  applyVoiceDiagramAddNodes,
  applyVoiceDiagramRemoveNodes,
} from '@/composables/editor/diagramVoiceMutations'
import { executeWorkbuddyCanvasCommand } from '@/composables/workbuddy/workbuddyCanvasCommands'
import { useDiagramStore } from '@/stores/diagram'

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

function loadWaterCycle() {
  const store = useDiagramStore()
  expect(
    store.loadFromSpec(
      {
        topic: '水循环',
        concepts: ['蒸发', '降水'],
        relationships: [{ from: '蒸发', to: '降水', label: '形成' }],
      },
      'concept_map',
      { emitLoaded: false }
    )
  ).toBe(true)
  return store
}

describe('concept map voice and WorkBuddy Novak edits', () => {
  beforeEach(() => {
    stubMatchMedia()
    setActivePinia(createPinia())
  })

  it('adds a concept with a store-assigned id', () => {
    const store = loadWaterCycle()
    expect(applyVoiceDiagramAddNodes(store, [{ text: '凝结' }])).toBe(1)
    const added = store.data?.nodes.find((node) => node.text === '凝结')
    expect(added?.id).toBeTruthy()
    expect(added?.id?.startsWith('concept-')).toBe(true)
    expect(/^concept-\d+$/.test(added?.id ?? '')).toBe(false)
  })

  it('turns a voice relationship into a linking-phrase node', () => {
    const store = loadWaterCycle()
    expect(applyVoiceDiagramAddNodes(store, [{ text: '凝结' }])).toBe(1)
    expect(applyVoiceDiagramAddNodes(store, [{ from: '蒸发', to: '凝结', label: '冷却成' }])).toBe(
      1
    )
    const phrase = store.data?.nodes.find(
      (node) => node.type === 'linking_phrase' && node.text === '冷却成'
    )
    expect(phrase).toBeTruthy()
    const labeled = (store.data?.connections ?? []).filter((conn) => (conn.label ?? '').trim())
    expect(labeled).toHaveLength(0)
  })

  it('deletes a relationship by removing its linking phrase', () => {
    const store = loadWaterCycle()
    const before = store.data?.nodes.filter((node) => node.type === 'linking_phrase').length ?? 0
    expect(before).toBeGreaterThan(0)
    expect(applyVoiceDiagramRemoveNodes(store, [{ relationship_index: 0 }])).toBe(1)
    const after = store.data?.nodes.filter((node) => node.type === 'linking_phrase').length ?? 0
    expect(after).toBe(before - 1)
  })

  it('keeps an unlabeled concept-to-concept canvas link direct', () => {
    const store = loadWaterCycle()
    expect(applyVoiceDiagramAddNodes(store, [{ text: '凝结' }])).toBe(1)
    const from = store.data?.nodes.find((node) => node.text === '蒸发')
    const to = store.data?.nodes.find((node) => node.text === '凝结')
    if (!from?.id || !to?.id) throw new Error('concept nodes missing')
    const before = store.data?.nodes.filter((node) => node.type === 'linking_phrase').length ?? 0
    expect(store.addConnection(from.id, to.id, '')).toBeTruthy()
    const after = store.data?.nodes.filter((node) => node.type === 'linking_phrase').length ?? 0
    expect(after).toBe(before)
    expect(
      store.data?.connections.some((conn) => conn.source === from.id && conn.target === to.id)
    ).toBe(true)
  })

  it('lets WorkBuddy add, rename, and delete a linking-phrase relationship', async () => {
    const store = loadWaterCycle()
    expect(applyVoiceDiagramAddNodes(store, [{ text: '凝结' }])).toBe(1)
    const added = await executeWorkbuddyCanvasCommand('add_relationship', {
      from: '蒸发',
      to: '凝结',
      label: '冷却成',
    })
    expect(added.ok).toBe(true)
    const phrase = store.data?.nodes.find(
      (node) => node.type === 'linking_phrase' && node.text === '冷却成'
    )
    if (!phrase?.id) throw new Error('linking phrase missing')
    const phraseId = phrase.id
    const renamed = await executeWorkbuddyCanvasCommand('update_relationship', {
      from: '蒸发',
      to: '凝结',
      label: '变成',
    })
    expect(renamed.ok).toBe(true)
    expect(store.data?.nodes.find((node) => node.id === phraseId)?.text).toBe('变成')
    const removed = await executeWorkbuddyCanvasCommand('delete_relationship', {
      from: '蒸发',
      to: '凝结',
    })
    expect(removed.ok).toBe(true)
    expect(store.data?.nodes.some((node) => node.id === phraseId)).toBe(false)
  })

  it('inserts a WorkBuddy concept without a sequential concept-N id', async () => {
    loadWaterCycle()
    const result = await executeWorkbuddyCanvasCommand('insert_action', {
      insert: 'node',
      text: '径流',
    })
    expect(result.ok).toBe(true)
    const store = useDiagramStore()
    const added = store.data?.nodes.find((node) => node.text === '径流')
    expect(added?.id).toBeTruthy()
    expect(/^concept-\d+$/.test(added?.id ?? '')).toBe(false)
  })
})
