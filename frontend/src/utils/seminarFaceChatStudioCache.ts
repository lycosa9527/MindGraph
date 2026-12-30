/**
 * Keep generated face-chat minutes, timeline, and mind map so reopening does not regenerate.
 */
import type { FaceChatMindmapSpec } from '@/utils/seminarFaceChatMindmap'
import {
  FACE_CHAT_TEMPLATE_IDS,
  type FaceChatMinutesModel,
  type FaceChatMinutesSection,
  type FaceChatTemplateId,
  type FaceChatTimelineCard,
} from '@/utils/seminarFaceChatReview'

const STORAGE_PREFIX = 'mg_face_studio_v1'
const NAMES_PREFIX = 'mg_face_studio_names_v1'
const TITLE_PREFIX = 'mg_face_studio_title_v1'
const MAX_CACHE_CHARS = 1_500_000

export type FaceChatStudioCacheScope = {
  sessionId: string
  fileId: string
}

export type FaceChatStudioCacheRecord = {
  language: string
  fingerprint: string
  minutes: Partial<Record<FaceChatTemplateId, FaceChatMinutesModel>>
  timeline: FaceChatTimelineCard[] | null
  mindmap: FaceChatMindmapSpec | null
}

export function faceChatTranscriptFingerprint(text: string): string {
  let hash = 0
  for (let index = 0; index < text.length; index += 1) {
    hash = (hash * 31 + text.charCodeAt(index)) | 0
  }
  return `${text.length}:${hash}`
}

function storage(): Storage | null {
  try {
    return globalThis.localStorage
  } catch {
    return null
  }
}

function scopeToken(scope: FaceChatStudioCacheScope): string {
  return `${scope.sessionId.trim() || 'none'}:${scope.fileId.trim() || 'open'}`
}

export function faceChatStudioCacheKey(
  scope: FaceChatStudioCacheScope,
  language: string,
  fingerprint: string
): string {
  const session = scope.sessionId.trim() || 'none'
  return `${STORAGE_PREFIX}:${session}:${language}:${fingerprint}`
}

function namesKey(scope: FaceChatStudioCacheScope): string {
  return `${NAMES_PREFIX}:${scopeToken(scope)}`
}

function titleKey(scope: FaceChatStudioCacheScope): string {
  return `${TITLE_PREFIX}:${scopeToken(scope)}`
}

export type FaceChatStudioTitleRecord = {
  title: string
  locked: boolean
}

export function readFaceChatStudioTitle(
  scope: FaceChatStudioCacheScope
): FaceChatStudioTitleRecord | null {
  const pending = parseTitleRecord(readJson(titleKey({ sessionId: scope.sessionId, fileId: '' })))
  if (!scope.fileId.trim()) return pending
  return parseTitleRecord(readJson(titleKey(scope))) ?? pending
}

export function writeFaceChatStudioTitle(
  scope: FaceChatStudioCacheScope,
  record: FaceChatStudioTitleRecord
): void {
  const title = record.title.trim()
  if (!title) return
  const stored = { title, locked: record.locked }
  writeJson(titleKey(scope), stored)
  if (scope.fileId.trim()) {
    writeJson(titleKey({ sessionId: scope.sessionId, fileId: '' }), stored)
  }
}

function parseTitleRecord(raw: unknown): FaceChatStudioTitleRecord | null {
  const parsed = asRecord(raw)
  if (!parsed) return null
  const title = asText(parsed.title).trim()
  if (!title) return null
  return { title, locked: parsed.locked === true }
}

function asRecord(value: unknown): Record<string, unknown> | null {
  if (!value || typeof value !== 'object' || Array.isArray(value)) return null
  return value as Record<string, unknown>
}

function asText(value: unknown): string {
  return typeof value === 'string' ? value : ''
}

function asStringList(value: unknown): string[] {
  if (!Array.isArray(value)) return []
  return value.filter((item): item is string => typeof item === 'string')
}

