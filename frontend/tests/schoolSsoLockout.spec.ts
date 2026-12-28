import { afterEach, describe, expect, it } from 'vitest'

import {
  SCHOOL_SSO_LOCKED_CODE,
  clearSchoolSsoLockForced,
  emitSchoolSsoLockFromPayload,
  isSchoolSsoLockedPayload,
  schoolSsoLockForced,
} from '@/utils/schoolSsoLockout'

describe('schoolSsoLockout', () => {
  afterEach(() => {
    clearSchoolSsoLockForced()
  })

  it('reads the structured FastAPI lock code', () => {
    expect(
      isSchoolSsoLockedPayload({
        detail: {
          code: SCHOOL_SSO_LOCKED_CODE,
          message: 'This school is not unlocked yet.',
        },
      })
    ).toBe(true)
  })

  it('forces the overlay when a product API returns the lock', () => {
    expect(
      emitSchoolSsoLockFromPayload({
        detail: { code: SCHOOL_SSO_LOCKED_CODE, message: 'locked' },
      })
    ).toBe(true)
    expect(schoolSsoLockForced.value).toBe(true)
  })
})
