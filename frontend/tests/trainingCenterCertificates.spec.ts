import { createApp, h, nextTick } from 'vue'
import { RouterView, createMemoryHistory, createRouter } from 'vue-router'

import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import I18nText from '@/components/common/I18nText.vue'
import CertificateVerifyPage from '@/pages/CertificateVerifyPage.vue'
import { canOpenCenterPage, centerMenu, trainingCenterRoutes } from '@/router/trainingCenter'

const auth = vi.hoisted(() => ({ isSuperAdmin: false }))
const api = vi.hoisted(() => ({
  json: vi.fn(),
  get: vi.fn(),
  post: vi.fn(),
  successKey: vi.fn(),
  errorKey: vi.fn(),
}))
vi.mock('@/stores/auth', () => ({ useAuthStore: () => auth }))
vi.mock('@/stores/ui', () => ({ useUIStore: () => ({ language: 'zh' }) }))
vi.mock('@/utils/apiClient', () => ({
  apiRequestJson: api.json,
  apiGet: api.get,
  apiPost: api.post,
  parseApiErrorDetail: (payload: { detail: string }) => payload.detail,
}))
vi.mock('@/composables/core/useNotifications', () => ({ useNotifications: () => api }))
vi.mock('@/composables/core/useLanguage', () => ({
  useLanguage: () => ({ t: (key: string) => key, currentLanguage: { value: 'zh' } }),
}))
vi.mock('@/components/common/I18nText.vue', () => ({
  default: { props: ['k', 'params'], template: '<span>{{ k }} {{ params }}</span>' },
}))

const roles = { isTeacher: false, isSchoolAdmin: false, isExpert: false, isSuperAdmin: false }
const learner = ['Certification', 'TrainingCenterCourses', 'TrainingCenterCertificate']

describe('training center access', () => {
  it('maps sidebar entries and direct URLs through the same rules', () => {
    const router = createRouter({ history: createMemoryHistory(), routes: trainingCenterRoutes })
    for (const role of ['isTeacher', 'isSchoolAdmin', 'isExpert', 'isSuperAdmin'] as const) {
      const user = { ...roles, [role]: true }
      const items = centerMenu(user, 'TrainingCenterLesson')
      const expected =
        role === 'isSuperAdmin'
          ? [...learner, 'MindSchoolAdmin']
          : role === 'isExpert'
            ? [...learner, 'TrainingCenterManage']
            : learner
      expect(items.map((item) => item.name)).toEqual(expected)
      if (user.isSuperAdmin || user.isExpert)
        expect(items.at(-1)?.path).toBe('/certification/courses/manage')
      expect(items.filter((item) => item.active).map((item) => item.name)).toEqual([
        'TrainingCenterCourses',
      ])
      for (const path of [
        '/certification/manage',
        '/certification/courses/manage',
        '/certification/certificate/manage',
      ]) {
        const resolved = router.resolve(path)
        expect(resolved.meta.requiresCertification).toBe(true)
        expect(resolved.meta.requiresAuth).toBe(true)
        expect(resolved.meta.viewKey).toBe('MindSchoolAdmin')
        expect(canOpenCenterPage(user, resolved.meta.centerAccess)).toBe(
          user.isSuperAdmin || (user.isExpert && path === '/certification/courses/manage')
        )
        if (user.isSuperAdmin) {
          expect(centerMenu(user, resolved.name).filter((item) => item.active)).toEqual([
            { name: 'MindSchoolAdmin', label: 'sidebar.mindSchoolAdmin', active: true, path },
          ])
        }
      }
    }
    expect(centerMenu(roles, null)).toEqual([])
    expect(canOpenCenterPage({ ...roles, isSuperAdmin: true }, undefined)).toBe(false)
    expect(router.resolve('/certification/library').matched[0].redirect).toEqual({
      name: 'CertificationManage',
    })
  })
})

