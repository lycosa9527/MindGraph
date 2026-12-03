/**
 * Voiceover sync: an entrance can start when a subtitle phrase is spoken.
 * Phrase times come from the recording length, paced like the on-screen subtitles.
 */
import {
  type AnimEntry,
  animEntries,
  elementMotionMap,
  writeStepAnim,
} from '@/config/trainingElementAnims'
import { subtitlePhraseStarts, subtitlePhrases } from '@/config/trainingSubtitles'
import type { TrainingCourseStep, TrainingOverlayAnim } from '@/types/training'

export interface VoicePhrase {
  index: number
  text: string
  /** Milliseconds after the reading begins. */
  start: number
}

export function voicePhrases(line: string, totalSeconds: number): VoicePhrase[] {
  const phrases = subtitlePhrases(line)
  const starts = subtitlePhraseStarts(phrases, totalSeconds)
  return phrases.map((text, index) => ({
    index,
    text,
    start: Math.round((starts[index] ?? 0) * 1000),
  }))
}

function unsynced(anim: TrainingOverlayAnim): TrainingOverlayAnim {
  const { at: _at, cue: _cue, ...rest } = anim
  return rest
}

/** Renumbers play order by start time so the animation pane lists them as they happen. */
function orderByStart(step: TrainingCourseStep, starts: Record<string, number>): void {
  const entries = animEntries(step)
  const keyed = entries.map((entry, index) => ({
    entry,
    index,
    start: typeof entry.anim.at === 'number' ? entry.anim.at : (starts[entry.id] ?? 0),
  }))
  keyed.sort((left, right) => left.start - right.start || left.index - right.index)
  keyed.forEach(({ entry }: { entry: AnimEntry }, order) => {
    writeStepAnim(step, entry.id, { ...entry.anim, order })
  })
}

/** Starts an entrance with `phrase`, or back to following the one before when null. */
export function syncAnimToPhrase(
  step: TrainingCourseStep,
  id: string,
  phrase: VoicePhrase | null
): boolean {
  const entry = animEntries(step).find((row) => row.id === id)
  if (!entry) return false
  const before = elementMotionMap(step)
  const starts = Object.fromEntries(Object.entries(before).map(([key, row]) => [key, row.delay]))
  const base = unsynced(entry.anim)
  writeStepAnim(step, id, phrase ? { ...base, at: phrase.start, cue: phrase.index } : base)
  orderByStart(step, starts)
  return true
}

/**
 * Re-times synced entrances after the line or the recording changed. An entrance whose
 * phrase is gone goes back to following the one before.
 */
export function retimeAnimSync(step: TrainingCourseStep, phrases: VoicePhrase[]): boolean {
  let changed = false
  for (const entry of animEntries(step)) {
    const cue = entry.anim.cue
    if (typeof cue !== 'number') continue
    const phrase = phrases[cue]
    if (phrase && phrase.start === entry.anim.at) continue
    writeStepAnim(
      step,
      entry.id,
      phrase ? { ...entry.anim, at: phrase.start } : unsynced(entry.anim)
    )
    changed = true
  }
  return changed
}
