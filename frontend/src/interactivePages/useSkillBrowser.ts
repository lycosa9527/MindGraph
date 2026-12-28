import { ref, shallowRef } from 'vue'

import { authFetch } from '@/utils/api'

import { type InstalledSkill, isInstalledSkill } from './workspaceState'

type CatalogIdentity = NonNullable<InstalledSkill['skill']['catalog']>

export interface SkillSummary {
  id: string
  name: string
  catalog?: CatalogIdentity | null
}

export function isCatalogIdentity(value: CatalogIdentity) {
  return (
    typeof value?.slug === 'string' &&
    !!value.slug &&
    typeof value.version === 'string' &&
    !!value.version &&
    typeof value.publisher === 'string'
  )
}

export async function skillApi(signal: AbortSignal, path: string, init?: RequestInit) {
  signal.throwIfAborted()
  const response = await authFetch(`/api/teaching-workspace/${path}`, { ...init, signal })
  signal.throwIfAborted()
  if (!response.ok) throw new Error('workspace')
  return response
}

export async function readSkill(signal: AbortSignal, id: string) {
  const response = await skillApi(signal, `skills/${encodeURIComponent(id)}`)
  const row: InstalledSkill = await response.json()
  signal.throwIfAborted()
  if (!isInstalledSkill(row) || row.id !== id) throw new Error('skill')
  return row
}

async function fetchPage(signal: AbortSignal, query: string, start: number) {
  const response = await skillApi(
    signal,
    `skills?limit=30&offset=${start}&q=${encodeURIComponent(query)}`
  )
  const { items, total }: { items: SkillSummary[]; total: number } = await response.json()
  signal.throwIfAborted()
  if (
    !Array.isArray(items) ||
    !Number.isSafeInteger(total) ||
    total < 0 ||
    !items.every(
      (item) =>
        typeof item?.id === 'string' &&
        item.id &&
        typeof item.name === 'string' &&
        (item.catalog == null || isCatalogIdentity(item.catalog))
    )
  ) {
    throw new Error('skills')
  }
  const next = start + items.length
  return { items, next, more: items.length > 0 && next < total }
}

export function useSkillBrowser() {
  const installed = shallowRef<SkillSummary[]>([])
  const hasMore = ref(false)
  let term: string | undefined
  let offset = 0

  function reset() {
    installed.value = []
    hasMore.value = false
    term = undefined
    offset = 0
  }

  async function loadPage(signal: AbortSignal, query: string) {
    const { items, next, more } = await fetchPage(signal, query, offset)
    signal.throwIfAborted()
    const rows = [...installed.value, ...items]
    installed.value = [...new Map(rows.map((row) => [row.id, row])).values()]
    term = query
    offset = next
    hasMore.value = more
  }

  function existing(entry: CatalogIdentity, rows = installed.value) {
    return rows.find(
      ({ catalog }) =>
        catalog?.slug === entry.slug &&
        catalog.version === entry.version &&
        catalog.publisher === entry.publisher
    )
  }

  async function findInstallation(signal: AbortSignal, entry: CatalogIdentity) {
    const match = existing(entry)
    if (match || (term === '' && !hasMore.value)) return match
    // Search only matches local names, which can differ from the catalog title.
    // Check unseen pages on demand without retaining an entire library in memory.
    let start = term === '' ? offset : 0
    for (;;) {
      const { items, more, next } = await fetchPage(signal, '', start)
      const found = existing(entry, items)
      if (found || !more) return found
      start = next
    }
  }

  function forget(id: string) {
    const before = installed.value.length
    installed.value = installed.value.filter((row) => row.id !== id)
    if (installed.value.length < before) offset = Math.max(0, offset - 1)
  }

  return { installed, hasMore, reset, loadPage, existing, findInstallation, forget }
}