const number = 'MG-T-0000-00000'
const record = {
  number,
  title: 'Exam',
  holder_name: 'Holder',
  status: 'active',
  issued_at: '2026-01-01T19:30:00Z',
}
const settings = {
  certificate_title: 'Certificate',
  issuer_name: 'Issuer',
  watch_percent: 90,
  template_id: 'classic',
  serial_prefix: 'MG-T',
}
const status = {
  lesson_total: 30,
  lesson_done: 29,
  hours_ready: false,
  exam_passed: true,
  ready: false,
  certificate_number: number,
  holder_name: 'Holder',
}
let app: ReturnType<typeof createApp> | undefined

async function mount(path: string) {
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      ...trainingCenterRoutes,
      { path: '/certificate/:number', name: 'CertificateVerify', component: CertificateVerifyPage },
    ],
  })
  await router.push(path)
  const root = document.createElement('div')
  document.body.appendChild(root)
  app = createApp({ render: () => h(RouterView) })
  app.component('I18nText', I18nText)
  app.use(router).mount(root)
  await nextTick()
  return root
}

beforeEach(() => {
  auth.isSuperAdmin = false
  api.json.mockReset()
  api.post.mockReset()
})

afterEach(() => {
  app?.unmount()
  app = undefined
  document.body.replaceChildren()
  vi.useRealTimers()
  vi.unstubAllGlobals()
  vi.restoreAllMocks()
})

