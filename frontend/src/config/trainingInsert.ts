import { markRotateVar } from '@/config/trainingMarkRotate'
import { textBubbleHeight, textBubbleWidth } from '@/config/trainingTextBubbles'
import type { TrainingInsertField, TrainingInsertForm, TrainingStepOverlay } from '@/types/training'
import { BEIJING_TIME_ZONE } from '@/utils/beijingClock'

export const INSERT_SHAPE_FORMS = [
  'rect',
  'round',
  'ellipse',
  'diamond',
  'triangle',
  'hexagon',
  'star',
  'arrow',
  'callout',
  'line',
] as const

export type InsertShapeForm = (typeof INSERT_SHAPE_FORMS)[number]

const SHAPE_LABEL: Record<InsertShapeForm, string> = {
  rect: 'training.builder.insertShapeRect',
  round: 'training.builder.insertShapeRound',
  ellipse: 'training.builder.insertShapeEllipse',
  diamond: 'training.builder.insertShapeDiamond',
  triangle: 'training.builder.insertShapeTriangle',
  hexagon: 'training.builder.insertShapeHexagon',
  star: 'training.builder.insertShapeStar',
  arrow: 'training.builder.insertShapeArrow',
  callout: 'training.builder.insertShapeCallout',
  line: 'training.builder.insertShapeLine',
}

export function insertShapeLabelKey(form: InsertShapeForm): string {
  return SHAPE_LABEL[form]
}

export function insertShapeForm(form: TrainingInsertForm | null | undefined): InsertShapeForm {
  return INSERT_SHAPE_FORMS.find((row) => row === form) ?? 'rect'
}

export const TABLE_MAX_ROWS = 12
export const TABLE_MAX_COLS = 10

export function blankTable(rows: number, cols: number): string[][] {
  const height = Math.min(TABLE_MAX_ROWS, Math.max(1, Math.round(rows)))
  const width = Math.min(TABLE_MAX_COLS, Math.max(1, Math.round(cols)))
  return Array.from({ length: height }, () => Array.from({ length: width }, () => ''))
}

export function tableMatrix(text: string | null | undefined): string[][] {
  if (!text) return blankTable(3, 3)
  try {
    const parsed = JSON.parse(text) as unknown
    if (!Array.isArray(parsed)) return blankTable(3, 3)
    const rows = parsed
      .filter((row): row is unknown[] => Array.isArray(row))
      .map((row) => row.map((cell) => (cell == null ? '' : String(cell))))
    if (!rows.length || !rows[0]?.length) return blankTable(3, 3)
    const width = Math.min(TABLE_MAX_COLS, Math.max(...rows.map((row) => row.length)))
    return rows.slice(0, TABLE_MAX_ROWS).map((row) => {
      const next = row.slice(0, TABLE_MAX_COLS)
      while (next.length < width) next.push('')
      return next
    })
  } catch {
    return blankTable(3, 3)
  }
}

export function tableSize(rows: number, cols: number): { w: number; h: number; text: string } {
  const matrix = blankTable(rows, cols)
  return {
    w: Math.min(72, 8 + matrix[0].length * 10),
    h: Math.min(56, 6 + matrix.length * 6),
    text: JSON.stringify(matrix),
  }
}

export function writeTableCell(
  text: string | null | undefined,
  row: number,
  col: number,
  value: string
): string {
  const matrix = tableMatrix(text)
  const line = matrix[row]
  if (!line || col < 0 || col >= line.length) return JSON.stringify(matrix)
  line[col] = value
  return JSON.stringify(matrix)
}

/** Adds an empty row before `at`; null when the table is full. */
export function tableInsertRow(text: string | null | undefined, at: number): string | null {
  const matrix = tableMatrix(text)
  if (matrix.length >= TABLE_MAX_ROWS) return null
  const index = Math.min(matrix.length, Math.max(0, Math.round(at)))
  matrix.splice(
    index,
    0,
    Array.from({ length: matrix[0]?.length ?? 1 }, () => '')
  )
  return JSON.stringify(matrix)
}

/** Adds an empty column before `at`; null when the table is full. */
export function tableInsertCol(text: string | null | undefined, at: number): string | null {
  const matrix = tableMatrix(text)
  const width = matrix[0]?.length ?? 0
  if (width >= TABLE_MAX_COLS) return null
  const index = Math.min(width, Math.max(0, Math.round(at)))
  for (const row of matrix) row.splice(index, 0, '')
  return JSON.stringify(matrix)
}

/** Drops one row; null when it is the last one. */
export function tableDeleteRow(text: string | null | undefined, at: number): string | null {
  const matrix = tableMatrix(text)
  if (matrix.length <= 1 || at < 0 || at >= matrix.length) return null
  matrix.splice(at, 1)
  return JSON.stringify(matrix)
}

