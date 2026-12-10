import { describe, expect, it } from 'vitest'

import {
  followerClassSlide,
  trainingStepLocation,
} from '@/composables/training/applyTrainingSnapshot'
import { readVote, setVoteSideType, toggleTrainingVote } from '@/composables/training/trainingVote'
import { applyTrainingVoteEvent, voteLive } from '@/composables/training/trainingVoteLive'
import type { TrainingCourseStep, TrainingSnapshot } from '@/types/training'

function blankStep(): TrainingCourseStep {
  return {
    position: 3,
    type: 'page',
    page_key: null,
    layout: 'title-slide',
    diagram_type: null,
    overlays: [],
  }
}

function snapshot(step: TrainingCourseStep): TrainingSnapshot {
  return {
    state: 'live',
    session_id: 'sess-1',
    org_id: 10,
    seq: 4,
    diagram_type: step.diagram_type || null,
    topic_options: [],
    instructor_id: 1,
    instructor_name: 'Ada',
    course_id: 'c1',
    step_index: step.position,
    step,
    pull_users: true,
  }
}

describe('training vote', () => {
  it('places two diagrams and keeps a picture that is already on the slide', () => {
    const step = blankStep()
    step.diagram_type = 'bubble_map'
    step.diagram_spec = { topic: '比较' }
    toggleTrainingVote(step)
    const vote = readVote(step)
    expect(vote?.left.diagram_type).toBe('bubble_map')
    expect(vote?.left.diagram_spec).toEqual({ topic: '比较' })
    expect(vote?.right.diagram_type).toBe('tree_map')
    expect(step.page_key).toBe('canvas')
    expect(step.type).toBe('canvas')
    expect(step.layout).toBe('title')
    setVoteSideType(step, 'right', 'flow_map')
    expect(readVote(step)?.right).toEqual({ diagram_type: 'flow_map', diagram_spec: null })
    toggleTrainingVote(step)
    expect(readVote(step)).toBeNull()
  })

  it('shows the vote on the teacher stage and does not open one canvas', () => {
    const step = blankStep()
    toggleTrainingVote(step)
    const live = snapshot(step)
    expect(followerClassSlide(live, 1, {})?.vote?.left.diagram_type).toBe('bubble_map')
    expect(followerClassSlide(live, 2, {})?.position).toBe(3)
    expect(trainingStepLocation('/canvas', live)).toBeNull()
  })

  it('applies a live count pushed to the class', () => {
    applyTrainingVoteEvent('{"step_index":3,"left":4,"right":1}')
    expect(voteLive.value).toEqual({ stepIndex: 3, left: 4, right: 1 })
    applyTrainingVoteEvent('not-json')
    expect(voteLive.value).toEqual({ stepIndex: 3, left: 4, right: 1 })
  })
})
