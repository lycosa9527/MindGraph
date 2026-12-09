import { markRotateVar } from '@/config/trainingMarkRotate'
import { textFontStack, textLeading } from '@/config/trainingTextFormat'
import type { TrainingStepOverlay, TrainingTextAlign } from '@/types/training'

export const TRAINING_TEXT_WIDTH_DEFAULT = 28
export const TRAINING_TEXT_WIDTH_MIN = 12
export const TRAINING_TEXT_WIDTH_MAX = 72
export const TRAINING_TEXT_HEIGHT_DEFAULT = 16
export const TRAINING_TEXT_HEIGHT_MIN = 5
export const TRAINING_TEXT_HEIGHT_MAX = 56
export const TRAINING_TEXT_SIZE_DEFAULT = 18
export const TRAINING_TEXT_SIZE_MIN = 12
export const TRAINING_TEXT_SIZE_MAX = 40
export const TRAINING_TEXT_SIZE_STEP = 2
export const TRAINING_TEXT_INK_DEFAULT = '#1c1917'
export const TRAINING_TEXT_STROKE_DEFAULT = '#d6d3d1'
/** Stored as the stroke for a text box drawn without an outline. */
export const TRAINING_TEXT_STROKE_NONE = 'none'
export const TRAINING_TEXT_DRAG_SLOP = 8

/** Objects drawn as a centred box sized by w / h. */
const BOXED_MARK_KINDS = new Set(['text', 'shape', 'table', 'image'])

export function isBoxedMark(overlay: TrainingStepOverlay): boolean {
  return BOXED_MARK_KINDS.has(overlay.kind)
}

const HEX_COLOR = /^#(?:[0-9a-fA-F]{3}|[0-9a-fA-F]{6})$/

function clampRound(value: number, min: number, max: number, fallback: number): number {
  if (!Number.isFinite(value)) return fallback
  return Math.min(max, Math.max(min, Math.round(value * 10) / 10))
}

export function clampTextWidth(value: number): number {
  return clampRound(
    value,
    TRAINING_TEXT_WIDTH_MIN,
    TRAINING_TEXT_WIDTH_MAX,
    TRAINING_TEXT_WIDTH_DEFAULT
  )
}

export function clampTextHeight(value: number): number {
  return clampRound(
    value,
    TRAINING_TEXT_HEIGHT_MIN,
    TRAINING_TEXT_HEIGHT_MAX,
    TRAINING_TEXT_HEIGHT_DEFAULT
  )
}

export function clampTextSize(value: number): number {
  if (!Number.isFinite(value)) return TRAINING_TEXT_SIZE_DEFAULT
  const snapped = Math.round(value / TRAINING_TEXT_SIZE_STEP) * TRAINING_TEXT_SIZE_STEP
  return Math.min(TRAINING_TEXT_SIZE_MAX, Math.max(TRAINING_TEXT_SIZE_MIN, snapped))
}

export function textBubbleWidth(overlay: TrainingStepOverlay): number {
  return clampTextWidth(overlay.w ?? TRAINING_TEXT_WIDTH_DEFAULT)
}

export function textBubbleHeight(overlay: TrainingStepOverlay): number {
  return clampTextHeight(overlay.h ?? TRAINING_TEXT_HEIGHT_DEFAULT)
}

export function textBubbleFontSize(overlay: TrainingStepOverlay): number {
  return clampTextSize(overlay.size ?? TRAINING_TEXT_SIZE_DEFAULT)
}

export function textBubbleAlign(overlay: TrainingStepOverlay): TrainingTextAlign {
  if (overlay.align === 'center' || overlay.align === 'right') return overlay.align
  return 'left'
}

export function textBubbleIsBold(overlay: TrainingStepOverlay): boolean {
  return overlay.bold === true
}

export function textBubbleIsItalic(overlay: TrainingStepOverlay): boolean {
  return overlay.italic === true
}

export type TextBoxEdge = 'n' | 's' | 'e' | 'w' | 'ne' | 'nw' | 'se' | 'sw'

export const TEXT_BOX_EDGES: readonly TextBoxEdge[] = ['nw', 'n', 'ne', 'e', 'se', 's', 'sw', 'w']

/** Free text boxes grow and shrink with their text, like PowerPoint's default text box. */
export function textBubbleAutoFit(overlay: TrainingStepOverlay): boolean {
  return overlay.kind === 'text' && !overlay.slot && !overlay.field
}

