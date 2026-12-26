import { describe, expect, it } from 'vitest'

import type { CenterCourse, CenterLesson } from '@/utils/trainingCenterApi'
import {
  bookmark,
  courseMinutes,
  courseStarted,
  learnerCourses,
  learnerLessons,
  lessonPercent,
  mergeQuizProgress,
  quizPending,
  resumeLesson,
  selectCourse,
  videoTime,
} from '@/utils/trainingCenterProgress'

function lesson(patch: Partial<CenterLesson> = {}): CenterLesson {
  return {
    id: 'lesson',
    title: 'Lesson',
    duration_ms: 120_000,
    status: 'published',
    sort_order: 0,
    credited_ms: 0,
    max_position_ms: 0,
    resume_ms: 0,
    last_activity_at: null,
    playback: 'file',
    required_ms: 100_000,
    complete: false,
    has_video: true,
    chapters: [],
    ...patch,
  }
}

function course(lessons: CenterLesson[]): CenterCourse {
  return {
    id: 'course',
    title: 'Course',
    summary: '',
    status: 'published',
    sort_order: 0,
    lessons,
  }
}

describe('training center course progress', () => {
  it('uses the effective credit requirement and leaves unavailable lessons empty', () => {
    expect(lessonPercent(lesson({ credited_ms: 50_000, required_ms: 100_000 }))).toBe(50)
    expect(lessonPercent(lesson({ has_video: false, credited_ms: 50_000 }))).toBe(0)
    expect(lessonPercent(lesson({ required_ms: 0 }))).toBe(0)
  })

  it('resumes the first unfinished lesson and sums the minutes', () => {
    const done = lesson({ id: 'done', complete: true, duration_ms: 60_000 })
    const next = lesson({ id: 'next', duration_ms: 90_000 })
    const row = course([done, next])
    expect(resumeLesson(row)?.id).toBe('next')
    expect(resumeLesson(course([done]))?.id).toBe('done')
    expect(courseMinutes(row)).toBe(3)
    expect(courseStarted(row)).toBe(true)
    expect(courseStarted(course([lesson()]))).toBe(false)
  })

  it('keeps an explicit course selection, otherwise finds the last unfinished activity', () => {
    const older = lesson({ id: 'older', last_activity_at: '2026-09-01T10:00:00Z' })
    const recent = lesson({ id: 'recent', last_activity_at: '2026-09-01T18:00:01+08:00' })
    const finished = lesson({ complete: true, last_activity_at: '2026-09-02T10:00:00Z' })
    const first = course([older])
    const second = { ...course([lesson(), older, recent, finished]), id: 'second' }
    expect(selectCourse([first, second], 'missing')).toBe(second)
    expect(selectCourse([first, second], first.id)).toBe(first)
    expect(resumeLesson(second)).toBe(recent)
    expect(selectCourse([], null)).toBeNull()
  })

  it('keeps legacy progress, skips missing media and offers review only for playable lessons', () => {
    const legacy = lesson({ credited_ms: 500 })
    const missing = lesson({ has_video: false, playback: '' })
    expect(resumeLesson(course([missing, lesson(), legacy]))).toBe(legacy)
    expect(resumeLesson(course([missing]))).toBeNull()
    expect(resumeLesson(course([]))).toBeNull()
  })

  it('continues a course between lessons and offers review ahead of an empty course', () => {
    const untouched = course([lesson()])
    const done = lesson({ complete: true, last_activity_at: '2026-12-04T07:00:00Z' })
    const ongoing = { ...course([done, lesson()]), id: 'ongoing' }
    expect(selectCourse([untouched, ongoing], undefined)).toBe(ongoing)
    const empty = course([lesson({ status: 'planned', has_video: false })])
    const finished = { ...course([done]), id: 'finished' }
    expect(selectCourse([empty, finished], undefined)).toBe(finished)
    expect(selectCourse([empty, finished], empty.id)).toBe(empty)
    expect(selectCourse([finished, untouched], undefined)).toBe(untouched)
  })

  it('recognizes a saved map bookmark before credit and ignores unavailable activity', () => {
    const missing = lesson({ has_video: false, credited_ms: 500 })
    const bookmarked = lesson({ resume_ms: 40_000, watched_ranges: [] })
    expect(courseStarted(course([missing]))).toBe(false)
    expect(courseStarted(course([bookmarked]))).toBe(true)
    expect(resumeLesson(course([missing, lesson(), bookmarked]))).toBe(bookmarked)
  })

  it('preserves planned sections and only the requested draft lesson during direct preview', () => {
    const planned = lesson({ id: 'planned', status: 'planned', has_video: false })
    const draft = lesson({ id: 'draft', status: 'draft' })
    const published = lesson({ id: 'published' })
    const row = course([planned, draft, published])
    const hidden = { ...course([draft]), id: 'private', status: 'draft' }
    const program = { author: false, watch_percent: 95, courses: [hidden, row] }
    expect(learnerCourses(program, hidden.id)).toEqual([{ ...row, lessons: [planned, published] }])
    expect(learnerLessons(row, draft.id)).toEqual([planned, draft, published])
    expect(learnerLessons(row, published.id)).toEqual([planned, published])
    expect(row.lessons).toHaveLength(3)
  })

  it('uses the last position after rewind and restarts at the end', () => {
    const saved = lesson({ resume_ms: 32_000, max_position_ms: 85_000 })
    expect(bookmark(saved)).toBe(32_000)
    expect(bookmark({ ...saved, resume_ms: 95_000 })).toBe(85_000)
    expect(bookmark(saved, 32_000)).toBe(0)
    expect(bookmark(saved, 0)).toBe(32_000)
    expect(videoTime(758_000)).toBe('12:38')
    expect(videoTime(3_665_000)).toBe('01:01:05')
  })

  it('restores approved map bookmarks but resumes unfinished endings at the first gap', () => {
    const saved = lesson({
      resume_ms: 90_000,
      max_position_ms: 30_000,
      watched_ranges: [[0, 30_000]],
      first_gap_ms: 30_000,
    })
    expect(bookmark(saved)).toBe(90_000)
    expect(bookmark({ ...saved, resume_ms: 120_000 })).toBe(30_000)
    expect(bookmark({ ...saved, complete: true, resume_ms: 120_000 })).toBe(0)
    expect(bookmark({ ...saved, first_gap_ms: 0 }, 90_000)).toBe(0)
  })

  it('does not round an unfinished lesson to 100%', () => {
    const near = lesson({ credited_ms: 99_999, watched_ranges: [[0, 99_999]] })
    expect(lessonPercent(near)).toBe(99)
    expect(lessonPercent({ ...near, complete: true })).toBe(100)
  })

  it('keeps a watched lesson resumable for its quiz without forcing a video gap', () => {
    const pending = lesson({
      video_complete: true,
      quiz_required: true,
      quiz_score: null,
      credited_ms: 110_000,
      max_position_ms: 120_000,
      resume_ms: 120_000,
      first_gap_ms: 40_000,
    })
    expect(quizPending(pending)).toBe(true)
    expect(bookmark(pending)).toBe(0)
    expect(resumeLesson(course([lesson(), pending]))).toBe(pending)
    expect(lessonPercent(pending)).toBe(99)
    const finished = { ...pending, quiz_score: 0, complete: true }
    expect(quizPending(finished)).toBe(false)
    expect(lessonPercent(finished)).toBe(100)
  })

  it('merges late video beats without rewinding answers or granting missing coverage', () => {
    const current = lesson({ video_complete: true, quiz_required: true, quiz_answered: 3 })
    const beat = {
      ...current,
      accepted: true,
      snap_to_ms: null,
      quiz_answered: 2,
      quiz_score: null,
    }
    expect(mergeQuizProgress(current, beat).quiz_answered).toBe(3)
    const finished = { ...current, complete: true, quiz_score: 0, quiz_answered: 20 }
    expect(mergeQuizProgress(finished, beat)).toMatchObject({
      complete: true,
      quiz_score: 0,
      quiz_answered: 20,
    })
    expect(mergeQuizProgress(finished, { ...beat, video_complete: false }).complete).toBe(false)
  })
})
