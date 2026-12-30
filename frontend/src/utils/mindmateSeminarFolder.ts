/**
 * Shared seminar background files.
 */
import { ref } from 'vue'

import { swissGlassPrompt } from '@/composables/common/useSwissGlassPrompt'
import {
  apiDelete,
  apiGet,
  apiPost,
  apiRequest,
  apiRequestJson,
  apiUpload,
  parseApiErrorDetail,
} from '@/utils/apiClient'
import {
  type SeminarDiagramArtifact,
  type SeminarDocumentArtifact,
  type SeminarReplyArtifactPayload,
  seminarTranscriptVisuals,
} from '@/utils/mindmateSeminarArtifacts'
import {
  parseSeminarBriefCard,
  parseSeminarSummaryCard,
  parseSeminarVideoCard,
  seminarBriefPlainText,
  seminarSummaryPlainText,
  seminarVideoPlainText,
} from '@/utils/mindmateSeminarCards'

export const SEMINAR_BACKGROUND_FILE_ACCEPT =
  '.pdf,.doc,.docx,.ppt,.pptx,.xls,.xlsx,.txt,.md,.png,.jpg,.jpeg,.webp,.gif'

export interface SeminarBackgroundFile {
  id: string
  filename: string
  contentType: string
  sizeBytes: number
  uploaderName: string
  pinned: boolean
  pinnedAt: string | null
  createdAt: string
  sourceMessageId: number | null
  listed: boolean
  artifact: boolean
  /** ``face_chat`` files belong in 面聊文档. */
  kind: string
  diagramId: string | null
}

interface SeminarBackgroundFileRaw {
  id: string
  filename: string
  content_type: string
  size_bytes: number
  uploader_name?: string
  pinned?: boolean
  pinned_at?: string | null
  created_at: string
  source_message_id?: number | null
  listed?: boolean
  artifact?: boolean
  kind?: string
  diagram_id?: string | null
}

function mapFile(raw: SeminarBackgroundFileRaw): SeminarBackgroundFile {
  return {
    id: raw.id,
    filename: raw.filename,
    contentType: raw.content_type,
    sizeBytes: raw.size_bytes,
    uploaderName: raw.uploader_name || '',
    pinned: Boolean(raw.pinned),
    pinnedAt: raw.pinned_at || null,
    createdAt: raw.created_at,
    sourceMessageId: typeof raw.source_message_id === 'number' ? raw.source_message_id : null,
    listed: Boolean(raw.listed),
    artifact: Boolean(raw.artifact),
    kind: typeof raw.kind === 'string' ? raw.kind : '',
    diagramId: typeof raw.diagram_id === 'string' && raw.diagram_id ? raw.diagram_id : null,
  }
}

const SEMINAR_MESSAGE_FILE_RE = /\[\[sf:([0-9a-fA-F-]{36})\|([^\]]*)\]\]/g

export interface SeminarMessageFileRef {
  id: string
  filename: string
}

const SEMINAR_VOICE_EXTS = new Set(['webm', 'weba', 'mp3', 'm4a', 'wav', 'ogg'])

export function isSeminarVoiceFilename(filename: string): boolean {
  const ext = filename.split('.').pop()?.toLowerCase() || ''
  return SEMINAR_VOICE_EXTS.has(ext)
}

export function seminarMessageFileToken(id: string, filename: string): string {
  const encoded = encodeURIComponent(filename).replace(/\]/g, '%5D')
  return `[[sf:${id}|${encoded}]]`
}

export function seminarCiteMessageBlock(
  cited: Array<{ fileId: string; filename: string }>
): string {
  return cited.map((item) => seminarMessageFileToken(item.fileId, item.filename)).join('\n')
}

export function splitSeminarMessageFiles(content: string): {
  text: string
  files: SeminarMessageFileRef[]
} {
  const files: SeminarMessageFileRef[] = []
  const text = (content || '')
    .replace(SEMINAR_MESSAGE_FILE_RE, (_match, id: string, encoded: string) => {
      let filename: string
      try {
        filename = decodeURIComponent(encoded)
      } catch {
        try {
          filename = decodeURIComponent(encoded.replace(/%(?![0-9A-Fa-f]{2})/g, '%25'))
        } catch {
          filename = encoded
        }
      }
      files.push({ id, filename })
      return ''
    })
    .replace(/\n{3,}/g, '\n\n')
    .trim()
  return { text, files }
}