describe('MindSchool administration', () => {
  it('opens the workbench for authors and hides administrator destinations', async () => {
    api.json.mockResolvedValueOnce({ author: true, courses: [] })
    const root = await mount('/certification/courses/manage')
    await vi.waitFor(() => expect(root.querySelector('.metrics')).toBeTruthy())
    expect(root.querySelectorAll('nav a')).toHaveLength(4)
    expect(root.querySelector('nav [aria-current]')?.textContent).toContain(
      'trainingCenter.desk.home'
    )
    expect(root.textContent).toContain('trainingCenter.desk.start')
    expect(api.json).toHaveBeenCalledTimes(1)
  })

  it('keeps the current destination on cancelled navigation and preserves admin URLs', async () => {
    auth.isSuperAdmin = true
    api.json.mockResolvedValueOnce(settings).mockResolvedValueOnce({ total: 0, items: [] })
    const root = await mount('/certification/certificate/manage')
    const segments = root.querySelectorAll<HTMLAnchorElement>('nav a')
    expect(Array.from(segments, (button) => button.textContent?.trim())).toEqual([
      'trainingCenter.desk.home',
      'trainingCenter.desk.courses',
      'trainingCenter.desk.media',
      'trainingCenter.desk.reports',
      'certification.manageTitle',
      'trainingCenter.certificateManage',
    ])
    const percent = root.querySelector<HTMLInputElement>('input[type=number]')
    if (!percent) throw new Error('Missing certificate settings')
    percent.value = '95'
    percent.dispatchEvent(new Event('input'))
    const confirm = vi.spyOn(window, 'confirm').mockReturnValueOnce(false).mockReturnValueOnce(true)
    segments[1].click()
    await vi.waitFor(() => expect(confirm).toHaveBeenCalledOnce())
    expect(segments[5].getAttribute('aria-current')).toBe('page')
    expect(percent.value).toBe('95')
    expect(api.json).toHaveBeenCalledTimes(2)

    api.json.mockResolvedValueOnce({ author: true, courses: [] })
    segments[1].click()
    await vi.waitFor(() => expect(root.querySelector('.catalog')).toBeTruthy())
    expect(segments[1].getAttribute('aria-current')).toBe('page')
    api.json.mockRejectedValueOnce(new Error('offline'))
    expect(segments[4].getAttribute('href')).toBe('/certification/manage')
    segments[4].click()
    await vi.waitFor(() => expect(segments[4].getAttribute('aria-current')).toBe('page'))
    expect(root.querySelector('h1')?.textContent).toContain('certification.manageTitle')
    expect(api.json).toHaveBeenLastCalledWith('/api/certification/library')
  })

  it('routes cross-course jobs to the correct workspace and guards unsaved changes', async () => {
    const courses = ['Writing', 'Geometry'].map((title, index) => ({
      title,
      id: `course-${index}`,
      summary: '',
      status: 'draft',
      lessons: [],
    }))
    const items = ['ready', 'failed'].map((state, index) => ({
      id: `job-${index}`,
      title: `Lesson ${index}`,
      course_id: courses[index].id,
      state,
    }))
    api.json.mockResolvedValueOnce({ author: true, courses }).mockResolvedValue({ items })
    const root = await mount('/certification/courses/manage')
    await vi.waitFor(() => expect(root.querySelectorAll('.task')).toHaveLength(2))
    expect(root.querySelector('.task')?.textContent).toContain('Geometry')
    root.querySelector<HTMLButtonElement>('[data-metric=review]')?.click()
    await vi.waitFor(() => expect(root.querySelectorAll('.task')).toHaveLength(1))
    expect(root.querySelector('.task')?.textContent).toContain('Writing')
    root.querySelector<HTMLButtonElement>('.task')?.click()
    await vi.waitFor(() => expect(root.querySelector('.studio')).toBeTruthy())
    expect(root.querySelector('h1')?.textContent).toContain('Writing')
    root.querySelector<HTMLButtonElement>('[data-panel=details]')?.click()
    await vi.waitFor(() =>
      expect(root.querySelector('[data-panel=details]')?.getAttribute('aria-pressed')).toBe('true')
    )
    const input = root.querySelector<HTMLInputElement>('.details input')
    if (!input) throw new Error('Missing course title field')
    input.value = 'Unfinished'
    input.dispatchEvent(new Event('input'))
    await nextTick()
    const confirm = vi.spyOn(window, 'confirm').mockReturnValueOnce(false).mockReturnValueOnce(true)
    const links = root.querySelectorAll<HTMLAnchorElement>('nav a')
    links[1].click()
    await vi.waitFor(() => expect(confirm).toHaveBeenCalledOnce())
    expect(input.value).toBe('Unfinished')
    links[1].click()
    await vi.waitFor(() => expect(root.querySelectorAll('.card')).toHaveLength(2))
    const search = root.querySelector<HTMLInputElement>('.catalog input')
    if (!search) throw new Error('Missing catalog search')
    search.value = 'geom'
    search.dispatchEvent(new Event('input'))
    await nextTick()
    expect(root.querySelectorAll('.card')).toHaveLength(1)
    expect(root.querySelector('.card')?.textContent).toContain('Geometry')
    expect(api.json).toHaveBeenCalledTimes(2)
  })
})

