/**
 * Post-recording views copied from Tencent Meeting notes:
 * 纪要 templates, a timeline, and a verbatim transcript.
 */
import type { VoiceNotesTurn } from '@/utils/voiceNotesTranscript'

export const FACE_CHAT_TEMPLATE_IDS = [
  'graphic',
  'collab',
  'study',
  'report',
  'kickoff',
  'meddicc',
  'bant',
] as const

/** Templates shown on the post-recording minutes card. */
export const FACE_CHAT_PICKER_TEMPLATE_IDS = ['graphic', 'collab'] as const

export type FaceChatTemplateId = (typeof FACE_CHAT_TEMPLATE_IDS)[number]

export type FaceChatReviewTab = 'minutes' | 'timeline' | 'verbatim'

export type FaceChatMinutesBlock = {
  title: string
  bullets: string[]
}

export type FaceChatMinutesStep = {
  when: string
  who: string
  text: string
}

export type FaceChatMinutesTodo = {
  text: string
  owner: string
}

export type FaceChatMinutesSection = {
  titleKey: string
  titleText: string
  tone: 'blue' | 'green' | 'orange' | 'plain'
  badge: string
  bullets: string[]
  blocks?: FaceChatMinutesBlock[]
  steps?: FaceChatMinutesStep[]
  todos?: FaceChatMinutesTodo[]
}

export type FaceChatMinutesModel = {
  title: string
  speakers: string
  summary: string
  sections: FaceChatMinutesSection[]
}

export type FaceChatTimelineCard = {
  stamp: string
  title: string
  body: string
}

export type FaceChatVerbatimLine = {
  speaker: string
  stamp: string
  text: string
}

const DECISION = /确认|确定|敲定|决定|约定|明确/
const TEMPLATE_TITLE_KEYS: Record<Exclude<FaceChatTemplateId, 'graphic'>, string[]> = {
  collab: [
    'mindmate.faceChat.section.basics',
    'mindmate.faceChat.section.start',
    'mindmate.faceChat.section.links',
    'mindmate.faceChat.section.debate',
    'mindmate.faceChat.section.consensus',
    'mindmate.faceChat.section.landing',
    'mindmate.faceChat.section.open',
    'mindmate.faceChat.section.thread',
  ],
  study: [
    'mindmate.faceChat.section.notes',
    'mindmate.faceChat.section.examples',
    'mindmate.faceChat.section.review',
  ],
  report: [
    'mindmate.faceChat.section.progress',
    'mindmate.faceChat.section.risks',
    'mindmate.faceChat.section.next',
  ],
  kickoff: [
    'mindmate.faceChat.section.goal',
    'mindmate.faceChat.section.scope',
    'mindmate.faceChat.section.milestone',
  ],
  meddicc: [
    'mindmate.faceChat.section.metrics',
    'mindmate.faceChat.section.buyer',
    'mindmate.faceChat.section.criteria',
    'mindmate.faceChat.section.process',
    'mindmate.faceChat.section.pain',
    'mindmate.faceChat.section.champion',
  ],
  bant: [
    'mindmate.faceChat.section.budget',
    'mindmate.faceChat.section.authority',
    'mindmate.faceChat.section.need',
    'mindmate.faceChat.section.timeline',
  ],
}

export function faceChatTemplateLabelKey(template: FaceChatTemplateId): string {
  return `mindmate.faceChat.template.${template}`
}

export function formatFaceChatStamp(startMs: number): string {
  const total = Number.isFinite(startMs) && startMs > 0 ? Math.floor(startMs / 1000) : 0
  const hours = Math.floor(total / 3600)
  const minutes = Math.floor((total % 3600) / 60)
  const seconds = total % 60
  return [hours, minutes, seconds].map((part) => String(part).padStart(2, '0')).join(':')
}

/** Live transcript clock: MM:SS under one hour, otherwise HH:MM:SS. */
export function formatFaceChatLiveStamp(startMs: number): string {
  const full = formatFaceChatStamp(startMs)
  return full.startsWith('00:') ? full.slice(3) : full
}

function committedTurns(turns: VoiceNotesTurn[]): VoiceNotesTurn[] {
  return turns.filter((turn) => turn.text.trim() && !turn.live)
}

function speakerLine(
  turn: VoiceNotesTurn,
  labelForSpeakerId: (speakerId: number) => string
): string {
  if (turn.speakerId < 0) return ''
  return labelForSpeakerId(turn.speakerId)
    .replace(/[：:]\s*$/, '')
    .trim()
}

