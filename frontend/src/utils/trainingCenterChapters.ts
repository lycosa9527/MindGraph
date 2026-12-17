/**
 * Author lines for chapter dots. `0 开场` or `1:30 练习`.
 */

export interface ChapterDraft {
  title: string
  start_ms: number
}

function parseClock(raw: string): number | null {
  const match = /^(?:(\d+):([0-5]\d)|(\d+))(?:\.(\d{1,3}))?$/.exec(raw)
  if (!match) return null
  const seconds = match[3] ? Number(match[3]) : Number(match[1]) * 60 + Number(match[2])
  const start = seconds * 1000 + Number((match[4] ?? '').padEnd(3, '0'))
  return start <= 8 * 3600_000 ? start : null
}

export function parseChapterLines(text: string): ChapterDraft[] | null {
  const rows: ChapterDraft[] = []
  for (const line of text.split('\n')) {
    const trimmed = line.trim()
    if (!trimmed) continue
    const space = trimmed.search(/\s/)
    if (space <= 0) return null
    const start = parseClock(trimmed.slice(0, space))
    const title = trimmed.slice(space + 1).trim()
    if (start == null || !title || [...title].length > 80 || rows.length >= 40) return null
    rows.push({ title, start_ms: start })
  }
  return rows
}

export function formatChapterLines(chapters: ChapterDraft[]): string {
  return chapters
    .map((chapter) => {
      const total = Math.floor(chapter.start_ms / 1000)
      const minutes = Math.floor(total / 60)
      const seconds = total % 60
      const clock = minutes > 0 ? `${minutes}:${String(seconds).padStart(2, '0')}` : String(total)
      const fraction = chapter.start_ms % 1000
      const suffix = fraction ? `.${String(fraction).padStart(3, '0')}` : ''
      return `${clock}${suffix} ${chapter.title}`
    })
    .join('\n')
}
