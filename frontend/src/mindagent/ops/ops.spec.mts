import { createApp, nextTick, ref } from 'vue'

import { afterEach, describe, expect, it, vi } from 'vitest'

import { visibleSettingsSubtabs } from '@/composables/admin/adminSettingsNav'
import { useAdminAccess } from '@/composables/admin/useAdminAccess'
import { apiRequest, apiRequestJson } from '@/utils/apiClient'

import MindAgentOpsTab from './MindAgentOpsTab.vue'
import { streamRun } from './api'
import { type NodeId, type RunEvent, mergeEvents, traceAt } from './model'
import { usePrompts } from './usePrompts'
import { useRuns } from './useRuns'
import { nodeState, workflowAt, workflowLayout } from './workflow'

const auth = vi.hoisted(() => ({
  isSuperAdmin: false,
  adminCapabilitiesPayload: { capabilities: ['tab.settings.view'] },
}))
vi.mock('@/stores/auth', () => ({ useAuthStore: () => auth }))
vi.mock('@/stores/ui', () => ({ useUIStore: () => ({ language: 'en' }) }))
vi.mock('vue-router', () => ({ useRouter: vi.fn(), useRoute: vi.fn() }))
vi.mock('@/utils/apiClient', () => ({ apiRequest: vi.fn(), apiRequestJson: vi.fn() }))

const root = '/api/mindagent/ops'
const event: RunEvent = {
  seq: 1,
  node: 'coordinator',
  parent: null,
  status: 'running',
  elapsed_ms: 0,
  input_tokens: 0,
  output_tokens: null,
  count: null,
}
const second = { ...event, seq: 2, parent: 'coordinator', node: 'teaching', status: 'completed' }
const routed: RunEvent = {
  ...event,
  seq: 2,
  elapsed_ms: 85,
  route: {
    focus: 'lesson_review',
    action: 'answer',
    reason: 'planner',
    memory: false,
    retrieval: true,
  },
}
const path = [
  event,
  routed,
  { ...second, seq: 3, node: 'retrieval', count: 3 },
  { ...second, seq: 4 },
  { ...event, seq: 5, status: 'completed', elapsed_ms: 1300 },
]
const templates = { coordinator: 'plan', teaching: 'teach', diagram: 'draw' }
const active = { version: 5, templates, reason: 'current', created_at: '2026-01-02' }
const previous = { ...active, version: 4, templates: { ...templates, diagram: 'old' } }
const cleanup: (() => void)[] = []

function setup<T>(composable: () => T) {
  let state: T | undefined
  const app = createApp({
    setup() {
      state = composable()
      return () => null
    },
  })
  app.mount(document.createElement('div'))
  cleanup.push(() => app.unmount())
  if (!state) throw new Error('Missing state')
  return state
}

afterEach(() => {
  cleanup.splice(0).forEach((dispose) => dispose())
  vi.unstubAllGlobals()
  vi.resetAllMocks()
  vi.useRealTimers()
})