function parseSection(value: unknown): FaceChatMinutesSection | null {
  const record = asRecord(value)
  if (!record) return null
  const tone = record.tone
  if (tone !== 'blue' && tone !== 'green' && tone !== 'orange' && tone !== 'plain') return null
  return {
    titleKey: asText(record.titleKey),
    titleText: asText(record.titleText),
    tone,
    badge: asText(record.badge),
    bullets: asStringList(record.bullets),
    blocks: Array.isArray(record.blocks)
      ? record.blocks
          .map((item) => {
            const block = asRecord(item)
            if (!block) return null
            return { title: asText(block.title), bullets: asStringList(block.bullets) }
          })
          .filter((item): item is { title: string; bullets: string[] } => item != null)
      : undefined,
    steps: Array.isArray(record.steps)
      ? record.steps
          .map((item) => {
            const step = asRecord(item)
            if (!step) return null
            return { when: asText(step.when), who: asText(step.who), text: asText(step.text) }
          })
          .filter((item): item is { when: string; who: string; text: string } => item != null)
      : undefined,
    todos: Array.isArray(record.todos)
      ? record.todos
          .map((item) => {
            const todo = asRecord(item)
            if (!todo) return null
            return { text: asText(todo.text), owner: asText(todo.owner) }
          })
          .filter((item): item is { text: string; owner: string } => item != null)
      : undefined,
  }
}

function parseMinutes(value: unknown): FaceChatMinutesModel | null {
  const record = asRecord(value)
  if (!record) return null
  const sections = Array.isArray(record.sections)
    ? record.sections
        .map(parseSection)
        .filter((item): item is FaceChatMinutesSection => item != null)
    : []
  const title = asText(record.title)
  const summary = asText(record.summary)
  if (!title && !summary && !sections.length) return null
  return {
    title,
    speakers: asText(record.speakers),
    summary,
    sections,
  }
}

function parseTimeline(value: unknown): FaceChatTimelineCard[] | null {
  if (!Array.isArray(value)) return null
  const cards: FaceChatTimelineCard[] = []
  for (const item of value) {
    const record = asRecord(item)
    if (!record) continue
    const stamp = asText(record.stamp)
    const title = asText(record.title)
    if (!stamp || !title) continue
    cards.push({ stamp, title, body: asText(record.body) })
  }
  return cards.length ? cards : null
}

function parseMindmap(value: unknown): FaceChatMindmapSpec | null {
  const record = asRecord(value)
  if (!record) return null
  const spec = asRecord(record.spec)
  const diagramType = asText(record.diagramType).trim() || 'mindmap'
  if (!spec) return null
  return { spec, diagramType }
}

function parseRecord(raw: unknown): FaceChatStudioCacheRecord | null {
  const record = asRecord(raw)
  if (!record) return null
  const language = asText(record.language).trim()
  const fingerprint = asText(record.fingerprint).trim()
  if (!language || !fingerprint) return null
  const minutes: Partial<Record<FaceChatTemplateId, FaceChatMinutesModel>> = {}
  const storedMinutes = asRecord(record.minutes)
  if (storedMinutes) {
    for (const template of FACE_CHAT_TEMPLATE_IDS) {
      const parsed = parseMinutes(storedMinutes[template])
      if (parsed) minutes[template] = parsed
    }
  }
  return {
    language,
    fingerprint,
    minutes,
    timeline: parseTimeline(record.timeline),
    mindmap: parseMindmap(record.mindmap),
  }
}

function readJson(key: string): unknown {
  const store = storage()
  if (!store) return null
  try {
    const raw = store.getItem(key)
    if (!raw) return null
    return JSON.parse(raw) as unknown
  } catch {
    return null
  }
}

function writeJson(key: string, value: unknown): void {
  const store = storage()
  if (!store) return
  try {
    const raw = JSON.stringify(value)
    if (raw.length > MAX_CACHE_CHARS) return
    store.setItem(key, raw)
  } catch {
    /* Quota or private mode: keep generating on the next open. */
  }
}

