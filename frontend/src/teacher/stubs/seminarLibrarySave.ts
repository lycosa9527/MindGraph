/** Teacher handout has no MindMate seminar library. */

export const MINDMATE_COLLAB_LIBRARY_CHANGED_EVENT = 'mindmate-seminar-library-changed'

export type SeminarLibrarySaveOutcome = 'saved' | 'failed' | 'joined'

export function notifyMindmateSeminarLibraryChanged(): void {
  return undefined
}

export function shouldAutoSaveSeminarOnOwnerEnd(): boolean {
  return false
}

export function shouldRefreshSavedSeminarLibrary(): boolean {
  return false
}

export function isStandaloneMindmateSeminarPath(): boolean {
  return false
}

export function openSavedMindmateSeminar(): void {
  return undefined
}

export function openLibraryMindmateSeminar(): void {
  return undefined
}

export function withoutSavedSeminarQuery<T extends Record<string, unknown>>(_query: T): T | null {
  return null
}

export function leaveSavedMindmateSeminar(): void {
  return undefined
}

export function focusPersonalMindmateThread(): void {
  return undefined
}

export function openLibraryConversation(): void {
  return undefined
}

export function saveFinishedSeminar(): Promise<SeminarLibrarySaveOutcome> {
  return Promise.resolve('failed')
}
