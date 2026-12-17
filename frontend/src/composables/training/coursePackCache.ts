/**
 * One download of the live course's COS files. Later slides read the local copy.
 */
import { reactive } from 'vue'

import { apiRequest } from '@/utils/apiClient'

export type CoursePackPhase = 'idle' | 'downloading' | 'ready' | 'error'

export const coursePack = reactive({
  phase: 'idle' as CoursePackPhase,
  loadedBytes: 0,
  speedBps: 0,
  done: 0,
  total: 0,
  failed: 0,
  viaLan: false,
})

const CACHE_NAME = 'mindgraph-course-pack'
const ASSET_PREFIX = '/api/training/assets/'
const blobs = new Map<string, string>()
const files = new Map<string, Blob>()
const expected = new Set<string>()
const failed = new Set<string>()
const samples: { t: number; bytes: number }[] = []
let listReady = false
let generation = 0
let activeKey = ''

export type PackGen = () => boolean
export type PackFetcher = (key: string, genOk: PackGen) => Promise<Blob | null>

let packFetcher: PackFetcher | null = null
let haveHook: ((key: string) => void) | null = null
let shareHook: ((keys: string[]) => Promise<void>) | null = null
let holdHook: ((key: string) => void) | null = null

export function setCoursePackFetcher(fetcher: PackFetcher | null): void {
  packFetcher = fetcher
}

export function setCoursePackHaveHook(hook: ((key: string) => void) | null): void {
  haveHook = hook
}

export function setCoursePackShareHook(hook: ((keys: string[]) => Promise<void>) | null): void {
  shareHook = hook
}

export function setCoursePackHoldHook(hook: ((key: string) => void) | null): void {
  holdHook = hook
}

export function coursePackFile(url: string): Blob | null {
  return files.get(packKey(url)) ?? null
}

export function packKey(url: string): string {
  const raw = url.trim()
  if (!raw) return ''
  try {
    return new URL(raw, 'http://local').pathname
  } catch {
    return raw.split('?')[0] || raw
  }
}

/** Blob URL while this course is cached. Holds pack files until their bytes arrive. */
export function courseAssetUrl(url: string | null | undefined): string {
  void coursePack.phase
  void coursePack.done
  void coursePack.failed
  const raw = (url || '').trim()
  if (!raw) return ''
  const key = packKey(raw)
  const local = blobs.get(key)
  if (local) return local
  if (coursePack.phase !== 'downloading' || !key.startsWith(ASSET_PREFIX)) return raw
  if (!listReady || (expected.has(key) && !failed.has(key))) return ''
  return raw
}

export function formatPackSpeed(bps: number): string {
  if (!Number.isFinite(bps) || bps < 1024) return '0 KB/s'
  if (bps < 1024 * 1024) {
    const kilo = bps / 1024
    return `${kilo < 10 ? kilo.toFixed(1) : kilo.toFixed(0)} KB/s`
  }
  return `${(bps / (1024 * 1024)).toFixed(1)} MB/s`
}

export function resetCoursePack(): void {
  generation += 1
  activeKey = ''
  listReady = false
  expected.clear()
  failed.clear()
  samples.length = 0
  for (const objectUrl of blobs.values()) URL.revokeObjectURL(objectUrl)
  blobs.clear()
  files.clear()
  coursePack.phase = 'idle'
  coursePack.loadedBytes = 0
  coursePack.speedBps = 0
  coursePack.done = 0
  coursePack.total = 0
  coursePack.failed = 0
  coursePack.viaLan = false
}

/** Start holding asset URLs for this session. False when that download is already running. */
export function beginCoursePack(sessionKey: string): boolean {
  if (sessionKey === activeKey && coursePack.phase !== 'idle') return false
  resetCoursePack()
  activeKey = sessionKey
  listReady = false
  coursePack.phase = 'downloading'
  return true
}

export function failCoursePack(): void {
  listReady = true
  coursePack.speedBps = 0
  coursePack.phase = 'error'
}

function mediaTypeForKey(key: string, header: string): string {
  const declared = header.split(';')[0].trim().toLowerCase()
  if (declared && declared !== 'application/octet-stream') return declared
  const path = key.split('?')[0].toLowerCase()
  if (path.endsWith('.mp3')) return 'audio/mpeg'
  if (path.endsWith('.wav')) return 'audio/wav'
  if (path.endsWith('.m4a')) return 'audio/mp4'
  if (path.endsWith('.mp4') || path.endsWith('.m4v')) return 'video/mp4'
  if (path.endsWith('.mov')) return 'video/quicktime'
  if (path.endsWith('.webm')) {
    return path.includes('/voice/') || path.includes('/music/') ? 'audio/webm' : 'video/webm'
  }
  if (path.endsWith('.png')) return 'image/png'
  if (path.endsWith('.jpg') || path.endsWith('.jpeg')) return 'image/jpeg'
  if (path.endsWith('.webp')) return 'image/webp'
  return declared || 'application/octet-stream'
}

function typedBlob(key: string, blob: Blob): Blob {
  const type = mediaTypeForKey(key, blob.type)
  if (type === blob.type) return blob
  return new Blob([blob], { type })
}

function remember(key: string, blob: Blob, share = true): void {
  const typed = typedBlob(key, blob)
  const previous = blobs.get(key)
  if (previous) URL.revokeObjectURL(previous)
  files.set(key, typed)
  blobs.set(key, URL.createObjectURL(typed))
  if (share) haveHook?.(key)
}

