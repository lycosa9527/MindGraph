import type { CenterLesson, OutlineItem } from '@/utils/trainingCenterApi'
import { videoTime } from '@/utils/trainingCenterProgress'

export interface EditableVideo {
  id: string
  title: string
  duration: string
  status: string
}

export interface EditableLecture {
  key: string
  title: string
  videos: EditableVideo[]
}

export function durationText(ms: number): string {
  const fraction = ms % 1000
  return videoTime(ms) + (fraction ? `.${String(fraction).padStart(3, '0')}` : '')
}

export function parseVideoDuration(text: string): number | null {
  const match = /^(?:(\d{1,2}):)?(\d{1,3}):([0-5]\d)(?:\.(\d{1,3}))?$/.exec(text.trim())
  if (!match || (match[1] && Number(match[2]) >= 60)) return null
  const minutes = Number(match[1] ?? 0) * 60 + Number(match[2])
  const ms = (minutes * 60 + Number(match[3])) * 1000 + Number((match[4] ?? '').padEnd(3, '0'))
  return ms > 0 && ms <= 8 * 3600_000 ? ms : null
}

export function editLectures(lessons: CenterLesson[], firstSection = ''): EditableLecture[] {
  const groups: EditableLecture[] = []
  for (const lesson of lessons) {
    let group = groups[groups.length - 1]
    const title = lesson.lecture_title?.trim() || group?.title || firstSection
    if (!group || group.title !== title) {
      group = { key: lesson.id, title, videos: [] }
      groups.push(group)
    }
    group.videos.push({
      id: lesson.id,
      title: lesson.title,
      duration: durationText(lesson.duration_ms),
      status: lesson.status,
    })
  }
  return groups
}

export function lectureDuration(group: EditableLecture): number {
  return group.videos.reduce((sum, row) => sum + (parseVideoDuration(row.duration) ?? 0), 0)
}

export function invalidLecture(group: EditableLecture, groups: EditableLecture[]): boolean {
  const title = group.title.trim()
  return (
    !title ||
    title.length > 200 ||
    groups.some((other) => other.key !== group.key && other.title.trim() === title) ||
    !group.videos.length ||
    group.videos.some(
      (row) =>
        !row.title.trim() ||
        row.title.trim().length > 200 ||
        parseVideoDuration(row.duration) == null
    )
  )
}

export function serializeOutline(groups: EditableLecture[]): OutlineItem[] | null {
  if (!groups.length || groups.some((group) => invalidLecture(group, groups))) return null
  return groups.flatMap((group) =>
    group.videos.map((row) => ({
      id: row.id,
      title: row.title.trim(),
      duration_ms: Number(parseVideoDuration(row.duration)),
      lecture_title: group.title.trim(),
    }))
  )
}

export function moveItem<T>(items: T[], index: number, offset: -1 | 1): void {
  const target = index + offset
  if (index < 0 || index >= items.length || target < 0 || target >= items.length) return
  const [item] = items.splice(index, 1)
  items.splice(target, 0, item)
}

export function renumberLectures(groups: EditableLecture[]): void {
  // Only renumber the existing course's numbered headings. Leave custom titles alone.
  groups.forEach((group, index) => {
    group.title = group.title.replace(
      /^(第)\d+(讲\s*·)/,
      (_, prefix, suffix) => `${prefix}${index + 1}${suffix}`
    )
  })
}
