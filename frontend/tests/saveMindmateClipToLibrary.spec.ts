import { describe, expect, it } from 'vitest'

import { mindmateClipMessages, mindmateClipTitle } from '@/utils/saveMindmateClipToLibrary'

describe('mindmate conversation excerpt payload', () => {
  it('keeps selected user and assistant turns in order', () => {
    const messages = mindmateClipMessages(
      [
        { id: 'u1', role: 'user', content: '什么是光合作用？' },
        { id: 'a1', role: 'assistant', content: '植物把光能变成化学能。' },
        { id: 'u2', role: 'user', content: '再举一例' },
      ],
      ['u1', 'a1']
    )
    expect(messages).toEqual([
      { role: 'user', content: '什么是光合作用？' },
      { role: 'assistant', content: '植物把光能变成化学能。' },
    ])
  })

  it('titles the excerpt from the first selected question', () => {
    expect(
      mindmateClipTitle(
        [
          { id: 'u1', role: 'user', content: '## 光合作用\n植物如何储能？' },
          { id: 'a1', role: 'assistant', content: '通过叶绿体。' },
        ],
        'MindMate'
      )
    ).toBe('光合作用 植物如何储能？')
  })
})
