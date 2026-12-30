/**
 * Works opened from 我的作品库 should return there, not to MindMate home.
 */
import router from '@/router'

export const LIBRARY_WORK_RETURN_KEY = 'mindgraph_library_work_return'

export function markLibraryWorkReturn(): void {
  if (typeof sessionStorage === 'undefined') {
    return
  }
  if (router.currentRoute.value.path !== '/my-library') {
    return
  }
  sessionStorage.setItem(LIBRARY_WORK_RETURN_KEY, '/my-library')
}

export function libraryWorkReturnPending(): boolean {
  if (typeof sessionStorage === 'undefined') {
    return false
  }
  return sessionStorage.getItem(LIBRARY_WORK_RETURN_KEY) === '/my-library'
}

export function clearLibraryWorkReturn(): void {
  if (typeof sessionStorage === 'undefined') {
    return
  }
  sessionStorage.removeItem(LIBRARY_WORK_RETURN_KEY)
}

export function returnToMyLibrary(): void {
  clearLibraryWorkReturn()
  void router.push('/my-library')
}
