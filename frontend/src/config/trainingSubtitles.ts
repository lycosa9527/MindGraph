/**
 * Voiceover subtitles. The glasses speak the line; the screen shows it a phrase at a time,
 * paced over the recording so each phrase lands roughly when it is said.
 */
import type {
  TrainingCourseStep,
  TrainingSubtitle,
  TrainingSubtitleLook,
  TrainingSubtitlePosition,
  TrainingSubtitleSize,
} from '@/types/training'

export const TRAINING_SUBTITLE_DEFAULT: TrainingSubtitle = {
  show: true,
  position: 'bottom',
  size: 'md',
  look: 'band',
  color: '#ffffff',
}

/** Ink each look uses until the author picks a color. */
export const SUBTITLE_LOOK_COLOR: Record<TrainingSubtitleLook, string> = {
  band: '#ffffff',
  outline: '#ffffff',
  card: '#1c1917',
}

export function subtitleInk(subtitle: TrainingSubtitle): string {
  const raw = (subtitle.color || '').trim()
  if (/^#[0-9a-f]{6}$/i.test(raw)) return raw
  return SUBTITLE_LOOK_COLOR[subtitle.look]
}

export const SUBTITLE_POSITIONS: readonly { value: TrainingSubtitlePosition; labelKey: string }[] =
  [
    { value: 'bottom', labelKey: 'training.builder.subtitleBottom' },
    { value: 'top', labelKey: 'training.builder.subtitleTop' },
  ]

export const SUBTITLE_SIZES: readonly { value: TrainingSubtitleSize; labelKey: string }[] = [
  { value: 'sm', labelKey: 'training.builder.subtitleSmall' },
  { value: 'md', labelKey: 'training.builder.subtitleMedium' },
  { value: 'lg', labelKey: 'training.builder.subtitleLarge' },
]

export const SUBTITLE_LOOKS: readonly { value: TrainingSubtitleLook; labelKey: string }[] = [
  { value: 'band', labelKey: 'training.builder.subtitleBand' },
  { value: 'outline', labelKey: 'training.builder.subtitleOutline' },
  { value: 'card', labelKey: 'training.builder.subtitleCard' },
]

/** Wide phrases wrap past this many CJK-width units. */
const PHRASE_UNITS_MAX = 22
const CJK = /[\u2e80-\u9fff\uf900-\ufaff\uff00-\uffef]/
/** Reading pace when the recording length is unknown, in CJK-width units per second. */
const UNITS_PER_SECOND = 4.2

export function resolveSubtitle(step: TrainingCourseStep | null | undefined): TrainingSubtitle {
  return { ...TRAINING_SUBTITLE_DEFAULT, ...(step?.subtitle || {}) }
}

/** Subtitles that play with the slide voiceover on this computer. */
export function resolveVoiceSubtitle(
  step: TrainingCourseStep | null | undefined
): TrainingSubtitle {
  return { ...TRAINING_SUBTITLE_DEFAULT, ...(step?.voice_subtitle || {}) }
}

function units(text: string): number {
  let total = 0
  for (const char of text) total += CJK.test(char) ? 1 : 0.5
  return total
}

function splitLong(phrase: string): string[] {
  if (units(phrase) <= PHRASE_UNITS_MAX) return [phrase]
  const parts = phrase.split(/(?<=[，,、：:])/)
  const out: string[] = []
  let current = ''
  for (const part of parts) {
    if (current && units(current + part) > PHRASE_UNITS_MAX) {
      out.push(current)
      current = ''
    }
    current += part
    while (units(current) > PHRASE_UNITS_MAX) {
      let cut = 0
      let used = 0
      for (const char of current) {
        used += CJK.test(char) ? 1 : 0.5
        if (used > PHRASE_UNITS_MAX) break
        cut += char.length
      }
      const space = current.lastIndexOf(' ', cut)
      const at = space > cut / 2 ? space : cut
      out.push(current.slice(0, at).trim())
      current = current.slice(at).trimStart()
    }
  }
  if (current.trim()) out.push(current)
  return out.map((row) => row.trim()).filter(Boolean)
}

/** Sentence-sized phrases, long sentences broken at commas or by width. */
export function subtitlePhrases(line: string): string[] {
  const sentences = (line || '')
    .split(/(?<=[。！？!?；;\n])|(?<=\.)\s+/)
    .map((row) => row.trim())
    .filter(Boolean)
  return sentences.flatMap(splitLong)
}

export function estimateSpeechSeconds(line: string, rate: number): number {
  const speed = rate > 0 ? rate : 1
  return Math.max(2, units(line) / UNITS_PER_SECOND / speed)
}

/** Start second of each phrase in a reading `total` seconds long, paced by length. */
export function subtitlePhraseStarts(phrases: string[], total: number): number[] {
  const weights = phrases.map((row) => Math.max(1, units(row)))
  const sum = weights.reduce((acc, value) => acc + value, 0)
  const starts: number[] = []
  let edge = 0
  for (const weight of weights) {
    starts.push(edge)
    edge += (weight / sum) * total
  }
  return starts
}

/** The phrase being said `elapsed` seconds into a reading `total` seconds long. */
export function subtitlePhraseAt(phrases: string[], elapsed: number, total: number): string {
  if (!phrases.length || elapsed < 0 || total <= 0 || elapsed >= total) return ''
  const starts = subtitlePhraseStarts(phrases, total)
  let index = 0
  while (index + 1 < starts.length && elapsed >= starts[index + 1]) index += 1
  return phrases[index]
}
