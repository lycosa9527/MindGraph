/**
 * Training center courses, the watch heartbeat, and the certificate PDF.
 */
import { apiGet, apiPost, apiRequestJson, apiUpload, parseApiErrorDetail } from '@/utils/apiClient'

export interface CenterChapter {
  id: string
  title: string
  start_ms: number
}

interface LessonProgress {
  credited_ms: number
  max_position_ms: number
  resume_ms: number
  watched_ranges?: [number, number][]
  first_gap_ms?: number | null
  last_activity_at: string | null
  required_ms: number
  video_complete?: boolean
  quiz_required?: boolean
  quiz_score?: number | null
  quiz_answered?: number
  complete: boolean
}

export interface CenterLesson extends LessonProgress {
  id: string
  title: string
  duration_ms: number
  status: string
  sort_order: number
  has_video: boolean
  playback: 'file' | 'vod' | ''
  chapters: CenterChapter[]
  vod_media_id?: string
  course_title?: string
  lecture_title?: string
}

export interface CenterCourse {
  id: string
  title: string
  summary: string
  cover_url?: string
  outline_revision?: string
  curriculum_revision?: string
  edit_revision?: string
  status: string
  sort_order: number
  lessons: CenterLesson[]
}

export interface OutlineItem {
  id: string
  title: string
  duration_ms: number
  lecture_title: string
}

export interface CertificateDesign {
  certificate_title: string
  issuer_name: string
  template_id: 'classic' | 'blueprint' | 'jade'
  serial_prefix: string
}

export interface CenterSettings extends CertificateDesign {
  watch_percent: number
}

export interface CenterProgram {
  author: boolean
  watch_percent: number
  courses: CenterCourse[]
}

export interface PlayToken {
  appId: string
  fileId: string
  psign: string
  licenseUrl: string
  licenseKey?: string
}

export interface BeatResult extends LessonProgress {
  accepted: boolean
  snap_to_ms: number | null
}

export interface CenterActivity {
  course_id: string
  course_title: string
  lesson_id: string
  lesson_title: string
  kind: 'started' | 'resumed' | 'completed'
  occurred_at: string
  position_ms: number
  credited_ms: number
}

export interface CertificateStatus {
  lesson_total: number
  lesson_done: number
  hours_ready: boolean
  exam_passed: boolean
  ready: boolean
  certificate_number: string | null
  holder_name: string | null
}

export function fetchTrainingProgram(): Promise<CenterProgram> {
  return apiRequestJson('/api/certification/center/program')
}

export function saveTrainingOutline(
  courseId: string,
  revision: string,
  lessons: OutlineItem[]
): Promise<{ revision: string }> {
  return apiRequestJson(
    `/api/certification/center/courses/${encodeURIComponent(courseId)}/outline`,
    {
      method: 'PUT',
      body: JSON.stringify({ revision, lessons }),
    }
  )
}

export function fetchTrainingHistory(): Promise<{ items: CenterActivity[] }> {
  return apiRequestJson('/api/certification/center/history')
}

export function fetchTrainingLesson(lessonId: string): Promise<CenterLesson> {
  return apiRequestJson(`/api/certification/center/lessons/${encodeURIComponent(lessonId)}`)
}

export type QuizStep =
  | { total: number; index: number; token: string; stem: string; choices: string[] }
  | { total: number; correct: number }

export function advanceLessonQuiz(
  lessonId: string,
  signal: AbortSignal,
  answer?: { token: string; choice: number }
): Promise<QuizStep> {
  return apiRequestJson(`/api/certification/center/lessons/${encodeURIComponent(lessonId)}/quiz`, {
    method: 'POST',
    signal,
    body: answer ? JSON.stringify(answer) : undefined,
  })
}

export function trainingLessonMediaPath(lessonId: string): string {
  return `/api/certification/center/lessons/${encodeURIComponent(lessonId)}/media`
}

export function playTrainingLesson(lessonId: string): Promise<PlayToken> {
  return apiRequestJson(`/api/certification/center/lessons/${encodeURIComponent(lessonId)}/play`, {
    method: 'POST',
  })
}

export function beatTrainingLesson(
  lessonId: string,
  sessionId: string,
  positionMs: number,
  action: 'watch' | 'seek' | 'release' = 'watch',
  ratePercent = 100
): Promise<BeatResult> {
  return apiRequestJson(`/api/certification/center/lessons/${encodeURIComponent(lessonId)}/beat`, {
    method: 'POST',
    keepalive: true,
    signal: AbortSignal.timeout(8000),
    body: JSON.stringify({
      session_id: sessionId,
      position_ms: Math.max(0, Math.round(positionMs)),
      ...(ratePercent !== 100 ? { rate_percent: ratePercent } : {}),
      release: action === 'release',
      seek: action === 'seek',
    }),
  })
}

