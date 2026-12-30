import { describe, expect, it } from 'vitest'

import {
  collectMindmatePairIds,
  mindmateSharePairIds,
  toggleMindmateSharePair,
} from '@/utils/mindmateSharePairs'

const thread = [
  { id: 'u1', role: 'user' },
  { id: 'a1', role: 'assistant' },
  { id: 'u2', role: 'user' },
  { id: 'a2', role: 'assistant' },
]

describe('mindmateSharePairIds', () => {
  it('pairs a reply with the question before it', () => {
    expect(mindmateSharePairIds(thread, 'a1')).toEqual(['u1', 'a1'])
  })

  it('pairs a question with the reply after it', () => {
    expect(mindmateSharePairIds(thread, 'u2')).toEqual(['u2', 'a2'])
  })
})

describe('collectMindmatePairIds', () => {
  it('expands mixed selections into complete question-reply pairs', () => {
    expect(collectMindmatePairIds(thread, ['a1', 'u2'])).toEqual(['u1', 'a1', 'u2', 'a2'])
  })
})

describe('toggleMindmateSharePair', () => {
  it('selects and clears both sides of a pair', () => {
    expect(toggleMindmateSharePair([], ['u1', 'a1'])).toEqual(['u1', 'a1'])
    expect(toggleMindmateSharePair(['u1', 'a1', 'u2'], ['u1', 'a1'])).toEqual(['u2'])
  })
})