/** Edges a box can be dragged by; auto-fit boxes only change width. */
export function textBoxEdges(overlay: TrainingStepOverlay): readonly TextBoxEdge[] {
  if (!textBubbleAutoFit(overlay)) return TEXT_BOX_EDGES
  return TEXT_BOX_EDGES.filter((edge) => edge !== 'n' && edge !== 's')
}

/**
 * Resizes from one handle while the opposite edge or corner stays put. With a ratio
 * (width / height in page percent) the box keeps its proportions. Ctrl keeps the center put.
 */
export function resizeTextBubbleFrom(
  overlay: TrainingStepOverlay,
  edge: TextBoxEdge,
  pointerX: number,
  pointerY: number,
  ratio: number | null = null,
  fromCenter = false
): void {
  const width = textBubbleWidth(overlay)
  const height = textBubbleHeight(overlay)
  const left = (overlay.x ?? 50) - width / 2
  const top = (overlay.y ?? 42) - height / 2
  const tall = !textBubbleAutoFit(overlay)
  const across = edge.includes('e') || edge.includes('w')
  const down = tall && (edge.includes('n') || edge.includes('s'))
  const west = edge.includes('w')
  const north = edge.includes('n')
  if (fromCenter) {
    const centerX = overlay.x ?? 50
    const centerY = overlay.y ?? 42
    let nextW = width
    let nextH = height
    if (across) nextW = clampTextWidth(Math.abs(pointerX - centerX) * 2)
    if (down) nextH = clampTextHeight(Math.abs(pointerY - centerY) * 2)
    if (ratio && ratio > 0 && tall) {
      const byWidth =
        across && (!down || Math.abs(nextW / width - 1) >= Math.abs(nextH / height - 1))
      if (byWidth) nextH = clampTextHeight(nextW / ratio)
      else nextW = clampTextWidth(nextH * ratio)
    }
    if (across) {
      overlay.w = nextW
      overlay.x = centerX
    }
    if (down) {
      overlay.h = nextH
      overlay.y = centerY
    }
    keepTextBubbleOnPage(overlay)
    return
  }
  let nextW = across ? clampTextWidth(west ? left + width - pointerX : pointerX - left) : width
  let nextH = down ? clampTextHeight(north ? top + height - pointerY : pointerY - top) : height
  if (ratio && ratio > 0 && tall) {
    const byWidth = across && (!down || Math.abs(nextW / width - 1) >= Math.abs(nextH / height - 1))
    if (byWidth) nextH = clampTextHeight(nextW / ratio)
    else nextW = clampTextWidth(nextH * ratio)
  }
  if (nextW !== width || across) {
    overlay.w = nextW
    if (across) overlay.x = west ? left + width - nextW / 2 : left + nextW / 2
  }
  if (tall && (nextH !== height || down)) {
    overlay.h = nextH
    if (down) overlay.y = north ? top + height - nextH / 2 : top + nextH / 2
  }
  keepTextBubbleOnPage(overlay)
}

/** Sets an auto-fit height, growing or shrinking from the top edge. */
export function fitTextBubbleHeight(overlay: TrainingStepOverlay, height: number): boolean {
  const current = textBubbleHeight(overlay)
  const next = clampTextHeight(height)
  if (Math.abs(next - current) < 0.3) return false
  const top = (overlay.y ?? 42) - current / 2
  overlay.h = next
  overlay.y = top + next / 2
  keepTextBubbleOnPage(overlay)
  return true
}

/** Pulls a box back so all of it stays on the slide page. */
export function keepTextBubbleOnPage(overlay: TrainingStepOverlay): void {
  const halfW = textBubbleWidth(overlay) / 2
  const halfH = textBubbleHeight(overlay) / 2
  overlay.x = Math.min(100 - halfW, Math.max(halfW, overlay.x ?? 50))
  overlay.y = Math.min(100 - halfH, Math.max(halfH, overlay.y ?? 42))
}

export function bumpTextBubbleFont(overlay: TrainingStepOverlay, delta: number): void {
  overlay.size = clampTextSize(textBubbleFontSize(overlay) + delta)
}

export function toggleTextBubbleBold(overlay: TrainingStepOverlay): void {
  overlay.bold = !textBubbleIsBold(overlay)
}

export function toggleTextBubbleItalic(overlay: TrainingStepOverlay): void {
  overlay.italic = !textBubbleIsItalic(overlay)
}

export function setTextBubbleAlign(overlay: TrainingStepOverlay, align: TrainingTextAlign): void {
  overlay.align = align
}

