/**
 * Voiceover sync: entrances keep the order set in the animation pane.
 * Matching stamps each one onto a phrase of the slide voiceover.
 * Phrase times come from the recording length, paced like the on-screen subtitles.
 */
import { animEntries, writeStepAnim } from '@/config/trainingElementAnims'
import { subtitlePhraseStarts, subtitlePhrases } from '@/config/trainingSubtitles'
import type { TrainingCourseStep, TrainingOverlayAnim } from '@/types/training'

export interface VoicePhrase {
  index: number
  text: string
  /** Milliseconds after the reading begins. */
  start: number
}

/** True once an entrance has been matched to the slide voiceover. */
export function voiceSyncSet(step: TrainingCourseStep | null | undefined): boolean {
  if (!step) return false
  return animEntries(step).some((entry) => typeof entry.anim.cue === 'number')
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

function timed(anim: TrainingOverlayAnim, phrase: VoicePhrase | null): TrainingOverlayAnim {
  const base = unsynced(anim)
  return phrase ? { ...base, at: phrase.start, cue: phrase.index } : base
}

function alreadyTimed(anim: TrainingOverlayAnim, phrase: VoicePhrase | null): boolean {
  if (!phrase) return anim.at === undefined && anim.cue === undefined
  return anim.at === phrase.start && anim.cue === phrase.index
}

/** Starts an entrance with `phrase`, or back to following the one before when null. Play order stays. */
export function syncAnimToPhrase(
  step: TrainingCourseStep,
  id: string,
  phrase: VoicePhrase | null
): boolean {
  const entry = animEntries(step).find((row) => row.id === id)
  if (!entry || alreadyTimed(entry.anim, phrase)) return false
  writeStepAnim(step, id, timed(entry.anim, phrase))
  return true
}

/** Pairs entrances, in the order already set, with the voiceover phrases. */
export function matchAnimsToVoice(step: TrainingCourseStep, phrases: VoicePhrase[]): boolean {
  let changed = false
  animEntries(step).forEach((entry, index) => {
    if (syncAnimToPhrase(step, entry.id, phrases[index] ?? null)) changed = true
  })
  return changed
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
