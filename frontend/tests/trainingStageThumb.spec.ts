import { describe, expect, it, vi } from 'vitest'

import {
  dataUrlToPngFile,
  isPersistedTrainingThumb,
} from '@/composables/training/persistTrainingThumb'
import {
  canCommitBuilderThumb,
  isTrainingMediaStep,
  shouldAwakeOnSelect,
  shouldRecaptureThumb,
} from '@/composables/training/trainingBuilderHibernate'
import { blankPageStep, blankSlideStep } from '@/composables/training/trainingBuilderSteps'
import {
  captureTrainingStage,
  raceCapture,
  trainingStageReady,
  trainingStepPageKey,
  trainingStepThumbKey,
} from '@/composables/training/trainingStageThumb'

describe('trainingStageThumb', () => {
  it('changes the thumb key when overlays or page targets change', () => {
    const step = blankPageStep(0)
    const before = trainingStepThumbKey(step)
    const pageBefore = trainingStepPageKey(step)
    step.focus_key = 'auth-register'
    step.overlays = [{ kind: 'text', x: 20, y: 18, text: '注册' }]
    expect(trainingStepThumbKey(step)).not.toBe(before)
    expect(trainingStepPageKey(step)).not.toBe(pageBefore)
    expect(trainingStepThumbKey(null)).toBe('')
  })

  it('changes the thumb key when the diagram on the slide changes', () => {
    const step = blankPageStep(0)
    const before = trainingStepThumbKey(step)
    step.diagram_spec = { type: 'circle_map', nodes: [{ id: 'n1', text: '主题' }] }
    expect(trainingStepThumbKey(step)).not.toBe(before)
  })

  it('changes the thumb key when the slide becomes a full canvas', () => {
    const step = blankPageStep(0)
    const before = trainingStepThumbKey(step)
    step.full_canvas = true
    expect(trainingStepThumbKey(step)).not.toBe(before)
  })

  it('keeps the page key stable when only overlays move', () => {
    const step = blankPageStep(0)
    const pageBefore = trainingStepPageKey(step)
    step.overlays = [{ kind: 'text', x: 20, y: 18, text: '注册' }]
    expect(trainingStepPageKey(step)).toBe(pageBefore)
  })

  it('waits until a canvas has drawn its nodes', () => {
    const pending = document.createElement('div')
    pending.innerHTML = '<div class="canvas-preview"><div class="vue-flow"></div></div>'
    expect(trainingStageReady(pending)).toBe(false)
    const node = document.createElement('div')
    node.className = 'vue-flow__node'
    pending.querySelector('.vue-flow')?.append(node)
    expect(trainingStageReady(pending)).toBe(true)
    expect(trainingStageReady(document.createElement('div'))).toBe(true)
  })

  it('returns no snapshot when the builder stage is missing', async () => {
    document.body.innerHTML = ''
    await expect(captureTrainingStage()).resolves.toBeNull()
  })

  it('gives up when a stage snapshot never resolves', async () => {
    vi.useFakeTimers()
    const pending = raceCapture(new Promise<string>(() => undefined), 1200)
    await vi.advanceTimersByTimeAsync(1200)
    await expect(pending).resolves.toBeNull()
    vi.useRealTimers()
  })
})

describe('training builder hibernate', () => {
  it('wakes page slides so the filmstrip stays tied to the live stage', () => {
    const step = blankPageStep(0)
    expect(shouldAwakeOnSelect(step)).toBe(true)
    expect(shouldAwakeOnSelect(null)).toBe(true)
  })

  it('does not commit a live canvas thumb until the session is bound', () => {
    const step: ReturnType<typeof blankPageStep> = {
      ...blankPageStep(0),
      type: 'canvas',
      page_key: 'canvas',
      diagram_type: 'mindmap',
    }
    expect(canCommitBuilderThumb(0, 0, step, false)).toBe(false)
    expect(canCommitBuilderThumb(0, 0, step, true)).toBe(true)
    expect(canCommitBuilderThumb(1, 0, step, true)).toBe(false)
  })

  it('never wakes a media slide and skips recapture while asleep', () => {
    const image = blankSlideStep(0)
    image.asset_url = '/api/training/assets/courses/x/slides/a.png'
    expect(isTrainingMediaStep(image)).toBe(true)
    expect(shouldAwakeOnSelect(image)).toBe(false)
    expect(shouldRecaptureThumb(null, '', image, true)).toBe(false)
    expect(
      shouldRecaptureThumb('data:image/png;base64,xx', 'page|mindgraph', blankPageStep(0), false)
    ).toBe(false)
  })

  it('treats COS asset URLs as persisted previews', () => {
    expect(isPersistedTrainingThumb('data:image/png;base64,xx')).toBe(false)
    expect(isPersistedTrainingThumb('/api/training/assets/courses/x/thumbs/a.png')).toBe(true)
  })

  it('decodes a PNG data URL without fetch (CSP connect-src blocks data:)', () => {
    const fetchSpy = vi.spyOn(globalThis, 'fetch')
    const pixel =
      'data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg=='
    const file = dataUrlToPngFile(pixel, 'slide-1.png')
    expect(file.name).toBe('slide-1.png')
    expect(file.type).toBe('image/png')
    expect(file.size).toBeGreaterThan(0)
    expect(fetchSpy).not.toHaveBeenCalled()
    fetchSpy.mockRestore()
  })

  it('rejects a data URL with no payload', () => {
    expect(() => dataUrlToPngFile('not-a-data-url', 'slide-1.png')).toThrow('invalid data url')
  })

  it('keeps two canvas slides on different thumb keys', () => {
    const first = blankPageStep(0)
    const second = blankPageStep(1)
    expect(trainingStepThumbKey(first)).not.toBe(trainingStepThumbKey(second))
  })

  it('recaptures when the live page or its marks change', () => {
    const step = blankPageStep(0)
    const key = trainingStepThumbKey(step)
    expect(shouldRecaptureThumb('data:image/png;base64,xx', key, step, true)).toBe(false)
    step.focus_key = 'auth-register'
    expect(shouldRecaptureThumb('data:image/png;base64,xx', key, step, true)).toBe(true)
    step.focus_key = null
    expect(shouldRecaptureThumb('data:image/png;base64,xx', key, step, true)).toBe(false)
    step.overlays = [{ kind: 'text', x: 20, y: 18, text: '注册' }]
    expect(shouldRecaptureThumb('data:image/png;base64,xx', key, step, true)).toBe(true)
  })
})
