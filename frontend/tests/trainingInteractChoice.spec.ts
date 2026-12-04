import { describe, expect, it } from 'vitest'

import { placeTrainingDiagram } from '@/composables/training/trainingBuilderSteps'
import { applyInteractDiagramChoice } from '@/composables/training/trainingInteractChoice'
import { diagramRendersInLayoutCanvas } from '@/config/trainingDiagramFrame'
import type { TrainingCourseStep } from '@/types/training'

function blankStep(): TrainingCourseStep {
  return {
    position: 1,
    type: 'page',
    page_key: null,
    layout: 'title-slide',
    diagram_type: null,
    overlays: [],
  }
}

describe('applyInteractDiagramChoice', () => {
  it('puts the chosen diagram on a title slide', () => {
    const step = blankStep()
    applyInteractDiagramChoice(step, 'bubble_map')
    expect(step.interact_diagram).toBe('bubble_map')
    expect(step.page_key).toBe('canvas')
    expect(step.type).toBe('canvas')
    expect(step.diagram_type).toBe('bubble_map')
    expect(step.layout).toBe('title')
    expect(step.diagram_box).not.toBeNull()
  })

  it('keeps a layout that already shows the diagram', () => {
    const step = blankStep()
    step.layout = 'side'
    applyInteractDiagramChoice(step, 'tree_map')
    expect(step.diagram_type).toBe('tree_map')
    expect(step.layout).toBe('side')
  })

  it('replaces a bubble picture with the tree map canvas', () => {
    const step = blankStep()
    step.layout = 'title'
    step.diagram_type = 'bubble_map'
    step.diagram_spec = { topic: '主题', attributes: ['属性1'] }
    step.diagram_box = { x: 50, y: 70, w: 30, h: 30 }
    placeTrainingDiagram(step, 'tree_map')
    expect(step.diagram_type).toBe('tree_map')
    expect(step.diagram_spec).toBeNull()
    expect(step.diagram_box?.w).toBeGreaterThan(80)
    for (const type of [
      'circle_map',
      'bubble_map',
      'double_bubble_map',
      'tree_map',
      'brace_map',
      'flow_map',
      'multi_flow_map',
      'bridge_map',
      'mindmap',
      'mind_map',
    ]) {
      expect(diagramRendersInLayoutCanvas(type)).toBe(true)
    }
    expect(diagramRendersInLayoutCanvas('concept_map')).toBe(false)
  })

  it('clears the exercise and leaves the slide diagram', () => {
    const step = blankStep()
    applyInteractDiagramChoice(step, 'bubble_map')
    applyInteractDiagramChoice(step, '')
    expect(step.interact_diagram).toBeNull()
    expect(step.diagram_type).toBe('bubble_map')
    expect(step.page_key).toBe('canvas')
  })
})
