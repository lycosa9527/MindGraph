/**
 * Drawing for inserted shapes: outline paths in a 100×100 box, fill / outline / dash,
 * and a readable colour for text typed inside the shape.
 */
import type { InsertShapeForm } from '@/config/trainingInsert'
import { TRAINING_TEXT_STROKE_NONE, normalizeTextHex } from '@/config/trainingTextBubbles'
import type { TrainingShapeDash, TrainingStepOverlay } from '@/types/training'

export const SHAPE_WEIGHTS = [1, 2, 3, 4, 6, 8] as const
export const SHAPE_DASHES: readonly TrainingShapeDash[] = ['solid', 'dash', 'dot']
export const SHAPE_FILL_DEFAULT = '#ffffff'
export const SHAPE_STROKE_DEFAULT = '#1c1917'
const SHAPE_WEIGHT_DEFAULT = 3
const SHAPE_TEXT_SIZE_DEFAULT = 16

const DASH_LABEL: Record<TrainingShapeDash, string> = {
  solid: 'training.builder.shapeDashSolid',
  dash: 'training.builder.shapeDashDash',
  dot: 'training.builder.shapeDashDot',
}

export function shapeDashLabelKey(dash: TrainingShapeDash): string {
  return DASH_LABEL[dash]
}

function starPath(): string {
  const points: string[] = []
  for (let index = 0; index < 10; index += 1) {
    const radius = index % 2 === 0 ? 48 : 20
    const angle = (Math.PI / 5) * index - Math.PI / 2
    const x = 50 + radius * Math.cos(angle)
    const y = 52 + radius * Math.sin(angle)
    points.push(`${x.toFixed(1)},${y.toFixed(1)}`)
  }
  return `M${points.join(' L')} Z`
}

const STAR_PATH = starPath()

/** Outline of a shape in its 0–100 box; `radius` is the rounded rectangle's corner. */
export function shapePath(form: InsertShapeForm, radius: number): string {
  if (form === 'round') {
    const r = Math.min(48, Math.max(0, radius))
    return `M${2 + r} 2 H${98 - r} A${r} ${r} 0 0 1 98 ${2 + r} V${98 - r} A${r} ${r} 0 0 1 ${98 - r} 98 H${2 + r} A${r} ${r} 0 0 1 2 ${98 - r} V${2 + r} A${r} ${r} 0 0 1 ${2 + r} 2 Z`
  }
  if (form === 'ellipse') return 'M50 3 A47 47 0 1 1 49.99 3 Z'
  if (form === 'diamond') return 'M50 3 L97 50 L50 97 L3 50 Z'
  if (form === 'triangle') return 'M50 3 L97 97 L3 97 Z'
  if (form === 'hexagon') return 'M26 3 H74 L97 50 L74 97 H26 L3 50 Z'
  if (form === 'star') return STAR_PATH
  if (form === 'arrow') return 'M2 30 H62 V6 L98 50 L62 94 V70 H2 Z'
  if (form === 'callout') return 'M2 2 H98 V72 H44 L24 97 L28 72 H2 Z'
  if (form === 'line') return 'M2 98 L98 2'
  return 'M2 2 H98 V98 H2 Z'
}

export function shapeHasFill(overlay: TrainingStepOverlay): boolean {
  return overlay.ink !== TRAINING_TEXT_STROKE_NONE && overlay.form !== 'line'
}

export function shapeHasStroke(overlay: TrainingStepOverlay): boolean {
  return overlay.stroke !== TRAINING_TEXT_STROKE_NONE
}

export function shapeFill(overlay: TrainingStepOverlay): string {
  return shapeHasFill(overlay) ? normalizeTextHex(overlay.ink, SHAPE_FILL_DEFAULT) : 'transparent'
}

export function shapeStroke(overlay: TrainingStepOverlay): string {
  return shapeHasStroke(overlay)
    ? normalizeTextHex(overlay.stroke, SHAPE_STROKE_DEFAULT)
    : 'transparent'
}

export function shapeWeight(overlay: TrainingStepOverlay): number {
  const value = overlay.weight
  if (typeof value !== 'number' || !Number.isFinite(value)) return SHAPE_WEIGHT_DEFAULT
  return Math.min(8, Math.max(1, Math.round(value)))
}

export function shapeDash(overlay: TrainingStepOverlay): TrainingShapeDash {
  return SHAPE_DASHES.find((row) => row === overlay.dash) ?? 'solid'
}

export function shapeDashArray(overlay: TrainingStepOverlay): string | undefined {
  const weight = shapeWeight(overlay)
  const dash = shapeDash(overlay)
  if (dash === 'dash') return `${weight * 3} ${weight * 2}`
  if (dash === 'dot') return `${weight} ${weight * 1.5}`
  return undefined
}

export function shapeTextSize(overlay: TrainingStepOverlay): number {
  const value = overlay.size
  if (typeof value !== 'number' || !Number.isFinite(value)) return SHAPE_TEXT_SIZE_DEFAULT
  return Math.min(40, Math.max(10, Math.round(value)))
}

/** Dark text on light fills, white on dark ones; no fill reads as light. */
export function shapeTextColor(overlay: TrainingStepOverlay): string {
  if (!shapeHasFill(overlay)) return SHAPE_STROKE_DEFAULT
  const hex = normalizeTextHex(overlay.ink, SHAPE_FILL_DEFAULT).slice(1)
  const full =
    hex.length === 3
      ? hex
          .split('')
          .map((ch) => ch + ch)
          .join('')
      : hex
  const red = parseInt(full.slice(0, 2), 16)
  const green = parseInt(full.slice(2, 4), 16)
  const blue = parseInt(full.slice(4, 6), 16)
  const light = (red * 299 + green * 587 + blue * 114) / 1000
  return light < 140 ? '#ffffff' : SHAPE_STROKE_DEFAULT
}
