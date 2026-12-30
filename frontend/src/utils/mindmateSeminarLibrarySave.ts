/**
 * Ending a seminar keeps the transcript for everyone who joined.
 */
import { setEmbeddedCollabRoomCode } from '@/composables/mindmate/mindmateSeminarEmbeddedBridge'
import router from '@/router'
import { type MindMateConversationRoute, useMindMateStore } from '@/stores/mindmate'
import { authFetch } from '@/utils/api'
import { markLibraryWorkReturn } from '@/utils/libraryWorkReturn'
import { formatMindmateSeminarCode } from '@/utils/mindmateSeminarSessions'
import { releaseMindmateSeminarClientState } from '@/utils/mindmateSeminarTeardown'

export const MINDMATE_COLLAB_LIBRARY_CHANGED_EVENT = 'mindmate-seminar-library-changed'

export type SeminarLibrarySaveOutcome = 'saved' | 'failed' | 'joined'

const savesInFlight = new Map<string, Promise<Exclude<SeminarLibrarySaveOutcome, 'joined'>>>()
const savedSessionIds = new Set<string>()

export interface MindmateSeminarLibraryChangeDetail {
  sessionId?: string
  title?: string
}

export function notifyMindmateSeminarLibraryChanged(
  detail?: MindmateSeminarLibraryChangeDetail
): void {
  if (typeof window === 'undefined') {
    return
  }
  window.dispatchEvent(new CustomEvent(MINDMATE_COLLAB_LIBRARY_CHANGED_EVENT, { detail }))
}

/** True when the owner ended the room, not when the 30-day cap closed it or a guest left. */
export function shouldAutoSaveSeminarOnOwnerEnd(
  reason: 'expired' | 'host' | 'left',
  isOwner: boolean
): boolean {
  return isOwner && reason === 'host'
}

/** True when a finished room should show up in the sidebar library. */
export function shouldRefreshSavedSeminarLibrary(reason: 'expired' | 'host' | 'left'): boolean {
  return reason === 'host' || reason === 'expired'
}

export function isStandaloneMindmateSeminarPath(path: string): boolean {
  return path === '/mindmate/seminar' || path.startsWith('/mindmate/seminar/')
}

export function openSavedMindmateSeminar(sessionId: string): void {
  const id = sessionId.trim()
  if (!id) {
    return
  }
  markLibraryWorkReturn()
  releaseMindmateSeminarClientState()
  void router.push({ path: '/mindmate', query: { saved_seminar: id } })
}

/**
 * Live library seminars reopen inside MindMate so the toolbar matches a room
 * started there, including 开启新对话. The standalone seminar page is only for
 * joins that never entered MindMate.
 */
export function libraryLiveSeminarStaysOnMindmate(path: string): boolean {
  return path.startsWith('/mindmate') && !isStandaloneMindmateSeminarPath(path)
}

/** Open a library seminar: live rooms rejoin, ended rooms open the transcript. */
export function openLibraryMindmateSeminar(seminar: {
  session_id: string
  ended_at?: string | null
  code?: string | null
}): void {
  const live = !seminar.ended_at
  const code = (seminar.code || '').trim()
  if (live && code) {
    const formatted = formatMindmateSeminarCode(code)
    leaveSavedMindmateSeminar()
    setEmbeddedCollabRoomCode(formatted)
    if (!libraryLiveSeminarStaysOnMindmate(router.currentRoute.value.path)) {
      markLibraryWorkReturn()
      void router.push({ path: '/mindmate' })
    }
    return
  }
  openSavedMindmateSeminar(seminar.session_id)
}

/** Drop `saved_seminar` so a personal thread can replace the read-only transcript. */
export function withoutSavedSeminarQuery<T extends Record<string, unknown>>(query: T): T | null {
  if (typeof query.saved_seminar !== 'string') {
    return null
  }
  const nextQuery = { ...query }
  delete nextQuery.saved_seminar
  return nextQuery
}

/** Leave a saved seminar opened from the sidebar library. */
export function leaveSavedMindmateSeminar(): void {
  const nextQuery = withoutSavedSeminarQuery(router.currentRoute.value.query)
  if (!nextQuery) {
    return
  }
  void router.replace({ query: nextQuery })
}

/**
 * Show a personal MindMate thread.
 * Drops the saved-seminar transcript and the embedded live room view.
 * A live room stays in the sidebar so it can be rejoined.
 */
export function focusPersonalMindmateThread(): void {
  releaseMindmateSeminarClientState()
  if (isStandaloneMindmateSeminarPath(router.currentRoute.value.path)) {
    void router.push('/mindmate')
    return
  }
  leaveSavedMindmateSeminar()
}

/** Open a personal MindMate conversation from library or recent history. */
export function openLibraryConversation(
  conversationId: string,
  title: string,
  route?: MindMateConversationRoute
): void {
  const id = conversationId.trim()
  if (!id) {
    return
  }
  focusPersonalMindmateThread()
  const store = useMindMateStore()
  if (route) {
    store.rememberConversationRoute(id, route)
  }
  store.setCurrentConversation(id, title)
  if (!router.currentRoute.value.path.startsWith('/mindmate')) {
    markLibraryWorkReturn()
    void router.push('/mindmate')
  }
}

async function requestSaveFinishedSeminar(sessionId: string): Promise<boolean> {
  try {
    const response = await authFetch(
      `/api/mindmate/seminar/${encodeURIComponent(sessionId)}/library`,
      { method: 'POST' }
    )
    return response.ok
  } catch {
    return false
  }
}

export async function removeFinishedSeminarFromLibrary(sessionId: string): Promise<boolean> {
  const id = sessionId.trim()
  if (!id) {
    return false
  }
  try {
    const response = await authFetch(`/api/mindmate/seminar/${encodeURIComponent(id)}/library`, {
      method: 'DELETE',
    })
    if (!response.ok) {
      return false
    }
    savedSessionIds.delete(id)
    notifyMindmateSeminarLibraryChanged({ sessionId: id })
    return true
  } catch {
    return false
  }
}

async function saveFinishedSeminarOnce(
  sessionId: string,
  openAfterSave: boolean
): Promise<Exclude<SeminarLibrarySaveOutcome, 'joined'>> {
  const saved = await requestSaveFinishedSeminar(sessionId)
  if (!saved) {
    return 'failed'
  }
  savedSessionIds.add(sessionId)
  notifyMindmateSeminarLibraryChanged()
  if (openAfterSave) {
    openSavedMindmateSeminar(sessionId)
  }
  return 'saved'
}

/** Persist a finished seminar. Repeated calls for the same room share one request. */
export function saveFinishedSeminar(
  sessionId: string,
  options: { openAfterSave?: boolean } = {}
): Promise<SeminarLibrarySaveOutcome> {
  const id = sessionId.trim()
  if (!id) {
    return Promise.resolve('failed')
  }
  if (savedSessionIds.has(id)) {
    return Promise.resolve('joined')
  }
  const existing = savesInFlight.get(id)
  if (existing) {
    return existing.then((outcome) => (outcome === 'failed' ? 'failed' : 'joined'))
  }
  const task = saveFinishedSeminarOnce(id, options.openAfterSave !== false)
  savesInFlight.set(id, task)
  void task.finally(() => {
    if (savesInFlight.get(id) === task) {
      savesInFlight.delete(id)
    }
  })
  return task
}
