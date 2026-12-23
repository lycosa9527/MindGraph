import { describe, expect, it } from 'vitest'

import {
  RESOURCE_FILTERS,
  RESOURCE_FILTERS_WITHOUT_COURSES,
} from '@/composables/sidebar/myResourceLibrary'
import { courseResourceShareUrl } from '@/utils/libraryCourseResources'

describe('RESOURCE_FILTERS', () => {
  it('puts AI course resources immediately after diagrams', () => {
    expect(RESOURCE_FILTERS.slice(0, 3)).toEqual(['all', 'diagram', 'course_resource'])
  })

  it('hides the course tab when the feature is off', () => {
    expect(RESOURCE_FILTERS_WITHOUT_COURSES).toEqual(['all', 'diagram', 'conversation', 'seminar'])
  })
})

describe('courseResourceShareUrl', () => {
  it('keeps the share link on the current host', () => {
    expect(courseResourceShareUrl('/c/abcdEFGH12345678', 'https://yannan.mindspringedu.com')).toBe(
      'https://yannan.mindspringedu.com/c/abcdEFGH12345678'
    )
  })
})
