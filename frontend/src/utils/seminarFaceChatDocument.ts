/**
 * Face-to-face notes archived under 面聊文档.
 * Live saves keep the transcript; a summary is written above it once drafted.
 */
import { beijingWallClock } from '@/utils/beijingClock'

export const SEMINAR_FACE_CHAT_KIND = 'face_chat'

export function isSeminarFaceChatFile(file: { kind?: string }): boolean {
  return file.kind === SEMINAR_FACE_CHAT_KIND
}

export function faceChatFilename(now: Date, stem: string): string {
  const wall = beijingWallClock(now)
  const safe = stem.replace(/[\\/:*?"<>|]/g, '').trim() || '面聊记录'
  return `${safe}-${wall.year}${wall.month}${wall.day}-${wall.hour}${wall.minute}.md`
}

export function faceChatRecordFilename(title: string): string {
  const safe = title.replace(/[\\/:*?"<>|]/g, '').trim() || '面聊记录'
  return `${safe}.md`
}

export function faceChatRecordName(filename: string, fallback: string): string {
  const stem = filename.replace(/\.md$/i, '').trim()
  if (!stem) return fallback
  const dated = stem.replace(/-\d{8}-\d{4}$/, '').trim()
  if (dated && dated !== stem) return dated
  return stem
}

export function faceChatSummaryText(markdown: string): string {
  const lines = faceChatVisibleText(markdown).split('\n')
  let start = 0
  if (/^#\s+\S/.test(lines[0]?.trim() || '')) start = 1
  const collected: string[] = []
  for (let index = start; index < lines.length; index += 1) {
    if (/^#\s+\S/.test(lines[index].trim())) break
    collected.push(lines[index])
  }
  return collected.join('\n').trim()
}

export function faceChatVisibleText(markdown: string): string {
  const cut = markdown.search(/(?:^|\n)<!--\s*mg-voice-notes/)
  const body = cut >= 0 ? markdown.slice(0, cut) : markdown
  return body.trim()
}

/** Transcript markdown, including the voice-notes comment, after a summary heading. */
export function faceChatTranscriptDocument(markdown: string): string {
  const text = markdown.replace(/\r\n/g, '\n')
  const cut = text.search(/(?:^|\n)<!--\s*mg-voice-notes/)
  const body = (cut >= 0 ? text.slice(0, cut) : text).trim()
  const comment = cut >= 0 ? text.slice(cut).trim() : ''
  const lines = body.split('\n')
  let heading = -1
  for (let index = 0; index < lines.length; index += 1) {
    if (/^#\s+\S/.test(lines[index].trim())) heading = index
  }
  const notes = (heading >= 0 ? lines.slice(heading + 1) : lines).join('\n').trim()
  return comment ? `${notes}\n${comment}` : notes
}

export function composeFaceChatDocument(input: {
  transcript: string
  summary: string
  summaryHeading: string
  notesHeading: string
}): string {
  const notes = input.transcript.trim()
  const summary = input.summary.trim()
  if (!summary) {
    return notes
  }
  return [`# ${input.summaryHeading}`, '', summary, '', `# ${input.notesHeading}`, '', notes].join(
    '\n'
  )
}
