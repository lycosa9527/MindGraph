import { describe, expect, it } from 'vitest'

import {
  parseHomeworkAssignmentId,
  planHomeworkRouteSync,
} from '@/composables/learningSpace/homeworkCanvasRoutePlan'

describe('planHomeworkRouteSync', () => {
  it('activates homework and keeps the mobile return path', () => {
    expect(planHomeworkRouteSync({ assignmentId: '12' }, '/m/canvas', false)).toEqual({
      action: 'activate',
      assignmentId: 12,
      returnPath: '/m/canvas',
    })
  })

  it('clears an open homework session when the query is gone', () => {
    expect(planHomeworkRouteSync({}, '/m/canvas', true)).toEqual({ action: 'clear' })
  })

  it('does nothing when the query is gone and homework is not open', () => {
    expect(planHomeworkRouteSync({}, '/canvas', false)).toEqual({ action: 'idle' })
  })

  it('rejects a non-numeric assignment id and clears an open session', () => {
    expect(planHomeworkRouteSync({ assignmentId: 'nope' }, '/m/canvas', true)).toEqual({
      action: 'clear',
    })
  })
})

describe('parseHomeworkAssignmentId', () => {
  it('accepts positive integers only', () => {
    expect(parseHomeworkAssignmentId('7')).toBe(7)
    expect(parseHomeworkAssignmentId(7)).toBe(7)
    expect(parseHomeworkAssignmentId(['9'])).toBe(9)
    expect(parseHomeworkAssignmentId('0')).toBeNull()
    expect(parseHomeworkAssignmentId('-1')).toBeNull()
    expect(parseHomeworkAssignmentId(undefined)).toBeNull()
  })
})
