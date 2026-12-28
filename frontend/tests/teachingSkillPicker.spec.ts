import { createApp, nextTick } from 'vue'

import { strToU8, zipSync } from 'fflate'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import WorkspacePicker from '@/interactivePages/WorkspacePicker.vue'
import type { SkillSummary } from '@/interactivePages/useSkillBrowser'
import { type InstalledSkill, freshState } from '@/interactivePages/workspaceState'
import { authFetch } from '@/utils/api'

vi.mock('@/components/common/I18nText.vue', () => ({
  default: { props: ['k'], template: '<span>{{ k }}</span>' },
}))
vi.mock('@/composables/core/useLanguage', () => ({
  useLanguage: () => ({ t: (key: string) => key }),
}))
vi.mock('@/utils/api', () => ({ authFetch: vi.fn() }))

const base = '/api/teaching-workspace'
const api = vi.mocked(authFetch)
const select = vi.fn<(item: InstalledSkill) => void>()
const close = vi.fn()
const catalog = { slug: 'orbit', publisher: 'Design', version: '1.0' }
const bundle = {
  id: 'orbit',
  name: 'Orbit',
  skill: { name: 'Orbit', guidance: 'Large headings', styles: [], catalog },
}
const first = Array.from({ length: 30 }, (_, i) => ({ id: `id${i}`, name: `Skill ${i}` }))
const last = { id: bundle.id, name: bundle.name, catalog }
let app: ReturnType<typeof createApp>

function page(items: SkillSummary[], total = items.length) {
  return Response.json({ items, total })
}

function paths() {
  return api.mock.calls.map(([path]) => path.replace(`${base}/`, ''))
}

function element<T extends HTMLElement = HTMLButtonElement>(selector: string) {
  const el = document.querySelector<T>(`.picker ${selector}`)
  if (!el) throw new Error(`Missing ${selector}`)
  return el
}

async function mount(selected: string[] = []) {
  const selection = freshState(null).selection
  selection.skills = selected.map((id) => ({ id, preset: 0 }))
  app = createApp(WorkspacePicker, {
    initial: 'installed',
    selection,
    onSelect: select,
    onClose: close,
  })
  app.mount(document.body.appendChild(document.createElement('div')))
  await vi.advanceTimersByTimeAsync(0)
}

async function click(selector: string) {
  const button = element(selector)
  expect(button.disabled).toBe(false)
  button.click()
  await vi.advanceTimersByTimeAsync(0)
}

async function type(text: string) {
  const input = element<HTMLInputElement>('input[type=search]')
  expect(input.disabled).toBe(false)
  input.value = text
  input.dispatchEvent(new Event('input'))
  await nextTick()
}

beforeEach(() => {
  vi.useFakeTimers()
  HTMLDialogElement.prototype.showModal = function () {
    this.open = true
  }
  HTMLDialogElement.prototype.close = function () {
    this.open = false
  }
  api.mockReset().mockRejectedValue(new Error('Unexpected request'))
})

afterEach(() => {
  app?.unmount()
  document.body.replaceChildren()
  vi.useRealTimers()
})

