import { beforeEach, describe, expect, it } from 'vitest'

import type { MindMateMessage } from '@/stores/mindmateActiveThread'
import { hideMindmateTurn, withoutHiddenMindmateMessages } from '@/utils/mindmateHiddenMessages'

const turn: MindMateMessage[] = [
  { id: 'u1', role: 'user', content: '问', timestamp: 1 },
  {
    id: 'a1',
    role: 'assistant',
    content: '答',
    timestamp: 2,
    difyMessageId: 'dify-1',
  },
  { id: 'u2', role: 'user', content: '再问', timestamp: 3 },
  {
    id: 'a2',
    role: 'assistant',
    content: '再答',
    timestamp: 4,
    difyMessageId: 'dify-2',
  },
]

describe('withoutHiddenMindmateMessages', () => {
  beforeEach(() => {
    localStorage.clear()
  })

  it('drops a hidden assistant turn and the user prompt before it', () => {
    hideMindmateTurn('conv-1', { localIds: ['u1', 'a1'], difyMessageId: 'dify-1' })
    expect(withoutHiddenMindmateMessages('conv-1', turn).map((message) => message.id)).toEqual([
      'u2',
      'a2',
    ])
  })

  it('keeps other conversations visible', () => {
    hideMindmateTurn('conv-1', { localIds: ['a1'], difyMessageId: 'dify-1' })
    expect(withoutHiddenMindmateMessages('conv-2', turn)).toHaveLength(4)
  })

  it('hides several selected pairs and keeps the rest of the thread', () => {
    hideMindmateTurn('conv-1', {
      localIds: ['u1', 'a1', 'u2', 'a2'],
      difyMessageIds: ['dify-1', 'dify-2'],
    })
    expect(withoutHiddenMindmateMessages('conv-1', turn)).toEqual([])
    hideMindmateTurn('conv-keep', {
      localIds: ['u1', 'a1'],
      difyMessageIds: ['dify-1'],
    })
    expect(withoutHiddenMindmateMessages('conv-keep', turn).map((message) => message.id)).toEqual([
      'u2',
      'a2',
    ])
  })
})
