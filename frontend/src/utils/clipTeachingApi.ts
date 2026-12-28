/**
 * Clip-teaching lesson API.
 */
import { apiDelete, apiGet, apiRequest, apiRequestJson, apiUpload } from '@/utils/apiClient'

export interface ClipChapter {
  id: string
  title: string
  start_ms: number
}

export interface ClipSlice extends ClipChapter {
  end_ms: number | null
  split_from?: string
}

export interface ClipMark {
  kind: 'pin' | 'arrow' | 'box'
  x: number
  y: number
  x2: number
  y2: number
}

export interface ClipAnchor {
  slice_id: string
  source_version: number
  start_ms: number
  end_ms: number | null
  tags: string[]
  marks: ClipMark[]
}

export type ClipPreviewStatus = 'none' | 'pending' | 'ready' | 'failed'

export interface ClipLessonDetail {
  id: string
  can_manage: boolean
  editing_finished: boolean
  revision: number
  source_version: number
  slices: ClipSlice[]
  organization_id: number
  owner_id: number
  owner_name: string
  is_owner: boolean
  title: string
  vod_media_id: string | null
  has_video: boolean
  video_storage: 'local' | 'vod' | 'cos'
  video_status: string | null
  duration_ms: number | null
  trim_start_ms: number
  trim_end_ms: number | null
  preview_status: ClipPreviewStatus
  has_deck: boolean
  chapters: ClipChapter[]
  created_at: string | null
  updated_at: string | null
}

export interface ClipLessonSummary {
  id: string
  can_manage: boolean
  slice_count: number
  discussion_count: number
  sequence_duration_ms: number | null
  owner_id: number
  owner_name: string
  is_owner: boolean
  title: string
  has_video: boolean
  preview_status: ClipPreviewStatus
  updated_at: string | null
}

export interface ClipComment {
  id: number
  slice_id: string | null
  source_version: number | null
  start_ms: number | null
  end_ms: number | null
  tags: string[]
  marks: ClipMark[]
  user_id: number
  author_name: string
  body: string
  created_at: string | null
  can_delete: boolean
  replies: ClipComment[]
}

export interface ClipUploadSign {
  signature: string
  source_context: string
}

export async function listClipLessons(): Promise<{
  items: ClipLessonSummary[]
  can_manage: boolean
}> {
  return apiRequestJson('/api/clip-teaching')
}

export async function createClipLesson(title: string): Promise<ClipLessonDetail> {
  return apiRequestJson<ClipLessonDetail>('/api/clip-teaching', {
    method: 'POST',
    body: JSON.stringify({ title }),
  })
}

export async function fetchClipLesson(lessonId: string): Promise<ClipLessonDetail> {
  return apiRequestJson<ClipLessonDetail>(`/api/clip-teaching/${lessonId}`)
}

export interface SpeechScan {
  source_version: number
  has_speech: boolean
  gaps: { start_ms: number; end_ms: number; review?: boolean }[]
  activity?: { start_ms: number; end_ms: number; kind: 'voice' | 'mixed' | 'pause' }[]
}

async function* audioEvents<T extends object>(
  url: string,
  options: RequestInit
): AsyncGenerator<T> {
  const response = await apiRequest(url, options)
  if (!response.ok || !response.body)
    throw new Error(response.status === 409 ? 'source_changed' : 'scan_failed')
  const reader = response.body.pipeThrough(new TextDecoderStream()).getReader()
  let buffer = ''
  try {
    while (true) {
      const { done, value } = await reader.read()
      if (done) break
      const lines = (buffer + value).split('\n')
      buffer = lines.pop() ?? ''
      for (const line of lines) {
        if (!line.trim()) continue
        const event = JSON.parse(line) as T | { error: string }
        if ('error' in event) throw new Error(event.error)
        yield event
      }
    }
  } finally {
    reader.releaseLock()
  }
  if (buffer.trim()) throw new Error('scan_failed')
}