export function jumpTrainingLesson(
  lessonId: string,
  sessionId: string,
  nodeId: string,
  revision: string
): Promise<BeatResult> {
  return apiRequestJson(
    `/api/certification/center/lessons/${encodeURIComponent(lessonId)}/map-jump`,
    {
      method: 'POST',
      signal: AbortSignal.timeout(8000),
      body: JSON.stringify({ session_id: sessionId, node_id: nodeId, revision }),
    }
  )
}

export function fetchCertificateStatus(): Promise<CertificateStatus> {
  return apiRequestJson('/api/certification/center/certificate')
}

export async function downloadCertificatePdf(): Promise<Blob> {
  const response = await apiGet('/api/certification/center/certificate.pdf')
  if (!response.ok) {
    const payload = await response.json().catch(() => null)
    throw new Error(parseApiErrorDetail(payload, 'not_ready'))
  }
  const blob = await response.blob()
  if (blob.type.split(';')[0] !== 'application/pdf' || !blob.size) throw new Error('invalid_pdf')
  return blob
}

export function fetchTrainingSettings(): Promise<CenterSettings> {
  return apiRequestJson('/api/certification/center/settings')
}

export async function previewCertificate(
  design: CertificateDesign,
  output: 'jpeg' | 'pdf',
  signal: AbortSignal
): Promise<Blob> {
  const response = await apiPost(
    `/api/certification/center/certificate/preview?output=${output}`,
    design,
    { signal }
  )
  const type = output === 'jpeg' ? 'image/jpeg' : 'application/pdf'
  if (!response.ok || response.headers.get('content-type')?.split(';')[0] !== type) {
    throw new Error('invalid_preview')
  }
  const blob = await response.blob()
  if (!blob.size) throw new Error('empty_preview')
  return blob
}

export function saveTrainingSettings(body: CenterSettings): Promise<{ ok: boolean }> {
  return apiRequestJson('/api/certification/center/settings', {
    method: 'PUT',
    body: JSON.stringify(body),
  })
}

export function createTrainingCourse(body: {
  title: string
  summary: string
  status: string
}): Promise<{ id: string }> {
  return apiRequestJson('/api/certification/center/courses', {
    method: 'POST',
    body: JSON.stringify(body),
  })
}

export function updateTrainingCourse(
  courseId: string,
  body: {
    title: string
    summary: string
    status: string
    sort_order: number
    edit_revision?: string
  }
): Promise<{ id: string; edit_revision?: string }> {
  return apiRequestJson(`/api/certification/center/courses/${encodeURIComponent(courseId)}`, {
    method: 'PATCH',
    body: JSON.stringify(body),
  })
}

export async function uploadTrainingCourseCover(courseId: string, file: File): Promise<void> {
  const form = new FormData()
  form.append('file', file)
  const response = await apiUpload(
    `/api/certification/center/courses/${encodeURIComponent(courseId)}/cover`,
    form
  )
  if (!response.ok) {
    const payload: unknown = await response.json().catch(() => null)
    throw new Error(parseApiErrorDetail(payload, 'bad_cover'))
  }
}

export function deleteTrainingCourse(courseId: string): Promise<{ ok: boolean }> {
  return apiRequestJson(`/api/certification/center/courses/${encodeURIComponent(courseId)}`, {
    method: 'DELETE',
  })
}

export function deleteTrainingLesson(lessonId: string): Promise<{ ok: boolean }> {
  return apiRequestJson(`/api/certification/center/lessons/${encodeURIComponent(lessonId)}`, {
    method: 'DELETE',
  })
}

export function createTrainingLesson(body: {
  course_id: string
  title: string
  vod_media_id: string
  duration_ms: number
  status: string
}): Promise<{ id: string }> {
  return apiRequestJson('/api/certification/center/lessons', {
    method: 'POST',
    body: JSON.stringify(body),
  })
}

export function saveTrainingChapters(
  lessonId: string,
  chapters: Array<{ title: string; start_ms: number }>
): Promise<{ ok: boolean }> {
  return apiRequestJson(
    `/api/certification/center/lessons/${encodeURIComponent(lessonId)}/chapters`,
    {
      method: 'PUT',
      body: JSON.stringify({ chapters }),
    }
  )
}
