import { apiRequestJson } from '@/utils/apiClient'
import type { CenterCourse } from '@/utils/trainingCenterApi'

export interface StudioJob {
  id: string
  course_id: string
  title: string
  sort_order: number
  size: number
  uploaded: number
  state: 'uploading' | 'queued' | 'media' | 'captions' | 'quiz' | 'ready' | 'failed' | 'released'
  error: string
  version: number
  duration_ms: number
  thumbnail_url: string
  has_captions: boolean
  has_quiz: boolean
}

export interface StudioCue {
  start_ms: number
  text: string
}

export interface LessonAssets {
  id: string
  captions: boolean
  quiz: boolean
  mindmap: boolean
}

export interface StudioQuestion {
  cue: number
  stem: string
  choices: string[]
  correct: number
}

export interface StudioReview {
  version: number
  cues: StudioCue[]
  questions: StudioQuestion[]
}

export type StudioAction = 'cover' | 'retry' | 'discard' | 'release'
export const PART_SIZE = 4 * 1024 * 1024
export const QUIZ_SIZE = 20
const base = '/api/certification/center/studio'

export function supportsStudio(course: CenterCourse): boolean {
  return (
    !course.outline_revision &&
    (course.status === 'draft' || course.lessons.length > 0) &&
    course.lessons.every((lesson) => lesson.playback === 'file')
  )
}

function jobEndpoint(id: string): string {
  return `${base}/jobs/${encodeURIComponent(id)}`
}

export function fetchLessonAssets(
  courseId: string,
  signal: AbortSignal
): Promise<{ items: LessonAssets[] }> {
  return apiRequestJson(`${base}/courses/${encodeURIComponent(courseId)}/assets`, { signal })
}

export function previewPath(source: 'jobs' | 'lessons', id: string): string {
  return `${base}/${source}/${encodeURIComponent(id)}/preview/index.m3u8`
}

export function listStudioJobs(): Promise<{ items: StudioJob[] }> {
  return apiRequestJson(`${base}/jobs`, { signal: AbortSignal.timeout(15000) })
}

export function createStudioJob(
  courseId: string,
  title: string,
  order: number,
  size: number,
  requestId: string
): Promise<StudioJob> {
  return apiRequestJson(`${base}/courses/${encodeURIComponent(courseId)}/jobs`, {
    method: 'POST',
    body: JSON.stringify({ title, sort_order: order, size, request_id: requestId }),
    signal: AbortSignal.timeout(60000),
  })
}

export function uploadStudioPart(job: StudioJob, file: File): Promise<StudioJob> {
  const body = new FormData()
  const part = job.uploaded / PART_SIZE + 1
  body.append('file', file.slice(job.uploaded, job.uploaded + PART_SIZE, 'video/mp4'), 'video.mp4')
  return apiRequestJson(`${jobEndpoint(job.id)}/parts/${part}`, {
    method: 'PUT',
    body,
    signal: AbortSignal.timeout(180000),
  })
}

export function fetchStudioReview(id: string): Promise<StudioReview> {
  return apiRequestJson(`${jobEndpoint(id)}/review`)
}

export function saveStudioReview(
  id: string,
  review: StudioReview & Pick<StudioJob, 'title' | 'sort_order'>
): Promise<StudioJob> {
  return apiRequestJson(`${jobEndpoint(id)}/review`, {
    method: 'PUT',
    body: JSON.stringify(review),
  })
}

export function applyStudioAction(
  job: StudioJob,
  action: StudioAction,
  courseStatus: string
): Promise<{ ok: true }> {
  return apiRequestJson(`${jobEndpoint(job.id)}/${action}`, {
    method: 'POST',
    body: JSON.stringify({
      version: job.version,
      ...(action === 'release' ? { course_status: courseStatus } : {}),
    }),
  })
}

const knownErrors = new Set([
  'conflict',
  'bad_video',
  'bad_captions',
  'bad_quiz',
  'duplicate_question',
  'catalog_unavailable',
  'upload_failed',
  'media_failed',
  'captions_failed',
  'quiz_failed',
])

export function studioError(
  error: unknown,
  fallback = 'trainingCenter.studio.requestFailed'
): string {
  const code = error instanceof Error ? error.message : error
  return typeof code === 'string' && knownErrors.has(code)
    ? `trainingCenter.studio.${code}`
    : fallback
}

export function parseStudioCues(lines: string, duration: number): StudioCue[] | null {
  const cues: StudioCue[] = []
  let previous = -1
  for (const line of lines.split(/\r?\n/)) {
    if (!line.trim()) continue
    const match = /^(?:(?:(\d+):)?(\d+):([0-5]\d)|(\d+))\s+(.+)$/.exec(line.trim())
    if (!match || (match[1] && Number(match[2]) >= 60)) return null
    const seconds = match[4]
      ? Number(match[4])
      : Number(match[1] ?? 0) * 3600 + Number(match[2]) * 60 + Number(match[3])
    const start = seconds * 1000
    if (start <= previous || start >= duration || match[5].length > 8192) return null
    cues.push({ start_ms: start, text: match[5].trim() })
    previous = start
  }
  return cues
}

function normalizedText(text: string): string {
  return text.replace(/\s/g, '').toLowerCase()
}

function validChoice(text: string): boolean {
  return !!text.trim() && text.trim().length <= 200 && !/[\r\n]/.test(text)
}

export function validateStudioQuiz(questions: StudioQuestion[], cues: StudioCue[]): string {
  const used = new Set<number>()
  const stems = new Set<string>()
  if (questions.length !== QUIZ_SIZE) return 'trainingCenter.studio.bad_quiz'
  for (const { cue, stem, choices, correct } of questions) {
    const normalized = normalizedText(stem)
    if (
      !cues[cue] ||
      stem.trim().length < 5 ||
      stem.trim().length > 300 ||
      /[\r\n]/.test(stem) ||
      choices.length !== 4 ||
      !choices[correct] ||
      !choices.every(validChoice) ||
      new Set(choices.map(normalizedText)).size !== 4
    ) {
      return 'trainingCenter.studio.bad_quiz'
    }
    if (used.has(cue) || stems.has(normalized)) return 'trainingCenter.studio.duplicate_question'
    used.add(cue)
    stems.add(normalized)
  }
  return ''
}
