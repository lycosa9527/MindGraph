/**
 * Text box formatting beyond size / bold / colour: typeface, bullet or numbered lines,
 * and line spacing. List markers live in the text so every player shows them as typed.
 */
import type { TrainingStepOverlay, TrainingTextFont, TrainingTextList } from '@/types/training'

export const TRAINING_TEXT_FONTS: readonly {
  id: TrainingTextFont
  labelKey: string
  stack: string
}[] = [
  { id: 'sans', labelKey: 'training.builder.fontSans', stack: 'inherit' },
  {
    id: 'serif',
    labelKey: 'training.builder.fontSerif',
    stack: '"Noto Serif SC", "Songti SC", SimSun, "Times New Roman", serif',
  },
  {
    id: 'kai',
    labelKey: 'training.builder.fontKai',
    stack: 'KaiTi, STKaiti, "Kaiti SC", "AR PL UKai CN", serif',
  },
  {
    id: 'round',
    labelKey: 'training.builder.fontRound',
    stack: '"Yuanti SC", YouYuan, "Arial Rounded MT Bold", "Varela Round", sans-serif',
  },
  {
    id: 'mono',
    labelKey: 'training.builder.fontMono',
    stack: '"JetBrains Mono", "Sarasa Mono SC", Consolas, "Courier New", monospace',
  },
]

export type TextFormatPatch =
  { font: TrainingTextFont } | { leading: number } | { list: TrainingTextList }

export const TRAINING_TEXT_LEADINGS = [1, 1.2, 1.5, 2] as const
export const TRAINING_TEXT_LEADING_DEFAULT = 1.35

const MARKER = /^(\s*)(?:•|\d{1,3}\.)\s/

export function textFont(overlay: TrainingStepOverlay): TrainingTextFont {
  return TRAINING_TEXT_FONTS.some((row) => row.id === overlay.font) && overlay.font
    ? overlay.font
    : 'sans'
}

export function textFontStack(overlay: TrainingStepOverlay): string {
  const id = textFont(overlay)
  return TRAINING_TEXT_FONTS.find((row) => row.id === id)?.stack ?? 'inherit'
}

export function textLeading(overlay: TrainingStepOverlay): number {
  const value = overlay.leading
  return typeof value === 'number' && TRAINING_TEXT_LEADINGS.some((row) => row === value)
    ? value
    : TRAINING_TEXT_LEADING_DEFAULT
}

export function textList(overlay: TrainingStepOverlay): TrainingTextList | null {
  return overlay.list === 'bullet' || overlay.list === 'number' ? overlay.list : null
}

function marker(list: TrainingTextList, number: number): string {
  return list === 'bullet' ? '• ' : `${number}. `
}

/** Rewrites every non-empty line with the list's marker, or strips markers for none. */
export function applyTextList(text: string, list: TrainingTextList | null): string {
  let number = 0
  return text
    .split('\n')
    .map((line) => {
      const match = MARKER.exec(line)
      const indent = match?.[1] ?? ''
      const body = match ? line.slice(match[0].length) : line.trimStart()
      if (!list) return match ? `${indent}${body}` : line
      if (!body.trim() && !match) return line
      number += 1
      return `${indent}${marker(list, number)}${body}`
    })
    .join('\n')
}

/** Text after pressing Enter at `caret` inside a list, and where the caret lands. */
export function continueTextList(
  text: string,
  caret: number,
  list: TrainingTextList
): { text: string; caret: number } {
  const before = text.slice(0, caret)
  const lineStart = before.lastIndexOf('\n') + 1
  const line = before.slice(lineStart)
  const match = MARKER.exec(line)
  if (match && line.length === match[0].length) {
    const cleared = text.slice(0, lineStart) + text.slice(caret)
    return { text: applyTextList(cleared, list), caret: lineStart }
  }
  const inserted = `${before}\n${marker(list, 1)}`
  const next = applyTextList(inserted + text.slice(caret), list)
  const head = applyTextList(inserted, list)
  return { text: next, caret: head.length }
}

/** Renumbers after an edit, keeping the caret beside the same character. */
export function renumberTextList(
  text: string,
  caret: number,
  list: TrainingTextList
): { text: string; caret: number } {
  const head = applyTextList(text.slice(0, caret), list)
  const whole = applyTextList(text, list)
  return { text: whole, caret: Math.min(whole.length, head.length) }
}

export function setTextFont(overlay: TrainingStepOverlay, font: TrainingTextFont): void {
  if (font === 'sans') delete overlay.font
  else overlay.font = font
}

export function setTextLeading(overlay: TrainingStepOverlay, leading: number): void {
  if (leading === TRAINING_TEXT_LEADING_DEFAULT) delete overlay.leading
  else overlay.leading = leading
}

export function applyTextFormat(overlay: TrainingStepOverlay, patch: TextFormatPatch): void {
  if ('font' in patch) setTextFont(overlay, patch.font)
  else if ('leading' in patch) setTextLeading(overlay, patch.leading)
  else toggleTextList(overlay, patch.list)
}

/** Turns a list kind on, switches kinds, or turns it off when picked again. */
export function toggleTextList(overlay: TrainingStepOverlay, list: TrainingTextList): void {
  const next = textList(overlay) === list ? null : list
  overlay.text = applyTextList(overlay.text || '', next)
  if (next) overlay.list = next
  else delete overlay.list
}
