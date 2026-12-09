import { describe, expect, it } from 'vitest'

import {
  addRehearsalStudent,
  isInteractTryMessage,
  isInteractTryQuery,
  rehearsalStarOn,
  rehearsalStudents,
  toggleRehearsalStar,
} from '@/composables/training/trainingInteractRehearsal'

describe('interactive mode try-out', () => {
  it('numbers each handed-in copy after the default diagram', () => {
    const key = 'step-try'
    const first = addRehearsalStudent(key, { nodes: [{ id: 'a' }] })
    const second = addRehearsalStudent(key, { nodes: [{ id: 'b' }] })
    expect([first.id, second.id]).toEqual([1, 2])
    expect(rehearsalStudents(key).map((row) => row.id)).toEqual([1, 2])
    expect(rehearsalStudents(key)[0]?.spec).toEqual({ nodes: [{ id: 'a' }] })
    expect(rehearsalStudents(key)[1]?.spec).not.toBe(rehearsalStudents(key)[0]?.spec)
  })

  it('recognizes the try-out window from its address', () => {
    expect(isInteractTryQuery({ interactTry: '1' })).toBe(true)
    expect(isInteractTryQuery({ interactTry: ['1'] })).toBe(true)
    expect(isInteractTryQuery({ interactTry: '1', tryNonce: 'abc' })).toBe(true)
    expect(isInteractTryQuery({ type: 'mindmap' })).toBe(false)
  })

  it('keeps a star on the slide that received it', () => {
    toggleRehearsalStar('slide-a', 'default')
    toggleRehearsalStar('slide-a', 'student-1')
    expect(rehearsalStarOn('slide-a', 'default')).toBe(true)
    expect(rehearsalStarOn('slide-a', 'student-1')).toBe(true)
    expect(rehearsalStarOn('slide-b', 'default')).toBe(false)
    expect(rehearsalStarOn('slide-b', 'student-1')).toBe(false)
    toggleRehearsalStar('slide-a', 'default')
    expect(rehearsalStarOn('slide-a', 'default')).toBe(false)
    expect(rehearsalStarOn('slide-a', 'student-1')).toBe(true)
  })

  it('accepts only a spec handed back from the student window', () => {
    expect(
      isInteractTryMessage({ source: 'mg-interact-try', spec: { nodes: [] }, stepKey: 'slide-1' })
    ).toBe(true)
    expect(isInteractTryMessage({ source: 'other', spec: { nodes: [] }, stepKey: 'slide-1' })).toBe(
      false
    )
    expect(isInteractTryMessage({ source: 'mg-interact-try', spec: { nodes: [] } })).toBe(false)
    expect(isInteractTryMessage(null)).toBe(false)
  })
})
