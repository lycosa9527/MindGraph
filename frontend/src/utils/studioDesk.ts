import type { CourseStudioState } from '@/components/trainingCenter/useCourseStudio'
import type { CenterCourse, CenterLesson } from '@/utils/trainingCenterApi'
import type { StudioJob } from '@/utils/trainingCenterStudio'

export type CoursePanel = 'outline' | 'media' | 'markers' | 'details' | 'publish'
export const queueFilters = ['all', 'attention', 'review', 'active', 'released'] as const
export type QueueFilter = (typeof queueFilters)[number]

export function queueFilter(value?: string): QueueFilter {
  return queueFilters.find((key) => key === value) ?? 'all'
}

export interface LibraryVideo {
  course: CenterCourse
  lesson: CenterLesson
  live: boolean
}

export interface MediaFolder {
  course: CenterCourse
  count: number
  duration: number
  files: string[]
}

export function mediaFolders(courses: CenterCourse[], videos: LibraryVideo[]): MediaFolder[] {
  const folders = new Map<string, MediaFolder>()
  for (const course of courses) {
    folders.set(course.id, { course, count: 0, duration: 0, files: [] })
  }
  for (const { course, lesson } of videos) {
    const folder = folders.get(course.id)
    if (!folder) continue
    folder.count++
    folder.duration += lesson.duration_ms
    if (lesson.playback === 'file') folder.files.push(lesson.id)
  }
  return [...folders.values()]
}

/** Preserve syllabus order, even if separate sections share the same heading. */
export function mediaSections<T extends { row: LibraryVideo }>(entries: T[], grouped: boolean) {
  const sections: { id: string; title: string; items: T[]; duration: number }[] = []
  const showTitles = grouped && entries.some(({ row }) => row.lesson.lecture_title?.trim())
  for (const item of entries) {
    const lesson = item.row.lesson
    const title = showTitles ? lesson.lecture_title?.trim() || '' : ''
    let section = sections[sections.length - 1]
    if (!section || section.title !== title) {
      section = { id: lesson.id, title, items: [], duration: 0 }
      sections.push(section)
    }
    section.items.push(item)
    section.duration += lesson.duration_ms
  }
  return sections
}

// The catalog owns lesson identity. Jobs only supply optional production metadata.
export function libraryVideos(courses: CenterCourse[]): LibraryVideo[] {
  return courses.flatMap((course) =>
    course.lessons
      .filter((lesson) => lesson.status !== 'planned' && lesson.has_video && !!lesson.playback)
      .map((lesson) => ({
        course,
        lesson,
        live: course.status === 'published' && lesson.status === 'published',
      }))
  )
}

export function videoPoster(course: CenterCourse, lessonId: string, jobs: StudioJob[]): string {
  return (
    jobs.find(
      (job) => job.id === lessonId && job.course_id === course.id && job.state === 'released'
    )?.thumbnail_url ||
    course.cover_url ||
    ''
  )
}

export interface StudioTask {
  key: string
  jobId?: string
  courseId: string
  title: string
  state: StudioJob['state'] | 'waiting' | 'paused'
  thumbnail?: string
  percent?: number
}

export function studioTasks(studio: Pick<CourseStudioState, 'jobs' | 'transfers'>): StudioTask[] {
  const local = new Set(studio.transfers.map((item) => item.job?.id))
  return [
    ...studio.transfers.map((item) => ({
      key: `transfer-${item.key}`,
      jobId: item.job?.id,
      courseId: item.courseId,
      title: item.title,
      state: item.state,
      percent: Math.floor((100 * (item.job?.uploaded ?? 0)) / item.file.size),
    })),
    ...studio.jobs
      .filter((job) => !local.has(job.id))
      .map((job) => ({
        key: job.id,
        jobId: job.id,
        courseId: job.course_id,
        title: job.title,
        state: job.state,
        thumbnail: job.thumbnail_url,
        percent:
          job.state === 'uploading' ? Math.floor((100 * job.uploaded) / job.size) : undefined,
      })),
  ]
}

export function taskGroup(task: StudioTask): Exclude<QueueFilter, 'all'> {
  if (task.state === 'failed' || task.state === 'paused') return 'attention'
  if (task.state === 'ready') return 'review'
  if (task.state === 'released') return 'released'
  return 'active'
}

export function includedLessons(course: CenterCourse) {
  return course.lessons.filter(
    (lesson) => lesson.status === 'published' && lesson.has_video && lesson.duration_ms > 0
  )
}

export function taskLabel(state: StudioTask['state'], published: boolean): string {
  if (state !== 'released') return `trainingCenter.studio.${state}`
  return published ? 'trainingCenter.desk.live' : 'trainingCenter.desk.inDraft'
}
