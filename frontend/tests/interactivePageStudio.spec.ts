import { createApp, h, nextTick, ref } from 'vue'

import { createPinia, disposePinia } from 'pinia'

import { strToU8, zipSync } from 'fflate'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import InteractivePageStudio from '@/interactivePages/InteractivePageStudio.vue'
import TeachingWorkspacePage from '@/interactivePages/TeachingWorkspacePage.vue'
import { useTeachingWorkspaceStore } from '@/interactivePages/workspaceSessions'
import {
  buildPlanRequest,
  compactState,
  freshState,
  restoreState,
} from '@/interactivePages/workspaceState'
import { authFetch } from '@/utils/api'
import { saveLibraryCourseResource } from '@/utils/libraryCourseResources'

vi.mock('@/stores/auth', () => ({
  useAuthStore: () => ({
    isAuthenticated: true,
    get user() {
      return { id: owner.value, role: 'teacher' }
    },
  }),
}))
vi.mock('@/components/common/I18nText.vue', () => ({
  default: { props: ['k'], template: '<span>{{ k }}</span>' },
}))
vi.mock('@/composables/core/useFeatureFlags', () => ({
  useFeatureFlags: () => ({ featureAiCourseResource: ref(true) }),
}))
vi.mock('@/composables/llm/useCanvasLlmModelNames', () => ({
  useCanvasLlmModelNames: () => ({ names: ref({}) }),
}))
vi.mock('@/composables/core/useLanguage', () => ({
  useLanguage: () => ({
    currentLanguage: ref('zh'),
    promptLanguage: ref('en'),
    t: (key: string, params?: Record<string, string>) =>
      params ? Object.values(params).join(' ') : key,
  }),
}))
vi.mock('@/composables/diagram/useDiagramSession', () => ({
  useDiagramSession: () => ({
    get title() {
      return canvasTitle.value
    },
    type: 'mindmap',
    get data() {
      return canvasTitle.value
        ? {
            nodes: [
              { id: 'topic', text: 'Solar system', type: 'topic' },
              { id: 'planet', text: 'Mars', type: 'branch' },
            ],
            connections: [{ id: 'edge', source: 'topic', target: 'planet' }],
          }
        : null
    },
    getSpecForSave: () => ({ topic: 'Solar system', privateMetadata: 'not for the planner' }),
  }),
}))
vi.mock('@/utils/api', () => ({ authFetch: vi.fn() }))
vi.mock(import('@/utils/libraryCourseResources'), async (original) => ({
  ...(await original()),
  saveLibraryCourseResource: vi.fn(),
}))

const plan = {
  title: 'Explore Mars',
  subtitle: '',
  slides: [{ layout: 'question', title: 'Which planet?', items: ['Mars'], notes: '' }],
}
const page = {
  title: 'Explore Mars',
  html: '<!doctype html><html><head><title>Explore Mars</title></head><body><h1>Explore Mars</h1><script>document.body.dataset.ready="1"</script></body></html>',
}
function pageResponse(result = page) {
  const events = [
    { event: 'tool', name: 'read_prompt' },
    { event: 'text', text: 'building' },
    { event: 'text', text: 'ready' },
    { event: 'page', ...result },
  ]
  return new Response(events.map((data) => `data: ${JSON.stringify(data)}\n\n`).join(''), {
    headers: { 'Content-Type': 'text/event-stream; charset=utf-8' },
  })
}
const api = vi.mocked(authFetch)
const publish = vi.mocked(saveLibraryCourseResource)
let app: ReturnType<typeof createApp> | undefined
let pinia: ReturnType<typeof createPinia>
const visible = ref(true)
const owner = ref(7)
const canvasTitle = ref('Solar system')
const diagramId = ref<string | null>(null)
const generating = ref(false)

async function mount(modal = false) {
  app?.unmount()
  document.body.replaceChildren()
  visible.value = true
  diagramId.value = null
  generating.value = false
  app = createApp({
    render: () =>
      modal
        ? h(InteractivePageStudio, {
            visible: visible.value,
            diagramId: diagramId.value,
            onClose: () => {
              visible.value = false
            },
            onGenerating: (value: boolean) => {
              generating.value = value
            },
          })
        : h(TeachingWorkspacePage),
  })
  app.use(pinia).mount(document.body.appendChild(document.createElement('div')))
  await nextTick()
}

