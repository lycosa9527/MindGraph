/**
 * While a certification attempt is open, the rest of the app stays unreachable.
 * sessionStorage survives a refresh and dies when the tab closes.
 */
import { ref } from 'vue'

const STORAGE_KEY = 'mindgraph_cert_exam_lock'

function readLock(): boolean {
  if (typeof sessionStorage === 'undefined') return false
  try {
    return sessionStorage.getItem(STORAGE_KEY) === '1'
  } catch {
    return false
  }
}

export const certExamLock = ref(readLock())

export function setCertExamLock(active: boolean): void {
  certExamLock.value = active
  if (typeof sessionStorage === 'undefined') return
  try {
    if (active) sessionStorage.setItem(STORAGE_KEY, '1')
    else sessionStorage.removeItem(STORAGE_KEY)
  } catch {
    // Private mode can reject storage. The in-memory flag still blocks this page.
  }
}

export function isCertExamPath(path: string): boolean {
  return path === '/certification' || path === '/certification/'
}
