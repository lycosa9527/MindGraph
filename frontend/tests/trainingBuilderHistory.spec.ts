import { createApp, defineComponent } from 'vue'

import { createPinia, setActivePinia } from 'pinia'

import { afterEach, beforeEach, describe, expect, it } from 'vitest'

import { useTrainingBuilderHistory } from '@/composables/training/useTrainingBuilderHistory'
import { useTrainingBuilderStore } from '@/stores/trainingBuilder'
import type { TrainingCourseStep } from '@/types/training'

type History = ReturnType<typeof useTrainingBuilderHistory>

let unmount: () => void = () => undefined

function mountHistory(): History {
  const pinia = createPinia()
  setActivePinia(pinia)
  let api: History | null = null
  const Harness = defineComponent({
    setup() {
      api = useTrainingBuilderHistory((index) => {
        useTrainingBuilderStore().setSelected(index)
      })
      return () => null
    },
  })
  const host = document.createElement('div')
  const app = createApp(Harness)
  app.use(pinia)
  app.mount(host)
  unmount = () => app.unmount()
  if (!api) throw new Error('history not mounted')
  return api
}

function slide(position: number, text: string): TrainingCourseStep {
  return {
    position,
    type: 'canvas',
    diagram_spec: { nodes: [text] } as unknown as TrainingCourseStep['diagram_spec'],
    overlays: [{ id: `t${position}`, kind: 'text', text, x: 50, y: 50 }],
  }
}

describe('useTrainingBuilderHistory', () => {
  let history: History
  let builder: ReturnType<typeof useTrainingBuilderStore>

  beforeEach(() => {
    history = mountHistory()
    builder = useTrainingBuilderStore()
    builder.setCourseId('course')
    builder.steps = [slide(0, 'one'), slide(1, 'two')]
    builder.thumbs = [null, null]
    builder.thumbKeys = ['', '']
    history.resetHistory()
  })

  afterEach(() => {
    unmount()
  })

  it('undoes and redoes an object edit in place', async () => {
    const first = builder.steps[0]
    const box = first?.overlays?.[0]
    if (!box) throw new Error('missing box')
    box.x = 20
    await history.undo()
    expect(builder.steps[0]).toBe(first)
    expect(builder.steps[0]?.overlays?.[0]?.x).toBe(50)
    expect(history.canRedo.value).toBe(true)
    await history.redo()
    expect(builder.steps[0]?.overlays?.[0]?.x).toBe(20)
  })

  it('brings a deleted slide back with its diagram', async () => {
    builder.removeStepAt(1)
    expect(builder.steps).toHaveLength(1)
    await history.undo()
    expect(builder.steps).toHaveLength(2)
    expect(builder.steps[1]?.diagram_spec).toEqual({ nodes: ['two'] })
    expect(builder.selected).toBe(0)
  })

  it('keeps the live diagram when undoing a slide edit', async () => {
    const first = builder.steps[0]
    if (!first) throw new Error('missing slide')
    first.notes = 'later'
    first.diagram_spec = { nodes: ['edited'] } as unknown as TrainingCourseStep['diagram_spec']
    await history.undo()
    expect(first.notes).toBeUndefined()
    expect(first.diagram_spec).toEqual({ nodes: ['edited'] })
  })

  it('does not record server ids or thumbnails as edits', async () => {
    const first = builder.steps[0]
    if (!first) throw new Error('missing slide')
    first.id = '0b6c3c39-3d8f-4a65-9a7f-8d7c50b0f1a2'
    first.thumb_url = 'https://example.test/thumb.webp'
    await history.undo()
    expect(history.canUndo.value).toBe(false)
    expect(first.id).toBe('0b6c3c39-3d8f-4a65-9a7f-8d7c50b0f1a2')
  })
})