function click(selector: string) {
  const button = document.querySelector<HTMLButtonElement>(selector)
  expect(button, selector).not.toBeNull()
  expect(button?.disabled, selector).toBe(false)
  button?.click()
}

async function input(text: string, selector = 'textarea') {
  const field = document.querySelector<HTMLInputElement | HTMLTextAreaElement>(selector)
  if (!field) throw new Error(`Missing input: ${selector}`)
  field.value = text
  field.dispatchEvent(new Event('input'))
  await nextTick()
}

function previewTitle() {
  const frame = document.querySelector<HTMLIFrameElement>('iframe.preview')
  const title = frame?.srcdoc.match(/<title>(.*?)<\/title>/)?.[1]
  return title || document.querySelector('.preview')?.shadowRoot?.querySelector('h1')?.textContent
}

function requests() {
  return api.mock.calls
    .filter(([path]) => path.endsWith('/page/stream'))
    .map(([, init]) => JSON.parse(String(init?.body)))
}

function snapshots() {
  return api.mock.calls
    .filter(([path, init]) => path.includes('/tasks/') && init?.method === 'PUT')
    .map(([, init]) => JSON.parse(String(init?.body)))
}

beforeEach(() => {
  pinia = createPinia()
  owner.value = 7
  canvasTitle.value = 'Solar system'
  sessionStorage.clear()
  HTMLDialogElement.prototype.showModal = function () {
    this.open = true
  }
  HTMLDialogElement.prototype.close = function () {
    this.open = false
  }
  publish.mockReset().mockResolvedValue({
    id: 'one',
    title: plan.title,
    filename: 'Mars.html',
    byte_size: 1000,
    share_token: 'share',
    share_path: '/c/share',
    created_at: '',
    updated_at: '',
  })
  const saved = new Map<string, { title: string; version: number; state: unknown }>()
  const installed: unknown[] = []
  api.mockReset().mockImplementation(async (path, options) => {
    const route = path.replace('/api/interactive-pages/', '')
    if (route.startsWith('tasks?')) {
      const q = new URLSearchParams(route.split('?')[1]).get('q')?.toLowerCase() || ''
      const items = [...saved.values()].filter((row) => row.title.toLowerCase().includes(q))
      return Response.json({ items, total: items.length })
    }
    if (route.startsWith('tasks/')) {
      const id = route.split('/')[1].split('?')[0]
      if (options?.method === 'PUT') {
        const { title, version, state } = JSON.parse(String(options.body))
        if (version !== (saved.get(id)?.version ?? 0)) return new Response(null, { status: 409 })
        const item = {
          id: route.split('/')[1],
          version: version + 1,
          title,
          updated_at: '2026-12-26T04:00:00Z',
        }
        saved.set(id, { ...item, state })
        return Response.json(item)
      }
      if (options?.method === 'DELETE') {
        if (!route.endsWith(`?version=${saved.get(id)?.version}`))
          return new Response(null, { status: 409 })
        saved.delete(id)
        return new Response(null, { status: 204 })
      }
      return saved.has(id) ? Response.json(saved.get(id)) : new Response(null, { status: 404 })
    }
    if (route === 'skills' || route.startsWith('skills?'))
      return Response.json({ items: installed, total: installed.length })
    if (route.startsWith('skills/')) {
      const skill = { ...JSON.parse(String(options?.body)), id: route.split('/')[1] }
      installed.push(skill)
      return Response.json(skill)
    }
    if (route === 'catalog' || route === 'catalog?q=slide%20design') {
      return Response.json({
        items: [
          {
            slug: 'style',
            version: '1.0.0',
            publisher: 'Design',
            name: 'Design kit',
            description: 'Typography',
          },
        ],
      })
    }
    if (route === 'catalog/style/download?version=1.0.0') {
      return new Response(
        new Uint8Array(zipSync({ 'SKILL.md': strToU8('# Typography\nLarge titles') }))
      )
    }
    if (route === 'page/stream') {
      return JSON.parse(String(options?.body)).instruction === 'Fail'
        ? new Response(null, { status: 502 })
        : pageResponse()
    }
    if (route === 'canvas-template')
      return new Response('<html><head></head><body><div id="app"></div></body></html>')
    throw new Error(`Unexpected API request: ${path}`)
  })
})

