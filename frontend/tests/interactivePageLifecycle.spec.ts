import { createApp, h, nextTick, ref } from 'vue'

import { createPinia, disposePinia } from 'pinia'

import { expect, it, vi } from 'vitest'

import InteractivePageStudio from '@/interactivePages/InteractivePageStudio.vue'
import { useTeachingWorkspaceStore } from '@/interactivePages/workspaceSessions'
import { freshState } from '@/interactivePages/workspaceState'
import { useLLMResultsStore } from '@/stores'
import { authFetch } from '@/utils/api'
import { courseResourceShareUrl, saveLibraryCourseResource } from '@/utils/libraryCourseResources'

vi.mock('@/stores/auth', () => ({
  useAuthStore: () => ({ isAuthenticated: true, user: { id: 123, role: 'teacher' } }),
}))
vi.mock('@/components/common/I18nText.vue', () => ({
  default: { props: ['k'], template: '<span>{{ k }}</span>' },
}))
vi.mock('@/composables/core/useFeatureFlags', () => ({
  useFeatureFlags: () => ({ featureAiCourseResource: canPublish }),
}))
vi.mock('@/composables/llm/useCanvasLlmModelNames', () => ({
  useCanvasLlmModelNames: () => ({ names: ref({}) }),
}))
vi.mock('@/composables/core/useLanguage', () => ({
  useLanguage: () => ({
    currentLanguage: ref('en'),
    promptLanguage: ref('en'),
    t: (key: string) => key,
  }),
}))
vi.mock('@/composables/diagram/useDiagramSession', () => ({
  useDiagramSession: () => ({
    title: 'Solar system',
    type: 'mindmap',
    data: { nodes: [{ id: 'topic', text: 'Solar system', type: 'topic' }] },
    getSpecForSave: () => ({}),
  }),
}))
vi.mock('@/utils/api', () => ({ authFetch: vi.fn() }))
vi.mock(import('@/utils/libraryCourseResources'), async (original) => ({
  ...(await original()),
  saveLibraryCourseResource: vi.fn(),
}))

const canPublish = ref(false)

function mountStudio(id: string | null = null) {
  sessionStorage.clear()
  canPublish.value = false
  HTMLDialogElement.prototype.showModal = function () {
    this.open = true
  }
  HTMLDialogElement.prototype.close = function () {
    this.open = false
  }
  const visible = ref(true)
  const diagramId = ref(id)
  const pinia = createPinia()
  const app = createApp(() =>
    h(InteractivePageStudio, { visible: visible.value, diagramId: diagramId.value })
  )
  const container = document.body.appendChild(document.createElement('div'))
  app.use(pinia).mount(container)
  return {
    visible,
    diagramId,
    pinia,
    dispose() {
      app.unmount()
      disposePinia(pinia)
      container.remove()
      vi.restoreAllMocks()
    },
  }
}

function click(selector: string) {
  const button = document.querySelector<HTMLButtonElement>(selector)
  if (!button || button.disabled) throw new Error(`Missing enabled button: ${selector}`)
  button.click()
}

async function attach(name: string, contents: string) {
  const input = document.querySelector<HTMLInputElement>('.tools input[type=file]')
  if (!input) throw new Error('No attachment field')
  Object.defineProperty(input, 'files', { configurable: true, value: [new File([contents], name)] })
  input.dispatchEvent(new Event('change'))
  await nextTick()
  await vi.waitFor(() => expect(document.querySelector('textarea')?.disabled).toBe(false))
}

function connectorList(url: string) {
  return url.includes('/connectors') && !url.includes('/catalog')
    ? Response.json({ items: [], total: 0 })
    : undefined
}

function mockOperations() {
  const plans: { instruction: string; previous: string; outline: string; model: string }[] = []
  const template = '<html><head></head><body><div id="app"></div></body></html>'
  vi.mocked(authFetch)
    .mockReset()
    .mockImplementation(async (url, init) => {
      const listed = connectorList(url)
      if (listed) return listed
      if (url.endsWith('/canvas-template')) return new Response(template)
      if (init?.method === 'PUT') {
        const { title, version } = JSON.parse(String(init.body))
        return Response.json({ id: url.split('/').pop(), version: version + 1, title })
      }
      if (!url.endsWith('/page/stream')) throw new Error(`Unexpected request: ${url}`)
      const plan = JSON.parse(String(init?.body))
      plans.push(plan)
      const html = `<html><title>${plan.instruction}</title><body>Page ${plans.length}</body></html>`
      const page = { event: 'page', html }
      return new Response(`data: ${JSON.stringify(page)}\n\n`, {
        headers: { 'Content-Type': 'text/event-stream' },
      })
    })
  return plans
}

