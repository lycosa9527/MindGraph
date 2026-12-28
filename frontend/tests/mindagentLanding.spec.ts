import { createApp, nextTick } from 'vue'
import { createMemoryHistory, createRouter } from 'vue-router'

import { afterEach, describe, expect, it, vi } from 'vitest'

import MindAgentPage from '@/mindagent/MindAgentPage.vue'
import { createThread, sendTurn } from '@/mindagent/chatApi'
import { cycleMs, letters, outerTrace } from '@/mindagent/wordmark'

const access = vi.hoisted(() => ({ isSuperAdmin: false, isManagementPanelUser: false }))
vi.mock('@/stores/ui', () => ({ useUIStore: () => ({ language: 'en', promptLanguage: 'en' }) }))
vi.mock('@/stores/auth', () => ({
  useAuthStore: () => ({
    ...access,
    userRole: access.isSuperAdmin ? 'superadmin' : 'teacher',
    adminCapabilitiesPayload: access.isManagementPanelUser
      ? { capabilities: ['tab.settings.view'] }
      : null,
    user: { id: 1, username: 'Teacher', schoolId: 1 },
  }),
}))
vi.mock('@/mindagent/chatApi', () => ({
  limits: { message: 8000, subject: 80, title: 120 },
  createThread: vi.fn(),
  sendTurn: vi.fn(),
}))
vi.mock('@/mindagent/DiagramReview.vue', () => ({ default: { render: () => null } }))
vi.mock('@/mindagent/ChatMessageRow.vue', () => ({ default: { render: () => null } }))

function mountLanding(reduced = false) {
  vi.stubGlobal('matchMedia', (query: string) => ({
    matches: reduced && query.includes('prefers-reduced-motion'),
    media: query,
    addEventListener: vi.fn(),
    removeEventListener: vi.fn(),
  }))
  const host = document.createElement('div')
  document.body.append(host)
  const app = createApp(MindAgentPage)
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/', component: MindAgentPage },
      { path: '/admin', name: 'Admin', component: { render: () => null } },
    ],
  })
  app.use(router)
  app.mount(host)
  return {
    host,
    button(label: string) {
      const button = host.querySelector<HTMLButtonElement>(`button[aria-label="${label}"]`)
      if (!button) throw new Error(`Missing control: ${label}`)
      return button
    },
    dispose() {
      app.unmount()
      host.remove()
    },
  }
}

afterEach(() => {
  access.isSuperAdmin = false
  access.isManagementPanelUser = false
  vi.useRealTimers()
  vi.unstubAllGlobals()
  vi.clearAllMocks()
})

