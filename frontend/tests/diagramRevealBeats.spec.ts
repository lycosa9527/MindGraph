import { describe, expect, it } from 'vitest'

import { revealBeats } from '@/config/diagramRevealBeats'
import { diagramRevealOptions, readDiagramReveal } from '@/config/trainingDiagramReveal'
import type { DiagramNode } from '@/types'
import type { TrainingCourseStep } from '@/types/training'

function node(id: string, type: string, data?: Record<string, unknown>): DiagramNode {
  return { id, type, text: id, data } as DiagramNode
}

describe('reveal beats', () => {
  it('keeps a brace part together with its details, or names the parts first', () => {
    const nodes = [
      node('brace-whole', 'topic'),
      node('part-b', 'brace', { groupIndex: 1 }),
      node('part-a', 'brace', { groupIndex: 0 }),
    ]
    const links = [
      { source: 'brace-whole', target: 'part-b' },
      { source: 'brace-whole', target: 'part-a' },
      { source: 'part-a', target: 'detail' },
    ]
    nodes.push(node('detail', 'brace'))
    expect(revealBeats('brace-groups', nodes, links)).toEqual([
      ['brace-whole'],
      ['part-a', 'detail'],
      ['part-b'],
    ])
    expect(revealBeats('brace-parts', nodes, links)).toEqual([
      ['brace-whole'],
      ['part-a'],
      ['part-b'],
      ['detail'],
    ])
  })

  it('walks a flow in step order, with substeps after their step', () => {
    const nodes = [
      node('flow-topic', 'topic'),
      node('second', 'flow', { stepIndex: 1 }),
      node('first', 'flow', { stepIndex: 0 }),
      node('note', 'flowSubstep', { stepIndex: 0, substepIndex: 0, parentStepId: 'first' }),
    ]
    expect(revealBeats('flow-steps', nodes, [])).toEqual([
      ['flow-topic'],
      ['first', 'note'],
      ['second'],
    ])
    expect(revealBeats('flow-detail', nodes, [])?.[3]).toEqual(['note'])
  })

  it('names the event, then every cause, then every effect', () => {
    const nodes = [
      node('event', 'topic'),
      node('effect-b', 'flow', { multiFlowRole: 'effect', groupIndex: 1 }),
      node('cause', 'flow', { multiFlowRole: 'cause', groupIndex: 0 }),
      node('effect-a', 'flow', { multiFlowRole: 'effect', groupIndex: 0 }),
    ]
    expect(revealBeats('multi-stages', nodes, [])).toEqual([
      ['event'],
      ['cause'],
      ['effect-a'],
      ['effect-b'],
    ])
  })

  it('shows each bridge analogy as a pair, or left then right', () => {
    const nodes = [
      node('dimension-label', 'label'),
      node('as-right', 'bridge', { pairIndex: 0, position: 'right' }),
      node('as-left', 'bridge', { pairIndex: 0, position: 'left' }),
    ]
    expect(revealBeats('bridge-pairs', nodes, [])).toEqual([
      ['dimension-label'],
      ['as-left', 'as-right'],
    ])
    expect(revealBeats('bridge-sides', nodes, [])).toEqual([
      ['dimension-label'],
      ['as-left'],
      ['as-right'],
    ])
  })

  it('brings a mind-map branch in with its children, right side first', () => {
    const nodes = [
      node('topic', 'topic'),
      node('left', 'branch', { mindMapSide: 'left' }),
      node('right', 'branch', { mindMapSide: 'right' }),
      node('child', 'branch', { mindMapSide: 'right', mindMapDepth: 2 }),
    ]
    const links = [
      { source: 'topic', target: 'left' },
      { source: 'topic', target: 'right' },
      { source: 'right', target: 'child' },
    ]
    expect(revealBeats('mind-branches', nodes, links)).toEqual([
      ['topic'],
      ['right', 'child'],
      ['left'],
    ])
    expect(revealBeats('mind-levels', nodes, links)).toEqual([
      ['topic'],
      ['right'],
      ['left'],
      ['child'],
    ])
  })

  it('follows concept relationships out from the topic', () => {
    const nodes = [node('topic', 'topic'), node('near', 'branch'), node('far', 'branch')]
    const links = [
      { source: 'topic', target: 'near' },
      { source: 'near', target: 'far' },
    ]
    expect(revealBeats('concept-out', nodes, links)).toEqual([['topic'], ['near'], ['far']])
  })
})

describe('diagram reveal options', () => {
  it('offers clockwise only where the nodes sit in a ring', () => {
    expect(diagramRevealOptions('bubble_map').map((row) => row.value)).toEqual([
      '',
      'clockwise',
      'highlight',
    ])
    expect(diagramRevealOptions('circle_map')[1]?.value).toBe('clockwise')
    expect(diagramRevealOptions('flow_map').map((row) => row.value)).toEqual([
      '',
      'flow-steps',
      'flow-detail',
      'highlight',
    ])
    expect(diagramRevealOptions('concept_map').map((row) => row.value)).toContain('concept-out')
    const step = { diagram_type: 'mindmap', glasses_reveal: 'clockwise' } as TrainingCourseStep
    expect(readDiagramReveal(step).mode).toBe('')
  })
})
