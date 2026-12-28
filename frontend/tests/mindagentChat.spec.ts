import { createApp, effectScope, h, nextTick, ref, withDirectives } from 'vue'

import { afterEach, describe, expect, it, vi } from 'vitest'

import { sendTurn } from '@/mindagent/chatApi'
import { vMarkdown } from '@/mindagent/markdown'
import { useChat } from '@/mindagent/useChat'
import { authFetch } from '@/utils/api'

vi.mock('@/stores/ui', () => ({ useUIStore: () => ({ language: 'en', promptLanguage: 'en' }) }))
vi.mock('@/utils/api', () => ({ authFetch: vi.fn() }))
vi.mock('@/utils/apiClient', () => ({ parseApiErrorDetail: () => 'error' }))

const request = vi.mocked(authFetch)
const thread = { id: 'conversation', title: 'Plants', subject: 'Biology', updated_at: '2026-12-29' }
const done = 'data: {"event":"done"}\n\n'
const delta = 'data: {"event":"delta","text":"Roots"}\n\n'

afterEach(() => {
  request.mockReset()
})

describe('MindAgent conversation', () => {
  it('renders streamed formulas without enabling images, trusted commands or math in code', async () => {
    const text = ref('斜率 $k = ')
    const app = createApp(() => withDirectives(h('div'), [[vMarkdown, text.value]]))
    const host = document.createElement('div')
    app.mount(host)
    try {
      expect(host.querySelector('.katex')).toBeNull()
      text.value += '\\tan \\alpha$。\n\n$$\\frac{1}{2}$$\n\n`$literal$`'
      await nextTick()
      expect(host.querySelectorAll('.katex')).toHaveLength(2)
      expect(host.querySelector('.katex-display mfrac')).not.toBeNull()
      expect(host.querySelector('code')?.textContent).toBe('$literal$')
      text.value = '<img src="x"> ![image](https://example.org) $\\href{https://example.net}{x}$'
      await nextTick()
      expect(host.querySelector('img, script, a[href="https://example.net"]')).toBeNull()
      expect(host.querySelector('a')?.getAttribute('rel')).toBe('noopener noreferrer')
    } finally {
      app.unmount()
    }
  })

  it('uses only native endpoints and can disable private preferences for a turn', async () => {
    const scope = effectScope()
    const chat = scope.run(useChat)
    if (!chat) throw new Error('Inactive chat scope')
    request.mockResolvedValueOnce(Response.json(thread))
    request.mockResolvedValueOnce(new Response(delta + done))
    chat.draft.value = 'Plants'
    chat.subject.value = 'Biology'
    chat.recall.value = false
    await Promise.all([chat.send(), chat.send()])
    expect(request.mock.calls.map(([url]) => url)).toEqual([
      '/api/mindagent/threads',
      '/api/mindagent/threads/conversation/turns',
    ])
    expect(JSON.parse(request.mock.calls[1][1]?.body as string)).toEqual({
      message: 'Plants',
      language: 'en',
      use_memory: false,
    })
    expect(chat.messages.value[1].content).toBe('Roots')
    scope.stop()
  })

  it('reassembles split UTF-8 and only announces a staged proposal', async () => {
    const events = 'data: {"event":"delta","text":"根"}\r\n\r\ndata: {"event":"proposal"}\n\n'
    const body = new ReadableStream({
      start(controller) {
        for (const byte of new TextEncoder().encode(events + done)) {
          controller.enqueue(Uint8Array.of(byte))
        }
        controller.close()
      },
    })
    request.mockResolvedValueOnce(new Response(body))
    const update = vi.fn()
    const turn = { message: 'Plants', language: 'zh', diagram: true as const }
    await sendTurn(thread.id, turn, new AbortController().signal, update)
    expect(update.mock.calls).toEqual([[{ event: 'delta', text: '根' }], [{ event: 'proposal' }]])
    expect(request).toHaveBeenCalledTimes(1)
  })

  it('does not let a late history request replace a new conversation', async () => {
    const scope = effectScope()
    const chat = scope.run(useChat)
    if (!chat) throw new Error('Inactive chat scope')
    request.mockResolvedValueOnce(Response.json([{ id: 'old', role: 'user', content: 'old' }]))
    const pending = chat.open(thread)
    chat.reset()
    await pending
    expect(chat.messages.value).toHaveLength(0)
    expect(chat.active.value).toBeNull()
    scope.stop()
  })
})
