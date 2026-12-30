/**
 * Structured seminar cards stored inside collab message text.
 * The brief seed and a posted summary render as cards, not chat bubbles.
 */
import { SEMINAR_MINUTES_QUOTES_LIMIT } from '@/utils/mindmateSeminarHighlights'

export const SEMINAR_BRIEF_MARKER = '[[seminar-brief]]'
export const SEMINAR_SUMMARY_MARKER = '[[seminar-summary]]'
export const SEMINAR_VIDEO_MARKER = '[[seminar-video]]'

const TOPIC_HEADERS = new Set(['教研主题', 'Seminar topic'])
const GOAL_HEADERS = new Set(['教研目标', 'Seminar goals'])
const PEOPLE_HEADERS = new Set(['参与人员', 'Participants'])
const FILE_HEADERS = new Set(['资源准备', 'Materials'])

export interface SeminarBriefCardModel {
  topic: string
  goals: string[]
  visibility: string
  participants: Array<{ name: string; role: string }>
  resources: string[]
}

export interface SeminarBriefEditPayload {
  topic: string
  goals: string[]
}

export type SeminarMinutesGoalStatus = 'met' | 'partial' | 'open'

export interface SeminarMinutesGoal {
  goal: string
  status: SeminarMinutesGoalStatus
}

export interface SeminarMinutesSpeaker {
  name: string
  role: string
}

export interface SeminarSummaryCardModel {
  scope: string
  body: string
  topic: string
  timeRange: string
  speakers: SeminarMinutesSpeaker[]
  observers: string[]
  goals: SeminarMinutesGoal[]
  consensus: string[]
  open: string[]
  materials: string[]
  tasks: string[]
  quotes: string[]
  author: string
  /** False for summaries saved before the structured minutes card. */
  structured: boolean
  /** Face-chat transcript file. Empty on a normal seminar minutes card. */
  fileId?: string
  startedAt?: string
  elapsedMs?: number
}

function stripNumber(line: string): string {
  return line.replace(/^\d+\.\s*/, '').trim()
}

function splitParticipant(line: string): { name: string; role: string } {
  const text = stripNumber(line)
  const match = text.match(/^(.+?)（([^）]+)）(.*)$/)
  if (!match) {
    return { name: text, role: '' }
  }
  const extra = match[3].replace(/[（）]/g, '').trim()
  return {
    name: match[1].trim(),
    role: extra ? `${match[2]} · ${extra}` : match[2],
  }
}

export function parseSeminarBriefCard(content: string): SeminarBriefCardModel | null {
  let text = (content || '').trim()
  if (text.startsWith(SEMINAR_SUMMARY_MARKER)) {
    return null
  }
  if (text.startsWith(SEMINAR_BRIEF_MARKER)) {
    text = text.slice(SEMINAR_BRIEF_MARKER.length).trim()
  }
  const lines = text.split('\n')
  if (!TOPIC_HEADERS.has(lines[0]?.trim() || '')) {
    return null
  }

  let section: 'topic' | 'goals' | 'people' | 'files' | null = null
  const buckets: Record<'topic' | 'goals' | 'people' | 'files', string[]> = {
    topic: [],
    goals: [],
    people: [],
    files: [],
  }
  for (const raw of lines) {
    const line = raw.trim()
    if (!line) {
      continue
    }
    if (TOPIC_HEADERS.has(line)) {
      section = 'topic'
      continue
    }
    if (GOAL_HEADERS.has(line)) {
      section = 'goals'
      continue
    }
    if (PEOPLE_HEADERS.has(line)) {
      section = 'people'
      continue
    }
    if (FILE_HEADERS.has(line)) {
      section = 'files'
      continue
    }
    if (section) {
      buckets[section].push(line)
    }
  }

  const topic = buckets.topic.join(' ').trim()
  if (!topic) {
    return null
  }
  const people = buckets.people
  const visibility = people.find((line) => !/^\d+\.\s*/.test(line)) || ''
  return {
    topic,
    goals: buckets.goals.map(stripNumber).filter(Boolean),
    visibility,
    participants: people.filter((line) => /^\d+\.\s*/.test(line)).map(splitParticipant),
    resources: buckets.files.map(stripNumber).filter(Boolean),
  }
}

