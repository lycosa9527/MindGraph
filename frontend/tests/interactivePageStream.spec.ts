import { beforeEach, describe, expect, it, vi } from 'vitest'

import { eventBus } from '@/composables/core/useEventBus'
import { generatePage } from '@/interactivePages/pageStream'
import {
  type WorkspaceState,
  buildPlanRequest,
  compactState,
  freshState,
  restoreState,
} from '@/interactivePages/workspaceState'
import { authFetch } from '@/utils/api'

const { patchThinkingCoinsSummary } = vi.hoisted(() => ({ patchThinkingCoinsSummary: vi.fn() }))
vi.mock('@/stores/auth', () => ({ useAuthStore: () => ({ patchThinkingCoinsSummary }) }))
vi.mock('@/composables/core/useEventBus', () => ({ eventBus: { emit: vi.fn() } }))
vi.mock('@/interactivePages/teachingModel', () => ({ isTeachingModel: vi.fn() }))
vi.mock('@/utils/api', () => ({ authFetch: vi.fn() }))

const api = vi.mocked(authFetch)
const plan = buildPlanRequest({ ...freshState(null), prompt: 'Mars' }, 'en')
const page = { title: '火星', html: '<html><title>火星</title><body>Mars</body></html>' }
const headers = { 'Content-Type': 'text/event-stream; charset=utf-8' }
const frame = (data: unknown) => `data: ${JSON.stringify(data)}\r\n\r\n`
const terminal = frame({ event: 'page', ...page, thinking_coins: { eligible: true, balance: 7 } })

beforeEach(() => {
  api.mockReset()
  vi.clearAllMocks()
})

