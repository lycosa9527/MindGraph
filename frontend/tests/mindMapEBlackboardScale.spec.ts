import { describe, expect, it } from 'vitest'

import { mindMapControlScale } from '@/config/mindMapEBlackboard'

describe('mindMap control scale', () => {
  it('stays 1x for mouse, laptop, phone, and tablet / board', () => {
    expect(mindMapControlScale('mouse')).toBe(1)
    expect(mindMapControlScale('laptop')).toBe(1)
    expect(mindMapControlScale('mobile')).toBe(1)
    expect(mindMapControlScale('board')).toBe(1)
  })
})