afterEach(() => {
  app?.unmount()
  app = undefined
  disposePinia(pinia)
  vi.restoreAllMocks()
  vi.useRealTimers()
  document.body.replaceChildren()
})

describe('AI Teaching Workspace', () => {
  it('keeps a running generation alive across close and Escape, and saves its result while hidden', async () => {
    const response = Promise.withResolvers<Response>()
    await mount(true)
    const dialog = document.querySelector<HTMLDialogElement>('.studio')
    expect(dialog?.open).toBe(true)
    await input('Make a classroom quiz')
    const handler = api.getMockImplementation()
    if (!handler) throw new Error('Missing API mock')
    api.mockImplementation((url, init) =>
      url.endsWith('/page/stream') ? response.promise : handler(url, init)
    )
    click('.send')
    await vi.waitFor(() => expect(requests()).toHaveLength(1))
    const signal = api.mock.calls.find(([url]) => url.endsWith('/page/stream'))?.[1]?.signal
    expect(generating.value).toBe(true)
    click('.close-workspace')
    await nextTick()
    expect(dialog?.open).toBe(false)
    expect(signal?.aborted).toBe(false)
    diagramId.value = 'first-save'
    visible.value = true
    await nextTick()
    expect(dialog?.open).toBe(true)
    expect(document.querySelector('.progress')).toBeTruthy()
    dialog?.dispatchEvent(new Event('cancel', { cancelable: true }))
    await nextTick()
    expect(dialog?.open).toBe(false)
    response.resolve(pageResponse())
    await vi.waitFor(() => expect(snapshots()).toHaveLength(2))
    expect(snapshots()[1].state.revisions[0].html).toBe(page.html)
    expect(generating.value).toBe(false)
    visible.value = true
    await nextTick()
    expect(previewTitle()).toBe(plan.title)
    expect(requests()).toHaveLength(1)
    click('.inspector nav button:nth-child(2)')
    await input('Use a larger title')
    click('.close-workspace')
    await vi.waitFor(() => expect(snapshots()[2]?.state.prompt).toBe('Use a larger title'))
    visible.value = true
    await nextTick()
    expect(document.querySelector('.listing')?.textContent).toContain('Explore Mars.html')
    expect(document.querySelector('textarea')?.value).toBe('Use a larger title')
  })

  it('autosaves edits without blocking typing or allowing overlapping versions', async () => {
    vi.useFakeTimers()
    await mount()
    const first = Promise.withResolvers<Response>()
    api.mockReturnValueOnce(first.promise)
    await input('first draft')
    await vi.advanceTimersByTimeAsync(1200)
    expect(snapshots()).toHaveLength(1)
    expect(document.querySelector('textarea')?.disabled).toBe(false)
    await input('second draft')
    await vi.advanceTimersByTimeAsync(1500)
    expect(snapshots()).toHaveLength(1)
    const id = api.mock.calls[0][0].split('/').pop()
    api.mockResolvedValueOnce(Response.json({ id, version: 2, title: 'second draft' }))
    first.resolve(Response.json({ id, version: 1, title: 'first draft' }))
    await vi.advanceTimersByTimeAsync(10)
    expect(snapshots().map((item) => [item.version, item.state.prompt])).toEqual([
      [0, 'first draft'],
      [1, 'second draft'],
    ])
    expect(document.querySelector('.save-task')?.textContent).toContain('editor.savedSuccess')
    expect(requests()).toHaveLength(0)
  })

  it('flushes unsent edits on close, keeps the draft on reopen and filters dated history', async () => {
    await mount(true)
    await input('Start with a question')
    click('.close-workspace')
    await nextTick()
    expect(snapshots()[0].state.prompt).toBe('Start with a question')
    visible.value = true
    await nextTick()
    expect(document.querySelector('textarea')?.value).toBe('Start with a question')
    click('[aria-label="canvas.web.recent"]')
    await vi.waitFor(() =>
      expect(document.querySelector('.task-link time')?.textContent).toContain('2026')
    )
    await input('not in the list', '.history-search input')
    expect(document.querySelector('.history')?.textContent).toContain('canvas.web.noMatches')
    await input('SOLAR', '.history-search input')
    expect(document.querySelectorAll('.task-link')).toHaveLength(1)
    expect(snapshots()).toHaveLength(1)
  })

  it('generates from the modal with local and catalog skills, then resumes and publishes on the page', async () => {
    await mount(true)
    expect(document.querySelector('.chip')?.textContent).toContain('Solar system')
    expect(document.querySelector('.preview')).toBeNull()
    expect(api).not.toHaveBeenCalled()
    click('[aria-label="canvas.web.installed"]')
    await vi.waitFor(() =>
      expect(document.querySelector('.picker .imports button:enabled')).toBeTruthy()
    )
    const picker = document.querySelector('.picker input[type=file]') as HTMLInputElement
    Object.defineProperty(picker, 'files', {
      value: [new File(['# Astronomy\nUse a star chart palette'], 'SKILL.md')],
    })
    picker.dispatchEvent(new Event('change'))
    await vi.waitFor(() =>
      expect(document.querySelector('.skill')?.textContent).toContain('Astronomy')
    )
    click('.picker header button:nth-child(2)')
    await vi.waitFor(() =>
      expect(document.querySelector('.picker .results')?.textContent).toContain('Design kit')
    )
    await input('slide design', '.picker input[type=search]')
    click('.picker form button')
    await vi.waitFor(() =>
      expect(document.querySelector('.picker .results')?.textContent).toContain('Design kit')
    )
    click('.picker .row button')
    await vi.waitFor(() => expect(document.querySelectorAll('.skill')).toHaveLength(2))
    click('.picker .close')
    await input('Ask the class')
    const model = document.querySelector('.model-trigger')
    expect(model?.getAttribute('data-llm')).toBe('express')
    expect(model?.querySelector('img')).not.toBeNull()
    click('.model-trigger')
    await vi.waitFor(() => expect(document.querySelector('.studio-model-menu')).not.toBeNull())
    const options = [...document.querySelectorAll<HTMLElement>('.studio-model-menu [data-llm]')]
    expect(options.map((option) => option.dataset.llm)).toEqual([
      'express',
      'qwen3.8-flash',
      'qwen3-max',
      'kimi',
      'doubao21',
    ])
    expect(options[0].getAttribute('aria-current')).toBe('true')
    expect(options[0].querySelector('small')?.textContent).toBeTruthy()
    options[2].click()
    await nextTick()
    expect(model?.getAttribute('data-llm')).toBe('qwen3-max')
    click('.send')
    await vi.waitFor(() => expect(previewTitle()).toBe(plan.title))
    expect(requests()[0]).toMatchObject({
      language: 'en',
      instruction: 'Ask the class',
      skill: expect.stringContaining('star chart'),
      outline: expect.stringContaining('Mars'),
      previous: '',
      model: 'qwen3-max',
    })
    expect(requests()[0].skill).toContain('Large titles')
    expect(JSON.stringify(requests()[0])).not.toContain('not for the planner')

    await mount()
    expect(document.querySelector('.chip')?.textContent).toContain('Solar system')
    click('[aria-label="canvas.web.recent"]')
    await vi.waitFor(() =>
      expect(document.querySelector('.task-link')?.textContent).toContain('Solar system')
    )
    click('.task-link')
    await vi.waitFor(() => expect(document.querySelector('.history')).toBeNull())
    expect(previewTitle()).toBe(plan.title)
    expect(document.querySelectorAll('.skill')).toHaveLength(2)
    await input('Ask a second question')
    click('.send')
    await vi.waitFor(() => expect(document.querySelectorAll('.turn .revision')).toHaveLength(2))
    expect(requests()[1].previous).toBe(page.html)
    await input('Fail')
    click('.send')
    await vi.waitFor(() =>
      expect(document.querySelector('.problem')?.textContent).toContain('canvas.web.failed')
    )
    expect(previewTitle()).toBe(plan.title)
    click('.actions .primary')
    await vi.waitFor(() =>
      expect(document.querySelector('.status')?.textContent).toContain('canvas.web.saved')
    )
    const { file, workspace } = publish.mock.calls[0][0]
    expect(workspace).toBe(true)
    expect(restoreState(snapshots().pop().state).revisions[1].publication?.path).toBe('/c/share')
    const html = await file.text()
    expect(html).toBe(page.html)
    expect(html).toContain('Explore Mars')
    click('.revision')
    await nextTick()
    expect(previewTitle()).toBe('Solar system')
    expect(document.querySelectorAll('.skill')).toHaveLength(2)
  })

  it('starts with a topic alone and exports standalone interactive HTML without a canvas template', async () => {
    await mount()
    await input('Teach Mars')
    click('.send')
    await vi.waitFor(() => expect(previewTitle()).toBe(plan.title))
    expect(requests()[0].outline).toBe('Teach Mars')
    click('.actions .primary')
    await vi.waitFor(() => expect(publish).toHaveBeenCalledOnce())
    const html = await publish.mock.calls[0][0].file.text()
    expect(html).toBe(page.html)
    expect(html).toContain('<script>')
    expect(api.mock.calls.some(([url]) => url.endsWith('canvas-template'))).toBe(false)
  })

  it('retains the draft on a save conflict without starting a billable generation', async () => {
    await mount()
    await input('Explain Mars')
    api.mockResolvedValueOnce(new Response(null, { status: 409 }))
    click('.send')
    await vi.waitFor(() =>
      expect(document.querySelector('.problem')?.textContent).toContain('canvas.web.conflict')
    )
    expect(requests()).toHaveLength(0)
    expect(document.querySelector('textarea')?.value).toBe('Explain Mars')
    click('.problem button')
    await vi.waitFor(() => expect(document.querySelector('.save-task.saved')).toBeTruthy())
    expect(api.mock.calls[0][0]).not.toBe(api.mock.calls[1][0])
    expect(snapshots()[1]).toMatchObject({ version: 0, state: { prompt: 'Explain Mars' } })
  })

  it('hands a running task to the full page without aborting, replaying, or fetching a stale draft', async () => {
    const response = Promise.withResolvers<Response>()
    await mount(true)
    const handler = api.getMockImplementation()
    if (!handler) throw new Error('Missing API mock')
    api.mockImplementation((url, init) =>
      url.endsWith('/page/stream') ? response.promise : handler(url, init)
    )
    await input('Continue in the sidebar')
    click('.send')
    await vi.waitFor(() => expect(requests()).toHaveLength(1))
    const signal = api.mock.calls.find(([url]) => url.endsWith('/page/stream'))?.[1]?.signal
    await mount()
    expect(signal?.aborted).toBe(false)
    expect(document.querySelector('.progress')).toBeTruthy()
    response.resolve(pageResponse())
    await vi.waitFor(() => expect(previewTitle()).toBe(plan.title))
    expect(requests()).toHaveLength(1)
    expect(snapshots().map((item) => item.version)).toEqual([0, 1])
  })

  it('restores the saved task and pane across a fresh Pinia without caching lesson content in tab storage', async () => {
    await mount()
    await input('Private astronomy prompt')
    click('.send')
    await vi.waitFor(() => expect(previewTitle()).toBe(plan.title))
    click('.inspector nav button:nth-child(2)')
    await nextTick()
    expect(JSON.stringify(sessionStorage)).not.toContain('Private astronomy prompt')
    app?.unmount()
    app = undefined
    disposePinia(pinia)
    pinia = createPinia()
    await mount()
    await vi.waitFor(() =>
      expect(document.querySelector('.listing')?.textContent).toContain('Explore Mars.html')
    )
    expect(requests()).toHaveLength(1)
  })

  it('restores an interrupted prompt after reload without repeating generation', async () => {
    await mount()
    const response = Promise.withResolvers<Response>()
    const handler = api.getMockImplementation()
    if (!handler) throw new Error('Missing API mock')
    api.mockImplementation((url, init) =>
      url.endsWith('/page/stream') ? response.promise : handler(url, init)
    )
    await input('Interrupted Mars lesson')
    click('.send')
    await vi.waitFor(() => expect(requests()).toHaveLength(1))
    const signal = api.mock.calls.find(([url]) => url.endsWith('/page/stream'))?.[1]?.signal
    app?.unmount()
    app = undefined
    disposePinia(pinia)
    expect(signal?.aborted).toBe(true)
    response.resolve(pageResponse())
    pinia = createPinia()
    await mount()
    await vi.waitFor(() =>
      expect(document.querySelector('.problem')?.textContent).toContain('canvas.web.interrupted')
    )
    expect(document.querySelector('textarea')?.value).toBe('Interrupted Mars lesson')
    expect(document.querySelector('.turn')?.textContent).toContain('canvas.web.agent.stopped')
    expect(document.querySelector('.progress')).toBeNull()
    expect(requests()).toHaveLength(1)
    expect(snapshots()).toHaveLength(1)
  })

  it('retries the identical snapshot on transient failure and never retries the planner', async () => {
    vi.useFakeTimers()
    await mount()
    await input('Retry save')
    api.mockResolvedValueOnce(new Response(null, { status: 503 }))
    click('.send')
    await vi.advanceTimersByTimeAsync(700)
    expect(snapshots()[1]).toEqual(snapshots()[0])
    expect(api.mock.calls[0][0]).toEqual(api.mock.calls[1][0])
    expect(requests()).toHaveLength(1)
  })

  it('protects a newer version from stale deletion', async () => {
    await mount()
    await input('Versioned deletion')
    click('.save-task')
    await vi.waitFor(() => expect(document.querySelector('.save-task.saved')).toBeTruthy())
    const store = useTeachingWorkspaceStore(pinia)
    const task = store.active?.current.value
    if (!task) throw new Error('Missing saved task')
    vi.spyOn(window, 'confirm').mockReturnValue(true)
    expect(await store.remove({ ...task, version: task.version - 1 })).toBe(false)
    expect(store.active?.current.value?.id).toBe(task.id)
    expect(await store.remove(task)).toBe(true)
    expect(store.active?.current.value).toBeNull()
  })

  it('saves a conflict as a copy, reloads the original and deletes only the confirmed task', async () => {
    await mount()
    await input('Original')
    click('.save-task')
    await vi.waitFor(() => expect(document.querySelector('.save-task.saved')).toBeTruthy())
    await input('Independent copy')
    api.mockResolvedValueOnce(new Response(null, { status: 409 }))
    click('.save-task')
    await vi.waitFor(() => expect(document.querySelector('.problem button')).toBeTruthy())
    click('.problem button')
    await vi.waitFor(() => expect(document.querySelector('.save-task.saved')).toBeTruthy())
    expect(snapshots().map(({ version }) => version)).toEqual([0, 1, 0])
    click('.new-task')
    await vi.waitFor(() => expect(document.querySelector('textarea')?.value).toBe(''))
    click('.history-trigger')
    await vi.waitFor(() => expect(document.querySelectorAll('.task-row')).toHaveLength(2))
    click('.task-link')
    await vi.waitFor(() => expect(document.querySelector('textarea')?.value).toBe('Original'))
    click('.history-trigger')
    await vi.waitFor(() => expect(document.querySelector('.selected .delete')).toBeTruthy())
    vi.spyOn(window, 'confirm').mockReturnValueOnce(false).mockReturnValueOnce(true)
    click('.selected .delete')
    await nextTick()
    expect(api.mock.calls.some(([, init]) => init?.method === 'DELETE')).toBe(false)
    click('.selected .delete')
    await vi.waitFor(() => expect(document.querySelector('textarea')?.value).toBe(''))
    click('.history-trigger')
    await vi.waitFor(() => expect(document.querySelectorAll('.task-row')).toHaveLength(1))
    click('.task-link')
    await vi.waitFor(() =>
      expect(document.querySelector('textarea')?.value).toBe('Independent copy')
    )
    expect(requests()).toEqual([])
    expect(snapshots()).toHaveLength(3)
  })

  it('pages history and ignores a stale response after a different search', async () => {
    const slow = Promise.withResolvers<Response>()
    await mount()
    const task = { id: 'first', title: 'First', updated_at: '', version: 1 }
    const second = { ...task, id: 'second', title: 'Second' }
    api.mockResolvedValueOnce(Response.json({ items: [task], total: 2 }))
    click('.history-trigger')
    await vi.waitFor(() => expect(document.querySelector('.task-list > button')).toBeTruthy())
    api.mockResolvedValueOnce(Response.json({ items: [second], total: 2 }))
    click('.task-list > button')
    await vi.waitFor(() => expect(document.querySelectorAll('.task-link')).toHaveLength(2))
    expect(api.mock.calls[1][0]).toContain('offset=1')
    vi.useFakeTimers()
    api.mockReturnValueOnce(slow.promise)
    await input('First', '.history-search input')
    await vi.advanceTimersByTimeAsync(250)
    api.mockResolvedValueOnce(Response.json({ items: [second], total: 1 }))
    await input('Second', '.history-search input')
    await vi.advanceTimersByTimeAsync(250)
    expect(api.mock.calls[2][1]?.signal?.aborted).toBe(true)
    slow.resolve(Response.json({ items: [task], total: 1 }))
    await vi.advanceTimersByTimeAsync(1)
    expect(document.querySelector('.task-link')?.textContent).toContain('Second')
  })

  it('distinguishes first save from a library teardown and isolates the running diagram', async () => {
    await mount(true)
    const response = Promise.withResolvers<Response>()
    const handler = api.getMockImplementation()
    if (!handler) throw new Error('Missing API mock')
    api.mockImplementation((url, init) =>
      url.endsWith('/page/stream') ? response.promise : handler(url, init)
    )
    await input('Only for A')
    click('.send')
    await vi.waitFor(() => expect(requests()).toHaveLength(1))
    click('.close-workspace')
    diagramId.value = 'A'
    await nextTick()
    canvasTitle.value = ''
    diagramId.value = null
    await nextTick()
    diagramId.value = 'B'
    canvasTitle.value = 'Oceans'
    visible.value = true
    await nextTick()
    expect(document.querySelector('.chip')?.textContent).toContain('Oceans')
    expect(document.querySelector('textarea')?.value).toBe('')
    response.resolve(pageResponse())
    await vi.waitFor(() => expect(snapshots()).toHaveLength(2))
    expect(previewTitle()).toBeUndefined()
    click('.close-workspace')
    await nextTick()
    diagramId.value = 'A'
    canvasTitle.value = 'Solar system'
    visible.value = true
    await nextTick()
    expect(previewTitle()).toBe(plan.title)
    expect(requests()).toHaveLength(1)
  })

  it('aborts old account requests and ignores late results after an identity change', async () => {
    await mount()
    const response = Promise.withResolvers<Response>()
    const handler = api.getMockImplementation()
    if (!handler) throw new Error('Missing API mock')
    api.mockImplementation((url, init) =>
      url.endsWith('/page/stream') ? response.promise : handler(url, init)
    )
    await input('First teacher only')
    click('.send')
    await vi.waitFor(() => expect(requests()).toHaveLength(1))
    owner.value = 8
    await nextTick()
    expect(
      api.mock.calls.find(([path]) => path.endsWith('/page/stream'))?.[1]?.signal?.aborted
    ).toBe(true)
    response.resolve(pageResponse())
    await nextTick()
    expect(document.querySelector('textarea')?.value).toBe('')
    expect(previewTitle()).toBeUndefined()
    expect(snapshots()).toHaveLength(1)
  })

  it('keeps paid results after a concurrent edit and forks a fresh task without another plan', async () => {
    await mount()
    const handler = api.getMockImplementation()
    if (!handler) throw new Error('Missing API mock')
    api.mockImplementation((url, init) =>
      init?.method === 'PUT' && JSON.parse(String(init.body)).version === 1
        ? Promise.resolve(new Response(null, { status: 409 }))
        : handler(url, init)
    )
    await input('Save my answer')
    click('.send')
    await vi.waitFor(() =>
      expect(document.querySelector('.problem')?.textContent).toContain('canvas.web.conflict')
    )
    expect(previewTitle()).toBe(plan.title)
    click('.problem button')
    await vi.waitFor(() => expect(document.querySelector('.save-task.saved')).toBeTruthy())
    expect(snapshots()[2]).toMatchObject({
      version: 0,
      state: { revisions: [{ html: page.html }] },
    })
    expect(requests()).toHaveLength(1)
  })

  it('blocks oversized snapshots before generation and preserves old versions until explicit rollover', async () => {
    await mount()
    const session = useTeachingWorkspaceStore(pinia).active
    if (!session) throw new Error('No session')
    const deck = { ...plan, slides: [{ ...plan.slides[0], layout: 'question' as const }] }
    const selection = freshState(null).selection
    session.state.value.revisions = [
      {
        deck: { ...deck, subtitle: 'x'.repeat(5 * 1024 * 1024) },
        request: 'first',
        selection,
        parent: -1,
      },
      { deck, request: 'second', selection, parent: 0 },
    ]
    session.state.value.active = 1
    await input('A new question')
    click('.send')
    await vi.waitFor(() =>
      expect(document.querySelector('.problem')?.textContent).toContain('canvas.web.tooLarge')
    )
    expect(api).not.toHaveBeenCalled()
    expect(session.state.value.revisions).toHaveLength(2)
    expect(compactState({ ...session.state.value, active: -1 }, true).revisions).toMatchObject([
      { request: 'second', parent: -1 },
    ])
    vi.spyOn(window, 'confirm').mockReturnValue(true)
    click('.problem button')
    await vi.waitFor(() => expect(document.querySelector('.save-task.saved')).toBeTruthy())
    expect(snapshots()[0].state.revisions).toHaveLength(1)
    expect(snapshots()[0].state.revisions[0]).toMatchObject({ request: 'second', parent: -1 })
    expect(snapshots()[0].state.messages).toMatchObject([
      { role: 'user', text: 'second', parent: -1 },
      { role: 'assistant', revision: 0, status: 'ready' },
    ])
    expect(requests()).toHaveLength(0)
  })

  it('branches from the clicked output, then persists each prompt with its tool steps and page', async () => {
    await mount()
    const handler = api.getMockImplementation()
    if (!handler) throw new Error('Missing API mock')
    const revised = { title: 'Venus', html: '<html><title>Venus</title><body>Venus</body></html>' }
    api.mockImplementation((url, init) =>
      url.endsWith('/page/stream') && JSON.parse(String(init?.body)).instruction === 'Compare'
        ? Promise.resolve(pageResponse(revised))
        : handler(url, init)
    )
    await input('Mars')
    click('.send')
    await vi.waitFor(() => expect(previewTitle()).toBe(page.title))
    await input('Compare')
    click('.send')
    await vi.waitFor(() => expect(previewTitle()).toBe(revised.title))
    click('.turn .revision')
    await nextTick()
    expect(previewTitle()).toBe(page.title)
    await input('Quiz')
    click('.send')
    await vi.waitFor(() => expect(document.querySelectorAll('.turn .revision')).toHaveLength(3))
    expect(requests().map(({ previous }) => previous)).toEqual(['', page.html, page.html])
    expect(snapshots().pop().state.messages.slice(-2)).toEqual([
      { role: 'user', text: 'Quiz', parent: 0 },
      { role: 'assistant', tools: ['read_prompt'], status: 'ready', revision: 2 },
    ])
    expect(document.querySelector('.turn:last-child .revision')?.getAttribute('aria-current')).toBe(
      'true'
    )
    expect(document.querySelector('.turn:last-child .bubble')?.textContent).toContain('Quiz')
  })

  it('budgets guidance across three skills and rejects missing packages on resume', () => {
    const state = freshState(null)
    for (const id of ['A', 'B', 'C']) {
      state.packages.push({
        id,
        name: id,
        skill: { name: id, guidance: id.repeat(21000), styles: [] },
      })
      state.selection.skills.push({ id, preset: 0 })
    }
    const { skill } = buildPlanRequest(restoreState(state), 'zh')
    expect(skill.length).toBeLessThanOrEqual(24000)
    for (const id of ['A', 'B', 'C']) expect(skill).toContain(id.repeat(7000))
    state.packages.pop()
    expect(() => restoreState(state)).toThrow('Invalid workspace state')
  })
})