describe('MindAgent landing', () => {
  it('traces the complete exterior of each letter in order, never entering a counter', () => {
    const paths = new Set<string>()
    const completed = new Set<number>()
    for (let ms = 0; ms < cycleMs; ms += 16) {
      for (const edge of outerTrace(ms)) {
        paths.add(`${edge.x}:${edge.path}`)
        if (edge.head >= edge.perimeter) completed.add(edge.x)
      }
    }
    expect([...completed]).toEqual(letters.map((glyph) => glyph.x))
    expect([...paths]).toEqual(
      letters.flatMap((glyph) =>
        [glyph.outline, glyph.dot].filter(Boolean).map((path) => `${glyph.x}:${path}`)
      )
    )
    expect(outerTrace(cycleMs - 1)).toEqual([])
    expect(outerTrace(cycleMs + 80)).toEqual(outerTrace(80))
  })

  it('respects reduced motion without displaying a playback control', async () => {
    vi.useFakeTimers()
    const page = mountLanding(true)
    try {
      await nextTick()
      expect(page.host.querySelectorAll('canvas')).toHaveLength(1)
      expect(page.host.querySelector('.wordmark')?.textContent).toBe('MindAgent')
      const logo = page.host.querySelector('.wordmark svg')
      expect(logo?.getAttribute('aria-hidden')).toBe('true')
      await vi.advanceTimersByTimeAsync(120)
      expect(logo?.querySelector('.trace')).toBeNull()
      expect(page.host.querySelector('button[aria-label*="animations"]')).toBeNull()
    } finally {
      page.dispose()
    }
  })

  it('automatically starts the slow letter trace with normal motion preferences', async () => {
    vi.useFakeTimers()
    const page = mountLanding()
    try {
      expect(cycleMs).toBe(25_500)
      const logo = page.host.querySelector('.wordmark svg')
      const offset = () => logo?.querySelector('.trace path')?.getAttribute('stroke-dashoffset')
      await vi.advanceTimersByTimeAsync(160)
      const moving = offset()
      expect(moving).toBeTruthy()
      expect(logo?.querySelector('.trace path')?.getAttribute('d')).toBe(letters[0]?.outline)
      await vi.advanceTimersByTimeAsync(80)
      expect(offset()).not.toBe(moving)
      expect(page.host.querySelector('button[aria-label*="animations"]')).toBeNull()
    } finally {
      page.dispose()
    }
  })

  it('links Backend beside New chat directly to MindAgent LLMOps in a separate tab', () => {
    access.isManagementPanelUser = true
    access.isSuperAdmin = true
    const page = mountLanding()
    try {
      const link = page.button('New chat').previousElementSibling
      expect(link?.textContent).toContain('Backend')
      expect(link?.getAttribute('href')).toBe('/admin?tab=settings&subtab=mindagent_ops')
      expect(link?.getAttribute('target')).toBe('_blank')
      expect(link?.getAttribute('rel')).toContain('noopener')
    } finally {
      page.dispose()
    }
  })

  it('hides Backend from users with settings access but no MindAgent operations access', () => {
    access.isManagementPanelUser = true
    const page = mountLanding()
    try {
      expect(page.host.querySelector('a[href*="mindagent_ops"]')).toBeNull()
    } finally {
      page.dispose()
    }
  })

  it('keeps a single composer and removes the slit scan during a conversation', async () => {
    const page = mountLanding()
    try {
      const { host, button } = page
      expect(button('Send').disabled).toBe(true)
      button('Expand input').click()
      await nextTick()
      expect(button('Collapse input').getAttribute('aria-expanded')).toBe('true')
      button('Collapse input').click()
      expect(host.querySelector('.ideas')?.textContent).toContain('Lesson opener')
      button('Mind map').click()
      await nextTick()
      expect(button('Mind map').getAttribute('aria-pressed')).toBe('true')
      const subject = host.querySelector('input')
      const draft = host.querySelector('textarea')
      if (!subject || !draft) throw new Error('Missing composer fields')
      subject.value = 'Science'
      subject.dispatchEvent(new Event('input'))
      host.querySelector<HTMLButtonElement>('.ideas button')?.click()
      await nextTick()
      expect(draft.value).toContain('water cycle')
      expect(button('Send').disabled).toBe(false)
      expect(document.activeElement).toBe(draft)
      draft.dispatchEvent(new KeyboardEvent('keydown', { key: 'Enter', isComposing: true }))
      expect(createThread).not.toHaveBeenCalled()
      vi.mocked(createThread).mockResolvedValueOnce({
        id: 't1',
        title: 'Water cycle',
        subject: 'Science',
        updated_at: '2026-12-29',
      })
      vi.mocked(sendTurn).mockResolvedValueOnce(undefined)
      button('Send').click()
      await vi.waitFor(() => expect(sendTurn).toHaveBeenCalledOnce())
      expect(vi.mocked(createThread).mock.calls[0]?.[1]).toBe('Science')
      expect(vi.mocked(sendTurn).mock.calls[0]?.[1].diagram).toBe(true)
      expect(host.querySelector('canvas')).toBeNull()
      expect(host.querySelector('.wordmark')).toBeNull()
      expect(host.querySelectorAll('textarea')).toHaveLength(1)
      button('New chat').click()
      await nextTick()
      expect(host.querySelector('canvas')).not.toBeNull()
      expect(button('Chat').getAttribute('aria-pressed')).toBe('true')
    } finally {
      page.dispose()
    }
  })
})
