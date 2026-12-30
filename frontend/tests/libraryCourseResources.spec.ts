import { describe, expect, it } from 'vitest'

import {
  RESOURCE_FILTERS,
  RESOURCE_FILTERS_WITHOUT_COURSES,
} from '@/composables/sidebar/myResourceLibrary'
import {
  courseResourceShareUrl,
  courseShareExpirePresetFromSaved,
  courseShareExpiresAt,
  courseShareExpiresAtForCopy,
  courseShareHasExpired,
  isCourseShareDocumentPath,
} from '@/utils/libraryCourseResources'

describe('RESOURCE_FILTERS', () => {
  it('puts AI course resources immediately after diagrams', () => {
    expect(RESOURCE_FILTERS.slice(0, 4)).toEqual([
      'all',
      'teaching_design',
      'diagram',
      'course_resource',
    ])
  })

  it('hides the course tab when the feature is off', () => {
    expect(RESOURCE_FILTERS_WITHOUT_COURSES).toEqual([
      'all',
      'teaching_design',
      'diagram',
      'conversation',
      'seminar',
    ])
  })
})

describe('isCourseShareDocumentPath', () => {
  it('treats /c/{token} as a backend document', () => {
    expect(isCourseShareDocumentPath('/c/abcdEFGH12345678')).toBe(true)
    expect(isCourseShareDocumentPath('/canvas')).toBe(false)
    expect(isCourseShareDocumentPath('/my-library')).toBe(false)
  })
})

describe('courseResourceShareUrl', () => {
  it('keeps the share link on the current host', () => {
    expect(courseResourceShareUrl('/c/abcdEFGH12345678', 'https://yannan.mindspringedu.com')).toBe(
      'https://yannan.mindspringedu.com/c/abcdEFGH12345678'
    )
  })

  it('drops the bind port from a public test-server origin', () => {
    expect(
      courseResourceShareUrl('/c/abcdEFGH12345678', 'https://test.mindspringedu.com:9527')
    ).toBe('https://test.mindspringedu.com/c/abcdEFGH12345678')
  })

  it('keeps the bind port on local origins', () => {
    expect(courseResourceShareUrl('/c/abcdEFGH12345678', 'http://localhost:9527')).toBe(
      'http://localhost:9527/c/abcdEFGH12345678'
    )
  })
})

describe('courseShareExpiresAt', () => {
  it('defaults a one-day share to 24 hours from now', () => {
    const now = new Date('2026-12-24T04:00:00.000Z')
    expect(courseShareExpiresAt('1d', now)).toBe('2026-12-25T04:00:00.000Z')
  })

  it('leaves a never-expiring share without a timestamp', () => {
    expect(courseShareExpiresAt('never')).toBeNull()
  })
})

describe('courseShareExpirePresetFromSaved', () => {
  it('restores never when the saved link has no expiry', () => {
    expect(courseShareExpirePresetFromSaved(null)).toBe('never')
  })

  it('maps a remaining week onto the seven-day preset', () => {
    const now = new Date('2026-12-24T04:00:00.000Z')
    expect(courseShareExpirePresetFromSaved('2026-12-30T04:00:00.000Z', now)).toBe('7d')
  })
})

describe('courseShareExpiresAtForCopy', () => {
  it('keeps the saved expiry when the preset is unchanged', () => {
    const now = new Date('2026-12-24T04:00:00.000Z')
    expect(courseShareExpiresAtForCopy('30d', '2027-01-13T04:00:00.000Z', true, now)).toBe(
      '2027-01-13T04:00:00.000Z'
    )
  })

  it('renews an expired share from the selected preset', () => {
    const now = new Date('2026-12-24T04:00:00.000Z')
    expect(courseShareHasExpired('2026-12-23T04:00:00.000Z', now)).toBe(true)
    expect(courseShareExpiresAtForCopy('1d', '2026-12-23T04:00:00.000Z', true, now)).toBe(
      '2026-12-25T04:00:00.000Z'
    )
  })
})