describe('AgentScope teaching page stream', () => {
  it('reports consultation or fallback without interrupting page generation', async () => {
    const data =
      frame({ event: 'text', text: 'consulting' }) +
      frame({ event: 'tool', name: 'consult_mindmate' }) +
      terminal
    api.mockResolvedValueOnce(new Response(data, { headers }))
    const progress = vi.fn()
    expect(plan.has_diagram).toBe(false)
    expect(plan).not.toHaveProperty('mindmate')
    await generatePage(plan, new AbortController().signal, progress)
    expect(progress.mock.calls).toEqual([
      [{ status: 'consulting' }],
      [{ tool: 'consult_mindmate' }],
    ])
    api.mockResolvedValueOnce(
      new Response(frame({ event: 'tool', name: 'mindmate_unavailable' }) + terminal, { headers })
    )
    await expect(generatePage(plan, new AbortController().signal, progress)).resolves.toEqual(page)
    expect(progress).toHaveBeenLastCalledWith({ tool: 'mindmate_unavailable' })
    expect(api).toHaveBeenCalledTimes(2)
  })

  it('decodes split UTF-8 and CRLF frames, accepts only known steps and finishes at the first page', async () => {
    const cancel = vi.fn()
    const data = [
      ': heartbeat\r\n\r\n',
      frame({ event: 'tool', name: 'read_prompt' }),
      frame({ event: 'tool', name: 'arbitrary tool' }),
      frame({ event: 'text', text: '<script>model text</script>' }),
      frame({ event: 'text', text: 'planning' }),
      frame({ event: 'progress', page: 0, total: 2 }),
      frame({ event: 'progress', page: 1, total: 2 }),
      frame({ event: 'progress', page: 9, total: 2 }),
      frame({ event: 'text', text: 'revising' }),
      frame({ event: 'text', text: 'ready' }),
      terminal,
      frame({ event: 'error', error_type: 'thinking_coin_insufficient' }),
    ].join('')
    const stream = new ReadableStream({
      start(controller) {
        for (const byte of new TextEncoder().encode(data)) controller.enqueue(Uint8Array.of(byte))
      },
      cancel,
    })
    api.mockResolvedValue(new Response(stream, { headers }))
    const progress = vi.fn()
    expect(await generatePage(plan, new AbortController().signal, progress)).toEqual(page)
    expect(progress.mock.calls).toEqual([
      [{ tool: 'read_prompt' }],
      [{ status: 'planning' }],
      [{ page: 0, total: 2 }],
      [{ page: 1, total: 2 }],
      [{ status: 'revising' }],
      [{ status: 'ready' }],
    ])
    expect(patchThinkingCoinsSummary).toHaveBeenCalledExactlyOnceWith({
      eligible: true,
      balance: 7,
    })
    expect(eventBus.emit).toHaveBeenCalledExactlyOnceWith(
      'thinking_coins:mutation',
      expect.objectContaining({ balance: 7 })
    )
    expect(cancel).toHaveBeenCalledOnce()
    expect(api).toHaveBeenCalledOnce()
  })

  it.each([404, 405])(
    'uses the identical JSON payload only for a missing route (%i)',
    async (status) => {
      api
        .mockResolvedValueOnce(new Response(null, { status }))
        .mockResolvedValueOnce(Response.json(page))
      const { signal } = new AbortController()
      expect(await generatePage(plan, signal, vi.fn())).toEqual(page)
      const options = { method: 'POST', body: JSON.stringify(plan), signal }
      expect(api.mock.calls).toEqual([
        ['/api/teaching-workspace/page/stream', options],
        ['/api/teaching-workspace/page', options],
      ])
    }
  )

  it.each([
    ['server failure', () => new Response(null, { status: 502 })],
    ['unexpected JSON', () => Response.json(page)],
    ['missing body', () => new Response(null, { headers })],
    [
      'interrupted after ready',
      () => new Response(frame({ event: 'text', text: 'ready' }), { headers }),
    ],
    ['truncated frame', () => new Response(terminal.trim(), { headers })],
    ['bad JSON', () => new Response('data: {\n\n', { headers })],
    [
      'invalid page',
      () => new Response(frame({ event: 'page', html: '<html><body>' }), { headers }),
    ],
    [
      'terminal error',
      () =>
        new Response(frame({ event: 'error', error_type: 'generation_failed' }) + terminal, {
          headers,
        }),
    ],
  ] as const)('never replays a paid request on %s', async (_, response) => {
    api.mockResolvedValueOnce(response())
    await expect(generatePage(plan, new AbortController().signal, vi.fn())).rejects.toThrow()
    expect(api).toHaveBeenCalledOnce()
    expect(patchThinkingCoinsSummary).not.toHaveBeenCalled()
  })

  it('raises a wallet event without leaking the error message or replaying', async () => {
    const error = frame({
      event: 'error',
      error_type: 'thinking_coin_insufficient',
      message: 'private data',
    })
    api.mockResolvedValueOnce(new Response(error + terminal, { headers }))
    const progress = vi.fn()
    await expect(generatePage(plan, new AbortController().signal, progress)).rejects.toThrow(
      'Page generation failed'
    )
    expect(progress).not.toHaveBeenCalled()
    expect(eventBus.emit).toHaveBeenCalledExactlyOnceWith('thinking_coins:insufficient', {})
    expect(api).toHaveBeenCalledOnce()
  })

  it('ignores a late 404 after cancellation instead of starting a fallback', async () => {
    const deferred = Promise.withResolvers<Response>()
    api.mockReturnValueOnce(deferred.promise)
    const controller = new AbortController()
    const pending = generatePage(plan, controller.signal, vi.fn())
    controller.abort()
    deferred.resolve(new Response(null, { status: 404 }))
    await expect(pending).rejects.toMatchObject({ name: 'AbortError' })
    expect(api).toHaveBeenCalledOnce()
  })
})

