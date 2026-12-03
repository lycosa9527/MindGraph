import { describe, expect, it } from 'vitest'

import {
  findInCourse,
  replaceAllInCourse,
  replaceHit,
} from '@/composables/training/trainingFindReplace'
import type { TrainingCourseStep } from '@/types/training'

function course(): TrainingCourseStep[] {
  return [
    {
      position: 0,
      type: 'page',
      notes: 'Say Cat twice',
      overlays: [
        { kind: 'text', x: 50, y: 50, text: 'A cat and a cat' },
        { kind: 'table', x: 50, y: 50, text: JSON.stringify([['cat', 'dog']]) },
        { kind: 'emoji', x: 1, y: 1, glyph: 'cat' },
      ],
    },
    { position: 1, type: 'page', glasses_line: 'No pets here' },
  ]
}

describe('findInCourse', () => {
  it('finds text in boxes, table cells and notes, ignoring case by default', () => {
    const hits = findInCourse(course(), 'cat')
    expect(hits.map((hit) => hit.field)).toEqual(['text', 'text', 'table', 'notes'])
    expect(hits[0]).toMatchObject({ step: 0, overlay: 0, start: 2, match: 'cat' })
    expect(hits[2]).toMatchObject({ row: 0, col: 0 })
  })

  it('respects match case and treats the query literally', () => {
    expect(findInCourse(course(), 'Cat', true)).toHaveLength(1)
    expect(findInCourse(course(), '.')).toHaveLength(0)
  })
})

describe('replace', () => {
  it('replaces one hit in place', () => {
    const steps = course()
    const [hit] = findInCourse(steps, 'cat')
    expect(replaceHit(steps, hit, 'cat', 'dog')).toBe(true)
    expect(steps[0].overlays?.[0].text).toBe('A dog and a cat')
    expect(replaceHit(steps, hit, 'cat', 'dog')).toBe(false)
  })

  it('replaces everywhere and keeps tables valid', () => {
    const steps = course()
    expect(replaceAllInCourse(steps, 'cat', 'fox')).toBe(4)
    expect(steps[0].notes).toBe('Say fox twice')
    expect(JSON.parse(steps[0].overlays?.[1].text || '')).toEqual([['fox', 'dog']])
    expect(steps[0].overlays?.[2].glyph).toBe('cat')
  })
})