async function submitPrompt(text: string) {
  const prompt = document.querySelector('textarea')
  if (!prompt || prompt.disabled) throw new Error('Missing enabled prompt')
  prompt.value = text
  prompt.dispatchEvent(new Event('input'))
  await nextTick()
  prompt.dispatchEvent(new KeyboardEvent('keydown', { key: 'Enter', ctrlKey: true }))
  await nextTick()
  return prompt
}

async function send(text: string) {
  const prompt = await submitPrompt(text)
  await vi.waitFor(() => {
    expect(document.querySelector<HTMLIFrameElement>('iframe.preview')?.srcdoc).toContain(
      `<title>${text}</title>`
    )
    expect(prompt.disabled).toBe(false)
  })
}

it('offers a library link per revision, accepts a later request and never sends links to the model', async () => {
  const plans = mockOperations()
  const publish = vi.mocked(saveLibraryCourseResource).mockReset().mockResolvedValue({
    id: 'one',
    title: 'Mars',
    filename: 'Mars.html',
    byte_size: 100,
    share_token: 'share',
    share_path: '/c/share',
    share_expires_at: '2099-01-01T00:00:00Z',
    created_at: '',
    updated_at: '',
  })
  const { dispose } = mountStudio()
  const clipboard = Object.getOwnPropertyDescriptor(navigator, 'clipboard')
  const writeText = vi.fn().mockResolvedValue(undefined)
  Object.defineProperty(navigator, 'clipboard', { configurable: true, value: { writeText } })
  try {
    canPublish.value = true
    await nextTick()
    await submitPrompt('保存到成果库')
    expect(document.querySelector('.problem')?.textContent).toContain('canvas.web.needPage')
    expect(plans).toHaveLength(0)
    await send('Mars')
    expect(document.querySelector('.agent')?.textContent).toContain('canvas.web.askSave')
    click('.save-offer button:last-child')
    await nextTick()
    expect(document.querySelector('.save-offer')).toBeNull()
    expect(publish).not.toHaveBeenCalled()
    const prompt = await submitPrompt('请帮我把这个网页保存到平台，并给我链接')
    const link = () => document.querySelector<HTMLAnchorElement>('.publication a')
    await vi.waitFor(() => expect(link()?.href).toBe(courseResourceShareUrl('/c/share')))
    expect(link()?.textContent).toBe(link()?.href)
    expect(link()?.target).toBe('_blank')
    expect(prompt.value).toBe('')
    expect(document.querySelector('.publication time')?.getAttribute('datetime')).toBe(
      '2099-01-01T00:00:00Z'
    )
    click('.publication button')
    await vi.waitFor(() => expect(writeText).toHaveBeenCalledWith(link()?.href))
    await vi.waitFor(() => expect(prompt.disabled).toBe(false))
    await submitPrompt('save it to the platform')
    await vi.waitFor(() => expect(prompt.disabled).toBe(false))
    expect(publish).toHaveBeenCalledOnce()
    expect(plans).toHaveLength(1)
    await send('Make the headings larger')
    expect(document.querySelectorAll('.publication')).toHaveLength(1)
    expect(JSON.stringify(plans[1])).not.toContain('/c/share')
    click('.save-offer .primary')
    await vi.waitFor(() => expect(document.querySelectorAll('.publication')).toHaveLength(2))
    expect(await publish.mock.calls[1][0].file.text()).toContain('Page 2')
  } finally {
    if (clipboard) Object.defineProperty(navigator, 'clipboard', clipboard)
    else Reflect.deleteProperty(navigator, 'clipboard')
    dispose()
  }
})