export function faceChatSpeakerList(
  turns: VoiceNotesTurn[],
  labelForSpeakerId: (speakerId: number) => string
): string {
  const names: string[] = []
  const seen = new Set<string>()
  for (const turn of committedTurns(turns)) {
    const name = speakerLine(turn, labelForSpeakerId)
    if (!name || seen.has(name)) continue
    seen.add(name)
    names.push(name)
  }
  return names.join('、')
}

export function faceChatVerbatimLines(
  turns: VoiceNotesTurn[],
  labelForSpeakerId: (speakerId: number) => string,
  query = ''
): FaceChatVerbatimLine[] {
  const needle = query.trim().toLowerCase()
  const lines: FaceChatVerbatimLine[] = []
  for (const turn of committedTurns(turns)) {
    const text = turn.text.trim()
    const speaker = speakerLine(turn, labelForSpeakerId)
    if (needle && !text.toLowerCase().includes(needle) && !speaker.toLowerCase().includes(needle)) {
      continue
    }
    lines.push({
      speaker,
      stamp: formatFaceChatStamp(turn.startTime),
      text,
    })
  }
  return lines
}

export function faceChatTimeline(turns: VoiceNotesTurn[]): FaceChatTimelineCard[] {
  const cards: FaceChatTimelineCard[] = []
  let bucket: VoiceNotesTurn[] = []
  let bucketStart = 0
  let previous = 0
  const flush = () => {
    if (!bucket.length) return
    const title = bucket[0].text.trim()
    const body = bucket
      .slice(1)
      .map((turn) => turn.text.trim())
      .filter(Boolean)
      .join('')
    cards.push({
      stamp: formatFaceChatStamp(bucketStart),
      title,
      body,
    })
    bucket = []
  }
  for (const turn of committedTurns(turns)) {
    const gap = bucket.length ? turn.startTime - previous : 0
    if (bucket.length >= 3 || (bucket.length > 0 && gap > 45_000)) flush()
    if (!bucket.length) bucketStart = turn.startTime
    bucket.push(turn)
    previous = turn.startTime
  }
  flush()
  return cards
}

function chunkBullets(lines: string[], size: number): string[][] {
  const groups: string[][] = []
  for (let index = 0; index < lines.length; index += size) {
    groups.push(lines.slice(index, index + size))
  }
  return groups.filter((group) => group.length > 0)
}

function graphicMinutes(
  turns: VoiceNotesTurn[],
  labelForSpeakerId: (speakerId: number) => string
): FaceChatMinutesModel {
  const lines = committedTurns(turns).map((turn) => turn.text.trim())
  const decisions = lines.filter((line) => DECISION.test(line))
  const conclusions = (decisions.length ? decisions : lines.slice(0, 3)).slice(0, 4)
  const rest = lines.filter((line) => !conclusions.includes(line))
  const tones = ['green', 'orange'] as const
  const sections: FaceChatMinutesSection[] = [
    {
      titleKey: 'mindmate.faceChat.conclusions',
      titleText: '',
      tone: 'blue',
      badge: '',
      bullets: conclusions,
    },
  ]
  chunkBullets(rest, 3).forEach((bullets, index) => {
    sections.push({
      titleKey: '',
      titleText: bullets[0],
      tone: tones[index % tones.length],
      badge: String(index + 1).padStart(2, '0'),
      bullets: bullets.slice(1),
    })
  })
  return {
    title: lines[0] || '',
    speakers: faceChatSpeakerList(turns, labelForSpeakerId),
    summary: lines.slice(0, 2).join(''),
    sections: sections.filter((section) => section.bullets.length > 0 || section.titleText),
  }
}

function slottedMinutes(
  template: Exclude<FaceChatTemplateId, 'graphic'>,
  turns: VoiceNotesTurn[],
  labelForSpeakerId: (speakerId: number) => string
): FaceChatMinutesModel {
  const lines = committedTurns(turns).map((turn) => turn.text.trim())
  const keys = TEMPLATE_TITLE_KEYS[template]
  const tones = ['blue', 'green', 'orange'] as const
  const sections = keys.map((titleKey, index) => ({
    titleKey,
    titleText: '',
    tone: tones[index % tones.length],
    badge: String(index + 1).padStart(2, '0'),
    bullets: lines.filter((_, lineIndex) => lineIndex % keys.length === index),
  }))
  return {
    title: lines[0] || '',
    speakers: faceChatSpeakerList(turns, labelForSpeakerId),
    summary: lines.slice(0, 2).join(''),
    sections: sections.filter((section) => section.bullets.length > 0),
  }
}