describe('Installed teaching skills', () => {
  it('appends summaries and loads the full package only on selection', async () => {
    api.mockResolvedValueOnce(page(first, 31)).mockResolvedValueOnce(page([last], 31))
    await mount()
    expect(document.querySelectorAll('.picker .row')).toHaveLength(30)
    await click('.load-more')
    expect(document.querySelectorAll('.picker .row')).toHaveLength(31)
    expect(element('.results').textContent).toContain('Design · 1.0')
    expect(document.querySelector('.picker .load-more')).toBeNull()
    expect(paths()).toEqual(['skills?limit=30&offset=0&q=', 'skills?limit=30&offset=30&q='])
    api.mockResolvedValueOnce(Response.json(bundle))
    await click('.row:last-child .name')
    expect(paths().at(-1)).toBe('skills/orbit')
    expect(select).toHaveBeenCalledExactlyOnceWith(bundle)
  })

  it('debounces and encodes search, discarding superseded responses even if fetch ignores abort', async () => {
    const old = Promise.withResolvers<Response>()
    api.mockReturnValueOnce(old.promise).mockResolvedValueOnce(page([last]))
    await mount()
    await type('or')
    await type('  orbit & 月  ')
    expect(api.mock.calls[0][1]?.signal?.aborted).toBe(true)
    await vi.advanceTimersByTimeAsync(249)
    expect(api).toHaveBeenCalledTimes(1)
    await vi.advanceTimersByTimeAsync(1)
    expect(paths()[1]).toBe('skills?limit=30&offset=0&q=orbit%20%26%20%E6%9C%88')
    old.resolve(page(first, 31))
    await vi.advanceTimersByTimeAsync(0)
    expect(document.querySelectorAll('.picker .row')).toHaveLength(1)
    expect(element('.name').textContent).toContain('Orbit')
    api.mockResolvedValueOnce(page(first, 31))
    await type('')
    await vi.advanceTimersByTimeAsync(250)
    expect(paths()[2]).toBe('skills?limit=30&offset=0&q=')
    expect(document.querySelectorAll('.picker .row')).toHaveLength(30)
  })

  it('preserves the first page on error and retries at the same offset', async () => {
    api
      .mockResolvedValueOnce(page(first, 31))
      .mockResolvedValueOnce(new Response(null, { status: 503 }))
      .mockResolvedValueOnce(page([last], 31))
    await mount()
    await click('.load-more')
    expect(element('[role=alert]').textContent).toContain('canvas.web.loadFailed')
    expect(document.querySelectorAll('.picker .row')).toHaveLength(30)
    await click('.load-more')
    expect(paths()[2]).toBe(paths()[1])
    expect(document.querySelector('.picker [role=alert]')).toBeNull()
    expect(document.querySelectorAll('.picker .row')).toHaveLength(31)
  })

  it('rejects invalid summaries and deduplicates rows without changing server offsets', async () => {
    api
      .mockResolvedValueOnce(Response.json({ items: [null], total: 1 }))
      .mockResolvedValueOnce(page([last, last], 3))
      .mockResolvedValueOnce(page([first[0]], 3))
    await mount()
    expect(element('[role=alert]').textContent).toContain('canvas.web.loadFailed')
    await click('header button:first-child')
    expect(document.querySelectorAll('.picker .row')).toHaveLength(1)
    await click('.load-more')
    expect(paths()[2]).toBe('skills?limit=30&offset=2&q=')
    expect(document.querySelectorAll('.picker .row')).toHaveLength(2)
  })

  it('clears outdated marketplace results on edit and handles malformed search results', async () => {
    api
      .mockResolvedValueOnce(page([]))
      .mockResolvedValueOnce(Response.json({ items: [{ ...catalog, name: 'Featured' }] }))
      .mockResolvedValueOnce(Response.json({ items: [{ ...catalog, name: 'Orbit' }] }))
      .mockResolvedValueOnce(Response.json({ items: [{ name: 'Unknown' }] }))
    await mount()
    await click('header button:nth-child(2)')
    expect(paths().at(-1)).toBe('catalog')
    expect(element('.row').textContent).toContain('Featured')
    await type('orbit')
    await click('form button')
    expect(element('.row').textContent).toContain('Orbit')
    await type('other')
    expect(document.querySelector('.picker .row')).toBeNull()
    expect(api).toHaveBeenCalledTimes(3)
    await click('form button')
    expect(element('[role=alert]').textContent).toContain('canvas.web.marketError')
    expect(document.querySelector('.picker .row')).toBeNull()
  })

  it('explains an empty marketplace search without treating it as a catalog failure', async () => {
    api
      .mockResolvedValueOnce(page([]))
      .mockResolvedValueOnce(Response.json({ items: [{ ...catalog, name: 'Featured' }] }))
      .mockResolvedValueOnce(Response.json({ items: [] }))
    await mount()
    await click('header button:nth-child(2)')
    await type('luobo-ppt')
    await click('form button')
    expect(paths().at(-1)).toBe('catalog?q=luobo-ppt')
    expect(document.querySelector('.picker [role=alert]')).toBeNull()
    expect(document.querySelector('.picker .results')?.textContent).toContain(
      'canvas.web.marketEmpty'
    )
  })

  it('discards slow featured results while entering a marketplace search', async () => {
    const pending = Promise.withResolvers<Response>()
    api.mockResolvedValueOnce(page([])).mockReturnValueOnce(pending.promise)
    await mount()
    await click('header button:nth-child(2)')
    await type('science')
    expect(api.mock.calls[1][1]?.signal?.aborted).toBe(true)
    pending.resolve(Response.json({ items: [{ ...catalog, name: 'Stale' }] }))
    await vi.advanceTimersByTimeAsync(0)
    expect(document.querySelector('.picker .row')).toBeNull()
  })

  it('downloads and installs the chosen publisher when slug and version coincide', async () => {
    const items = ['user_one', 'org-two'].map((namespace) => ({
      name: 'Slides',
      slug: 'pptx',
      publisher: namespace,
      namespace,
      version: '1.0.0',
    }))
    const zip = zipSync({ 'SKILL.md': strToU8('# Selected design') })
    api
      .mockResolvedValueOnce(page([]))
      .mockResolvedValueOnce(Response.json({ items }))
      .mockResolvedValueOnce(new Response(new Uint8Array(zip)))
      .mockResolvedValueOnce(new Response(null, { status: 204 }))
      .mockResolvedValueOnce(new Response(null, { status: 204 }))
      .mockResolvedValueOnce(page([]))
    await mount()
    await click('header button:nth-child(2)')
    await click('.row:last-child .install')
    expect(paths()[2]).toBe('catalog/pptx/download?version=1.0.0&namespace=org-two')
    expect(api.mock.calls[3][1]?.method).toBe('PUT')
    const installed = JSON.parse(String(api.mock.calls[3][1]?.body))
    expect(installed.skill.catalog).toEqual({
      slug: 'pptx',
      publisher: 'org-two',
      version: '1.0.0',
      namespace: 'org-two',
    })
    expect(paths()[4]).toBe(`skills/${select.mock.calls[0][0].id}/package`)
    expect(select.mock.calls[0][0].skill).toEqual(installed.skill)
  })

  it('recognizes an exact marketplace installation on an unseen page without downloading', async () => {
    const other = { id: 'other', name: 'Other', catalog: { ...catalog, publisher: 'Other' } }
    api
      .mockResolvedValueOnce(page([other, ...first.slice(1)], 31))
      .mockResolvedValueOnce(Response.json({ items: [{ ...catalog, name: 'Featured' }] }))
      .mockResolvedValueOnce(Response.json({ items: [{ ...catalog, name: 'Orbit' }] }))
      .mockResolvedValueOnce(page([last], 31))
      .mockResolvedValueOnce(Response.json(bundle))
      .mockResolvedValueOnce(page(first, 31))
    await mount()
    await click('header button:nth-child(2)')
    await type('orbit')
    await click('form button')
    await click('.row button')
    expect(paths().slice(1, 5)).toEqual([
      'catalog',
      'catalog?q=orbit',
      'skills?limit=30&offset=30&q=',
      'skills/orbit',
    ])
    expect(paths().some((path) => path.includes('download'))).toBe(false)
    expect(select).toHaveBeenCalledExactlyOnceWith(bundle)
    expect(element('header button').getAttribute('aria-pressed')).toBe('true')
  })

  it('rejects malformed or mismatched packages without changing the selection', async () => {
    api
      .mockResolvedValueOnce(page([last]))
      .mockResolvedValueOnce(Response.json(last))
      .mockResolvedValueOnce(Response.json({ ...bundle, id: 'other' }))
    await mount()
    await click('.row .name')
    expect(element('[role=alert]').textContent).toContain('canvas.web.loadFailed')
    await click('.row .name')
    expect(element('[role=alert]').textContent).toContain('canvas.web.loadFailed')
    expect(select).not.toHaveBeenCalled()
  })

  it('skips detail requests past the selection limit and adjusts pagination after deletion', async () => {
    vi.spyOn(window, 'confirm').mockReturnValue(true)
    api
      .mockResolvedValueOnce(page(first, 31))
      .mockResolvedValueOnce(new Response(null, { status: 204 }))
      .mockResolvedValueOnce(page([last], 30))
    await mount(['one', 'two', 'three'])
    await click('.row .name')
    expect(element('[role=alert]').textContent).toContain('canvas.web.limit')
    expect(api).toHaveBeenCalledOnce()
    await click('.row .delete')
    expect(api.mock.calls[1][1]?.method).toBe('DELETE')
    await click('.load-more')
    expect(paths()[2]).toBe('skills?limit=30&offset=29&q=')
    expect(document.querySelectorAll('.picker .row')).toHaveLength(30)
    expect(select).not.toHaveBeenCalled()
  })

  it('removes a selected installation only after the delete succeeds', async () => {
    vi.spyOn(window, 'confirm').mockReturnValue(true)
    const deletion = Promise.withResolvers<Response>()
    api
      .mockResolvedValueOnce(page([last]))
      .mockResolvedValueOnce(Response.json(bundle))
      .mockReturnValueOnce(deletion.promise)
    await mount([bundle.id])
    await click('.row .delete')
    expect(api.mock.calls[2][1]?.method).toBe('DELETE')
    expect(select).not.toHaveBeenCalled()
    deletion.resolve(new Response(null, { status: 204 }))
    await vi.advanceTimersByTimeAsync(0)
    expect(select).toHaveBeenCalledExactlyOnceWith(bundle)
    expect(document.querySelector('.picker .row')).toBeNull()
  })

  it('does not auto-select or reload a late upload after Escape', async () => {
    const pending = Promise.withResolvers<Response>()
    api.mockResolvedValueOnce(page([])).mockReturnValueOnce(pending.promise)
    await mount()
    const input = element<HTMLInputElement>('input[type=file]')
    Object.defineProperty(input, 'files', {
      value: [new File(['# Orbit\nLarge headings'], 'SKILL.md')],
    })
    input.dispatchEvent(new Event('change'))
    await vi.waitFor(() => expect(api.mock.calls[1]?.[1]?.method).toBe('PUT'))
    document.querySelector('.picker')?.dispatchEvent(new Event('cancel', { cancelable: true }))
    expect(close).toHaveBeenCalledOnce()
    expect(api.mock.calls[1][1]?.signal?.aborted).toBe(true)
    pending.resolve(Response.json(bundle))
    await vi.advanceTimersByTimeAsync(0)
    expect(select).not.toHaveBeenCalled()
    expect(api).toHaveBeenCalledTimes(2)
  })

  it.each(['.close', 'header button:nth-child(2)'])(
    'ignores pending detail responses after clicking %s',
    async (selector) => {
      const detail = Promise.withResolvers<Response>()
      api
        .mockResolvedValueOnce(page([last]))
        .mockReturnValueOnce(detail.promise)
        .mockResolvedValueOnce(Response.json({ items: [] }))
      await mount()
      await click('.row .name')
      await click(selector)
      expect(api.mock.calls[1][1]?.signal?.aborted).toBe(true)
      detail.resolve(Response.json(bundle))
      await vi.advanceTimersByTimeAsync(0)
      expect(select).not.toHaveBeenCalled()
      expect(document.querySelector('.picker [role=alert]')).toBeNull()
      if (selector === '.close') expect(close).toHaveBeenCalledOnce()
    }
  )

  it('cancels delayed searches on unmount', async () => {
    api.mockResolvedValueOnce(page([]))
    await mount()
    await type('pending')
    app.unmount()
    await vi.advanceTimersByTimeAsync(300)
    expect(api).toHaveBeenCalledOnce()
  })
})