export function normalizeTextHex(value: string | undefined, fallback: string): string {
  if (!value || !HEX_COLOR.test(value)) return fallback
  if (value.length === 4) {
    const red = value[1]
    const green = value[2]
    const blue = value[3]
    return `#${red}${red}${green}${green}${blue}${blue}`.toLowerCase()
  }
  return value.toLowerCase()
}

export function textBubbleInk(overlay: TrainingStepOverlay): string {
  return normalizeTextHex(overlay.ink, TRAINING_TEXT_INK_DEFAULT)
}

export function textBubbleStroke(overlay: TrainingStepOverlay): string {
  return normalizeTextHex(overlay.stroke, TRAINING_TEXT_STROKE_DEFAULT)
}

export function setTextBubbleInk(overlay: TrainingStepOverlay, value: string): void {
  overlay.ink = normalizeTextHex(value, TRAINING_TEXT_INK_DEFAULT)
}

export function textBubbleHasStroke(overlay: TrainingStepOverlay): boolean {
  return overlay.stroke !== TRAINING_TEXT_STROKE_NONE
}

export function setTextBubbleStroke(overlay: TrainingStepOverlay, value: string): void {
  overlay.stroke =
    value === TRAINING_TEXT_STROKE_NONE
      ? TRAINING_TEXT_STROKE_NONE
      : normalizeTextHex(value, TRAINING_TEXT_STROKE_DEFAULT)
}

const TEXT_BUBBLE_FILL = '#fffef8'

/** Painted fill, or transparent for a clear box / an explicit "no fill". */
export function textBubbleFill(overlay: TrainingStepOverlay): string {
  if (overlay.fill === TRAINING_TEXT_STROKE_NONE) return 'transparent'
  if (overlay.fill && HEX_COLOR.test(overlay.fill)) {
    return normalizeTextHex(overlay.fill, TEXT_BUBBLE_FILL)
  }
  if (overlay.form === 'box') return 'transparent'
  return TEXT_BUBBLE_FILL
}

export function textBubbleHasFill(overlay: TrainingStepOverlay): boolean {
  return textBubbleFill(overlay) !== 'transparent'
}

export function setTextBubbleFill(overlay: TrainingStepOverlay, value: string): void {
  overlay.fill =
    value === TRAINING_TEXT_STROKE_NONE
      ? TRAINING_TEXT_STROKE_NONE
      : normalizeTextHex(value, TEXT_BUBBLE_FILL)
}

/** Speech bubbles carry a shadow unless it was turned off; boxes stay flat unless turned on. */
export function textBubbleShadowOn(overlay: TrainingStepOverlay): boolean {
  if (overlay.shadow === true) return true
  if (overlay.shadow === false) return false
  return overlay.form !== 'box'
}

export function setTextBubbleShadow(overlay: TrainingStepOverlay, on: boolean): void {
  const fallback = overlay.form !== 'box'
  if (on === fallback) delete overlay.shadow
  else overlay.shadow = on
}

export function textBubbleDragReady(
  originX: number,
  originY: number,
  clientX: number,
  clientY: number
): boolean {
  const dx = clientX - originX
  const dy = clientY - originY
  return dx * dx + dy * dy >= TRAINING_TEXT_DRAG_SLOP * TRAINING_TEXT_DRAG_SLOP
}

export function textBubbleBox(overlay: TrainingStepOverlay): Record<string, string> {
  const stroke = textBubbleHasStroke(overlay) ? textBubbleStroke(overlay) : 'transparent'
  return {
    left: `${overlay.x ?? 50}%`,
    top: `${overlay.y ?? 42}%`,
    width: `${textBubbleWidth(overlay)}%`,
    height: `${textBubbleHeight(overlay)}%`,
    borderColor: stroke,
    backgroundColor: textBubbleFill(overlay),
    '--bubble-stroke': stroke,
    '--bubble-fill': textBubbleFill(overlay),
    ...markRotateVar(overlay),
  }
}

export function textBubbleFaceStyle(overlay: TrainingStepOverlay): Record<string, string> {
  return {
    color: textBubbleInk(overlay),
    fontSize: `${textBubbleFontSize(overlay)}px`,
    fontWeight: textBubbleIsBold(overlay) ? '700' : '500',
    fontStyle: textBubbleIsItalic(overlay) ? 'italic' : 'normal',
    fontFamily: textFontStack(overlay),
    lineHeight: String(textLeading(overlay)),
    textAlign: textBubbleAlign(overlay),
  }
}
