import { createPinia, setActivePinia } from 'pinia'

import { beforeEach, describe, expect, it, vi } from 'vitest'

import { builderDiagramSpecEpoch } from '@/composables/training/builderDiagramBridge'
import { blankPageStep } from '@/composables/training/trainingBuilderSteps'
import { writeStepDiagramSpec } from '@/composables/training/trainingCanvasSpec'
import { stepOffersFullCanvas, stepUsesFullCanvas } from '@/composables/training/trainingFullCanvas'
import { placeLibraryDiagram } from '@/composables/training/trainingLibraryInsert'
import { asDiagramSession, createDiagramSession } from '@/stores/diagram'

function stubMatchMedia(): void {
  vi.stubGlobal(
    'matchMedia',
    vi.fn(() => ({
      matches: false,
      media: '',
      addEventListener: vi.fn(),
      removeEventListener: vi.fn(),
      addListener: vi.fn(),
      removeListener: vi.fn(),
      dispatchEvent: vi.fn(),
    }))
  )
}

describe('stepUsesFullCanvas', () => {
  it('turns on only for a canvas or diagram slide that asked for the live canvas', () => {
    const step = blankPageStep(0)
    expect(stepOffersFullCanvas(step)).toBe(false)
    expect(stepUsesFullCanvas(step)).toBe(false)
    step.diagram_type = 'bubble_map'
    expect(stepOffersFullCanvas(step)).toBe(true)
    step.full_canvas = true
    expect(stepUsesFullCanvas(step)).toBe(true)
    step.diagram_type = null
    step.page_key = 'mindgraph'
    step.type = 'page'
    expect(stepUsesFullCanvas(step)).toBe(false)
    step.page_key = 'canvas'
    step.type = 'canvas'
    expect(stepOffersFullCanvas(step)).toBe(true)
    expect(stepUsesFullCanvas(step)).toBe(true)
  })
})

describe('placeLibraryDiagram', () => {
  beforeEach(() => {
    stubMatchMedia()
    setActivePinia(createPinia())
  })

  it('opens the canvas and stores the saved diagram', async () => {
    const step = blankPageStep(0)
    const before = builderDiagramSpecEpoch.value
    const placed = await placeLibraryDiagram(step, 'bubble_map', {
      type: 'bubble_map',
      topic: '猫',
      llm_results: { results: { a: 1 } },
    })
    expect(placed).toBe(true)
    expect(step.page_key).toBe('canvas')
    expect(step.type).toBe('canvas')
    expect(step.diagram_type).toBe('bubble_map')
    expect(step.diagram_spec?.topic).toBe('猫')
    expect(step.diagram_spec).not.toHaveProperty('llm_results')
    expect(builderDiagramSpecEpoch.value).toBe(before + 1)
  })

  it('trusts the spec type and gives a title slide a diagram area', async () => {
    const step = blankPageStep(0)
    step.layout = 'title-slide'
    const placed = await placeLibraryDiagram(step, 'bubble_map', {
      type: 'circle_map',
      topic: '圆',
    })
    expect(placed).toBe(true)
    expect(step.diagram_type).toBe('circle_map')
    expect(step.layout).toBe('title')
    expect(step.diagram_spec?.topic).toBe('圆')
  })

  it('leaves the slide alone when the type is unknown', async () => {
    const step = blankPageStep(0)
    const before = builderDiagramSpecEpoch.value
    expect(await placeLibraryDiagram(step, 'not_a_map', { topic: 'x' })).toBe(false)
    expect(step.page_key).toBeNull()
    expect(step.diagram_spec).toBeUndefined()
    expect(builderDiagramSpecEpoch.value).toBe(before)
  })

  it('releases the pin so a later flush can record the live canvas', async () => {
    const step = blankPageStep(0)
    const session = asDiagramSession(
      createDiagramSession({
        mode: 'edit',
        vueFlowId: 'test-library-insert',
        emitDiagramEvents: false,
      })
    )
    expect(session.loadDefaultTemplate('circle_map')).toBe(true)
    await placeLibraryDiagram(step, 'bubble_map', { type: 'bubble_map', topic: '库' })
    expect(step.diagram_spec?.topic).toBe('库')
    expect(writeStepDiagramSpec(step, session)).toBe(true)
    expect(step.diagram_spec?.type).toBe('circle_map')
    session.dispose()
  })
})
