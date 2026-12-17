/**
 * A slide vote: two diagrams side by side, and a box that compares left with right.
 */
import { ref } from 'vue'

import { layoutShowsDiagram } from '@/config/trainingSlideLayouts'
import type {
  TrainingBox,
  TrainingCourseStep,
  TrainingVote,
  TrainingVoteSide,
} from '@/types/training'
import { cloneShowcaseDiagramSpec } from '@/utils/showcaseDiagramThumbnail'
import { assignTrainingStepField } from '@/utils/trainingStepPatch'

import { applySlideLayout } from './trainingSlideLayout'

export type VoteSideName = 'left' | 'right'

/** Which diagram the builder is editing. Playback ignores this. */
export const voteEditSide = ref<VoteSideName>('left')

export const VOTE_LEFT_BOX: TrainingBox = { x: 25, y: 40, w: 44, h: 62 }
export const VOTE_RIGHT_BOX: TrainingBox = { x: 75, y: 40, w: 44, h: 62 }
export const VOTE_TALLY_BOX: TrainingBox = { x: 50, y: 88, w: 48, h: 16 }

const VOTE_TYPES = new Set([
  'circle_map',
  'bubble_map',
  'double_bubble_map',
  'tree_map',
  'brace_map',
  'flow_map',
  'multi_flow_map',
  'bridge_map',
  'mindmap',
  'concept_map',
])

interface SpecSession {
  getSpecForSave: () => Record<string, unknown> | null | undefined
}

function voteType(value: unknown): string {
  const text = value === 'mind_map' ? 'mindmap' : value
  return typeof text === 'string' && VOTE_TYPES.has(text) ? text : ''
}

function voteSide(raw: unknown): TrainingVoteSide | null {
  if (!raw || typeof raw !== 'object') return null
  const diagramType = voteType('diagram_type' in raw ? raw.diagram_type : '')
  if (!diagramType) return null
  const spec =
    'diagram_spec' in raw && raw.diagram_spec && typeof raw.diagram_spec === 'object'
      ? (raw.diagram_spec as Record<string, unknown>)
      : null
  return { diagram_type: diagramType, diagram_spec: spec }
}

export function readVote(step: { vote?: unknown } | null | undefined): TrainingVote | null {
  const raw = step?.vote
  if (!raw || typeof raw !== 'object') return null
  const left = voteSide('left' in raw ? raw.left : null)
  const right = voteSide('right' in raw ? raw.right : null)
  if (!left || !right) return null
  return { left, right }
}

function copySpec(
  spec: Record<string, unknown> | null | undefined
): Record<string, unknown> | null {
  if (!spec || typeof spec !== 'object' || Array.isArray(spec)) return null
  return JSON.parse(JSON.stringify(spec)) as Record<string, unknown>
}

function otherType(leftType: string): string {
  return leftType === 'tree_map' ? 'bubble_map' : 'tree_map'
}

/** Puts two diagrams on this slide, or takes the vote off. */
export function toggleTrainingVote(step: TrainingCourseStep): void {
  if (readVote(step)) {
    assignTrainingStepField(step, 'vote', null)
    return
  }
  const leftType = voteType(step.diagram_type) || 'bubble_map'
  const leftSpec = voteType(step.diagram_type) === leftType ? copySpec(step.diagram_spec) : null
  assignTrainingStepField(step, 'vote', {
    left: { diagram_type: leftType, diagram_spec: leftSpec },
    right: { diagram_type: otherType(leftType), diagram_spec: null },
  })
  voteEditSide.value = 'left'
  if (!layoutShowsDiagram(step.layout)) applySlideLayout(step, 'title')
  step.page_key = 'canvas'
  step.type = 'canvas'
  if (!step.diagram_type) step.diagram_type = leftType
}

/** Changes one side's diagram. The previous picture is dropped. */
export function setVoteSideType(
  step: TrainingCourseStep,
  side: VoteSideName,
  diagramType: string
): void {
  const vote = readVote(step)
  const type = voteType(diagramType)
  if (!vote || !type || vote[side].diagram_type === type) return
  const next: TrainingVote = {
    left: { ...vote.left },
    right: { ...vote.right },
  }
  next[side] = { diagram_type: type, diagram_spec: null }
  assignTrainingStepField(step, 'vote', next)
  voteEditSide.value = side
}

export function readVoteSideSpec(
  step: TrainingCourseStep | null | undefined,
  side: VoteSideName
): Record<string, unknown> | null {
  const spec = readVote(step)?.[side].diagram_spec
  if (!spec || typeof spec !== 'object' || Array.isArray(spec)) return null
  return spec
}

/** Copies the open canvas onto the vote side it is editing. */
export function writeVoteSideSpec(
  step: TrainingCourseStep,
  side: VoteSideName,
  session: SpecSession
): boolean {
  const vote = readVote(step)
  const spec = session.getSpecForSave()
  if (!vote || !spec || typeof spec !== 'object' || Array.isArray(spec)) return false
  const snapshot = cloneShowcaseDiagramSpec(spec)
  const previous = vote[side].diagram_spec
  if (previous && JSON.stringify(previous) === JSON.stringify(snapshot)) return false
  const next: TrainingVote = {
    left: { ...vote.left },
    right: { ...vote.right },
  }
  next[side] = { ...vote[side], diagram_spec: snapshot }
  assignTrainingStepField(step, 'vote', next)
  return true
}