it('allows exactly the text budget without a diagram and rejects invalid or overflowing files', async () => {
  const plans = mockOperations()
  const { dispose } = mountStudio()
  try {
    await nextTick()
    click('.chip [aria-label="common.delete"]')
    await nextTick()
    for (const [name, text] of [
      ['empty.md', ' '],
      ['data.txt', '\0'],
      ['bad.pdf', 'text'],
    ]) {
      await attach(name, text)
      expect(document.querySelector('.problem')?.textContent).toContain(
        'canvas.web.invalidResource'
      )
      expect(document.querySelector('.chip')).toBeNull()
    }
    const body = 'x'.repeat(20000 - 'notes.md\n'.length)
    await attach('notes.md', body)
    expect(document.querySelector('.chip')?.textContent).toContain('notes.md')
    await attach('more.txt', 'Overflow')
    expect(document.querySelector('.problem')?.textContent).toContain('canvas.web.invalidResource')
    expect(document.querySelectorAll('.chip')).toHaveLength(1)
    await send('Explain')
    expect(plans[0].outline).toBe(`notes.md\n${body}`)
  } finally {
    dispose()
  }
})

it('leaves style and MindMate to the agent across new requests, revisions and branches', async () => {
  const plans = mockOperations()
  const { dispose } = mountStudio()
  try {
    await nextTick()
    expect(document.querySelector('.tools select')).toBeNull()
    expect(document.querySelector('.tools .model-trigger')).not.toBeNull()
    expect(document.querySelector('.mindmate select')).toBeNull()
    await send('Explain the diagram')
    await send('Use a warm watercolor style')
    expect(plans[1]).toMatchObject({ instruction: 'Use a warm watercolor style' })
    click('.turn .revision')
    await nextTick()
    await send('Design a practice activity')
    expect(plans).toHaveLength(3)
    for (const plan of plans) {
      expect(plan).not.toHaveProperty('mindmate')
      expect(plan).toMatchObject({ has_diagram: true, skill: '' })
    }
  } finally {
    dispose()
  }
})

it('restores the model, resources and preview of the chosen parent before branching', async () => {
  const plans = mockOperations()
  const { pinia, dispose } = mountStudio()
  try {
    await nextTick()
    const canvas = useLLMResultsStore(pinia)
    canvas.selectedModel = 'glm'
    await attach('lesson.md', 'The red planet')
    await send('Original')
    const original = document.querySelector<HTMLIFrameElement>('iframe.preview')
    expect(original?.getAttribute('sandbox')).toBe('allow-scripts')
    const html = original?.srcdoc
    expect(plans[0].outline).toContain('lesson.md\nThe red planet')
    expect(plans[0].model).toBe('glm')
    click('button.chip')
    canvas.selectedModel = 'doubao21'
    await nextTick()
    click('.model-trigger')
    await vi.waitFor(() =>
      expect(
        document
          .querySelector('dialog .studio-model-menu [aria-current="true"]')
          ?.getAttribute('data-llm')
      ).toBe('glm')
    )
    click('.studio-model-menu [data-llm="express"]')
    await nextTick()
    await send('Revised')
    expect(plans[1].outline).not.toContain('The red planet')
    expect(plans[1]).toMatchObject({ previous: html, model: 'express' })
    click('.inspector nav button:nth-child(2)')
    await nextTick()
    click('.listing button:nth-child(2)')
    await nextTick()
    expect(document.querySelector<HTMLIFrameElement>('iframe.preview')?.srcdoc).toBe(html)
    expect(document.querySelector('button.chip')?.textContent).toContain('lesson.md')
    expect(document.querySelector('.model-trigger')?.getAttribute('data-llm')).toBe('glm')
    await send('Branch')
    expect(plans[2]).toMatchObject({ previous: html, model: 'glm', outline: plans[0].outline })
    expect(canvas.canvasModelChoice).toBe('doubao21')
    click('.draft')
    await nextTick()
    expect(document.querySelector('.preview')?.shadowRoot?.querySelector('h1')?.textContent).toBe(
      'Solar system'
    )
    await send('Fresh')
    expect(plans[3].previous).toBe('')
  } finally {
    dispose()
  }
})

