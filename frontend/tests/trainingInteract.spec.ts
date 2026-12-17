import { describe, expect, it } from 'vitest'

import { addOverlay } from '@/composables/training/trainingBuilderSteps'
import {
  emptyInteract,
  readInteract,
  shuffledBlanks,
} from '@/composables/training/trainingInteract'
import { alignInteractWithDiagram } from '@/composables/training/trainingInteractAlign'
import { advancePlayCursor, canAdvancePlayCursor } from '@/composables/training/trainingPlayCursor'
import type { TrainingCourseStep, TrainingInteract } from '@/types/training'

function step(patch: Partial<TrainingCourseStep> = {}): TrainingCourseStep {
  return { position: 0, type: 'canvas', page_key: 'canvas', ...patch }
}

function dragStep(patch: Partial<TrainingInteract> = {}): TrainingCourseStep {
  return step({ interact: { ...emptyInteract(), ...patch } })
}

describe('trainingInteract', () => {
  it('reads drag practice and ignores retired modes', () => {
    const row = dragStep({ blanks: [{ node_id: 'a', answer: 'A', hint: '  想想  ' }] })
    expect(readInteract(row)).toEqual({
      mode: 'drag',
      blanks: [{ node_id: 'a', answer: 'A', hint: '想想' }],
      sequence_saved: false,
    })
    const reading = step({ interact: { ...emptyInteract(), mode: 'read' as 'drag' } })
    expect(readInteract(reading)).toBeNull()
  })

  it('shows every object on the slide, whatever node it once belonged to', () => {
    const row = step()
    addOverlay(row, 'text', { text: '标题' })
    addOverlay(row, 'arrow', {})
    expect(row.overlays?.map((overlay) => overlay.kind)).toEqual(['text', 'arrow'])
  })

  it('moves one shown slide per click and skips hidden ones', () => {
    const deck = [step(), step({ hidden: true }), step()]
    expect(canAdvancePlayCursor(deck, 0, 1)).toBe(true)
    expect(advancePlayCursor(deck, 0, 1)).toBe(2)
    expect(advancePlayCursor(deck, 2, -1)).toBe(0)
    expect(canAdvancePlayCursor(deck, 2, 1)).toBe(false)
  })

  it('orders chips by node id so the tray is stable', () => {
    const first = shuffledBlanks([
      { node_id: 'bbbb', answer: 'B' },
      { node_id: 'aaaa', answer: 'A' },
    ])
    const second = shuffledBlanks([
      { node_id: 'aaaa', answer: 'A' },
      { node_id: 'bbbb', answer: 'B' },
    ])
    expect(first.map((row) => row.node_id)).toEqual(second.map((row) => row.node_id))
  })

  it('updates drag answers from live node text and drops deleted blanks', () => {
    const row = dragStep({
      blanks: [
        { node_id: 'keep', answer: '旧词', hint: '提示' },
        { node_id: 'gone', answer: '删除' },
      ],
      sequence_saved: true,
    })
    expect(
      alignInteractWithDiagram(row, [
        { id: 'keep', text: '新词' },
        { id: 'other', text: '其他' },
      ])
    ).toBe(true)
    expect(row.interact?.blanks).toEqual([{ node_id: 'keep', answer: '新词', hint: '提示' }])
    expect(row.interact?.sequence_saved).toBe(true)
  })

  it('drops the play-ready flag when generate replaces every blank node', () => {
    const row = dragStep({ blanks: [{ node_id: 'old', answer: 'A' }], sequence_saved: true })
    expect(alignInteractWithDiagram(row, [{ id: 'new', text: 'A' }])).toBe(true)
    expect(row.interact?.blanks).toEqual([])
    expect(row.interact?.sequence_saved).toBe(false)
  })

  it('leaves a matching diagram alone', () => {
    const row = dragStep({ blanks: [{ node_id: 'a', answer: 'A' }], sequence_saved: true })
    expect(alignInteractWithDiagram(row, [{ id: 'a', text: 'A' }])).toBe(false)
  })
})