export function faceChatMinutes(
  template: FaceChatTemplateId,
  turns: VoiceNotesTurn[],
  labelForSpeakerId: (speakerId: number) => string
): FaceChatMinutesModel {
  if (template === 'graphic') return graphicMinutes(turns, labelForSpeakerId)
  return slottedMinutes(template, turns, labelForSpeakerId)
}

export function faceChatPromptTranscript(
  turns: VoiceNotesTurn[],
  labelForSpeakerId: (speakerId: number) => string
): string {
  return faceChatVerbatimLines(turns, labelForSpeakerId)
    .map((line) => `${line.speaker} ${line.stamp}\n${line.text}`)
    .join('\n')
}

function asText(value: unknown, max: number): string {
  if (typeof value !== 'string') return ''
  const text = value.trim()
  return text.length > max ? text.slice(0, max) : text
}

function asLines(value: unknown): string[] {
  if (!Array.isArray(value)) return []
  const lines: string[] = []
  for (const item of value) {
    const text = asText(item, 360)
    if (text) lines.push(text)
    if (lines.length >= 12) break
  }
  return lines
}

function asRecord(value: unknown): Record<string, unknown> | null {
  if (!value || typeof value !== 'object' || Array.isArray(value)) return null
  return value as Record<string, unknown>
}

function asBlocks(value: unknown): FaceChatMinutesBlock[] {
  if (!Array.isArray(value)) return []
  const blocks: FaceChatMinutesBlock[] = []
  for (const item of value) {
    const record = asRecord(item)
    if (!record) continue
    const title = asText(record.title, 40)
    const bullets = asLines(record.bullets)
    if (!title && !bullets.length) continue
    blocks.push({ title, bullets })
    if (blocks.length >= 4) break
  }
  return blocks
}

function asSteps(value: unknown): FaceChatMinutesStep[] {
  if (!Array.isArray(value)) return []
  const steps: FaceChatMinutesStep[] = []
  for (const item of value) {
    const record = asRecord(item)
    if (!record) continue
    const when = asText(record.when, 40)
    const who = asText(record.who, 40)
    const text = asText(record.text, 240)
    if (!when && !who && !text) continue
    steps.push({ when, who, text })
    if (steps.length >= 8) break
  }
  return steps
}

function asTodos(value: unknown): FaceChatMinutesTodo[] {
  if (!Array.isArray(value)) return []
  const todos: FaceChatMinutesTodo[] = []
  for (const item of value) {
    const record = asRecord(item)
    if (!record) continue
    const text = asText(record.text, 240)
    const owner = asText(record.owner, 40)
    if (!text) continue
    todos.push({ text, owner })
    if (todos.length >= 8) break
  }
  return todos
}

function parseDraftObject(raw: string): Record<string, unknown> | null {
  let text = raw.trim()
  if (text.startsWith('```')) {
    text = text.replace(/^```(?:json)?\s*/i, '').replace(/\s*```$/, '')
  }
  try {
    const parsed: unknown = JSON.parse(text)
    if (!parsed || typeof parsed !== 'object' || Array.isArray(parsed)) return null
    return parsed as Record<string, unknown>
  } catch {
    return null
  }
}

function graphicFromDraft(
  data: Record<string, unknown>,
  speakers: string
): FaceChatMinutesModel | null {
  const sections: FaceChatMinutesSection[] = []
  const conclusions = asLines(data.conclusions)
  if (conclusions.length) {
    sections.push({
      titleKey: 'mindmate.faceChat.conclusions',
      titleText: '',
      tone: 'blue',
      badge: '',
      bullets: conclusions,
    })
  }
  if (Array.isArray(data.sections)) {
    data.sections.forEach((item) => {
      const topic = asRecord(item)
      if (!topic) return
      const title = asText(topic.title, 40)
      const bullets = asLines(topic.bullets)
      const blocks = asBlocks(topic.items)
      const steps = asSteps(topic.steps)
      const todos = asTodos(topic.todos)
      if (!title && !bullets.length && !blocks.length && !steps.length && !todos.length) return
      sections.push({
        titleKey: '',
        titleText: title,
        tone: 'plain',
        badge: '',
        bullets,
        blocks,
        steps,
        todos,
      })
    })
  }
  const title = asText(data.title, 80)
  const summary = asText(data.summary, 600)
  if (!title && !summary && !sections.length) return null
  return { title, speakers, summary, sections }
}

