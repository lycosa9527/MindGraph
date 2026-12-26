import { createPinia, setActivePinia } from 'pinia'

import { beforeEach, describe, expect, it, vi } from 'vitest'

import {
  shouldSkipLibraryReloadDuringGeneration,
  shouldSkipLibraryReloadForActiveDiagram,
} from '@/composables/canvasPage/skipLibraryReloadDuringGeneration'
import { SAVE } from '@/config'
import {
  isLlmResultForCurrentSession,
  shouldPaintCompletedLlmModel,
  shouldStampCanvasOntoLlmResult,
  useLLMResultsStore,
} from '@/stores/llmResults'
import {
  attachLlmResultsWithinSizeLimit,
  splitSavedLlmResultsFromSpec,
} from '@/stores/llmResultsPersist'

describe('shouldSkipLibraryReloadForActiveDiagram', () => {
  it('skips when route id matches the already-active diagram (first autosave URL sync)', () => {
    expect(shouldSkipLibraryReloadForActiveDiagram('diag-1', 'diag-1')).toBe(true)
    // Generating flag must not be required — Enter edits also hit this path.
    expect(shouldSkipLibraryReloadDuringGeneration(false, 'diag-1', 'diag-1')).toBe(true)
    expect(shouldSkipLibraryReloadDuringGeneration(true, 'diag-1', 'diag-1')).toBe(true)
  })

  it('does not skip when switching to another diagram', () => {
    expect(shouldSkipLibraryReloadForActiveDiagram('diag-2', 'diag-1')).toBe(false)
    expect(shouldSkipLibraryReloadDuringGeneration(true, 'diag-2', 'diag-1')).toBe(false)
  })

  it('does not skip when active diagram is unset', () => {
    expect(shouldSkipLibraryReloadForActiveDiagram('diag-1', null)).toBe(false)
    expect(shouldSkipLibraryReloadDuringGeneration(true, 'diag-1', null)).toBe(false)
  })
})

describe('llmResults teardown', () => {
  beforeEach(() => {
    vi.stubGlobal(
      'matchMedia',
      vi.fn(() => ({
        matches: false,
        media: '',
        onchange: null,
        addListener: vi.fn(),
        removeListener: vi.fn(),
        addEventListener: vi.fn(),
        removeEventListener: vi.fn(),
        dispatchEvent: vi.fn(),
      }))
    )
    setActivePinia(createPinia())
  })

  it('clearCache aborts registered in-flight controllers', () => {
    const store = useLLMResultsStore()

    let aborted = false
    const controller = new AbortController()
    controller.signal.addEventListener('abort', () => {
      aborted = true
    })
    store.addAbortController(controller)

    store.clearCache()

    expect(aborted).toBe(true)
    expect(store.isGenerating).toBe(false)
    expect(store.modelPhases.qwen).toBe('idle')
  })

  it('clearCachedResultsOnly clears results without aborting streams', () => {
    const store = useLLMResultsStore()

    store.startGeneration('session-1', 'mindmap', ['qwen', 'doubao'])
    store.storeResult('qwen', { success: true, spec: { topic: 't' }, elapsed: 1 })

    let aborted = false
    const controller = new AbortController()
    controller.signal.addEventListener('abort', () => {
      aborted = true
    })
    store.addAbortController(controller)

    store.setSelectedModel('kimi')
    store.clearCachedResultsOnly()

    expect(aborted).toBe(false)
    expect(store.isGenerating).toBe(true)
    expect(store.hasAnyResults).toBe(false)
    expect(store.readyModels).toEqual([])
    expect(store.modelStates.doubao).toBe('loading')
    expect(store.modelPhases.doubao).toBe('sending')
    expect(store.selectedModel).toBeNull()
    expect(store.canvasModelChoice).toBe('glm')
  })

  it('uses one GLM state and phase for both aliases', () => {
    const store = useLLMResultsStore()
    store.startGeneration('session-glm', 'mindmap', ['kimi', 'glm'])
    expect(store.totalModels).toBe(1)
    store.setModelState('kimi', 'error')
    expect(store.modelStates.glm).toBe('error')
    store.setAllModelsState('loading', ['kimi'])
    expect(store.modelStates.glm).toBe('loading')
    store.resetModelPhases(['kimi'])
    expect(store.modelPhases.glm).toBe('idle')
    expect(store.modelStates).not.toHaveProperty('kimi')
    expect(store.modelPhases).not.toHaveProperty('kimi')
  })

  it('drops stale model statuses on reset or restore and prefers a canonical saved result', () => {
    const store = useLLMResultsStore()
    store.storeResult('express', { success: true, spec: { topic: 'old diagram' } })
    store.restoreFromSaved(
      {
        selectedModel: 'kimi',
        results: {
          glm: { success: true, timestamp: 1, spec: { topic: 'current' } },
          kimi: { success: true, timestamp: 1, spec: { topic: 'legacy' } },
        },
      },
      'mindmap'
    )
    expect(store.readyModels).toEqual(['glm'])
    expect(store.getValidResult('kimi')?.spec).toEqual({ topic: 'current' })
    store.reset()
    expect(store.readyModels).toEqual([])
    expect(store.modelPhases.glm).toBe('idle')
  })
})

