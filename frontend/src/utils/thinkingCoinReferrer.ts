/**
 * Remember ?ref= from an invite link and send it on registration.
 */
const STORAGE_KEY = 'mg_referrer_user_id'

export function captureReferrerFromSearch(search: string = window.location.search): void {
  const raw = new URLSearchParams(search).get('ref')
  const id = Number(raw)
  if (!Number.isInteger(id) || id <= 0) return
  sessionStorage.setItem(STORAGE_KEY, String(id))
}

export function storedReferrerUserId(): number | undefined {
  const id = Number(sessionStorage.getItem(STORAGE_KEY))
  if (!Number.isInteger(id) || id <= 0) return undefined
  return id
}