export async function scanClipSpeech(
  lessonId: string,
  version: number,
  signal: AbortSignal,
  progress: (ms: number) => void
): Promise<SpeechScan> {
  const url = `/api/clip-teaching/${lessonId}/ai-cut?source_version=${version}`
  let result: SpeechScan | undefined
  for await (const event of audioEvents<SpeechScan | { scanned_ms: number }>(url, {
    method: 'POST',
    signal,
  })) {
    if ('scanned_ms' in event) progress(event.scanned_ms)
    else if (event.source_version === version && Array.isArray(event.gaps)) result = event
  }
  if (!result) throw new Error('scan_failed')
  return result
}

export interface ClipWaveform {
  stepMs: number
  peaks: Uint8Array
}

export async function fetchClipWaveform(
  lessonId: string,
  version: number,
  signal: AbortSignal,
  update: (wave: ClipWaveform) => void
): Promise<void> {
  const url = `/api/clip-teaching/${lessonId}/waveform?source_version=${version}`
  const events = audioEvents<{ step_ms: number; peaks: string; complete: boolean }>(url, { signal })
  let storage = new Uint8Array(0)
  let length = 0
  let stepMs = 0
  let complete = false
  let lastDraw = -Infinity
  for await (const event of events) {
    if (
      complete ||
      !Number.isInteger(event.step_ms) ||
      event.step_ms <= 0 ||
      (stepMs && stepMs !== event.step_ms)
    )
      throw new Error('waveform_failed')
    stepMs = event.step_ms
    const chunk = atob(event.peaks)
    if (storage.length < length + chunk.length) {
      const larger = new Uint8Array(Math.max(storage.length * 2, length + chunk.length))
      larger.set(storage)
      storage = larger
    }
    for (let i = 0; i < chunk.length; i++) storage[length++] = chunk.charCodeAt(i)
    complete = event.complete
    const now = performance.now()
    if (complete || now - lastDraw >= 150) {
      update({ stepMs, peaks: storage.subarray(0, length) })
      lastDraw = now
    }
  }
  if (!complete || !length) throw new Error('waveform_failed')
}

export interface ClipAnalysis {
  source_version: number
  revision: number
  editing_finished: boolean
  timebase: 'sequence'
  status: 'idle' | 'processing' | 'ready' | 'failed'
  stage?: 'extracting' | 'transcribing' | 'activities'
  cues: { start_ms: number; end_ms: number; text: string }[]
  activities: { start_ms: number; title: string; summary: string }[]
}

export function fetchClipAnalysis(lessonId: string, signal: AbortSignal): Promise<ClipAnalysis> {
  return apiRequestJson(`/api/clip-teaching/${lessonId}/analysis`, { signal })
}

export function startClipAnalysis(
  lessonId: string,
  sourceVersion: number,
  revision: number,
  signal?: AbortSignal
): Promise<ClipAnalysis> {
  return apiRequestJson(`/api/clip-teaching/${lessonId}/analysis`, {
    method: 'POST',
    body: JSON.stringify({ source_version: sourceVersion, revision }),
    signal,
  })
}

export async function saveClipSequence(
  lessonId: string,
  title: string,
  revision: number,
  slices: ClipSlice[]
): Promise<ClipLessonDetail> {
  return apiRequestJson<ClipLessonDetail>(`/api/clip-teaching/${lessonId}/sequence`, {
    method: 'PUT',
    body: JSON.stringify({ title, revision, slices }),
  })
}

export async function deleteClipLesson(lessonId: string): Promise<void> {
  const response = await apiDelete(`/api/clip-teaching/${lessonId}`)
  if (!response.ok) {
    throw new Error('save_failed')
  }
}

export async function signClipUpload(lessonId: string): Promise<ClipUploadSign> {
  return apiRequestJson<ClipUploadSign>(`/api/clip-teaching/${lessonId}/uploads/sign`, {
    method: 'POST',
    body: JSON.stringify({}),
  })
}

export async function registerClipMedia(
  lessonId: string,
  payload: { fileId: string; sourceContext: string },
  revision: number
): Promise<ClipLessonDetail> {
  return apiRequestJson<ClipLessonDetail>(
    `/api/clip-teaching/${lessonId}/media?revision=${revision}`,
    {
      method: 'POST',
      body: JSON.stringify({
        file_id: payload.fileId,
        source_context: payload.sourceContext,
      }),
    }
  )
}

export type ClipPlayTicket =
  | { mode: 'local'; url: string }
  | {
      mode?: 'vod'
      appId: string
      fileId: string
      psign: string
      licenseUrl: string
      licenseKey: string
    }