describe('llmResults regenerate paint / stamp', () => {
  beforeEach(() => {
    vi.stubGlobal(
      'matchMedia',
      vi.fn(() => ({
        matches: false,
        media: '',
        onchange: null,
        addListener: vi.fn(),
        addEventListener: vi.fn(),
        removeEventListener: vi.fn(),
        dispatchEvent: vi.fn(),
      }))
    )
  })

  it('paints the first success of the round even if selectedModel was reclaimed', () => {
    expect(
      shouldPaintCompletedLlmModel({
        paintedModel: null,
        selectedModel: 'deepseek',
        completedModel: 'deepseek',
      })
    ).toBe(true)
    expect(
      shouldPaintCompletedLlmModel({
        paintedModel: null,
        selectedModel: 'qwen',
        completedModel: 'deepseek',
      })
    ).toBe(true)
    expect(
      shouldPaintCompletedLlmModel({
        paintedModel: 'deepseek',
        selectedModel: 'deepseek',
        completedModel: 'qwen',
      })
    ).toBe(false)
    expect(
      shouldPaintCompletedLlmModel({
        paintedModel: 'deepseek',
        selectedModel: 'deepseek',
        completedModel: 'deepseek',
      })
    ).toBe(true)
    expect(
      shouldPaintCompletedLlmModel({
        paintedModel: null,
        selectedModel: 'express',
        completedModel: 'qwen3.8-flash',
        pinnedModel: 'express',
      })
    ).toBe(false)
  })

  it('drops completions from a superseded generate session', () => {
    expect(isLlmResultForCurrentSession('gen_2', 'gen_1')).toBe(false)
    expect(isLlmResultForCurrentSession('gen_2', 'gen_2')).toBe(true)
    expect(isLlmResultForCurrentSession(null, 'gen_2')).toBe(false)
  })

  it('refuses any canvas stamp while generating', () => {
    expect(
      shouldStampCanvasOntoLlmResult({
        isGenerating: true,
        selectedModel: 'deepseek',
      })
    ).toBe(false)
    expect(
      shouldStampCanvasOntoLlmResult({
        isGenerating: false,
        selectedModel: 'deepseek',
      })
    ).toBe(true)
  })

  it('drops store writes from a superseded generate session', async () => {
    setActivePinia(createPinia())
    const store = useLLMResultsStore()
    store.startGeneration('gen_2', 'mindmap', ['qwen', 'deepseek'])

    const painted = await store.handleModelSuccess(
      'deepseek',
      { topic: 'stale' },
      'mindmap',
      1,
      'gen_1'
    )
    store.handleModelError('qwen', 'timeout', 1, undefined, 'gen_1')

    expect(painted).toBe(false)
    expect(store.results.deepseek).toBeUndefined()
    expect(store.results.qwen).toBeUndefined()
  })

  it('manual work has nothing to attach, and one model is recorded without a second diagram', () => {
    setActivePinia(createPinia())
    const store = useLLMResultsStore()
    store.setSelectedModel('qwen3.8-flash')
    expect(store.getResultsForPersistence()).toBeNull()

    store.storeResult('kimi', { success: true, spec: { topic: 'only' }, elapsed: 1 })
    const one = store.getResultsForPersistence()
    expect(one?.selectedModel).toBe('')
    expect(one?.canvasOwnsSelected).toBe(false)
    expect(one?.results.glm.spec).toEqual({ topic: 'only' })
  })

  it('saves every model and the menu choice that was open when the diagram closed', () => {
    setActivePinia(createPinia())
    const store = useLLMResultsStore()
    const ids = ['express', 'qwen3.8-flash', 'qwen3-max', 'glm', 'doubao21']
    ids.forEach((id) => {
      store.storeResult(id, { success: true, spec: { topic: id }, elapsed: 1 })
    })
    store.setSelectedModel('glm')
    store.startGeneration('gen_next', 'mindmap', ['glm'])

    const persisted = store.getResultsForPersistence()
    expect(persisted?.selectedModel).toBe('glm')
    expect(Object.keys(persisted?.results ?? {}).sort()).toEqual([...ids].sort())

    const reopened = useLLMResultsStore()
    reopened.reset()
    reopened.restoreFromSaved(persisted ?? { results: {} }, 'mindmap', { topic: 'glm' })
    expect(reopened.canvasModelChoice).toBe('glm')
    expect(reopened.modelStates.express).toBe('ready')
    expect(reopened.getValidResult('doubao21')?.spec).toEqual({ topic: 'doubao21' })
  })

  it('keeps the open diagram on its model when the menu moves to an unused model', () => {
    setActivePinia(createPinia())
    const store = useLLMResultsStore()
    store.restoreFromSaved(
      {
        results: {
          express: { success: true, spec: { topic: 'express' }, timestamp: 1 },
          qwen: { success: true, spec: { topic: 'qwen' }, timestamp: 1 },
        },
        selectedModel: 'qwen',
      },
      'mindmap',
      { topic: 'qwen' }
    )
    store.setSelectedModel('doubao21')

    const persisted = store.getResultsForPersistence()
    expect(persisted?.selectedModel).toBe('doubao21')
    expect(persisted?.canvasModel).toBe('qwen')
    expect(persisted?.canvasOwnsSelected).toBe(false)
    const packed = attachLlmResultsWithinSizeLimit(
      { topic: 'qwen' },
      persisted,
      SAVE.MAX_SPEC_WITH_LLM_RESULTS_KB
    )
    const llm = packed.llm_results as {
      results: Record<string, { spec: { topic: string } }>
      selectedModel: string
      canvasModel: string
    }
    expect(packed.topic).toBe('qwen')
    expect(llm.selectedModel).toBe('doubao21')
    expect(llm.canvasModel).toBe('qwen')
    expect(llm.results.qwen).toBeUndefined()
    expect(llm.results.doubao21).toBeUndefined()
    expect(llm.results.express.spec.topic).toBe('express')

    const { specForLoad, saved } = splitSavedLlmResultsFromSpec(packed)
    const reopened = useLLMResultsStore()
    reopened.reset()
    reopened.restoreFromSaved(saved ?? { results: {} }, 'mindmap', specForLoad)
    expect(reopened.canvasModelChoice).toBe('doubao21')
    expect(reopened.isResultValid('doubao21')).toBe(false)
    expect(reopened.getValidResult('qwen')?.spec).toEqual({ topic: 'qwen' })
  })

  it('saves one diagram body for one painted model and five for five', () => {
    setActivePinia(createPinia())
    const store = useLLMResultsStore()
    store.restoreFromSaved({ results: {}, selectedModel: 'kimi' }, 'mindmap', { topic: 'only' })
    const one = store.getResultsForPersistence()
    const onePacked = attachLlmResultsWithinSizeLimit(
      { topic: 'only' },
      one,
      SAVE.MAX_SPEC_WITH_LLM_RESULTS_KB
    )
    const oneLlm = onePacked.llm_results as {
      results: Record<string, unknown>
      selectedModel: string
    }
    expect(oneLlm.selectedModel).toBe('glm')
    expect(oneLlm.results).toEqual({})

    const ids = ['express', 'qwen3.8-flash', 'qwen3-max', 'kimi', 'doubao21']
    const results: Record<string, { success: true; spec: { topic: string }; timestamp: number }> =
      {}
    ids.forEach((id) => {
      results[id] = { success: true, spec: { topic: id }, timestamp: 1 }
    })
    store.reset()
    store.restoreFromSaved({ results, selectedModel: 'kimi' }, 'mindmap', { topic: 'kimi' })
    const five = store.getResultsForPersistence()
    expect(five?.canvasOwnsSelected).toBe(true)
    const packed = attachLlmResultsWithinSizeLimit(
      { topic: 'kimi' },
      five,
      SAVE.MAX_SPEC_WITH_LLM_RESULTS_KB
    )
    const { specForLoad, saved } = splitSavedLlmResultsFromSpec(packed)
    expect(Object.keys(saved?.results ?? {}).sort()).toEqual(
      ids.filter((id) => id !== 'kimi').sort()
    )

    const reopened = useLLMResultsStore()
    reopened.reset()
    reopened.restoreFromSaved(saved ?? { results: {} }, 'mindmap', specForLoad)
    expect(reopened.canvasModelChoice).toBe('glm')
    expect(reopened.getValidResult('glm')?.spec).toEqual({ topic: 'kimi' })
    expect(reopened.getValidResult('express')?.spec).toEqual({ topic: 'express' })
    expect(reopened.getValidResult('doubao21')?.spec).toEqual({ topic: 'doubao21' })
  })

  it('persists 2+ results even when selectedModel was never painted', () => {
    setActivePinia(createPinia())
    const store = useLLMResultsStore()
    store.storeResult('qwen', { success: true, spec: { topic: 'q' }, elapsed: 1 })
    store.storeResult('deepseek', { success: true, spec: { topic: 'd' }, elapsed: 1 })

    const persisted = store.getResultsForPersistence()
    expect(persisted?.selectedModel).toBe('')
    expect(persisted?.canvasOwnsSelected).toBe(false)
    expect(Object.keys(persisted?.results ?? {}).sort()).toEqual(['deepseek', 'qwen'])
  })

  it('clones persisted results so a later store write cannot mutate a queued save', () => {
    setActivePinia(createPinia())
    const store = useLLMResultsStore()
    store.setSelectedModel('qwen')
    store.storeResult('qwen', { success: true, spec: { topic: 'q' }, elapsed: 1 })
    store.storeResult('deepseek', { success: true, spec: { topic: 'd' }, elapsed: 1 })

    const persisted = store.getResultsForPersistence()
    store.storeResult('qwen', { success: true, spec: { topic: 'mutated' }, elapsed: 2 })
    expect(persisted?.results.qwen.spec).toEqual({ topic: 'q' })
  })

  it('does not restore saved llm_results over an in-flight generate', () => {
    setActivePinia(createPinia())
    const store = useLLMResultsStore()
    store.startGeneration('gen_live', 'mindmap', ['qwen'])
    store.restoreFromSaved(
      {
        results: {
          qwen: { success: true, spec: { topic: 'library' }, elapsed: 1 },
        },
        selectedModel: 'qwen',
      },
      'mindmap'
    )

    expect(store.hasAnyResults).toBe(false)
    expect(store.selectedModel).toBeNull()
    expect(store.isGenerating).toBe(true)
  })

  it('keeps each model response when a later model runs', () => {
    setActivePinia(createPinia())
    const store = useLLMResultsStore()
    store.storeResult('express', {
      success: true,
      spec: { topic: 'express-map' },
      elapsed: 1,
    })
    store.setModelState('express', 'ready')
    store.setSelectedModel('qwen3.8-flash')

    store.startGeneration('gen_qwen', 'mindmap', ['qwen3.8-flash'], 'water')

    expect(store.getValidResult('express')?.spec).toEqual({ topic: 'express-map' })
    expect(store.modelStates.express).toBe('ready')
    expect(store.modelStates['qwen3.8-flash']).toBe('loading')
    expect(store.canvasModelChoice).toBe('qwen3.8-flash')

    store.storeResult('qwen3.8-flash', {
      success: true,
      spec: { topic: 'qwen-map' },
      elapsed: 2,
    })
    store.setSelectedModel('qwen3.8-flash')
    const persisted = store.getResultsForPersistence()
    expect(persisted?.selectedModel).toBe('qwen3.8-flash')
    expect(Object.keys(persisted?.results ?? {}).sort()).toEqual(['express', 'qwen3.8-flash'])
  })

  it('still returns a saved response after the old 10 minute cache window', () => {
    setActivePinia(createPinia())
    const store = useLLMResultsStore()
    store.storeResult('express', {
      success: true,
      spec: { topic: 'kept' },
      elapsed: 1,
    })
    store.results.express.timestamp = Date.now() - 11 * 60 * 1000

    expect(store.getValidResult('express')?.spec).toEqual({ topic: 'kept' })
    expect(store.modelStates.express).toBe('ready')
  })

  it('a failed rerun keeps the previous success for that model', () => {
    setActivePinia(createPinia())
    const store = useLLMResultsStore()
    store.startGeneration('gen_express', 'mindmap', ['express'])
    store.storeResult('express', {
      success: true,
      spec: { topic: 'first' },
      elapsed: 1,
    })

    store.startGeneration('gen_express_2', 'mindmap', ['express'])
    store.handleModelError('express', 'timeout', 2, 'timeout', 'gen_express_2')

    expect(store.results.express.spec).toEqual({ topic: 'first' })
    expect(store.modelStates.express).toBe('ready')
    expect(store.runSuccessCount(['express'])).toBe(0)
    expect(store.runErrorFor('express')?.error).toBe('timeout')
  })

  it('does not overwrite a fresh DeepSeek spec with the stale canvas mid-generate', () => {
    setActivePinia(createPinia())
    const store = useLLMResultsStore()
    store.startGeneration('session-regen', 'mindmap', ['qwen', 'deepseek', 'doubao'])
    store.storeResult('deepseek', {
      success: true,
      spec: { topic: 'FastAPI', children: [{ text: '小学' }] },
      elapsed: 1,
    })
    store.setSelectedModel('deepseek')

    store.updateCurrentModelSpec({
      topic: 'FastAPI',
      nodes: [{ id: 'topic', text: '专家旧图' }],
    })

    expect(store.results.deepseek.spec).toEqual({
      topic: 'FastAPI',
      children: [{ text: '小学' }],
    })
  })
})
