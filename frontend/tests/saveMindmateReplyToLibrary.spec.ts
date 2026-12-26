import { describe, expect, it } from 'vitest'

import {
  mindmateReplyLibraryFilename,
  mindmateReplyLibraryTitle,
} from '@/utils/saveMindmateReplyToLibrary'

describe('mindmate reply library titles', () => {
  it('uses the first visible line of the reply', () => {
    expect(mindmateReplyLibraryTitle('## 光合作用\n植物把光能变成化学能。')).toBe(
      '光合作用 植物把光能变成化学能。'
    )
  })

  it('falls back when the reply has no visible text', () => {
    expect(mindmateReplyLibraryTitle('![diagram](https://example.test/a.png)')).toBe('MindMate')
    expect(mindmateReplyLibraryFilename('光合作用/笔记')).toBe('光合作用 笔记.pdf')
  })
})