/**
 * Apply a rewritten brief to the pinned card.
 * A matching id wins. Otherwise the first brief row is the card still on screen.
 */
export function patchSeminarBriefRows<T extends { id?: number; content: string }>(
  rows: readonly T[],
  messageId: number | null,
  content: string
): T[] | null {
  const nextText = content.trim()
  if (!nextText) {
    return null
  }
  if (messageId != null && rows.some((row) => row.id === messageId)) {
    let changed = false
    const next = rows.map((row) => {
      if (row.id !== messageId || row.content === nextText) {
        return row
      }
      changed = true
      return { ...row, content: nextText }
    })
    return changed ? next : null
  }
  let replaced = false
  const next = rows.map((row) => {
    if (replaced || parseSeminarBriefCard(row.content) == null) {
      return row
    }
    replaced = true
    if (row.content === nextText) {
      return row
    }
    return { ...row, content: nextText }
  })
  if (!replaced || next.every((row, index) => row === rows[index])) {
    return null
  }
  return next
}

export function seminarBriefSeedContent(body: string): string {
  const text = body.trim()
  if (text.startsWith(SEMINAR_BRIEF_MARKER)) {
    return text
  }
  return `${SEMINAR_BRIEF_MARKER}\n${text}`
}

function lineFromUnknown(item: unknown): string {
  if (typeof item === 'string') {
    return item.trim()
  }
  if (typeof item === 'number' || typeof item === 'boolean') {
    return String(item)
  }
  if (!item || typeof item !== 'object') {
    return ''
  }
  const row = item as Record<string, unknown>
  for (const key of ['text', 'name', 'title', 'file', 'filename', 'label', 'value'] as const) {
    const value = row[key]
    if (typeof value === 'string' && value.trim()) {
      return value.trim()
    }
  }
  return ''
}

function asLines(raw: unknown): string[] {
  if (!Array.isArray(raw)) {
    if (typeof raw === 'string' && raw.trim()) {
      return raw
        .split('\n')
        .map((line) => line.trim())
        .filter(Boolean)
    }
    return []
  }
  return raw.map(lineFromUnknown).filter(Boolean)
}

function asStatus(raw: unknown): SeminarMinutesGoalStatus {
  if (raw === 'met' || raw === 'partial' || raw === 'open') {
    return raw
  }
  return 'open'
}

function asGoals(raw: unknown): SeminarMinutesGoal[] {
  if (!Array.isArray(raw)) {
    return []
  }
  const goals: SeminarMinutesGoal[] = []
  for (const item of raw) {
    if (!item || typeof item !== 'object') {
      continue
    }
    const row = item as { goal?: unknown; status?: unknown }
    const goal = typeof row.goal === 'string' ? row.goal.trim() : ''
    if (!goal) {
      continue
    }
    goals.push({ goal, status: asStatus(row.status) })
  }
  return goals
}

function asSpeakers(raw: unknown): SeminarMinutesSpeaker[] {
  if (!Array.isArray(raw)) {
    return []
  }
  const speakers: SeminarMinutesSpeaker[] = []
  for (const item of raw) {
    if (!item || typeof item !== 'object') {
      continue
    }
    const row = item as { name?: unknown; role?: unknown }
    const name = typeof row.name === 'string' ? row.name.trim() : ''
    if (!name) {
      continue
    }
    speakers.push({
      name,
      role: typeof row.role === 'string' ? row.role.trim() : '',
    })
  }
  return speakers
}