describe('certificate workflows', () => {
  it('previews draft designs, cancels stale samples and saves the normalized serial prefix', async () => {
    auth.isSuperAdmin = true
    api.json.mockResolvedValueOnce(settings).mockResolvedValueOnce({ total: 0, items: [] })
    const createObjectURL = vi.fn(() => 'blob:sample')
    const revokeObjectURL = vi.fn()
    vi.stubGlobal(
      'URL',
      class extends URL {
        static override createObjectURL = createObjectURL
        static override revokeObjectURL = revokeObjectURL
      }
    )
    const download = vi
      .spyOn(HTMLAnchorElement.prototype, 'click')
      .mockImplementation(() => undefined)
    vi.useFakeTimers({ toFake: ['setTimeout', 'clearTimeout'] })
    api.post
      .mockImplementationOnce(() => new Promise(() => {}))
      .mockResolvedValueOnce(new Response('sample', { headers: { 'content-type': 'image/jpeg' } }))
      .mockResolvedValueOnce(
        new Response('pdf', { headers: { 'content-type': 'application/pdf' } })
      )
    const root = await mount('/certification/certificate/manage')
    await vi.advanceTimersByTimeAsync(500)
    const prefix = root.querySelector<HTMLInputElement>('[name=serial-prefix]')
    const save = root.querySelector<HTMLButtonElement>('form [type=submit]')
    const jade = root.querySelector<HTMLInputElement>('[value=jade]')
    if (!prefix || !save || !jade) throw new Error('Missing certificate design controls')
    expect(root.querySelector('.serial')?.textContent).toContain('-XXXX-XXXX-XXXXX')
    expect(root.querySelectorAll('[name=certificate-template]')).toHaveLength(3)
    jade.click()
    prefix.value = 'MS--1'
    prefix.dispatchEvent(new Event('input'))
    await vi.advanceTimersByTimeAsync(500)
    expect(api.post.mock.calls[0][2].signal.aborted).toBe(true)
    expect(api.post).toHaveBeenCalledOnce()
    expect(save.disabled).toBe(true)
    prefix.value = 'ms-26'
    prefix.dispatchEvent(new Event('input'))
    await vi.advanceTimersByTimeAsync(500)
    const design = {
      certificate_title: 'Certificate',
      issuer_name: 'Issuer',
      template_id: 'jade',
      serial_prefix: 'MS-26',
    }
    expect(api.post.mock.calls[1].slice(0, 2)).toEqual([
      '/api/certification/center/certificate/preview?output=jpeg',
      design,
    ])
    expect(root.querySelector('.enlarge img')?.getAttribute('src')).toBe('blob:sample')
    root.querySelector<HTMLButtonElement>('figure header button')?.click()
    await vi.advanceTimersByTimeAsync(1)
    expect(api.post.mock.calls[2][0]).toContain('output=pdf')
    expect(download).toHaveBeenCalledOnce()
    expect(api.json).toHaveBeenCalledTimes(2)
    api.json.mockResolvedValueOnce({ ok: true })
    save.click()
    await vi.advanceTimersByTimeAsync(1)
    expect(JSON.parse(api.json.mock.calls[2][1].body)).toEqual({ ...design, watch_percent: 90 })
    app?.unmount()
    app = undefined
    expect(revokeObjectURL).toHaveBeenCalledWith('blob:sample')
  })

  it('shows both learner requirements, not management data, and gates the PDF', async () => {
    api.json.mockResolvedValueOnce(status)
    const root = await mount('/certification/certificate')
    await vi.waitFor(() => expect(root.querySelector('button')?.disabled).toBe(true))
    expect(root.querySelector('a[href="/certification/courses"]')).toBeTruthy()
    expect(root.querySelector('a[href="/certification"]')).toBeTruthy()
    expect(root.querySelector('form')).toBeNull()
    expect(api.json.mock.calls).toEqual([['/api/certification/center/certificate']])
    expect(api.get).not.toHaveBeenCalled()
  })

  it('rechecks learner eligibility after a revoked or out-of-date download', async () => {
    api.json
      .mockResolvedValueOnce({ ...status, ready: true, hours_ready: true, lesson_done: 30 })
      .mockResolvedValueOnce({ ...status, exam_passed: false, certificate_number: null })
    api.get.mockResolvedValueOnce(Response.json({ detail: 'not_ready' }, { status: 409 }))
    const root = await mount('/certification/certificate')
    await vi.waitFor(() => expect(root.querySelector('button')?.disabled).toBe(false))
    root.querySelector('button')?.click()
    await vi.waitFor(() => expect(root.querySelector('button')?.disabled).toBe(true))
    expect(root.textContent).toContain('trainingCenter.examNeeded')
  })

  it('saves only changed and valid settings and searches and revokes by the selected number', async () => {
    api.json
      .mockResolvedValueOnce(settings)
      .mockResolvedValueOnce({ total: 21, items: [{ ...record }] })
    const root = await mount('/certification/certificate/manage')
    await vi.waitFor(() => expect(root.querySelector('.revoke')).toBeTruthy())
    const save = root.querySelector<HTMLButtonElement>('form button[type="submit"]')
    const percent = root.querySelector<HTMLInputElement>('input[type="number"]')
    if (!save || !percent) throw new Error('Certificate settings did not load')
    expect(save.disabled).toBe(true)
    for (const value of ['49', '95']) {
      percent.value = value
      percent.dispatchEvent(new Event('input'))
      await nextTick()
      expect(save.disabled).toBe(value === '49')
    }
    api.json.mockResolvedValueOnce({ ok: true })
    save.click()
    await vi.waitFor(() => expect(api.successKey).toHaveBeenCalledWith('trainingCenter.saved'))
    expect(JSON.parse(api.json.mock.calls[2][1].body)).toEqual({ ...settings, watch_percent: 95 })
    const input = root.querySelector<HTMLInputElement>('input[type="search"]')
    if (!input) throw new Error('Missing certificate search')
    input.value = 'A & B'
    input.dispatchEvent(new Event('input'))
    api.json.mockResolvedValueOnce({ total: 1, items: [{ ...record }] })
    root.querySelector('form[role="search"]')?.dispatchEvent(new Event('submit'))
    await vi.waitFor(() =>
      expect(api.json.mock.calls[3][0]).toContain('q=A+%26+B&offset=0&limit=20')
    )
    await nextTick()
    const confirm = vi.spyOn(window, 'confirm').mockReturnValueOnce(false).mockReturnValueOnce(true)
    const revoke = root.querySelector<HTMLButtonElement>('.revoke')
    if (!revoke) throw new Error('Missing revoke button')
    revoke.click()
    expect(api.json).toHaveBeenCalledTimes(4)
    api.json.mockResolvedValueOnce({ ok: true })
    revoke.click()
    expect(confirm).toHaveBeenCalledTimes(2)
    await vi.waitFor(() => expect(root.querySelector('.revoke')).toBeNull())
    expect(api.json).toHaveBeenLastCalledWith(`/api/certification/certificates/${number}/revoke`, {
      method: 'POST',
    })
    expect(root.textContent).toContain('certification.verifyRevoked')
  })

  it('labels sample QR scans without looking up a fictional certificate and allows manual verification', async () => {
    const fetch = vi.fn().mockResolvedValueOnce(Response.json(record))
    vi.stubGlobal('fetch', fetch)
    const root = await mount('/certificate/sample')
    expect(fetch).not.toHaveBeenCalled()
    expect(root.textContent).toContain('certification.verifySample')
    expect(root.querySelector('.cert-card')).toBeNull()
    const input = root.querySelector('input')
    if (!input) throw new Error('Missing verification field')
    expect(input.value).toBe('')
    input.value = number
    input.dispatchEvent(new Event('input'))
    root.querySelector('form')?.dispatchEvent(new Event('submit'))
    await vi.waitFor(() => expect(root.textContent).toContain('Holder'))
    expect(root.textContent).not.toContain('certification.verifySample')
    expect(fetch.mock.calls[0][0]).toBe(`/api/certification/verify/${number}`)
  })

  it('uses the certificate’s Beijing date and distinguishes service failures from missing numbers', async () => {
    const fetch = vi
      .fn()
      .mockResolvedValueOnce(Response.json(record))
      .mockResolvedValueOnce(new Response(null, { status: 503 }))
      .mockResolvedValueOnce(new Response(null, { status: 404 }))
    vi.stubGlobal('fetch', fetch)
    const root = await mount(`/certificate/${number}`)
    await vi.waitFor(() => expect(root.textContent).toContain('2026-01-02'))
    for (const key of ['certification.verifyUnavailable', 'certification.verifyMissing']) {
      root.querySelector('form')?.dispatchEvent(new Event('submit'))
      await vi.waitFor(() => expect(root.textContent).toContain(key))
      expect(root.textContent).not.toContain('Holder')
    }
  })
})
