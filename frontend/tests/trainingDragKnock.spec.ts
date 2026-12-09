import { reactive } from 'vue'

import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import {
  TRAINING_DRAG_MARK_BAD_MS,
  TRAINING_DRAG_MARK_OK_MS,
  bindTrainingDragSurface,
  clearTrainingDragMarks,
  closeTrainingDragHint,
  dragExerciseComplete,
  dragExerciseHolding,
  noteTrainingDragWrongDrop,
  trainingDragBlankIds,
  trainingDragDropActive,
  trainingDragDropOnNode,
  trainingDragFilledIds,
  trainingDragHint,
  trainingDragMarks,
} from '@/composables/training/trainingDragKnock'
import { hostActivityReady } from '@/composables/training/trainingHostAdvance'
import { readInteract, writeInteract } from '@/composables/training/trainingInteract'
import { ensureDragPracticeAnim } from '@/config/trainingElementAnims'
import type { TrainingCourseStep, TrainingInteractBlank } from '@/types/training'

function resetDragSurface(): void {
  trainingDragDropActive.value = false
  bindTrainingDragSurface(null)
  closeTrainingDragHint()
  clearTrainingDragMarks()
}

function dragStep(blanks: TrainingInteractBlank[], saved = true): TrainingCourseStep {
  return {
    position: 0,
    type: 'canvas',
    page_key: 'canvas',
    interact: {
      mode: 'drag',
      blanks,
      sequence_saved: saved,
    },
  }
}

describe('trainingDragKnock', () => {
  beforeEach(() => {
    vi.useFakeTimers()
    resetDragSurface()
  })

  afterEach(() => {
    resetDragSurface()
    vi.useRealTimers()
  })

  it('grades a drop only while the word bank is open', () => {
    bindTrainingDragSurface(dragStep([{ node_id: 'a', answer: '主题A' }]))
    expect(trainingDragDropOnNode('a', '主题A')).toBe(false)
    trainingDragDropActive.value = true
    expect(trainingDragDropOnNode('a', '主题A')).toBe(true)
    expect(trainingDragMarks.value.a).toBe(true)
    expect(trainingDragFilledIds.value).toEqual(['a'])
    expect(trainingDragDropOnNode('a', '别的')).toBe(false)
    expect(trainingDragMarks.value.a).toBe(true)
    expect(trainingDragDropOnNode('missing', '主题A')).toBe(false)
  })

  it('keeps a correct word and fades the check, then the cross', () => {
    bindTrainingDragSurface(
      dragStep([
        { node_id: 'a', answer: '主题A' },
        { node_id: 'b', answer: '主题B' },
      ])
    )
    trainingDragDropActive.value = true
    expect(trainingDragDropOnNode('a', '主题A')).toBe(true)
    expect(trainingDragDropOnNode('b', '别的')).toBe(false)
    vi.advanceTimersByTime(TRAINING_DRAG_MARK_BAD_MS - 1)
    expect(trainingDragMarks.value.b).toBe(false)
    vi.advanceTimersByTime(1)
    expect(trainingDragMarks.value.b).toBeUndefined()
    expect(trainingDragFilledIds.value).toEqual(['a'])
    expect(trainingDragMarks.value.a).toBe(true)
    vi.advanceTimersByTime(TRAINING_DRAG_MARK_OK_MS - TRAINING_DRAG_MARK_BAD_MS)
    expect(trainingDragMarks.value.a).toBeUndefined()
    expect(trainingDragFilledIds.value).toEqual(['a'])
  })

  it('opens the node hint after a wrong drop', () => {
    bindTrainingDragSurface(dragStep([{ node_id: 'a', answer: '主题A', hint: '想想主题' }]))
    trainingDragDropActive.value = true
    expect(trainingDragDropOnNode('a', '别的')).toBe(false)
    noteTrainingDragWrongDrop('a')
    expect(trainingDragHint.value).toEqual({ nodeId: 'a', text: '想想主题' })
  })

  it('follows the blanks drag practice writes onto the bound slide', () => {
    const row = reactive(dragStep([], false))
    bindTrainingDragSurface(row)
    expect(trainingDragBlankIds.value).toEqual([])
    const current = readInteract(row)
    if (!current) throw new Error('drag interact missing')
    writeInteract(row, { ...current, blanks: [{ node_id: 'n1', answer: '子项1.1' }] })
    expect(trainingDragBlankIds.value).toEqual(['n1'])
    writeInteract(row, {
      ...current,
      blanks: [
        { node_id: 'n1', answer: '子项1.1' },
        { node_id: 'n2', answer: '分支4' },
      ],
    })
    expect(trainingDragBlankIds.value).toEqual(['n1', 'n2'])
  })

  it('moves the class on once the drag exercise or every student diagram is in', () => {
    const step = dragStep([
      { node_id: 'a', answer: '冰' },
      { node_id: 'b', answer: '水' },
    ])
    ensureDragPracticeAnim(step)
    trainingDragDropActive.value = true
    expect(hostActivityReady(step, [], [])).toBe('')
    trainingDragFilledIds.value = ['a', 'b']
    expect(hostActivityReady(step, [], [])).toBe('drag')
    const diagram = dragStep([])
    diagram.interact = undefined
    diagram.interact_diagram = 'tree_map'
    expect(hostActivityReady(diagram, [{ user_id: 2 }], [2, 3])).toBe('')
    expect(hostActivityReady(diagram, [{ user_id: 2 }, { user_id: 3 }], [2, 3])).toBe('diagram')
    diagram.anim_advance = 'click'
    expect(hostActivityReady(diagram, [{ user_id: 2 }, { user_id: 3 }], [2, 3])).toBe('')
  })

  it('holds the slide until the drag exercise on the animation list is finished', () => {
    const step = dragStep([
      { node_id: 'a', answer: '冰' },
      { node_id: 'b', answer: '水' },
    ])
    trainingDragDropActive.value = true
    expect(dragExerciseHolding(step)).toBe(false)
    ensureDragPracticeAnim(step)
    expect(dragExerciseHolding(step)).toBe(true)
    trainingDragFilledIds.value = ['a']
    expect(dragExerciseHolding(step)).toBe(true)
    trainingDragFilledIds.value = ['a', 'b']
    expect(dragExerciseHolding(step)).toBe(false)
    expect(dragExerciseComplete(step)).toBe(true)
  })

  it('clears drop marks', () => {
    trainingDragMarks.value = { a: true }
    clearTrainingDragMarks()
    expect(trainingDragMarks.value).toEqual({})
  })
})
