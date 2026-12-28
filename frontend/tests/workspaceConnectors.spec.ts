import { createApp, nextTick } from 'vue'

import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import WorkspaceConnectors from '@/interactivePages/WorkspaceConnectors.vue'
import { authFetch } from '@/utils/api'

vi.mock('@/components/common/I18nText.vue', () => ({
  default: { props: ['k'], template: '<span>{{ k }}</span>' },
}))
vi.mock('@/composables/core/useLanguage', () => ({
  useLanguage: () => ({ t: (key: string) => key }),
}))
vi.mock('@/utils/api', () => ({ authFetch: vi.fn() }))

const api = vi.mocked(authFetch)
const listing = {
  name: 'Classroom docs',
  description: 'Search classroom teaching docs.',
  publisher: 'example.docs',
  url: 'https://mcp.example.com/docs',
  version: '1.2.0',
}
let app: ReturnType<typeof createApp>
const installed: { id: string; name: string; url: string; has_token: boolean }[] = []

function click(selector: string) {
  const button = document.querySelector(selector) as HTMLButtonElement | null
  button?.click()
}

async function readyInstall() {
  await vi.waitFor(() => {
    const button = document.querySelector('.picker .row .primary') as HTMLButtonElement | null
    expect(button?.disabled).toBe(false)
  })
}

beforeEach(() => {
  HTMLDialogElement.prototype.showModal = function () {
    this.open = true
  }
  installed.length = 0
  api.mockReset().mockImplementation(async (path, options) => {
    const route = String(path).replace('/api/teaching-workspace/', '')
    if (route === 'connectors' || route.startsWith('connectors?'))
      return Response.json({ items: installed, total: installed.length })
    if (route === 'connectors/catalog' || route.startsWith('connectors/catalog?')) {
      const page = new URL(String(path), 'http://local').searchParams.get('page')
      if (page === '2')
        return Response.json({
          items: [{ ...listing, name: 'Open papers', url: 'https://mcp.example.com/papers' }],
          more: false,
        })
      return Response.json({ items: [listing], more: true })
    }
    if (route.startsWith('connectors/') && options?.method === 'PUT') {
      const body = JSON.parse(String(options.body))
      const item = { id: route.split('/')[1], name: body.name, url: body.url, has_token: false }
      installed.push(item)
      return Response.json(item)
    }
    if (route === 'connectors/upload' && options?.method === 'POST') {
      const item = {
        id: 'uploaded',
        name: 'Campus MCP',
        url: 'https://mcp.example.com/api',
        has_token: false,
      }
      installed.push(item)
      return Response.json({ items: [item] })
    }
    return new Response(null, { status: 404 })
  })
  document.body.innerHTML = '<div id="root"></div>'
  app = createApp(WorkspaceConnectors, { initial: 'market' })
  app.mount('#root')
})

afterEach(() => {
  app.unmount()
})

describe('connector marketplace', () => {
  it('ignores a late search response and deduplicates listings by URL', async () => {
    await readyInstall()
    const slow = Promise.withResolvers<Response>()
    api
      .mockReturnValueOnce(slow.promise)
      .mockResolvedValueOnce(Response.json({ items: [listing, listing], more: false }))
    const search = document.querySelector('.picker input[type=search]') as HTMLInputElement
    for (const term of ['old', 'new']) {
      search.value = term
      search.dispatchEvent(new Event('input'))
      click('.picker form button')
      await nextTick()
    }
    await readyInstall()
    expect(api.mock.calls.find(([path]) => path.includes('q=old'))?.[1]?.signal?.aborted).toBe(true)
    slow.resolve(Response.json({ items: [{ ...listing, name: 'Old' }], more: true }))
    await vi.waitFor(() => expect(api.mock.calls).toHaveLength(4))
    await nextTick()
    expect(document.querySelectorAll('.picker .row')).toHaveLength(1)
    expect(document.querySelector('.picker .row')?.textContent).toContain('Classroom docs')
  })

  it('searches, installs and uploads connectors', async () => {
    await vi.waitFor(() => {
      expect(document.querySelector('.picker .row')?.textContent).toContain('Classroom docs')
    })
    const search = document.querySelector('.picker input[type=search]') as HTMLInputElement
    search.value = 'docs'
    search.dispatchEvent(new Event('input'))
    click('.picker form button')
    await vi.waitFor(() => {
      expect(api.mock.calls.some(([path]) => String(path).includes('q=docs'))).toBe(true)
    })
    await readyInstall()
    click('.picker .row .primary')
    await vi.waitFor(() => {
      expect(installed[0]?.url).toBe(listing.url)
    })
    await vi.waitFor(() => {
      const upload = document.querySelector('.picker .imports button') as HTMLButtonElement | null
      expect(upload?.disabled).toBe(false)
    })
    const file = document.querySelector('.picker input[type=file]') as HTMLInputElement
    Object.defineProperty(file, 'files', {
      value: [
        new File(['{"name":"Campus MCP","url":"https://mcp.example.com/api"}'], 'campus.json'),
      ],
    })
    file.dispatchEvent(new Event('change'))
    await vi.waitFor(() => {
      expect(api.mock.calls.some(([path]) => String(path).includes('connectors/upload'))).toBe(true)
      expect(document.body.textContent).toContain('Campus MCP')
    })
    await nextTick()
  })

  it('loads the next marketplace page when the list is scrolled', async () => {
    await vi.waitFor(() => {
      expect(document.querySelector('.picker .row')?.textContent).toContain('Classroom docs')
    })
    const box = document.querySelector('.picker .results') as HTMLElement
    Object.defineProperty(box, 'scrollHeight', { configurable: true, value: 800 })
    Object.defineProperty(box, 'clientHeight', { configurable: true, value: 240 })
    Object.defineProperty(box, 'scrollTop', { configurable: true, value: 560 })
    box.dispatchEvent(new Event('scroll'))
    await vi.waitFor(() => {
      expect(
        api.mock.calls.some(([path]) => String(path).includes('connectors/catalog?page=2'))
      ).toBe(true)
      expect(document.body.textContent).toContain('Open papers')
    })
  })
})
