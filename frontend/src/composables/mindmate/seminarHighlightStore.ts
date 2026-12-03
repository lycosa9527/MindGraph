/**
 * Shared seminar highlights. The list is the Postgres rows for this seminar.
 * Pins left in this browser from before that table are uploaded once, then the cache key is removed.
 */
import { ref } from 'vue'

import {
  MAX_SEMINAR_HIGHLIGHT_TEXT,
  type SeminarHighlight,
  createSeminarHighlightApi,
  deleteSeminarHighlightApi,
  highlightDedupeKey,
  listSeminarHighlightsApi,
} from '@/utils/mindmateSeminarHighlights'

/** Group highlights pinned from chat. Loaded from the seminar API. */
export const seminarHighlights = ref<SeminarHighlight[]>([])

let highlightsLoadToken = 0

function invalidateHighlightLoads(): void {
  highlightsLoadToken += 1
}

function highlightsStorageKey(sessionId: string): string {
  return `mindmate.seminar.highlights.${sessionId}`
}

function readLocalHighlights(sessionId: string): SeminarHighlight[] {
  try {
    const raw = localStorage.getItem(highlightsStorageKey(sessionId))
    const parsed = raw ? (JSON.parse(raw) as unknown) : []
    if (!Array.isArray(parsed)) {
      return []
    }
    return parsed.flatMap((item) => {
      if (!item || typeof item !== 'object') {
        return []
      }
      const row = item as SeminarHighlight
      const text = typeof row.text === 'string' ? row.text.trim() : ''
      if (!text) {
        return []
      }
      return [{ ...row, text }]
    })
  } catch {
    return []
  }
}

function dropLocalHighlights(sessionId: string): void {
  try {
    localStorage.removeItem(highlightsStorageKey(sessionId))
  } catch {
    /* private mode */
  }
}

export function clearSeminarHighlightList(): void {
  highlightsLoadToken += 1
  seminarHighlights.value = []
}

function upsertSeminarHighlight(item: SeminarHighlight): void {
  const rest = seminarHighlights.value.filter((row) => row.id !== item.id)
  seminarHighlights.value = [item, ...rest]
}

function dropSeminarHighlight(id: string): void {
  seminarHighlights.value = seminarHighlights.value.filter((row) => row.id !== id)
}

const SETTLED_CACHE_ERRORS = new Set(['duplicate', 'observer_readonly', 'forbidden', 'empty'])

function cachePinSettled(error: unknown): boolean {
  return error instanceof Error && SETTLED_CACHE_ERRORS.has(error.message)
}

async function uploadCachedHighlights(
  sessionId: string,
  remote: SeminarHighlight[],
  token: number
): Promise<void> {
  const leftovers = readLocalHighlights(sessionId)
  if (leftovers.length === 0) {
    dropLocalHighlights(sessionId)
    return
  }
  const remoteKeys = new Set(remote.map(highlightDedupeKey))
  let pending = false
  for (const item of leftovers) {
    if (remoteKeys.has(highlightDedupeKey(item))) {
      continue
    }
    try {
      const saved = await createSeminarHighlightApi(sessionId, {
        text: item.text.slice(0, MAX_SEMINAR_HIGHLIGHT_TEXT),
        authorName: item.authorName,
        createdByName: item.createdByName,
        messageId: item.messageId,
        messageAt: item.messageAt,
      })
      if (token !== highlightsLoadToken) {
        return
      }
      upsertSeminarHighlight(saved)
      remoteKeys.add(highlightDedupeKey(saved))
    } catch (error) {
      if (!cachePinSettled(error)) {
        pending = true
      }
    }
  }
  if (token === highlightsLoadToken && !pending) {
    dropLocalHighlights(sessionId)
  }
}

export function applyRemoteSeminarHighlight(
  action: 'set' | 'cancel',
  highlight: SeminarHighlight
): void {
  if (action === 'cancel') {
    dropSeminarHighlight(highlight.id)
    return
  }
  upsertSeminarHighlight(highlight)
}

export async function loadSeminarHighlights(sessionId: string): Promise<void> {
  const token = ++highlightsLoadToken
  if (!sessionId) {
    seminarHighlights.value = []
    return
  }
  try {
    const remote = await listSeminarHighlightsApi(sessionId)
    if (token !== highlightsLoadToken) {
      return
    }
    seminarHighlights.value = remote
    await uploadCachedHighlights(sessionId, remote, token)
  } catch {
    // Keep the last server list. A failed load must not paint the browser cache.
  }
}

export async function addSeminarHighlight(
  sessionId: string,
  entry: Omit<SeminarHighlight, 'id' | 'createdAt'> & { id?: string; createdAt?: string }
): Promise<SeminarHighlight | null> {
  const text = entry.text.trim()
  if (!sessionId || !text) {
    return null
  }
  const duplicate = seminarHighlights.value.some(
    (row) =>
      row.text === text &&
      row.messageId === entry.messageId &&
      (entry.createdByUserId == null || row.createdByUserId === entry.createdByUserId)
  )
  if (duplicate) {
    return null
  }
  try {
    const saved = await createSeminarHighlightApi(sessionId, {
      text: text.slice(0, MAX_SEMINAR_HIGHLIGHT_TEXT),
      authorName: entry.authorName,
      createdByName: entry.createdByName,
      messageId: entry.messageId,
      messageAt: entry.messageAt,
    })
    invalidateHighlightLoads()
    upsertSeminarHighlight(saved)
    return saved
  } catch {
    return null
  }
}

export async function removeSeminarHighlight(sessionId: string, id: string): Promise<void> {
  const previous = seminarHighlights.value
  dropSeminarHighlight(id)
  try {
    await deleteSeminarHighlightApi(sessionId, id)
    invalidateHighlightLoads()
  } catch {
    seminarHighlights.value = previous
  }
}
