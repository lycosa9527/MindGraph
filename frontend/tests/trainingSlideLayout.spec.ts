import { describe, expect, it } from 'vitest'

import { applySlideLayout } from '@/composables/training/trainingSlideLayout'
import {
  TRAINING_FULL_BOX,
  TRAINING_SLIDE_LAYOUTS,
  clampDiagramBox,
  diagramBox,
  layoutShowsDiagram,
} from '@/config/trainingSlideLayouts'
import { keepTextBubbleOnPage } from '@/config/trainingTextBubbles'
import type { TrainingCourseStep } from '@/types/training'

function canvasStep(): TrainingCourseStep {
  return {
    position: 0,
    type: 'canvas',
    page_key: 'canvas',
    overlays: [{ id: 'note', kind: 'text', text: 'keep me', x: 70, y: 70 }],
  }
}

describe('applySlideLayout', () => {
  it('lists the title slide first, with no diagram', () => {
    expect(TRAINING_SLIDE_LAYOUTS[0]?.id).toBe('title-slide')
    expect(layoutShowsDiagram('title-slide')).toBe(false)
    expect(layoutShowsDiagram(null)).toBe(true)
  })

  it('places a centered title and subtitle and hides the diagram', () => {
    const step = canvasStep()
    applySlideLayout(step, 'title-slide')
    expect(step.layout).toBe('title-slide')
    expect(step.diagram_box).toBeNull()
    expect(step.overlays?.find((row) => row.slot === 'title')).toMatchObject({
      align: 'center',
      bold: true,
    })
    expect(step.overlays?.some((row) => row.slot === 'subtitle')).toBe(true)
  })

  it('adds an empty title box and shrinks the diagram region', () => {
    const step = canvasStep()
    applySlideLayout(step, 'title')
    expect(step.layout).toBe('title')
    const title = step.overlays?.find((row) => row.slot === 'title')
    expect(title).toMatchObject({ kind: 'text', form: 'box', text: '', bold: true })
    expect(title?.id).toBeTruthy()
    expect(step.overlays?.find((row) => row.id === 'note')?.text).toBe('keep me')
    const box = diagramBox(step)
    expect(box.y - box.h / 2).toBeGreaterThanOrEqual(18)
    expect(box.w).toBeLessThan(100)
  })

  it('moves a written title into the next layout and drops empty slots', () => {
    const step = canvasStep()
    applySlideLayout(step, 'title-sub')
    const title = step.overlays?.find((row) => row.slot === 'title')
    if (!title) throw new Error('missing title')
    title.text = 'Plants'
    applySlideLayout(step, 'caption')
    expect(step.overlays?.filter((row) => row.slot === 'title')).toHaveLength(1)
    expect(step.overlays?.find((row) => row.slot === 'title')?.text).toBe('Plants')
    expect(step.overlays?.some((row) => row.slot === 'subtitle')).toBe(false)
    expect(step.overlays?.some((row) => row.slot === 'caption')).toBe(true)
  })

  it('keeps written slot text as a plain box when going back to diagram only', () => {
    const step = canvasStep()
    applySlideLayout(step, 'title')
    const title = step.overlays?.find((row) => row.slot === 'title')
    if (!title) throw new Error('missing title')
    title.text = 'Plants'
    applySlideLayout(step, 'diagram')
    expect(step.layout).toBeNull()
    expect(step.diagram_box).toBeNull()
    expect(diagramBox(step)).toEqual(TRAINING_FULL_BOX)
    const kept = step.overlays?.find((row) => row.text === 'Plants')
    expect(kept).toBeTruthy()
    expect(kept?.slot).toBeUndefined()
  })
})

describe('diagram box', () => {
  it('leaves the side column free for the notes box', () => {
    const step = canvasStep()
    applySlideLayout(step, 'side')
    const box = diagramBox(step)
    const body = step.overlays?.find((row) => row.slot === 'body')
    expect(box.x + box.w / 2).toBeLessThanOrEqual((body?.x ?? 0) - (body?.w ?? 0) / 2)
  })

  it('keeps a dragged box at the minimum size and on the page', () => {
    expect(clampDiagramBox({ x: 99, y: 2, w: 4, h: 30 })).toEqual({ x: 94, y: 15, w: 12, h: 30 })
  })
})

describe('keepTextBubbleOnPage', () => {
  it('pulls a box back inside the page', () => {
    const overlay = { kind: 'text' as const, x: 98, y: 1, w: 40, h: 10 }
    keepTextBubbleOnPage(overlay)
    expect(overlay.x).toBe(80)
    expect(overlay.y).toBe(5)
  })
})