function noteBytes(total: number): void {
  const now = performance.now()
  samples.push({ t: now, bytes: total })
  const cutoff = now - 1000
  while (samples.length > 1 && samples[0] && samples[0].t < cutoff) samples.shift()
  const first = samples[0]
  if (!first) return
  const seconds = (now - first.t) / 1000
  if (seconds >= 0.25) coursePack.speedBps = (total - first.bytes) / seconds
}

async function readCached(key: string): Promise<Blob | null> {
  if (typeof caches === 'undefined') return null
  try {
    const cache = await caches.open(CACHE_NAME)
    const hit = await cache.match(key)
    if (!hit) return null
    return await hit.blob()
  } catch {
    return null
  }
}

async function storeCached(key: string, blob: Blob, type: string): Promise<void> {
  if (typeof caches === 'undefined') return
  try {
    const cache = await caches.open(CACHE_NAME)
    await cache.put(
      key,
      new Response(blob, { headers: { 'Content-Type': type || 'application/octet-stream' } })
    )
  } catch {
    // This tab still plays from the blob URL when the disk cache is full.
  }
}

async function downloadPackBlob(key: string, genOk: PackGen): Promise<Blob> {
  const response = await apiRequest(`${key}?proxy=1&stream=1`)
  if (!genOk()) throw new Error('pack')
  if (!response.ok || !response.body) throw new Error('pack')
  const reader = response.body.getReader()
  const chunks: ArrayBuffer[] = []
  let heldAt = performance.now()
  while (genOk()) {
    const step = await reader.read()
    if (step.done) break
    if (!step.value) continue
    const view = step.value
    chunks.push(view.buffer.slice(view.byteOffset, view.byteOffset + view.byteLength))
    coursePack.loadedBytes += view.byteLength
    noteBytes(coursePack.loadedBytes)
    if (holdHook && performance.now() - heldAt > 10000) {
      heldAt = performance.now()
      holdHook(key)
    }
  }
  if (!genOk()) {
    await reader.cancel()
    throw new Error('pack')
  }
  const type = mediaTypeForKey(key, response.headers.get('Content-Type') || '')
  return new Blob(chunks, { type })
}

async function warmCached(urls: string[]): Promise<void> {
  const ready: string[] = []
  for (const url of urls) {
    const blob = await readCached(url)
    if (!blob || files.has(url)) continue
    remember(url, blob, false)
    ready.push(url)
  }
  if (ready.length && shareHook) await shareHook(ready)
}

async function pullOne(key: string, gen: number): Promise<void> {
  const genOk = (): boolean => gen === generation
  const existing = files.get(key)
  if (existing) {
    coursePack.loadedBytes += existing.size
    coursePack.done += 1
    return
  }
  const cached = await readCached(key)
  if (!genOk()) return
  if (cached) {
    remember(key, cached)
    coursePack.loadedBytes += cached.size
    coursePack.done += 1
    return
  }
  const fromLan = packFetcher ? await packFetcher(key, genOk) : null
  if (!genOk()) return
  if (fromLan) {
    remember(key, fromLan)
    coursePack.loadedBytes += fromLan.size
    noteBytes(coursePack.loadedBytes)
    await storeCached(key, fromLan, fromLan.type)
    coursePack.done += 1
    return
  }
  const blob = await downloadPackBlob(key, genOk)
  if (!genOk()) return
  remember(key, blob)
  await storeCached(key, blob, blob.type)
  coursePack.done += 1
}

async function pool(urls: string[], gen: number): Promise<void> {
  let cursor = 0
  const workers = Array.from({ length: Math.min(2, urls.length) }, async () => {
    while (gen === generation) {
      const index = cursor
      cursor += 1
      const url = urls[index]
      if (!url) return
      try {
        await pullOne(url, gen)
      } catch {
        if (gen !== generation) return
        failed.add(url)
        coursePack.failed += 1
        coursePack.done += 1
      }
    }
  })
  await Promise.all(workers)
}

export async function runCoursePack(urls: string[]): Promise<void> {
  const gen = generation
  const unique = [...new Set(urls.map(packKey).filter((url) => url.startsWith(ASSET_PREFIX)))]
  expected.clear()
  failed.clear()
  unique.forEach((url) => expected.add(url))
  listReady = true
  coursePack.total = unique.length
  coursePack.done = 0
  coursePack.failed = 0
  coursePack.loadedBytes = 0
  coursePack.speedBps = 0
  if (!unique.length) {
    coursePack.phase = 'ready'
    return
  }
  coursePack.phase = 'downloading'
  await warmCached(unique)
  if (gen !== generation) return
  await pool(unique, gen)
  if (gen !== generation) return
  finishPackPhase()
}

export async function retryFailedCoursePack(): Promise<void> {
  if (coursePack.phase === 'downloading') return
  const urls = [...failed]
  if (!urls.length) return
  const gen = generation
  failed.clear()
  coursePack.failed = 0
  coursePack.done = Math.max(0, coursePack.total - urls.length)
  coursePack.speedBps = 0
  coursePack.phase = 'downloading'
  await pool(urls, gen)
  if (gen !== generation) return
  finishPackPhase()
}

function finishPackPhase(): void {
  coursePack.speedBps = 0
  const missedAll = coursePack.total > 0 && coursePack.failed === coursePack.total
  coursePack.phase = missedAll ? 'error' : 'ready'
}
