/**
 * Shared seminar highlights. The list comes from the seminar API.
 * A one-time read of the old browser cache uploads pins that never reached the server.
 */
import { ref } from 'vue'

import {
  MAX_SEMINAR_HIGHLIGHT_TEXT,
  type SeminarHighlight,
  createSeminarHighlightApi,
  deleteSeminarHighlightApi,
  highlightDedupeKey,
  listSeminarHighlightsApi,
  mergeSeminarHighlights,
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
    const parsed = raw ? (JSON.parse(raw) as SeminarHighlight[]) : []
    return Array.isArray(parsed) ? parsed : []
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

export function upsertSeminarHighlight(item: SeminarHighlight): void {
  const rest = seminarHighlights.value.filter((row) => row.id !== item.id)
  seminarHighlights.value = [item, ...rest]
}

export function dropSeminarHighlight(id: string): void {
  seminarHighlights.value = seminarHighlights.value.filter((row) => row.id !== id)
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
  const leftovers = readLocalHighlights(sessionId)
  try {
    const remote = await listSeminarHighlightsApi(sessionId)
    if (token !== highlightsLoadToken) {
      return
    }
    seminarHighlights.value = mergeSeminarHighlights(
      mergeSeminarHighlights(remote, leftovers),
      seminarHighlights.value
    )
    let migrateOk = true
    const remoteKeys = new Set(remote.map(highlightDedupeKey))
    for (const item of leftovers) {
      if (!item.text.trim() || remoteKeys.has(highlightDedupeKey(item))) {
        continue
      }
      try {
        const saved = await createSeminarHighlightApi(sessionId, {
          text: item.text,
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
      } catch {
        migrateOk = false
      }
    }
    if (migrateOk) {
      dropLocalHighlights(sessionId)
    }
  } catch {
    if (token === highlightsLoadToken) {
      seminarHighlights.value = leftovers
    }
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