/** Drops one column; null when it is the last one. */
export function tableDeleteCol(text: string | null | undefined, at: number): string | null {
  const matrix = tableMatrix(text)
  const width = matrix[0]?.length ?? 0
  if (width <= 1 || at < 0 || at >= width) return null
  for (const row of matrix) row.splice(at, 1)
  return JSON.stringify(matrix)
}

/** Per-cell backgrounds, sized to the table; '' is a clear cell. */
export function tableShade(overlay: TrainingStepOverlay): string[][] {
  const matrix = tableMatrix(overlay.text)
  const raw = Array.isArray(overlay.shade) ? overlay.shade : []
  return matrix.map((line, row) =>
    line.map((_cell, col) => {
      const value = raw[row]?.[col]
      return typeof value === 'string' ? value : ''
    })
  )
}

/** Keeps cell shading in step with an inserted or deleted row / column. */
export function spliceTableShade(
  shade: string[][],
  axis: 'row' | 'col',
  at: number,
  remove: boolean
): string[][] {
  const next = shade.map((line) => [...line])
  if (axis === 'row') {
    if (remove) next.splice(at, 1)
    else
      next.splice(
        at,
        0,
        Array.from({ length: next[0]?.length ?? 1 }, () => '')
      )
    return next
  }
  for (const line of next) {
    if (remove) line.splice(at, 1)
    else line.splice(at, 0, '')
  }
  return next
}

/** Shades one cell; undefined once no cell is shaded. */
export function shadeTableCell(
  overlay: TrainingStepOverlay,
  row: number,
  col: number,
  color: string
): string[][] | undefined {
  const shade = tableShade(overlay)
  const line = shade[row]
  if (!line || col < 0 || col >= line.length) return overlay.shade
  line[col] = color
  return shade.some((cells) => cells.some(Boolean)) ? shade : undefined
}

export function insertFieldLabel(
  field: TrainingInsertField,
  slideNumber: number,
  now: Date,
  locale: string
): string {
  if (field === 'slide') return String(Math.max(1, Math.round(slideNumber) || 1))
  if (field === 'time') {
    return new Intl.DateTimeFormat(locale, {
      hour: '2-digit',
      minute: '2-digit',
      hourCycle: 'h23',
      timeZone: BEIJING_TIME_ZONE,
    }).format(now)
  }
  return new Intl.DateTimeFormat(locale, {
    year: 'numeric',
    month: 'short',
    day: 'numeric',
    timeZone: BEIJING_TIME_ZONE,
  }).format(now)
}

const SHAPE_CORNER_DEFAULT = 16
const SHAPE_CORNER_MAX = 42
const EMOJI_SIZE_MIN = 16
const EMOJI_SIZE_MAX = 96

export function shapeCornerRadius(overlay: TrainingStepOverlay): number {
  const value = overlay.r
  if (typeof value !== 'number' || !Number.isFinite(value)) return SHAPE_CORNER_DEFAULT
  return Math.min(SHAPE_CORNER_MAX, Math.max(0, Math.round(value)))
}

export function resizeShapeCorner(overlay: TrainingStepOverlay, pointerX: number): void {
  const width = textBubbleWidth(overlay)
  const left = (overlay.x ?? 50) - width / 2
  const along = ((pointerX - left) / width) * 100
  overlay.r = Math.min(SHAPE_CORNER_MAX, Math.max(0, Math.round(along)))
}

export function resizeEmoji(
  overlay: TrainingStepOverlay,
  pointerX: number,
  pointerY: number
): void {
  const dx = pointerX - (overlay.x ?? 50)
  const dy = pointerY - (overlay.y ?? 50)
  overlay.size = Math.min(
    EMOJI_SIZE_MAX,
    Math.max(EMOJI_SIZE_MIN, Math.round(Math.hypot(dx, dy) * 2))
  )
}

export function emojiFontSize(overlay: TrainingStepOverlay): string | undefined {
  const size = overlay.size
  if (typeof size !== 'number' || !Number.isFinite(size)) return undefined
  return `${Math.min(EMOJI_SIZE_MAX, Math.max(EMOJI_SIZE_MIN, Math.round(size)))}px`
}

export function insertShapeBox(overlay: TrainingStepOverlay): Record<string, string> {
  return {
    left: `${overlay.x ?? 50}%`,
    top: `${overlay.y ?? 46}%`,
    width: `${textBubbleWidth(overlay)}%`,
    height: `${textBubbleHeight(overlay)}%`,
    ...markRotateVar(overlay),
  }
}
