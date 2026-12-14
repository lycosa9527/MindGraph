/**
 * Author lines for chapter dots. `0 开场` or `1:30 练习`.
 */

export interface ChapterDraft {
  title: string
  start_ms: number
}

function parseClock(raw: string): number | null {
  const text = raw.trim()
  if (/^\d+$/.test(text)) return Number(text) * 1000
  const match = /^(\d+):(\d{2})$/.exec(text)
  if (!match) return null
  const seconds = Number(match[2])
  if (seconds > 59) return null
  return (Number(match[1]) * 60 + seconds) * 1000
}

export function parseChapterLines(text: string): ChapterDraft[] | null {
  const rows: ChapterDraft[] = []
  for (const line of text.split('\n')) {
    const trimmed = line.trim()
    if (!trimmed) continue
    const space = trimmed.indexOf(' ')
    if (space <= 0) return null
    const start = parseClock(trimmed.slice(0, space))
    const title = trimmed.slice(space + 1).trim()
    if (start == null || !title) return null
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
      return `${clock} ${chapter.title}`
    })
    .join('\n')
}