describe('MindAgent operations', () => {
  it('selects a different run and closes the dashboard history panel', async () => {
    vi.stubGlobal(
      'ResizeObserver',
      class {
        observe = vi.fn()
        unobserve = vi.fn()
        disconnect = vi.fn()
      }
    )
    const runs = ['first', 'second'].map((id) => ({
      id,
      status: 'completed',
      version: 1,
      started_at: '2026-01-02T12:00:00Z',
    }))
    vi.mocked(apiRequestJson).mockImplementation(async (url) => {
      if (url === `${root}/runs`) return runs
      if (url === `${root}/runs/first/events`) return path
      if (url === `${root}/cluster`)
        return {
          model: 'qwen',
          agents: {
            coordinator: [],
            teaching: [{ id: 'lesson_review', en: 'Lesson review', zh: '教学设计评价' }],
            diagram: [],
          },
          services: ['memory', 'retrieval'],
        }
      return []
    })
    const host = document.createElement('div')
    const app = createApp(MindAgentOpsTab)
    app.mount(host)
    cleanup.push(() => app.unmount())
    const history = host.querySelector<HTMLButtonElement>('.panels button')
    history?.click()
    await vi.waitFor(() => expect(host.querySelectorAll('.run-list button')).toHaveLength(2))
    await vi.waitFor(() =>
      expect(host.querySelector('.decision')?.textContent).toContain('Teaching / Lesson review')
    )
    expect(host.querySelector('.decision')?.textContent).toContain('85 ms')
    expect([...host.querySelectorAll('.calls li')].map((item) => item.textContent?.trim())).toEqual(
      ['Coordinator', 'Retrieval · 3', 'Teaching']
    )
    expect(history?.getAttribute('aria-expanded')).toBe('true')
    const secondRun = host.querySelector<HTMLButtonElement>('.run-list button[title="second"]')
    expect(secondRun?.getAttribute('aria-pressed')).toBe('false')
    secondRun?.click()
    await nextTick()
    expect(secondRun?.getAttribute('aria-pressed')).toBe('true')
    expect(history?.getAttribute('aria-expanded')).toBe('false')
    expect(host.querySelector('.decision')).toBeNull()
  })

  it('separates planned, skipped and observed nodes without leaking future decisions', () => {
    expect(traceAt(path, 1).decision).toBeUndefined()
    expect(traceAt([event, second], 2).decision).toBeUndefined()
    const planned = traceAt(path, 2)
    expect(planned.decision?.mode).toBe('lesson_review')
    expect(nodeState(planned, 'memory')).toBe('skipped')
    expect(nodeState(planned, 'diagram')).toBe('skipped')
    expect(nodeState(planned, 'retrieval')).toBe('unknown')
    expect(workflowAt(planned).response).toBeUndefined()
    expect(traceAt(path, path.length).decision).toEqual(planned.decision)
    const map = traceAt(
      [
        {
          ...routed,
          route: {
            focus: 'general',
            action: 'edit_map',
            reason: 'explicit',
            memory: true,
            retrieval: false,
          },
        },
      ],
      1
    )
    expect(map.decision).toMatchObject({ responder: 'diagram', mode: 'edit_map' })
    expect(nodeState(map, 'teaching')).toBe('skipped')
  })

  it('excludes other settings users even with settings view access', () => {
    const { canViewSettingsSubtab } = useAdminAccess()
    const settings = (featureMindagent = true) =>
      visibleSettingsSubtabs({ canViewSettingsSubtab, featureLibrary: false, featureMindagent })
    expect(settings()).not.toContain('mindagent_ops')
    auth.isSuperAdmin = true
    expect(settings()).toContain('mindagent_ops')
    expect(settings(false)).not.toContain('mindagent_ops')
  })

  it('deduplicates the history/live boundary and never shows future edges', () => {
    const events = mergeEvents([second], [event, second])
    expect(events).toEqual([event, second])
    expect(traceAt(events, 1).links.size).toBe(0)
    expect(traceAt(events, 2).links.get('coordinator-teaching')).toEqual({
      source: 'coordinator',
      target: 'teaching',
    })
  })

  it('shows the full workflow before a run without marking any branch as executed', () => {
    const { routes, input, output } = workflowAt(traceAt([], 0))
    expect(input).toBe('unknown')
    expect(output).toBe('unknown')
    expect(routes.every((route) => route.state === 'unknown')).toBe(true)
    for (const vertical of [true, false]) {
      const axis = vertical ? 'y' : 'x'
      const layout = workflowLayout(vertical)
      const positions = new Map(layout.map((node) => [node.id, node.position[axis]]))
      expect(positions.get('userPrompt')).toBe(Math.min(...positions.values()))
      expect(positions.get('finalOutput')).toBe(Math.max(...positions.values()))
      for (const { source, target } of routes) {
        expect(positions.get(source)).toBeLessThan(positions.get(target) ?? -Infinity)
      }
    }
  })

  it('lights only recorded context and response branches, withholding output until commit', () => {
    const events = [
      event,
      { ...second, node: 'memory' },
      { ...second, node: 'retrieval', seq: 3, status: 'skipped' },
      { ...second, node: 'diagram', seq: 4, status: 'running' },
      { ...second, node: 'diagram', seq: 5 },
      { ...event, seq: 6, status: 'completed' },
    ]
    const replay = (position: number) => workflowAt(traceAt(events, position))
    expect(replay(1).input).toBe('succeeded')
    expect(replay(3).response).toBeUndefined()
    expect(replay(4).routes).toContainEqual({
      source: 'context',
      target: 'diagram',
      state: 'running',
    })
    expect(replay(5).output).toBe('unknown')
    expect(replay(6).output).toBe('succeeded')
    expect(
      replay(6)
        .routes.filter(({ state }) => state === 'succeeded')
        .map(({ source, target }) => `${source}:${target}`)
    ).toEqual([
      'userPrompt:coordinator',
      'coordinator:memory',
      'memory:context',
      'context:diagram',
      'diagram:finalOutput',
    ])
  })

  it('supports direct answers and never reports a failed or cancelled save as output', () => {
    for (const status of ['completed', 'failed', 'cancelled']) {
      const workflow = workflowAt(traceAt([event, second, { ...event, seq: 3, status }], 3))
      expect(workflow.response).toBe('teaching')
      expect(workflow.routes).toContainEqual({
        source: 'coordinator',
        target: 'context',
        state: 'succeeded',
      })
      expect(workflow.output).toBe(status === 'completed' ? 'succeeded' : status)
    }
  })

  it('decodes split SSE lines, comments, CRLF and final data without a newline', async () => {
    const lines = [
      ': hello\r\nda',
      `ta: ${JSON.stringify(event)}\r`,
      `\n\r\ndata:${JSON.stringify(second)}`,
    ]
    const stream = new ReadableStream({
      start(controller) {
        for (const line of lines) controller.enqueue(new TextEncoder().encode(line))
        controller.close()
      },
    })
    vi.mocked(apiRequest).mockResolvedValueOnce(new Response(stream))
    const received: RunEvent[] = []
    const { signal } = new AbortController()
    await streamRun('a/b', signal, (item) => received.push(item))
    expect(apiRequest).toHaveBeenCalledWith(`${root}/runs/a%2Fb/stream?after=0`, {
      signal,
      headers: { Accept: 'text/event-stream' },
    })
    expect(received).toEqual([event, second])
  })

  it('follows live events once and refreshes status when the stream closes', async () => {
    const run = { id: 'live', status: 'running', version: 1 }
    vi.mocked(apiRequestJson)
      .mockResolvedValueOnce([run])
      .mockResolvedValueOnce([event])
      .mockResolvedValueOnce([{ ...run, status: 'completed' }])
    const frames = [event, second].map((item) => `data: ${JSON.stringify(item)}\n\n`)
    vi.mocked(apiRequest).mockResolvedValueOnce(new Response(frames.join('')))
    const state = setup(useRuns)
    await vi.waitFor(() => expect(state.active.value?.status).toBe('completed'))
    expect(state.position.value).toBe(2)
    expect(state.trace.value.links.size).toBe(1)
    expect(state.traceState.value).toBe('ready')
  })

  it('replays completed runs and stops at the last event', async () => {
    vi.mocked(apiRequestJson)
      .mockResolvedValueOnce([{ id: 'run', status: 'completed', version: 1 }])
      .mockResolvedValueOnce([event, second])
    const state = setup(useRuns)
    await vi.waitFor(() => expect(state.events.value).toHaveLength(2))
    vi.useFakeTimers()
    state.togglePlayback()
    expect(state.position.value).toBe(0)
    vi.advanceTimersByTime(900)
    expect(state.position.value).toBe(1)
    vi.advanceTimersByTime(900)
    expect(state.selected.value).toBe('teaching')
    expect(state.playing.value).toBe(false)
    expect(apiRequest).not.toHaveBeenCalled()
  })

  it('tests literal prompts, publishes only the selected draft, and rolls back as a new release', async () => {
    const node = ref<NodeId>('memory')
    vi.mocked(apiRequestJson).mockResolvedValueOnce([active, previous])
    const state = setup(() => usePrompts(node))
    await vi.waitFor(() => expect(state.active.value?.version).toBe(5))
    state.sample.value = 'ask'
    state.focus.value = 'thinking_tools'
    expect(state.canTest.value).toBe(false)
    node.value = 'diagram'
    state.template.value = 'other draft'
    node.value = 'teaching'
    state.template.value = 'explain'
    state.sample.value = 'x'.repeat(2001)
    expect(state.canTest.value).toBe(false)
    state.sample.value = 'ask'
    vi.mocked(apiRequestJson).mockResolvedValueOnce({ active: 'a', draft: 'b' })
    await state.compare()
    expect(apiRequestJson).toHaveBeenLastCalledWith(
      `${root}/test`,
      expect.objectContaining({
        method: 'POST',
        body: JSON.stringify({
          node: 'teaching',
          template: 'explain',
          case: 'ask',
          focus: 'thinking_tools',
        }),
      })
    )
    expect(state.result.value?.draft).toBe('b')
    state.reason.value = 'new'
    const changed = { ...templates, teaching: 'explain' }
    vi.mocked(apiRequest).mockResolvedValueOnce(
      Response.json({ ...active, version: 6, templates: changed })
    )
    await state.save()
    expect(apiRequest).toHaveBeenLastCalledWith(
      `${root}/publish`,
      expect.objectContaining({
        method: 'POST',
        body: JSON.stringify({ base_version: 5, templates: changed, reason: 'new' }),
      })
    )
    expect(state.result.value).toBeUndefined()
    state.restore(previous)
    state.reason.value = 'restore v4'
    vi.mocked(apiRequest).mockResolvedValueOnce(Response.json({ ...previous, version: 7 }))
    await state.save()
    expect(apiRequest).toHaveBeenLastCalledWith(
      `${root}/publish`,
      expect.objectContaining({
        method: 'POST',
        body: JSON.stringify({
          base_version: 6,
          templates: previous.templates,
          reason: 'restore v4',
        }),
      })
    )
    expect(state.active.value?.version).toBe(7)
  })

  it('retains a conflicting draft instead of retrying against a different version', async () => {
    vi.mocked(apiRequestJson).mockResolvedValueOnce([active])
    const state = setup(() => usePrompts(ref<NodeId>('diagram')))
    await vi.waitFor(() => expect(state.active.value?.version).toBe(5))
    state.template.value = 'draft'
    state.reason.value = 'update'
    vi.mocked(apiRequest).mockResolvedValueOnce(new Response(null, { status: 409 }))
    await state.save()
    expect(state.conflict.value).toBe(true)
    expect(state.template.value).toBe('draft')
    expect(state.canPublish.value).toBe(false)
  })
})