it('downloads the displayed draft and generated page, and handles failed and successful uploads', async () => {
  const plans = mockOperations()
  const create = vi
    .spyOn(URL, 'createObjectURL')
    .mockReturnValueOnce('blob:draft')
    .mockReturnValue('blob:page')
  const revoke = vi.spyOn(URL, 'revokeObjectURL').mockImplementation(() => {})
  const downloads: string[] = []
  vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(function (
    this: HTMLAnchorElement
  ) {
    downloads.push(`${this.download} ${this.href}`)
  })
  const publish = vi.mocked(saveLibraryCourseResource).mockReset()
  const { dispose } = mountStudio()
  try {
    await nextTick()
    click('.below button:last-child')
    await nextTick()
    expect(document.querySelector('.actions .primary')).toBeNull()
    vi.mocked(authFetch).mockResolvedValueOnce(new Response(null, { status: 503 }))
    click('.actions button')
    await vi.waitFor(() =>
      expect(document.querySelector('.problem')?.textContent).toContain('canvas.web.exportFailed')
    )
    expect(create).not.toHaveBeenCalled()
    click('.actions button')
    await vi.waitFor(() => expect(downloads).toEqual(['Solar system.html blob:draft']))
    expect(await (create.mock.calls[0][0] as File).text()).toContain('mg-presentation-data')
    await send('Mars: Quiz')
    const html = document.querySelector<HTMLIFrameElement>('iframe.preview')?.srcdoc
    expect(document.querySelector('.save-offer')).toBeNull()
    await submitPrompt('Save to platform')
    expect(document.querySelector('.problem')?.textContent).toContain(
      'canvas.web.libraryUnavailable'
    )
    expect(plans).toHaveLength(1)
    expect(publish).not.toHaveBeenCalled()
    click('.actions button')
    expect(downloads[1]).toBe('Mars- Quiz.html blob:page')
    expect(await (create.mock.calls[1][0] as File).text()).toBe(html)
    canPublish.value = true
    await nextTick()
    publish.mockResolvedValueOnce(null)
    click('.actions .primary')
    await vi.waitFor(() =>
      expect(document.querySelector('.problem')?.textContent).toContain(
        'sidebar.resource.courseResourceUploadFailed'
      )
    )
    publish.mockResolvedValueOnce({
      id: 'saved',
      title: 'Mars: Quiz',
      filename: 'Quiz.html',
      byte_size: 50,
      share_token: 'test',
      share_path: '/c/test',
      created_at: '',
      updated_at: '',
    })
    click('.actions .primary')
    await vi.waitFor(() =>
      expect(document.querySelector('.status')?.textContent).toContain('canvas.web.saved')
    )
    expect(publish.mock.calls[1][0]).toMatchObject({ title: 'Mars: Quiz', workspace: true })
    expect(await publish.mock.calls[1][0].file.text()).toBe(html)
    expect(plans).toHaveLength(1)
  } finally {
    dispose()
  }
  expect(revoke.mock.calls).toEqual([['blob:draft'], ['blob:page']])
})

it('unlocks the original editor when a new diagram supersedes a history load', async () => {
  const late = Promise.withResolvers<Response>()
  const entry = { id: 'external', title: 'Remote', version: 1, updated_at: '' }
  const api = vi.mocked(authFetch).mockReset()
  api.mockImplementation(async (url) => {
    const listed = connectorList(url)
    if (listed) return listed
    if (url.includes('/tasks/other'))
      return Response.json({ ...entry, id: 'other', state: freshState(null) })
    return late.promise
  })
  const { diagramId, pinia, dispose } = mountStudio('A')
  try {
    await nextTick()
    const store = useTeachingWorkspaceStore(pinia)
    const first = store.active
    void store.open(entry)
    await vi.waitFor(() =>
      expect(api.mock.calls.some(([url]) => url.includes('/tasks/external'))).toBe(true)
    )
    sessionStorage.setItem('mg:teaching:123:diagram:B', 'other')
    diagramId.value = 'B'
    await vi.waitFor(() => expect(store.active?.current.value?.id).toBe('other'))
    expect(api.mock.calls.find(([url]) => url.includes('/tasks/'))?.[1]?.signal?.aborted).toBe(true)
    diagramId.value = 'A'
    await nextTick()
    expect(store.active).toBe(first)
    expect(document.querySelector('textarea')?.disabled).toBe(false)
    late.resolve(Response.json({ ...entry, state: freshState(null) }))
    await late.promise
    await nextTick()
    expect(store.active).toBe(first)
    expect(document.querySelector('.chip')?.textContent).toContain('Solar system')
  } finally {
    late.resolve(new Response(null, { status: 404 }))
    dispose()
  }
})