export function emptySeminarSummary(scope = ''): SeminarSummaryCardModel {
  return {
    scope,
    body: '',
    topic: '',
    timeRange: '',
    speakers: [],
    observers: [],
    goals: [],
    consensus: [],
    open: [],
    materials: [],
    tasks: [],
    quotes: [],
    author: '',
    structured: false,
    fileId: '',
    startedAt: '',
    elapsedMs: 0,
  }
}

export function seminarSummaryHasContent(model: SeminarSummaryCardModel): boolean {
  return Boolean(
    model.body.trim() ||
    model.consensus.length ||
    model.goals.length ||
    model.open.length ||
    model.materials.length ||
    model.tasks.length ||
    model.quotes.length
  )
}

export function parseSeminarSummaryCard(content: string): SeminarSummaryCardModel | null {
  const text = (content || '').trim()
  if (!text.startsWith(SEMINAR_SUMMARY_MARKER)) {
    return null
  }
  const raw = text.slice(SEMINAR_SUMMARY_MARKER.length).trim()
  try {
    const parsed = JSON.parse(raw) as Record<string, unknown>
    const body = typeof parsed.body === 'string' ? parsed.body.trim() : ''
    const scope = typeof parsed.scope === 'string' ? parsed.scope.trim() : ''
    const goals = asGoals(parsed.goals)
    const consensus = asLines(parsed.consensus)
    const open = asLines(parsed.open)
    const materials = asLines(parsed.materials)
    const tasks = asLines(parsed.tasks)
    const quotes = asLines(parsed.quotes).slice(0, SEMINAR_MINUTES_QUOTES_LIMIT)
    const fileId = typeof parsed.fileId === 'string' ? parsed.fileId.trim() : ''
    const structured = Boolean(
      parsed.structured ||
      goals.length ||
      consensus.length ||
      open.length ||
      materials.length ||
      tasks.length ||
      quotes.length ||
      fileId
    )
    if (!body && !structured) {
      return null
    }
    const elapsed =
      typeof parsed.elapsedMs === 'number' ? parsed.elapsedMs : Number(parsed.elapsedMs)
    return {
      scope,
      body,
      topic: typeof parsed.topic === 'string' ? parsed.topic.trim() : '',
      timeRange: typeof parsed.timeRange === 'string' ? parsed.timeRange.trim() : '',
      speakers: asSpeakers(parsed.speakers),
      observers: asLines(parsed.observers),
      goals,
      consensus,
      open,
      materials,
      tasks,
      quotes,
      author: typeof parsed.author === 'string' ? parsed.author.trim() : '',
      structured,
      fileId,
      startedAt: typeof parsed.startedAt === 'string' ? parsed.startedAt.trim() : '',
      elapsedMs: Number.isFinite(elapsed) && elapsed > 0 ? Math.floor(elapsed) : 0,
    }
  } catch {
    return null
  }
}

export function seminarSummaryMessage(scope: string, body: string): string {
  return `${SEMINAR_SUMMARY_MARKER}\n${JSON.stringify({ scope, body })}`
}

export function seminarMinutesMessage(model: SeminarSummaryCardModel): string {
  const payload = {
    scope: model.scope,
    body: model.body,
    topic: model.topic,
    timeRange: model.timeRange,
    speakers: model.speakers,
    observers: model.observers,
    goals: model.goals,
    consensus: model.consensus,
    open: model.open,
    materials: model.materials,
    tasks: model.tasks,
    quotes: model.quotes.slice(0, SEMINAR_MINUTES_QUOTES_LIMIT),
    author: model.author,
    structured: true,
    fileId: model.fileId?.trim() || '',
    startedAt: model.startedAt?.trim() || '',
    elapsedMs: model.elapsedMs && model.elapsedMs > 0 ? Math.floor(model.elapsedMs) : 0,
  }
  return `${SEMINAR_SUMMARY_MARKER}\n${JSON.stringify(payload)}`
}

