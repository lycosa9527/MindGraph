/**
 * Course-level watch figures for the training center landing and catalog.
 */
import { parseApiInstant } from '@/utils/beijingClock'
import type {
  BeatResult,
  CenterCourse,
  CenterLesson,
  CenterProgram,
} from '@/utils/trainingCenterApi'

export const LESSON_QUIZ_SIZE = 20

export type LessonUpdate =
  | BeatResult
  | { quiz_answered: number }
  | Pick<CenterLesson, 'complete' | 'video_complete' | 'quiz_score' | 'quiz_answered'>

/** A beat may have started before the learner submitted their latest answer. */
export function mergeQuizProgress(lesson: CenterLesson, result: BeatResult): BeatResult {
  if (!result.quiz_required || result.quiz_score != null) return result
  if (lesson.quiz_score != null) {
    return {
      ...result,
      quiz_score: lesson.quiz_score,
      quiz_answered: LESSON_QUIZ_SIZE,
      complete: result.video_complete ?? lesson.complete,
    }
  }
  const answered = lesson.quiz_answered ?? 0
  return answered > (result.quiz_answered ?? 0) ? { ...result, quiz_answered: answered } : result
}

export function videoComplete(lesson: CenterLesson): boolean {
  return lesson.video_complete ?? lesson.complete
}

export function quizPending(lesson: CenterLesson): boolean {
  return (
    !!lesson.quiz_required && videoComplete(lesson) && !lesson.complete && lesson.quiz_score == null
  )
}

export function lessonPercent(lesson: CenterLesson): number {
  if (!lesson.has_video) return 0
  if (lesson.complete) return 100
  if (lesson.required_ms <= 0) return 0
  return Math.min(99, Math.round((lesson.credited_ms / lesson.required_ms) * 100))
}

export function courseMinutes(course: CenterCourse): number {
  const ms = course.lessons.reduce((total, lesson) => total + lesson.duration_ms, 0)
  return Math.round(ms / 60000)
}

/** Authors can still open a draft lesson directly, without making it a normal next lesson. */
export function learnerLessons(course: CenterCourse, previewId?: string): CenterLesson[] {
  if (course.status === 'draft') return course.lessons
  return course.lessons.filter(
    (lesson) =>
      lesson.status === 'published' || lesson.status === 'planned' || lesson.id === previewId
  )
}

export function learnerCourses(program: CenterProgram, requested: unknown): CenterCourse[] {
  const hasPublished = program.courses.some((course) => course.status === 'published')
  return program.courses
    .filter(
      (course) =>
        course.status === 'published' ||
        (program.author && (!hasPublished || course.id === requested))
    )
    .map((course) => ({ ...course, lessons: learnerLessons(course) }))
}

export function courseStarted(course: CenterCourse): boolean {
  return course.lessons.some((lesson) => lesson.has_video && recency(lesson) >= 0)
}

function recency(lesson: CenterLesson): number {
  const started = videoComplete(lesson) || lesson.credited_ms > 0 || bookmark(lesson) > 0
  return parseApiInstant(lesson.last_activity_at)?.getTime() ?? (started ? 0 : -1)
}

function unfinished(lesson: CenterLesson): boolean {
  return lesson.has_video && !lesson.complete
}

function latest(lessons: CenterLesson[]): CenterLesson | null {
  return lessons.reduce<CenterLesson | null>((best, item) => {
    if (!item.has_video) return best
    return !best || recency(item) > recency(best) ? item : best
  }, null)
}

export function resumeLesson(course: CenterCourse): CenterLesson | null {
  return (
    latest(course.lessons.filter(unfinished)) ??
    course.lessons.find((item) => item.has_video) ??
    null
  )
}

export function selectCourse(courses: CenterCourse[], id: unknown): CenterCourse | null {
  const selected = courses.find((course) => course.id === id)
  if (selected) return selected
  const pending = courses.filter((course) => course.lessons.some(unfinished))
  const lessons = (pending.length ? pending : courses).flatMap((course) => course.lessons)
  const active = latest(lessons.filter(unfinished))
  // Between lessons, continue the last active course. With no work left, prefer playable review.
  const recent = active && recency(active) >= 0 ? active : latest(lessons)
  return (recent && courses.find((course) => course.lessons.includes(recent))) ?? courses[0] ?? null
}

export function bookmark(lesson: CenterLesson, durationMs = lesson.duration_ms): number {
  const resume = Math.max(0, lesson.resume_ms ?? 0)
  // The server can bookmark an approved map cue before any playback there.
  const position = lesson.watched_ranges ? resume : Math.min(resume, lesson.max_position_ms)
  if (durationMs <= 0 || position < durationMs) return position
  const gap = lesson.first_gap_ms
  return !videoComplete(lesson) && gap != null && gap >= 0 && gap < durationMs ? gap : 0
}

export function videoTime(ms: number): string {
  const total = Math.max(0, Math.floor(ms / 1000))
  const parts = [Math.floor(total / 60) % 60, total % 60]
  if (total >= 3600) parts.unshift(Math.floor(total / 3600))
  return parts.map((value) => String(value).padStart(2, '0')).join(':')
}