it('disposes minimized preview and picker resources without losing task or playback', async () => {
  const pending = Promise.withResolvers<Response>()
  const api = vi
    .mocked(authFetch)
    .mockReset()
    .mockImplementation(async (url) => connectorList(url) ?? pending.promise)
  const { visible, pinia, dispose } = mountStudio()
  try {
    await nextTick()
    const store = useTeachingWorkspaceStore(pinia)
    const task = store.active
    document.querySelector<HTMLButtonElement>('.below button:last-child')?.click()
    await nextTick()
    const root = document.querySelector('.preview')?.shadowRoot
    root?.querySelector<HTMLButtonElement>('.start')?.click()
    expect(task?.playback.value?.index).toBe(1)
    document.querySelector<HTMLButtonElement>('[aria-label="canvas.web.installed"]')?.click()
    await nextTick()
    const signal = api.mock.calls.find(([url]) => url.includes('/skills?'))?.[1]?.signal
    expect(signal?.aborted).toBe(false)
    visible.value = false
    await nextTick()
    expect(signal?.aborted).toBe(true)
    expect(document.querySelector('.picker')).toBeNull()
    expect(document.querySelector('.teaching')).toBeNull()
    expect(root?.childNodes).toHaveLength(0)
    visible.value = true
    await nextTick()
    expect(store.active).toBe(task)
    expect(document.querySelector('.preview')?.shadowRoot?.querySelector('h2')?.textContent).toBe(
      'Solar system'
    )
    expect(document.querySelector('.picker')).toBeNull()
  } finally {
    pending.resolve(Response.json({ items: [], total: 0 }))
    dispose()
  }
})

it('keeps live steps across minimize, stops the reader and retries only on a new send', async () => {
  const cancel = vi.fn()
  let stream!: ReadableStreamDefaultController<Uint8Array>
  const first = new ReadableStream<Uint8Array>({
    start(controller) {
      stream = controller
    },
    cancel,
  })
  const emit = (data: unknown) =>
    stream.enqueue(new TextEncoder().encode(`data: ${JSON.stringify(data)}\n\n`))
  const result = { event: 'page', title: 'Mars', html: '<html><body>Mars</body></html>' }
  const headers = { 'Content-Type': 'text/event-stream' }
  let posts = 0
  const snapshots: Record<string, unknown>[] = []
  vi.mocked(authFetch)
    .mockReset()
    .mockImplementation(async (url, init) => {
      const listed = connectorList(url)
      if (listed) return listed
      if (init?.method === 'PUT') {
        const { state, title, version } = JSON.parse(String(init.body))
        snapshots.push(state)
        return Response.json({ id: url.split('/').pop(), title, version: version + 1 })
      }
      posts++
      return new Response(posts === 1 ? first : `data: ${JSON.stringify(result)}\n\n`, { headers })
    })
  const { visible, pinia, dispose } = mountStudio()
  try {
    await nextTick()
    const task = useTeachingWorkspaceStore(pinia).active
    if (!task) throw new Error('No task')
    task.state.value.prompt = 'Teach Mars'
    const pending = task.generate()
    await task.generate()
    await vi.waitFor(() => expect(posts).toBe(1))
    expect(snapshots[0].pendingGeneration).toBeTruthy()
    emit({ event: 'tool', name: 'read_prompt' })
    emit({ event: 'tool', name: 'read_diagram' })
    emit({ event: 'tool', name: 'read_prompt' })
    emit({ event: 'text', text: 'not a status' })
    await vi.waitFor(() =>
      expect(document.querySelector('.thinking-toggle')?.getAttribute('aria-expanded')).toBe(
        'false'
      )
    )
    expect(document.querySelector('.thinking-toggle .elapsed')).toBeTruthy()
    expect(document.querySelector('.steps')).toBeNull()
    click('.thinking-toggle')
    await vi.waitFor(() => expect(document.querySelectorAll('.steps li')).toHaveLength(2))
    click('.thinking-toggle')
    expect(document.querySelector('.bubble')?.textContent).toContain('Teach Mars')
    expect(document.querySelector('.progress')?.textContent).toContain('canvas.web.agent.building')
    visible.value = false
    await nextTick()
    emit({ event: 'tool', name: 'read_skill' })
    emit({ event: 'text', text: 'retrying' })
    visible.value = true
    await vi.waitFor(() =>
      expect(document.querySelector('.progress')?.textContent).toContain(
        'canvas.web.agent.retrying'
      )
    )
    expect(document.querySelector('.steps')).toBeNull()
    click('.thinking-toggle')
    await nextTick()
    expect(document.querySelectorAll('.steps li')).toHaveLength(3)
    expect(snapshots).toHaveLength(1)
    document.querySelector<HTMLButtonElement>('.stop')?.click()
    await pending
    expect(cancel).toHaveBeenCalledOnce()
    expect(snapshots[1].pendingGeneration).toBeUndefined()
    expect(snapshots[1].messages).toMatchObject([
      { text: 'Teach Mars' },
      { status: 'stopped', tools: ['read_prompt', 'read_diagram', 'read_skill'] },
    ])
    expect(document.querySelector('textarea')?.value).toBe('Teach Mars')
    expect(document.querySelector('.progress')).toBeNull()
    expect(posts).toBe(1)
    await task.generate()
    expect(posts).toBe(2)
    expect(task.state.value.revisions).toHaveLength(1)
    expect(document.querySelectorAll('.turn')).toHaveLength(2)
    expect(document.querySelector('.turn:last-child .revision')?.textContent).toContain('Mars')
    expect(snapshots[3].pendingGeneration).toBeUndefined()
  } finally {
    dispose()
  }
})