export function seminarFaceChatShareMessage(input: {
  fileId: string
  topic: string
  scope: string
  body: string
  timeRange: string
  speakers: SeminarMinutesSpeaker[]
  startedAt: string
  elapsedMs: number
  author: string
}): string {
  return seminarMinutesMessage({
    ...emptySeminarSummary(input.scope),
    topic: input.topic,
    body: input.body,
    timeRange: input.timeRange,
    speakers: input.speakers,
    author: input.author,
    structured: true,
    fileId: input.fileId,
    startedAt: input.startedAt,
    elapsedMs: input.elapsedMs,
  })
}

function sectionBlock(title: string, rows: string[]): string {
  if (!rows.length) {
    return ''
  }
  return `${title}\n${rows.map((item) => `· ${item}`).join('\n')}`
}

/** Readable minutes body for share sheets, clipboard, and exports. */
export function seminarSummaryPlainText(model: SeminarSummaryCardModel): string {
  if (!model.structured) {
    return [model.scope, model.body].filter(Boolean).join('\n\n')
  }
  const speakers = model.speakers
    .map((row) => (row.role ? `${row.name}（${row.role}）` : row.name))
    .filter(Boolean)
  const goals = model.goals
    .map((row) => row.goal.trim())
    .filter(Boolean)
    .map((goal) => goal)
  const blocks = [
    model.topic.trim(),
    model.scope.trim(),
    model.timeRange.trim(),
    speakers.length ? speakers.join('、') : '',
    model.observers.length ? model.observers.join('、') : '',
    sectionBlock('对照目标', goals),
    sectionBlock('共识', model.consensus),
    sectionBlock('分歧与未决', model.open),
    sectionBlock(
      '用到的材料',
      model.materials.filter((item) => !item.includes('[object Object]'))
    ),
    sectionBlock('待办', model.tasks),
    sectionBlock('精华摘录', model.quotes),
    model.body.trim(),
  ]
  return blocks.filter(Boolean).join('\n\n')
}

/** Brief seed card as plain text for share sheets. */
export function seminarBriefPlainText(model: SeminarBriefCardModel): string {
  const people = model.participants
    .map((row) => (row.role ? `${row.name}（${row.role}）` : row.name))
    .filter(Boolean)
  return [
    model.topic.trim(),
    model.goals.length ? model.goals.map((item) => `· ${item}`).join('\n') : '',
    people.length ? people.join('、') : '',
    model.resources.length ? model.resources.map((item) => `· ${item}`).join('\n') : '',
  ]
    .filter(Boolean)
    .join('\n\n')
}

export interface SeminarVideoCardModel {
  title: string
  url: string
  thumbnail: string
}

function httpLink(value: unknown): string {
  if (typeof value !== 'string') {
    return ''
  }
  const text = value.trim()
  if (text.startsWith('https://') || text.startsWith('http://')) {
    return text
  }
  return ''
}

/** A shared lesson film: title, watch link, and an optional poster. */
export function parseSeminarVideoCard(content: string): SeminarVideoCardModel | null {
  const text = (content || '').trim()
  if (!text.startsWith(SEMINAR_VIDEO_MARKER)) {
    return null
  }
  const raw = text.slice(SEMINAR_VIDEO_MARKER.length).trim()
  let data: unknown
  try {
    data = JSON.parse(raw)
  } catch {
    return null
  }
  if (!data || typeof data !== 'object') {
    return null
  }
  const row = data as { title?: unknown; url?: unknown; thumbnail?: unknown }
  const url = httpLink(row.url)
  if (!url) {
    return null
  }
  const title = typeof row.title === 'string' ? row.title.trim() : ''
  return {
    title: title || url,
    url,
    thumbnail: httpLink(row.thumbnail),
  }
}

export function seminarVideoPlainText(model: SeminarVideoCardModel): string {
  return [model.title.trim(), model.url.trim()].filter(Boolean).join('\n')
}
