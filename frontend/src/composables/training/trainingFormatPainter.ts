/**
 * Format painter (格式刷): copies the look of a text box, shape or table onto another
 * object. Objects of the same kind take every style; other kinds take the shared text style.
 * Table cell shading follows the table's own rows and columns, so it is not copied.
 */
import type { TrainingStepOverlay } from '@/types/training'

type FormatKey =
  | 'ink'
  | 'stroke'
  | 'fill'
  | 'shadow'
  | 'list'
  | 'size'
  | 'bold'
  | 'italic'
  | 'align'
  | 'font'
  | 'leading'
  | 'weight'
  | 'dash'
  | 'header'

export interface MarkFormat {
  kind: TrainingStepOverlay['kind']
  style: Partial<Pick<TrainingStepOverlay, FormatKey>>
}

const KIND_KEYS: Partial<Record<TrainingStepOverlay['kind'], readonly FormatKey[]>> = {
  text: [
    'ink',
    'stroke',
    'fill',
    'shadow',
    'size',
    'bold',
    'italic',
    'align',
    'font',
    'leading',
    'list',
  ],
  shape: ['ink', 'stroke', 'weight', 'dash', 'size', 'bold', 'italic', 'align', 'font'],
  table: ['ink', 'size', 'font', 'header'],
}

const SHARED_KEYS: readonly FormatKey[] = ['font', 'size', 'bold', 'italic']

export function canPaintFormat(overlay: TrainingStepOverlay | null | undefined): boolean {
  return Boolean(overlay && KIND_KEYS[overlay.kind])
}

export function pickMarkFormat(overlay: TrainingStepOverlay | null | undefined): MarkFormat | null {
  if (!overlay) return null
  const keys = KIND_KEYS[overlay.kind]
  if (!keys) return null
  const style: MarkFormat['style'] = {}
  for (const key of keys) {
    if (overlay[key] !== undefined) Object.assign(style, { [key]: overlay[key] })
  }
  return { kind: overlay.kind, style }
}

/** Applies a copied format; returns false when the object takes no formatting. */
export function applyMarkFormat(target: TrainingStepOverlay, format: MarkFormat): boolean {
  const own = KIND_KEYS[target.kind]
  if (!own) return false
  const keys = target.kind === format.kind ? own : SHARED_KEYS.filter((key) => own.includes(key))
  for (const key of keys) {
    const value = format.style[key]
    if (value === undefined) Reflect.deleteProperty(target, key)
    else Object.assign(target, { [key]: value })
  }
  return keys.length > 0
}
