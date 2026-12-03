/**
 * Find and replace across a course: text boxes, shapes, table cells, speaker notes and
 * the glasses voiceover line. Diagram node text is edited in the diagram itself.
 */
import { tableMatrix, writeTableCell } from '@/config/trainingInsert'
import type { TrainingCourseStep } from '@/types/training'

export type FindField = 'text' | 'table' | 'notes' | 'glasses'

export interface FindSpot {
  step: number
  field: FindField
  overlay?: number
  row?: number
  col?: number
}

export interface FindHit extends FindSpot {
  start: number
  before: string
  match: string
  after: string
}

const CONTEXT = 24
const WORDED = new Set(['text', 'shape'])

function spotsOf(step: TrainingCourseStep, index: number): FindSpot[] {
  const spots: FindSpot[] = []
  step.overlays?.forEach((overlay, overlayIndex) => {
    if (WORDED.has(overlay.kind) && overlay.text) {
      spots.push({ step: index, field: 'text', overlay: overlayIndex })
    } else if (overlay.kind === 'table' && overlay.text) {
      tableMatrix(overlay.text).forEach((line, row) => {
        line.forEach((_cell, col) => {
          spots.push({ step: index, field: 'table', overlay: overlayIndex, row, col })
        })
      })
    }
  })
  if (step.notes) spots.push({ step: index, field: 'notes' })
  if (step.glasses_line) spots.push({ step: index, field: 'glasses' })
  return spots
}

function readSpot(steps: TrainingCourseStep[], spot: FindSpot): string {
  const step = steps[spot.step]
  if (!step) return ''
  if (spot.field === 'notes') return step.notes || ''
  if (spot.field === 'glasses') return step.glasses_line || ''
  const overlay = step.overlays?.[spot.overlay ?? -1]
  if (!overlay) return ''
  if (spot.field === 'text') return overlay.text || ''
  return tableMatrix(overlay.text)[spot.row ?? -1]?.[spot.col ?? -1] ?? ''
}

function writeSpot(steps: TrainingCourseStep[], spot: FindSpot, value: string): void {
  const step = steps[spot.step]
  if (!step) return
  if (spot.field === 'notes') {
    step.notes = value
    return
  }
  if (spot.field === 'glasses') {
    step.glasses_line = value
    return
  }
  const overlay = step.overlays?.[spot.overlay ?? -1]
  if (!overlay) return
  overlay.text =
    spot.field === 'text'
      ? value
      : writeTableCell(overlay.text, spot.row ?? 0, spot.col ?? 0, value)
}

function escapeRegExp(value: string): string {
  return value.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')
}

function pattern(query: string, matchCase: boolean): RegExp {
  return new RegExp(escapeRegExp(query), matchCase ? 'g' : 'gi')
}

export function findInCourse(
  steps: TrainingCourseStep[],
  query: string,
  matchCase = false
): FindHit[] {
  if (!query) return []
  const hits: FindHit[] = []
  steps.forEach((step, index) => {
    for (const spot of spotsOf(step, index)) {
      const text = readSpot(steps, spot)
      for (const found of text.matchAll(pattern(query, matchCase))) {
        const start = found.index ?? 0
        const end = start + found[0].length
        hits.push({
          ...spot,
          start,
          before: text.slice(Math.max(0, start - CONTEXT), start),
          match: found[0],
          after: text.slice(end, end + CONTEXT),
        })
      }
    }
  })
  return hits
}

function sameText(a: string, b: string, matchCase: boolean): boolean {
  return matchCase ? a === b : a.toLowerCase() === b.toLowerCase()
}

/** Replaces one hit, if the text there still matches the query. */
export function replaceHit(
  steps: TrainingCourseStep[],
  hit: FindHit,
  query: string,
  replacement: string,
  matchCase = false
): boolean {
  const text = readSpot(steps, hit)
  const found = text.slice(hit.start, hit.start + query.length)
  if (!query || !sameText(found, query, matchCase)) return false
  writeSpot(
    steps,
    hit,
    text.slice(0, hit.start) + replacement + text.slice(hit.start + query.length)
  )
  return true
}

export function replaceAllInCourse(
  steps: TrainingCourseStep[],
  query: string,
  replacement: string,
  matchCase = false
): number {
  if (!query) return 0
  let count = 0
  steps.forEach((step, index) => {
    for (const spot of spotsOf(step, index)) {
      const text = readSpot(steps, spot)
      const next = text.replace(pattern(query, matchCase), () => {
        count += 1
        return replacement
      })
      if (next !== text) writeSpot(steps, spot, next)
    }
  })
  return count
}
