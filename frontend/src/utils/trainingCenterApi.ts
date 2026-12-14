/**
 * Training center courses, the watch heartbeat, and the certificate PDF.
 */
import { apiGet, apiRequestJson, parseApiErrorDetail } from '@/utils/apiClient'

export interface CenterChapter {
  id: string
  title: string
  start_ms: number
}

export interface CenterLesson {
  id: string
  title: string
  duration_ms: number
  status: string
  sort_order: number
  credited_ms: number
  max_position_ms: number
  required_ms: number
  complete: boolean
  has_video: boolean
  chapters: CenterChapter[]
  vod_media_id?: string
  course_title?: string
}

export interface CenterCourse {
  id: string
  title: string
  summary: string
  status: string
  sort_order: number
  lessons: CenterLesson[]
}

export interface CenterSettings {
  certificate_title: string
  issuer_name: string
  watch_percent: number
}

export interface CenterProgram {
  author: boolean
  watch_percent: number
  courses: CenterCourse[]
  settings?: CenterSettings
}

export interface PlayToken {
  appId: string
  fileId: string
  psign: string
  licenseUrl: string
  licenseKey?: string
}

export interface BeatResult {
  accepted: boolean
  snap_to_ms: number | null
  credited_ms: number
  max_position_ms: number
  required_ms: number
  complete: boolean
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

export function fetchTrainingLesson(lessonId: string): Promise<CenterLesson> {
  return apiRequestJson(`/api/certification/center/lessons/${encodeURIComponent(lessonId)}`)
}

export function playTrainingLesson(lessonId: string): Promise<PlayToken> {
  return apiRequestJson(`/api/certification/center/lessons/${encodeURIComponent(lessonId)}/play`, {
    method: 'POST',
  })
}

export function beatTrainingLesson(
  lessonId: string,
  sessionId: string,
  positionMs: number
): Promise<BeatResult> {
  return apiRequestJson(`/api/certification/center/lessons/${encodeURIComponent(lessonId)}/beat`, {
    method: 'POST',
    body: JSON.stringify({
      session_id: sessionId,
      position_ms: Math.max(0, Math.round(positionMs)),
    }),
  })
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
  return response.blob()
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
  body: { title: string; summary: string; status: string; sort_order: number }
): Promise<{ id: string }> {
  return apiRequestJson(`/api/certification/center/courses/${encodeURIComponent(courseId)}`, {
    method: 'PATCH',
    body: JSON.stringify(body),
  })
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