function slottedFromDraft(
  template: Exclude<FaceChatTemplateId, 'graphic'>,
  data: Record<string, unknown>,
  speakers: string
): FaceChatMinutesModel | null {
  const bag = data.sections
  if (!bag || typeof bag !== 'object' || Array.isArray(bag)) return null
  const slots = bag as Record<string, unknown>
  const tones = ['blue', 'green', 'orange'] as const
  const sections: FaceChatMinutesSection[] = []
  TEMPLATE_TITLE_KEYS[template].forEach((titleKey, index) => {
    const id = titleKey.split('.').pop() ?? ''
    const bullets = asLines(slots[id])
    if (!bullets.length) return
    sections.push({
      titleKey,
      titleText: '',
      tone: tones[index % tones.length],
      badge: String(index + 1).padStart(2, '0'),
      bullets,
    })
  })
  const title = asText(data.title, 80)
  const summary = asText(data.summary, 600)
  if (!title && !summary && !sections.length) return null
  return { title, speakers, summary, sections }
}

/** Model JSON for one template. Null keeps the local line layout. */
export function faceChatMinutesFromTemplateDraft(
  template: FaceChatTemplateId,
  raw: string,
  speakers: string
): FaceChatMinutesModel | null {
  const data = parseDraftObject(raw)
  if (!data) return null
  if (template === 'graphic') return graphicFromDraft(data, speakers)
  return slottedFromDraft(template, data, speakers)
}

const TIMELINE_STAMP = /^\d{2}:\d{2}:\d{2}$/
const TIMELINE_STAMP_SHORT = /^\d{1,2}:\d{2}$/

export function normalizeFaceChatTimelineStamp(raw: string): string {
  const stamp = raw.trim()
  if (TIMELINE_STAMP.test(stamp)) return stamp
  if (TIMELINE_STAMP_SHORT.test(stamp)) {
    const [minutes, seconds] = stamp.split(':')
    return `00:${minutes.padStart(2, '0')}:${seconds}`
  }
  const loose = /^(\d{1,2}):(\d{2}):(\d{2})$/.exec(stamp)
  if (!loose) return ''
  return `${loose[1].padStart(2, '0')}:${loose[2]}:${loose[3]}`
}

/** Written timeline cards. Null keeps the local grouping of raw lines. */
export function faceChatTimelineFromDraft(raw: string): FaceChatTimelineCard[] | null {
  const data = parseDraftObject(raw)
  const cards = data?.cards
  if (!Array.isArray(cards)) return null
  const parsed: FaceChatTimelineCard[] = []
  for (const item of cards) {
    const record = asRecord(item)
    if (!record) continue
    const stamp = normalizeFaceChatTimelineStamp(asText(record.stamp, 12))
    const title = asText(record.title, 80)
    const body = asText(record.body, 600)
    if (!stamp || !title) continue
    parsed.push({ stamp, title, body })
    if (parsed.length >= 8) break
  }
  return parsed.length ? parsed : null
}

export function repairFaceChatTimelineStamps(
  cards: FaceChatTimelineCard[],
  turns: VoiceNotesTurn[]
): FaceChatTimelineCard[] {
  if (!cards.length) return cards
  if (cards.some((card) => card.stamp !== '00:00:00')) return cards
  const local = faceChatTimeline(turns)
  if (!local.some((card) => card.stamp !== '00:00:00')) return cards
  return cards.map((card, index) => ({
    ...card,
    stamp: local[Math.min(index, local.length - 1)]?.stamp ?? card.stamp,
  }))
}

/** Translated lines in transcript order. A different count keeps the spoken text. */
export function faceChatVerbatimFromDraft(
  raw: string,
  original: FaceChatVerbatimLine[]
): FaceChatVerbatimLine[] | null {
  const data = parseDraftObject(raw)
  const lines = data?.lines
  if (!Array.isArray(lines) || lines.length !== original.length || !original.length) return null
  const translated: FaceChatVerbatimLine[] = []
  for (let index = 0; index < original.length; index += 1) {
    const record = asRecord(lines[index])
    const source = original[index]
    if (!record || !source) return null
    const text = asText(record.text, 400)
    if (!text) return null
    translated.push({ speaker: source.speaker, stamp: source.stamp, text })
  }
  return translated
}