it('cancels during preparation, ignores a stale response and saves a disconnected retry', async () => {
  const preparation = Promise.withResolvers<Response>()
  const stale = Promise.withResolvers<Response>()
  const latest = Promise.withResolvers<Response>()
  const posts = [stale, latest]
  const snapshots: Record<string, unknown>[] = []
  const api = vi
    .mocked(authFetch)
    .mockReset()
    .mockImplementation(async (url, init) => {
      const listed = connectorList(url)
      if (listed) return listed
      if (init?.method !== 'PUT') {
        const response = posts.shift()
        if (!response) throw new Error('Unexpected repeated POST')
        return response.promise
      }
      const { state, title, version } = JSON.parse(String(init.body))
      snapshots.push(state)
      return version === 0
        ? preparation.promise
        : Response.json({ id: url.split('/').pop(), title, version: version + 1 })
    })
  const { pinia, dispose } = mountStudio()
  try {
    await nextTick()
    const task = useTeachingWorkspaceStore(pinia).active
    if (!task) throw new Error('No task')
    task.state.value.prompt = 'First'
    const cancelled = task.generate()
    task.cancel()
    const id = api.mock.calls
      .find(([, init]) => init?.method === 'PUT')?.[0]
      .split('/')
      .pop()
    preparation.resolve(Response.json({ id, version: 1, title: 'First' }))
    await cancelled
    expect(posts).toHaveLength(2)
    expect(snapshots[1].pendingGeneration).toBeUndefined()

    const first = task.generate()
    await vi.waitFor(() => expect(posts).toHaveLength(1))
    task.cancel()
    task.state.value.prompt = 'Second'
    const second = task.generate()
    await vi.waitFor(() => expect(posts).toHaveLength(0))
    const headers = { 'Content-Type': 'text/event-stream' }
    const html = '<html><body>First</body></html>'
    stale.resolve(new Response(`data: ${JSON.stringify({ event: 'page', html })}\n\n`, { headers }))
    await first
    expect(task.busy.value).toBe('generate')
    expect(task.state.value.pendingGeneration).toBeTruthy()
    expect(task.state.value.revisions).toHaveLength(0)
    latest.resolve(new Response('data: {"event":"tool","name":"read_skill"}\n\n', { headers }))
    await second
    expect(task.state.value.prompt).toBe('Second')
    expect(task.state.value.pendingGeneration).toBeUndefined()
    expect(task.state.value.revisions).toHaveLength(0)
    expect(task.busy.value).toBe('')
    expect(snapshots[snapshots.length - 1].messages).toMatchObject([
      { text: 'First' },
      { status: 'stopped' },
      { text: 'First' },
      { status: 'stopped' },
      { text: 'Second' },
      { status: 'failed', tools: ['read_skill'] },
    ])
    expect(api.mock.calls.filter(([, init]) => init?.method === 'POST')).toHaveLength(2)
  } finally {
    dispose()
  }
})