export async function playClipLesson(
  lessonId: string,
  sourceVersion: number
): Promise<ClipPlayTicket> {
  return apiRequestJson(`/api/clip-teaching/${lessonId}/play?source_version=${sourceVersion}`)
}

export async function uploadClipVideoToCos(
  lessonId: string,
  file: File,
  revision: number,
  onProgress?: (percent: number) => void
): Promise<ClipLessonDetail> {
  const grant = await apiRequestJson<{
    put_url: string
    key: string
    headers: Record<string, string>
  }>(`/api/clip-teaching/${lessonId}/uploads/cos`, {
    method: 'POST',
    body: JSON.stringify({
      filename: file.name || 'video.mp4',
      content_type: file.type || 'video/mp4',
      size_bytes: file.size,
    }),
  })
  await new Promise<void>((resolve, reject) => {
    const xhr = new XMLHttpRequest()
    xhr.open('PUT', grant.put_url)
    for (const [name, value] of Object.entries(grant.headers || {}))
      xhr.setRequestHeader(name, value)
    xhr.upload.onprogress = (event) => {
      if (event.lengthComputable && onProgress)
        onProgress(Math.round((event.loaded / event.total) * 100))
    }
    xhr.onload = () => {
      if (xhr.status >= 200 && xhr.status < 300) resolve()
      else reject(new Error('video_store_failed'))
    }
    xhr.onerror = () => reject(new Error('video_store_failed'))
    xhr.send(file)
  })
  return apiRequestJson<ClipLessonDetail>(
    `/api/clip-teaching/${lessonId}/video/complete?revision=${revision}`,
    {
      method: 'POST',
      body: JSON.stringify({ key: grant.key }),
    }
  )
}

export async function uploadClipVideo(
  lessonId: string,
  file: File,
  revision: number
): Promise<ClipLessonDetail> {
  const form = new FormData()
  form.append('upload', file)
  const response = await apiUpload(
    `/api/clip-teaching/${lessonId}/video?revision=${revision}`,
    form
  )
  if (!response.ok) {
    const payload = await response.json().catch(() => null)
    const detail =
      payload && typeof payload === 'object' && 'detail' in payload ? String(payload.detail) : ''
    throw new Error(detail || 'video_invalid')
  }
  return (await response.json()) as ClipLessonDetail
}

export async function uploadClipDeck(lessonId: string, file: File): Promise<ClipLessonDetail> {
  const form = new FormData()
  form.append('upload', file)
  const response = await apiUpload(`/api/clip-teaching/${lessonId}/deck`, form)
  if (!response.ok) {
    const payload = await response.json().catch(() => null)
    const detail =
      payload && typeof payload === 'object' && 'detail' in payload ? String(payload.detail) : ''
    throw new Error(detail || 'deck_invalid')
  }
  return (await response.json()) as ClipLessonDetail
}

export async function fetchClipPreview(lessonId: string): Promise<Uint8Array> {
  const response = await apiGet(`/api/clip-teaching/${lessonId}/deck/preview`)
  if (!response.ok) {
    throw new Error('preview_pending')
  }
  return new Uint8Array(await response.arrayBuffer())
}

export async function listClipComments(lessonId: string): Promise<ClipComment[]> {
  const payload = await apiRequestJson<{ items: ClipComment[] }>(
    `/api/clip-teaching/${lessonId}/comments`
  )
  return payload.items
}

export async function addClipComment(
  lessonId: string,
  body: string,
  parentId: number | null,
  anchor?: ClipAnchor
): Promise<ClipComment[]> {
  const payload = await apiRequestJson<{ items: ClipComment[] }>(
    `/api/clip-teaching/${lessonId}/comments`,
    {
      method: 'POST',
      body: JSON.stringify({ body, parent_id: parentId, ...anchor }),
    }
  )
  return payload.items
}

export async function deleteClipComment(
  lessonId: string,
  commentId: number
): Promise<ClipComment[]> {
  const payload = await apiRequestJson<{ items: ClipComment[] }>(
    `/api/clip-teaching/${lessonId}/comments/${commentId}`,
    { method: 'DELETE' }
  )
  return payload.items
}