function legacyTask() {
  const state = freshState(null)
  const { selection } = state
  state.revisions.push(
    {
      request: '',
      parent: -1,
      selection,
      deck: {
        title: 'Sun',
        subtitle: '',
        slides: [{ layout: 'question', title: 'Stars', items: ['Sun'], notes: '' }],
      },
    },
    { ...page, request: 'Mars', parent: 0, selection },
    { ...page, request: 'Add a quiz', parent: 1, selection }
  )
  state.active = 1
  const legacy: Partial<WorkspaceState> = state
  delete legacy.messages
  return state
}

describe('Teaching conversation snapshots', () => {
  it('keeps legacy themes for slide playback without imposing them on generated pages', () => {
    const state = legacyTask()
    state.selection.theme = 'paper'
    const restored = restoreState(state)
    expect(restored.revisions[0].selection.theme).toBe('paper')
    expect(buildPlanRequest(restored, 'en').skill).toBe('')
  })

  it('drops old MindMate overrides from the composer and saved branches', () => {
    const state = legacyTask()
    Object.assign(state.selection, { mindmate: 'off' })
    state.revisions[1].selection = Object.assign({ ...state.selection }, { mindmate: 'required' })
    const restored = restoreState(state)
    expect(restored.selection).not.toHaveProperty('mindmate')
    expect(restored.revisions[1].selection).not.toHaveProperty('mindmate')
    expect(buildPlanRequest(restored, 'zh')).not.toHaveProperty('mindmate')
  })

  it('migrates deck and HTML revisions, retaining the active branch and interrupted draft', () => {
    const state = restoreState({ ...legacyTask(), pendingGeneration: 'job', prompt: 'Try steps' })
    expect(state.active).toBe(1)
    expect(state.messages).toEqual([
      { role: 'user', text: 'Sun', parent: -1 },
      { role: 'assistant', tools: [], status: 'ready', revision: 0 },
      { role: 'user', text: 'Mars', parent: 0 },
      { role: 'assistant', tools: [], status: 'ready', revision: 1 },
      { role: 'user', text: 'Add a quiz', parent: 1 },
      { role: 'assistant', tools: [], status: 'ready', revision: 2 },
      { role: 'user', text: 'Try steps', parent: 1 },
      { role: 'assistant', tools: [], status: 'stopped' },
    ])
    expect(restoreState(state).messages).toHaveLength(8)
  })

  it('remaps only the selected output and tool history without changing the original', () => {
    const state = restoreState(legacyTask())
    state.messages.splice(
      2,
      0,
      { role: 'user', text: 'First try', parent: 0 },
      { role: 'assistant', tools: ['read_diagram'], status: 'failed' }
    )
    const selected = state.messages[5]
    if (selected.role === 'assistant') {
      selected.tools.push('read_prompt', 'read_skill')
      selected.elapsedMs = 18200
      selected.tokens = 12345
    }
    expect(compactState(state).messages).toEqual(state.messages)
    const copy = restoreState(compactState(state, true))
    expect(copy.messages).toEqual([
      { role: 'user', text: 'Mars', parent: -1 },
      {
        role: 'assistant',
        tools: ['read_prompt', 'read_skill'],
        status: 'ready',
        revision: 0,
        elapsedMs: 18200,
        tokens: 12345,
      },
    ])
    expect(copy.active).toBe(0)
    expect(copy.revisions).toEqual([{ ...state.revisions[1], parent: -1 }])
    expect(state.messages).toHaveLength(8)
    expect(state.revisions[1].parent).toBe(0)
  })

  it.each([
    { role: 'tool' },
    { status: 'unknown' },
    { status: 'failed' },
    { tools: ['unknown'] },
    { tools: ['read_prompt', 'read_prompt'] },
    { elapsedMs: -1 },
    { elapsedMs: '120' },
    { tokens: -1 },
    { revision: -1 },
    { revision: 1 },
    { revision: '0' },
  ])('rejects invalid persisted assistant fields %j', (bad) => {
    const state = restoreState(legacyTask())
    Object.assign(state.messages[1], bad)
    expect(() => restoreState(state)).toThrow()
  })
})
