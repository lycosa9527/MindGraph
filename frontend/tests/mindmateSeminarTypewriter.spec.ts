import { describe, expect, it } from 'vitest'

import { createSeminarTypewriter } from '@/utils/mindmateSeminarTypewriter'

describe('seminar answer stream', () => {
  it('shows each chunk in full and finishes on the saved reply', () => {
    const paints: string[] = []
    let done = 0
    const writer = createSeminarTypewriter({
      onPaint: (visible) => {
        paints.push(visible)
      },
      onDone: () => {
        done += 1
      },
    })

    writer.push('师们')
    writer.push('好')
    expect(paints).toEqual(['师们', '师们好'])
    expect(writer.isActive()).toBe(true)
    expect(done).toBe(0)

    writer.seal('师们好')
    expect(paints).toEqual(['师们', '师们好'])
    expect(done).toBe(1)
    expect(writer.isActive()).toBe(false)
  })

  it('replaces a partial stream with the finished answer', () => {
    const paints: string[] = []
    let done = 0
    const writer = createSeminarTypewriter({
      onPaint: (visible) => {
        paints.push(visible)
      },
      onDone: () => {
        done += 1
      },
    })

    writer.push('师')
    writer.seal('师们好，这是完整回复')
    expect(paints).toEqual(['师', '师们好，这是完整回复'])
    expect(done).toBe(1)
    writer.seal('师们好，这是完整回复')
    expect(done).toBe(1)
    expect(paints).toHaveLength(2)
  })

  it('ignores an empty chunk and starts a new reply after the previous one finishes', () => {
    const paints: string[] = []
    const writer = createSeminarTypewriter({
      onPaint: (visible) => {
        paints.push(visible)
      },
      onDone: () => undefined,
    })

    writer.push('')
    writer.push('第一段')
    writer.seal('第一段')
    writer.push('第二段')
    expect(paints).toEqual(['第一段', '第二段'])
    expect(writer.isActive()).toBe(true)
  })
})