export function seminarBubblePlainText(content: string): string {
  const raw = (content || '').trim()
  if (!raw) {
    return ''
  }
  const summary = parseSeminarSummaryCard(raw)
  if (summary) {
    return seminarSummaryPlainText(summary)
  }
  const brief = parseSeminarBriefCard(raw)
  if (brief) {
    return seminarBriefPlainText(brief)
  }
  const video = parseSeminarVideoCard(raw)
  if (video) {
    return seminarVideoPlainText(video)
  }
  const split = splitSeminarMessageFiles(raw)
  const text = split.text
    .replace(/!\[[^\]]*]\([^)]+\)/g, '')
    .replace(/<!--\s*mg-diagram-id:[a-f0-9-]+\s*-->/gi, '')
    .replace(/\n{3,}/g, '\n\n')
    .trim()
  const names = split.files.map((file) => file.filename).filter(Boolean)
  return [text, ...names].filter(Boolean).join('\n')
}

export function formatSeminarFileSize(bytes: number): string {
  if (bytes < 1024) {
    return `${bytes} B`
  }
  if (bytes < 1024 * 1024) {
    return `${Math.max(1, Math.round(bytes / 1024))} KB`
  }
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`
}

export {
  seminarFileFailureMessage,
  seminarFileFailureRetries,
  seminarFileNotice,
  seminarFileReason,
  type SeminarFileReason,
} from '@/utils/mindmateSeminarFileErrors'

const seminarFileMetaCache = new Map<string, SeminarBackgroundFile>()
const seminarFileMetaRevision = ref(0)
const seminarLocalDocuments = new Map<string, { blob: Blob; text: string }>()

function seminarLocalDocumentKey(sessionId: string, fileId: string): string {
  return `${sessionId.trim()}:${fileId.trim()}`
}

/** Replay shelf: open and download this file without a seminar upload. */
export function rememberSeminarLocalDocument(
  sessionId: string,
  file: SeminarBackgroundFile,
  body: Blob | string
): void {
  const key = seminarLocalDocumentKey(sessionId, file.id)
  if (!key || key.startsWith(':') || key.endsWith(':')) {
    return
  }
  rememberSeminarBackgroundFile(sessionId, file)
  if (typeof body === 'string') {
    seminarLocalDocuments.set(key, {
      blob: new Blob([body], { type: 'text/plain;charset=utf-8' }),
      text: body,
    })
    return
  }
  seminarLocalDocuments.set(key, { blob: body, text: '' })
}

export function forgetSeminarLocalDocuments(sessionId: string): void {
  const prefix = `${sessionId.trim()}:`
  if (prefix === ':') {
    return
  }
  let dropped = false
  for (const key of seminarLocalDocuments.keys()) {
    if (key.startsWith(prefix)) {
      seminarLocalDocuments.delete(key)
      dropped = true
    }
  }
  for (const key of seminarFileMetaCache.keys()) {
    if (key.startsWith(prefix)) {
      seminarFileMetaCache.delete(key)
      dropped = true
    }
  }
  if (dropped) {
    seminarFileMetaRevision.value += 1
  }
}

const RENAMED_EXT_RE = /\.[A-Za-z0-9]{1,8}$/

let seminarRenamePromptOpen = false

/** Keep the original extension when a rename is typed as a title only. */
export function seminarRenameFilename(current: string, requested: string): string {
  const next = requested.trim()
  const currentExt = RENAMED_EXT_RE.exec(current.trim())?.[0] || ''
  if (!currentExt || next.toLowerCase().endsWith(currentExt.toLowerCase())) {
    return next
  }
  const stem = next.replace(RENAMED_EXT_RE, '').trim()
  return `${stem || next}${currentExt}`
}

export function rememberSeminarBackgroundFile(
  sessionId: string,
  file: SeminarBackgroundFile
): void {
  const session = sessionId.trim()
  if (!session || !file.id) {
    return
  }
  seminarFileMetaCache.set(`${session}:${file.id}`, file)
  seminarFileMetaRevision.value += 1
}

/** Shelf name when a rename has replaced the name stored in a chat message. */
export function seminarLiveFilename(sessionId: string, fileId: string, fallback: string): string {
  void seminarFileMetaRevision.value
  const session = sessionId.trim()
  const id = fileId.trim()
  if (!session || !id) {
    return fallback
  }
  return seminarFileMetaCache.get(`${session}:${id}`)?.filename || fallback
}

/**
 * Ask for a new shelf name after the dropdown click has finished.
 * Opening the prompt in that same click dismisses it immediately.
 */
export async function promptSeminarBackgroundRename(
  t: (key: string) => string,
  currentFilename: string
): Promise<string | null> {
  if (seminarRenamePromptOpen) {
    return null
  }
  seminarRenamePromptOpen = true
  try {
    await new Promise<void>((resolve) => {
      window.setTimeout(resolve, 0)
    })
    const typed = await swissGlassPrompt(
      t('mindmate.folder.renameHint'),
      t('mindmate.folder.rename'),
      {
        ribbonKey: 'mindmate.folder.rename',
        titleKey: 'mindmate.folder.rename',
        line1Key: 'mindmate.folder.renameHint',
        confirmButtonText: t('common.confirm'),
        cancelButtonText: t('common.cancel'),
        confirmLabelKey: 'common.confirm',
        cancelLabelKey: 'common.cancel',
        inputValue: currentFilename,
        inputPattern: /\S+/,
        inputErrorMessage: t('mindmate.folder.renameRequired'),
        inputMaxLength: 180,
      }
    )
    const next = seminarRenameFilename(currentFilename, typed)
    if (!next || next === currentFilename) {
      return null
    }
    return next
  } catch {
    return null
  } finally {
    seminarRenamePromptOpen = false
  }
}

export async function fetchSeminarBackgroundFile(
  sessionId: string,
  fileId: string
): Promise<SeminarBackgroundFile | null> {
  const session = sessionId.trim()
  const id = fileId.trim()
  if (!session || !id) {
    return null
  }
  const cacheKey = `${session}:${id}`
  const cached = seminarFileMetaCache.get(cacheKey)
  if (cached) {
    return cached
  }
  try {
    const raw = await apiRequestJson<SeminarBackgroundFileRaw>(
      `/api/mindmate/seminar/background-files/${encodeURIComponent(id)}?session_id=${encodeURIComponent(session)}`
    )
    const file = mapFile(raw)
    rememberSeminarBackgroundFile(session, file)
    return file
  } catch {
    return null
  }
}

export function seminarArtifactFromPayload(raw: unknown): SeminarBackgroundFile | null {
  if (!raw || typeof raw !== 'object') {
    return null
  }
  const row = raw as SeminarBackgroundFileRaw
  if (!row.id || !row.filename) {
    return null
  }
  return mapFile({
    ...row,
    content_type: row.content_type || '',
    size_bytes: row.size_bytes || 0,
    created_at: row.created_at || new Date().toISOString(),
  })
}

export interface SeminarReplyArtifactList {
  items: SeminarBackgroundFile[]
  diagrams: SeminarDiagramArtifact[]
  documents: SeminarDocumentArtifact[]
}

export async function listSeminarReplyArtifacts(
  sessionId: string
): Promise<SeminarReplyArtifactList> {
  const payload = await apiRequestJson<
    SeminarReplyArtifactPayload & { items?: SeminarBackgroundFileRaw[] }
  >(`/api/mindmate/seminar/${encodeURIComponent(sessionId)}/reply-artifacts`)
  const visuals = seminarTranscriptVisuals(payload)
  return {
    items: (payload.items || []).map(mapFile),
    diagrams: visuals.diagrams,
    documents: visuals.documents,
  }
}

export async function shelveSeminarItem(
  sessionId: string,
  body: {
    kind: 'file' | 'diagram'
    destination: 'resource' | 'artifact'
    fileId?: string
    diagramId?: string
    title?: string
  }
): Promise<SeminarBackgroundFile> {
  const raw = await apiRequestJson<SeminarBackgroundFileRaw>(
    `/api/mindmate/seminar/${encodeURIComponent(sessionId)}/shelf`,
    {
      method: 'POST',
      body: JSON.stringify({
        kind: body.kind,
        destination: body.destination,
        file_id: body.fileId || '',
        diagram_id: body.diagramId || '',
        title: body.title || '',
      }),
    }
  )
  const file = mapFile(raw)
  rememberSeminarBackgroundFile(sessionId, file)
  return file
}

export async function claimSeminarFaceChat(
  sessionId: string,
  token: string,
  refresh = false
): Promise<void> {
  await apiRequestJson(`/api/mindmate/seminar/${encodeURIComponent(sessionId)}/face-chat/claim`, {
    method: 'POST',
    body: JSON.stringify({ token, refresh }),
  })
}

export async function releaseSeminarFaceChat(sessionId: string, token: string): Promise<void> {
  await apiRequestJson(`/api/mindmate/seminar/${encodeURIComponent(sessionId)}/face-chat/release`, {
    method: 'POST',
    body: JSON.stringify({ token }),
  })
}

export async function publishSeminarFaceChatLive(
  sessionId: string,
  body: { content: string; token: string }
): Promise<void> {
  await apiRequestJson(`/api/mindmate/seminar/${encodeURIComponent(sessionId)}/face-chat/live`, {
    method: 'POST',
    body: JSON.stringify({
      content: body.content,
      token: body.token,
    }),
  })
}

export interface SeminarFaceChatSessionItem {
  id: string
  filename: string
  createdAt: string
  sizeBytes: number
}

export async function listSeminarFaceChatSessions(
  sessionId: string
): Promise<SeminarFaceChatSessionItem[]> {
  const payload = await apiRequestJson<{
    items: { id: string; filename: string; created_at: string; size_bytes: number }[]
  }>(`/api/mindmate/seminar/${encodeURIComponent(sessionId)}/face-chat/sessions`)
  return (payload.items || []).map((item) => ({
    id: item.id,
    filename: item.filename,
    createdAt: item.created_at,
    sizeBytes: item.size_bytes,
  }))
}

export async function readSeminarFaceChatText(sessionId: string, fileId: string): Promise<string> {
  const response = await apiRequest(
    `/api/mindmate/seminar/background-files/${encodeURIComponent(fileId)}/content?session_id=${encodeURIComponent(sessionId)}`
  )
  if (!response.ok) {
    const payload = await response.json().catch(() => null)
    throw new Error(parseApiErrorDetail(payload, response.statusText || 'read_failed'))
  }
  return response.text()
}

export async function readSeminarFaceChatAudio(
  sessionId: string,
  fileId: string
): Promise<Blob | null> {
  const response = await apiRequest(
    `/api/mindmate/seminar/${encodeURIComponent(sessionId)}/face-chat/audio?file_id=${encodeURIComponent(fileId)}`
  )
  if (response.status === 404) {
    return null
  }
  if (!response.ok) {
    const payload = await response.json().catch(() => null)
    throw new Error(parseApiErrorDetail(payload, response.statusText || 'read_failed'))
  }
  return response.blob()
}

export async function saveSeminarFaceChatAudio(
  sessionId: string,
  body: { fileId: string; token: string; wav: Blob }
): Promise<void> {
  const form = new FormData()
  form.append('file_id', body.fileId)
  form.append('token', body.token)
  form.append('audio', body.wav, `${body.fileId}.wav`)
  const response = await apiRequest(
    `/api/mindmate/seminar/${encodeURIComponent(sessionId)}/face-chat/audio`,
    { method: 'PUT', body: form }
  )
  if (!response.ok) {
    const payload = await response.json().catch(() => null)
    throw new Error(parseApiErrorDetail(payload, response.statusText || 'upload_failed'))
  }
}

export async function saveSeminarFaceChat(
  sessionId: string,
  body: { content: string; filename: string; fileId: string; token: string; fresh?: boolean }
): Promise<SeminarBackgroundFile> {
  const raw = await apiRequestJson<SeminarBackgroundFileRaw>(
    `/api/mindmate/seminar/${encodeURIComponent(sessionId)}/face-chat`,
    {
      method: 'PUT',
      body: JSON.stringify({
        content: body.content,
        filename: body.filename,
        file_id: body.fileId,
        token: body.token,
        fresh: Boolean(body.fresh),
      }),
    }
  )
  const file = mapFile(raw)
  rememberSeminarBackgroundFile(sessionId, file)
  return file
}

export async function archiveSeminarReplyDocx(
  sessionId: string,
  messageId: number
): Promise<SeminarBackgroundFile> {
  const raw = await apiRequestJson<SeminarBackgroundFileRaw>(
    `/api/mindmate/seminar/${encodeURIComponent(sessionId)}/reply-artifacts`,
    {
      method: 'POST',
      body: JSON.stringify({ message_id: messageId }),
    }
  )
  return mapFile(raw)
}

export async function listSeminarBackgroundFiles(
  sessionId: string
): Promise<SeminarBackgroundFile[]> {
  const payload = await apiRequestJson<{ items: SeminarBackgroundFileRaw[] }>(
    `/api/mindmate/seminar/background-files?session_id=${encodeURIComponent(sessionId)}`
  )
  return (payload.items || []).map(mapFile)
}

export async function uploadSeminarBackgroundFile(
  sessionId: string,
  file: File,
  options: { listed?: boolean } = {}
): Promise<SeminarBackgroundFile> {
  const body = new FormData()
  body.append('session_id', sessionId)
  body.append('file', file, file.name)
  if (options.listed === false) {
    body.append('listed', 'false')
  }
  const response = await apiUpload('/api/mindmate/seminar/background-files', body)
  if (!response.ok) {
    const payload = await response.json().catch(() => null)
    throw new Error(parseApiErrorDetail(payload, response.statusText || 'upload_failed'))
  }
  const payload = (await response.json()) as SeminarBackgroundFileRaw
  return mapFile(payload)
}

export async function renameSeminarBackgroundFile(
  sessionId: string,
  fileId: string,
  filename: string
): Promise<SeminarBackgroundFile> {
  const payload = await apiRequestJson<SeminarBackgroundFileRaw>(
    `/api/mindmate/seminar/background-files/${encodeURIComponent(fileId)}`,
    {
      method: 'PATCH',
      body: JSON.stringify({ session_id: sessionId, filename }),
    }
  )
  const file = mapFile(payload)
  rememberSeminarBackgroundFile(sessionId, file)
  return file
}

export async function pinSeminarBackgroundFile(
  sessionId: string,
  fileId: string,
  pinned: boolean
): Promise<SeminarBackgroundFile> {
  const response = await apiPost(
    `/api/mindmate/seminar/background-files/${encodeURIComponent(fileId)}/pin`,
    {
      session_id: sessionId,
      pinned,
    }
  )
  if (!response.ok) {
    const payload = await response.json().catch(() => null)
    throw new Error(parseApiErrorDetail(payload, response.statusText || 'pin_failed'))
  }
  const payload = (await response.json()) as SeminarBackgroundFileRaw
  return mapFile(payload)
}

export async function deleteSeminarBackgroundFile(
  sessionId: string,
  fileId: string
): Promise<void> {
  const response = await apiDelete(
    `/api/mindmate/seminar/background-files/${encodeURIComponent(fileId)}?session_id=${encodeURIComponent(sessionId)}`
  )
  if (!response.ok) {
    const payload = await response.json().catch(() => null)
    throw new Error(parseApiErrorDetail(payload, response.statusText || 'delete_failed'))
  }
}

async function fetchSeminarBackgroundBytes(
  sessionId: string,
  fileId: string,
  kind: 'content' | 'download',
  signal?: AbortSignal
): Promise<Blob> {
  const local = seminarLocalDocuments.get(seminarLocalDocumentKey(sessionId, fileId))
  if (local) {
    return local.blob
  }
  const response = await apiGet(
    `/api/mindmate/seminar/background-files/${encodeURIComponent(fileId)}/${kind}?session_id=${encodeURIComponent(sessionId)}`,
    signal ? { signal } : {}
  )
  if (!response.ok) {
    const payload = await response.json().catch(() => null)
    throw new Error(parseApiErrorDetail(payload, response.statusText || kind))
  }
  return response.blob()
}

export async function fetchSeminarBackgroundBlob(
  sessionId: string,
  fileId: string,
  signal?: AbortSignal
): Promise<Blob> {
  return fetchSeminarBackgroundBytes(sessionId, fileId, 'content', signal)
}

export async function downloadSeminarBackgroundFile(
  sessionId: string,
  file: SeminarBackgroundFile
): Promise<void> {
  const blob = await fetchSeminarBackgroundBytes(sessionId, file.id, 'download')
  const url = URL.createObjectURL(blob)
  const anchor = document.createElement('a')
  anchor.href = url
  anchor.download = file.filename
  document.body.appendChild(anchor)
  anchor.click()
  anchor.remove()
  URL.revokeObjectURL(url)
}

export type SeminarFilePreviewMode = 'image' | 'pdf' | 'text' | 'office' | 'unsupported'

const OFFICE_EXTS = new Set(['doc', 'docx', 'ppt', 'pptx', 'xls', 'xlsx'])

export function seminarFilePreviewMode(
  contentType: string,
  filename: string
): SeminarFilePreviewMode {
  const type = (contentType || '').toLowerCase()
  const ext = filename.split('.').pop()?.toLowerCase() || ''
  if (type.startsWith('image/') || ['png', 'jpg', 'jpeg', 'webp', 'gif'].includes(ext)) {
    return 'image'
  }
  if (type === 'application/pdf' || ext === 'pdf') {
    return 'pdf'
  }
  if (
    OFFICE_EXTS.has(ext) ||
    type.includes('officedocument') ||
    type.includes('msword') ||
    type.includes('ms-powerpoint') ||
    type.includes('ms-excel')
  ) {
    return 'office'
  }
  if (
    type.startsWith('text/') ||
    type === 'application/json' ||
    ['txt', 'md', 'markdown', 'csv', 'json', 'log'].includes(ext)
  ) {
    return 'text'
  }
  return 'unsupported'
}

export type SeminarPreviewPayload =
  { kind: 'pdf'; data: Uint8Array } | { kind: 'text'; text: string }

export function seminarPreviewFromResponse(
  contentType: string,
  body: Uint8Array
): SeminarPreviewPayload {
  const type = (contentType || '').toLowerCase()
  if (type.includes('text/plain') || type.includes('text/markdown')) {
    return { kind: 'text', text: new TextDecoder('utf-8').decode(body) }
  }
  return { kind: 'pdf', data: body }
}

async function localSeminarPreview(local: {
  blob: Blob
  text: string
}): Promise<SeminarPreviewPayload> {
  const type = local.blob.type.toLowerCase()
  const head = new Uint8Array(await local.blob.slice(0, 5).arrayBuffer())
  const isPdf =
    type.includes('pdf') ||
    (head[0] === 0x25 && head[1] === 0x50 && head[2] === 0x44 && head[3] === 0x46)
  if (isPdf) {
    return { kind: 'pdf', data: new Uint8Array(await local.blob.arrayBuffer()) }
  }
  if (local.text) {
    return { kind: 'text', text: local.text }
  }
  throw new Error('local_office_preview')
}

export async function fetchSeminarBackgroundPreview(
  sessionId: string,
  fileId: string,
  signal?: AbortSignal
): Promise<SeminarPreviewPayload> {
  const local = seminarLocalDocuments.get(seminarLocalDocumentKey(sessionId, fileId))
  if (local) {
    return localSeminarPreview(local)
  }
  const response = await apiGet(
    `/api/mindmate/seminar/background-files/${encodeURIComponent(fileId)}/preview?session_id=${encodeURIComponent(sessionId)}`,
    signal ? { signal } : {}
  )
  if (!response.ok) {
    const payload = await response.json().catch(() => null)
    throw new Error(parseApiErrorDetail(payload, response.statusText || 'preview_failed'))
  }
  const body = new Uint8Array(await response.arrayBuffer())
  return seminarPreviewFromResponse(response.headers.get('content-type') || '', body)
}