export function readFaceChatStudioCache(
  scope: FaceChatStudioCacheScope,
  language: string,
  fingerprint: string
): FaceChatStudioCacheRecord | null {
  if (!fingerprint.trim() || !language.trim()) return null
  const parsed = parseRecord(readJson(faceChatStudioCacheKey(scope, language, fingerprint)))
  if (!parsed) return null
  if (parsed.language !== language || parsed.fingerprint !== fingerprint) return null
  return parsed
}

export function writeFaceChatStudioCache(
  scope: FaceChatStudioCacheScope,
  language: string,
  fingerprint: string,
  patch: Partial<Pick<FaceChatStudioCacheRecord, 'minutes' | 'timeline' | 'mindmap'>>
): void {
  if (!fingerprint.trim() || !language.trim()) return
  const current =
    readFaceChatStudioCache(scope, language, fingerprint) ??
    ({
      language,
      fingerprint,
      minutes: {},
      timeline: null,
      mindmap: null,
    } satisfies FaceChatStudioCacheRecord)
  const next: FaceChatStudioCacheRecord = {
    language,
    fingerprint,
    minutes: { ...current.minutes, ...(patch.minutes ?? {}) },
    timeline: patch.timeline !== undefined ? patch.timeline : current.timeline,
    mindmap: patch.mindmap !== undefined ? patch.mindmap : current.mindmap,
  }
  writeJson(faceChatStudioCacheKey(scope, language, fingerprint), next)
}

export function clearFaceChatStudioCache(
  scope: FaceChatStudioCacheScope,
  language: string,
  fingerprint: string
): void {
  const store = storage()
  if (!store || !fingerprint.trim() || !language.trim()) return
  try {
    store.removeItem(faceChatStudioCacheKey(scope, language, fingerprint))
  } catch {
    /* Ignore storage failures. */
  }
}

/** Drop cached minutes and timeline, keep a previously generated mind map. */
export function clearFaceChatStudioDrafts(
  scope: FaceChatStudioCacheScope,
  language: string,
  fingerprint: string
): void {
  const current = readFaceChatStudioCache(scope, language, fingerprint)
  if (!current) return
  if (!current.mindmap) {
    clearFaceChatStudioCache(scope, language, fingerprint)
    return
  }
  writeJson(faceChatStudioCacheKey(scope, language, fingerprint), {
    language,
    fingerprint,
    minutes: {},
    timeline: null,
    mindmap: current.mindmap,
  } satisfies FaceChatStudioCacheRecord)
}

function parseSpeakerNames(raw: unknown): Record<number, string> {
  const parsed = asRecord(raw)
  if (!parsed) return {}
  const names: Record<number, string> = {}
  for (const [key, value] of Object.entries(parsed)) {
    const speakerId = Number(key)
    if (!Number.isInteger(speakerId) || speakerId < 0) continue
    if (typeof value !== 'string' || !value.trim()) continue
    names[speakerId] = value.trim()
  }
  return names
}

export function readFaceChatStudioSpeakerNames(
  scope: FaceChatStudioCacheScope
): Record<number, string> {
  const pending = parseSpeakerNames(readJson(namesKey({ sessionId: scope.sessionId, fileId: '' })))
  if (!scope.fileId.trim()) return pending
  return { ...pending, ...parseSpeakerNames(readJson(namesKey(scope))) }
}

export function writeFaceChatStudioSpeakerNames(
  scope: FaceChatStudioCacheScope,
  names: Record<number, string>
): void {
  const stored: Record<string, string> = {}
  for (const [key, value] of Object.entries(names)) {
    const speakerId = Number(key)
    if (!Number.isInteger(speakerId) || speakerId < 0) continue
    if (!value.trim()) continue
    stored[String(speakerId)] = value.trim()
  }
  writeJson(namesKey(scope), stored)
  if (scope.fileId.trim()) {
    writeJson(namesKey({ sessionId: scope.sessionId, fileId: '' }), stored)
  }
}
