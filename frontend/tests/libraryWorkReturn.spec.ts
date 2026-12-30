import { beforeEach, describe, expect, it, vi } from 'vitest'

import router from '@/router'
import {
  LIBRARY_WORK_RETURN_KEY,
  clearLibraryWorkReturn,
  libraryWorkReturnPending,
  markLibraryWorkReturn,
  returnToMyLibrary,
} from '@/utils/libraryWorkReturn'

vi.mock('@/router', () => ({
  default: {
    currentRoute: { value: { path: '/my-library' } },
    push: vi.fn(),
  },
}))

describe('libraryWorkReturn', () => {
  beforeEach(() => {
    sessionStorage.removeItem(LIBRARY_WORK_RETURN_KEY)
    router.currentRoute.value.path = '/my-library'
  })

  it('remembers a work opened from My library', () => {
    markLibraryWorkReturn()
    expect(libraryWorkReturnPending()).toBe(true)
  })

  it('does not mark a work opened from recent history', () => {
    router.currentRoute.value.path = '/mindmate'
    markLibraryWorkReturn()
    expect(libraryWorkReturnPending()).toBe(false)
  })

  it('returns to My library and clears the mark', () => {
    markLibraryWorkReturn()
    returnToMyLibrary()
    expect(router.push).toHaveBeenCalledWith('/my-library')
    expect(libraryWorkReturnPending()).toBe(false)
    clearLibraryWorkReturn()
  })
})
