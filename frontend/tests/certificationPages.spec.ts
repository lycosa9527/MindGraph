import { createApp, h, nextTick } from 'vue'
import { RouterView, createMemoryHistory, createRouter } from 'vue-router'

import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import CertificationLibraryPage from '@/pages/CertificationLibraryPage.vue'
import CertificationPage from '@/pages/CertificationPage.vue'
import TrainingCenterCertificateManagePage from '@/pages/TrainingCenterCertificateManagePage.vue'
import type {
  CertHome,
  CertLibrary,
  CertQuestionState,
  CertResult,
  CertStep,
} from '@/utils/certificationApi'
import { certExamLock, setCertExamLock } from '@/utils/certificationLock'
import type { CenterLesson, CenterProgram } from '@/utils/trainingCenterApi'

const training = vi.hoisted(() => ({
  fetchTrainingProgram: vi.fn(),
  advanceLessonQuiz: vi.fn(),
  fetchTrainingSettings: vi.fn(),
}))
vi.mock('@/utils/trainingCenterApi', () => training)
vi.mock('@/composables/core/useNotifications', () => ({ useNotifications: () => ({}) }))

const api = vi.hoisted(() => ({
  fetchCertHome: vi.fn(),
  startCertAttempt: vi.fn(),
  advanceCertAttempt: vi.fn(),
  beatCertAttempt: vi.fn(),
  isCertResult: (step: CertStep) => step.kind === 'result',
  fetchCertLibrary: vi.fn(),
  saveCertBlueprint: vi.fn(),
  fetchCertOverlap: vi.fn(),
  addCertQuestion: vi.fn(),
  retireCertQuestion: vi.fn(),
  fetchCertificateRecords: vi.fn(),
  certificateDate: (issuedAt: string) => issuedAt,
}))
vi.mock('@/utils/certificationApi', () => api)
vi.mock('@/composables/core/useLanguage', () => ({
  useLanguage: () => ({ currentLanguage: { value: 'en' }, t: (key: string) => key }),
}))
vi.mock('@/components/common/I18nText.vue', () => ({
  default: { props: ['k', 'params'], template: '<span>{{ k }} {{ params }}</span>' },
}))

function home(open: string | null = null): CertHome {
  return {
    exams: [
      {
        id: 'exam',
        title: 'Mapping',
        ready: open === null,
        pass_percent: 75,
        question_count: 50,
        lesson_count: 30,
        pool_size: 600,
        time_limit_seconds: 600,
        open_attempt_id: open,
      },
    ],
    certificates: [],
  }
}

function lesson(id: string, patch: Partial<CenterLesson> = {}): CenterLesson {
  return {
    id,
    title: `Lesson ${id}`,
    duration_ms: 100,
    required_ms: 95,
    status: 'published',
    sort_order: 1,
    has_video: true,
    playback: 'file',
    chapters: [],
    credited_ms: 100,
    max_position_ms: 100,
    resume_ms: 0,
    last_activity_at: null,
    complete: false,
    video_complete: true,
    quiz_required: true,
    quiz_answered: 0,
    quiz_score: null,
    ...patch,
  }
}

function program(): CenterProgram {
  const course = {
    id: 'first',
    title: 'First course',
    summary: '',
    sort_order: 1,
    status: 'published',
    lessons: [
      lesson('watch/first', { credited_ms: 0, video_complete: false }),
      lesson('available'),
      lesson('partial', { quiz_answered: 19 }),
      lesson('zero', { complete: true, quiz_score: 0, quiz_answered: 20 }),
      lesson('draft', { status: 'draft' }),
      lesson('planned', { status: 'planned' }),
      lesson('optional', { quiz_required: false }),
    ],
  }
  return {
    author: true,
    watch_percent: 95,
    courses: [
      course,
      { ...course, id: 'second', title: 'Second course', lessons: [lesson('second')] },
      { ...course, id: 'empty', title: 'Empty course', lessons: [] },
      { ...course, id: 'draft', title: 'Draft course', status: 'draft' },
    ],
  }
}

function question(index = 1, selected: string | null = null): CertQuestionState {
  return {
    kind: 'question',
    attempt_id: 'sitting',
    exam_id: 'exam',
    title: 'Mapping',
    expires_at: new Date(Date.now() + 600_000).toISOString(),
    index,
    total: 2,
    question: {
      id: `q${index}`,
      stem: `Stem ${index}`,
      choices: [
        { id: 'c1', text: 'Compare' },
        { id: 'c2', text: 'Classify' },
      ],
    },
    selected,
    lease_seconds: 20,
    review: 'withheld',
  }
}
const result: CertResult = {
  kind: 'result',
  attempt_id: 'sitting',
  passed: true,
  ended: 'submitted',
  certificate_number: null,
  score_percent: 100,
  review: 'withheld',
}

function library(): CertLibrary {
  return {
    exam: {
      id: 'exam',
      title: 'Mapping',
      ready: true,
      pass_percent: 80,
      time_limit_seconds: 1200,
      question_count: 50,
      lesson_count: 30,
      pool_size: 600,
    },
    questions: ['theory', 'platform'].flatMap((topic) =>
      Array.from({ length: 4 }, (_, n) => ({
        id: `${topic}${n}`,
        topic,
        family_key: `${topic}-${n}`,
        status: n === 3 ? 'retired' : 'active',
        stem_zh: `${topic} example ${n}`,
        stem_en: `Question ${n} on ${topic}`,
        choices: [
          { id: 'c1', zh: '甲', en: 'First' },
          { id: 'c2', zh: '乙', en: 'Second' },
        ],
        correct_choice_id: 'c2',
      }))
    ),
  }
}

let app: ReturnType<typeof createApp>
let root: HTMLElement
async function mount(path = '/certification') {
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/certification', component: CertificationPage },
      { path: '/certification/courses/:lessonId', component: { render: () => null } },
      { path: '/manage', component: CertificationLibraryPage },
      { path: '/records', component: TrainingCenterCertificateManagePage },
      {
        path: '/certificate/:number',
        name: 'CertificateVerify',
        component: { render: () => null },
      },
      { path: '/certification/certificate', component: { render: () => null } },
    ],
  })
  await router.push(path)
  root = document.createElement('div')
  document.body.appendChild(root)
  app = createApp({ render: () => h(RouterView) })
  app.use(router).mount(root)
  await settle()
}

async function settle() {
  await new Promise((resolve) => setTimeout(resolve, 0))
  await nextTick()
}
function get<T extends HTMLElement = HTMLButtonElement>(selector: string) {
  const el = root.querySelector<T>(selector)
  if (!el) throw new Error(`Missing ${selector}`)
  return el
}
function fill(selector: string, value: string) {
  const el = get<HTMLInputElement>(selector)
  el.value = value
  el.dispatchEvent(new Event('input', { bubbles: true }))
  el.dispatchEvent(new Event('change', { bubbles: true }))
}

beforeEach(() => {
  vi.resetAllMocks()
  training.fetchTrainingProgram.mockResolvedValue({ courses: [] })
  api.fetchCertHome.mockResolvedValue(home())
  api.startCertAttempt.mockResolvedValue(question())
  api.fetchCertLibrary.mockImplementation(async () => library())
})
afterEach(() => {
  app?.unmount()
  root?.remove()
  window.history.replaceState({}, '', '/')
  setCertExamLock(false)
  vi.useRealTimers()
})

describe('lesson quiz directory', () => {
  async function expandFirstCourse() {
    get('.course-toggle').click()
    await nextTick()
  }

  function step(index: number) {
    return {
      total: 20,
      index,
      stem: `Quiz question ${index}`,
      token: `item-${index}`,
      choices: ['Compare', 'Classify'],
    }
  }

  beforeEach(() => {
    training.fetchTrainingProgram.mockResolvedValue(program())
    training.advanceLessonQuiz.mockResolvedValue(step(1))
  })

  it('groups only published required quizzes and distinguishes locked, ready, paused and scored lessons', async () => {
    await mount()
    const directory = get('.quiz-directory')
    expect(directory.querySelectorAll('.course-toggle[aria-expanded="false"]')).toHaveLength(2)
    expect(directory.querySelector('li')).toBeNull()
    expect(get('.tc-ring').textContent).toContain('25%')
    await expandFirstCourse()
    expect(directory.textContent).not.toMatch(/draft|planned|optional|Empty course|Draft course/)
    expect(get('.course-toggle').getAttribute('aria-expanded')).toBe('true')
    expect(get('.locked a').getAttribute('href')).toBe('/certification/courses/watch%2Ffirst')
    expect(get('.locked').querySelector('button')).toBeNull()
    expect(get('li:nth-child(2) .row-actions').textContent).toContain('trainingCenter.quiz.pending')
    expect(get('li:nth-child(3) .row-actions').textContent).toMatch(
      /19.*20.*certification\.resume/s
    )
    expect(get('.quiz-score').textContent).toContain('0 / 20')
    expect(directory.querySelectorAll('li button')).toHaveLength(2)
    get('.quiz-course:last-child .course-toggle').click()
    await nextTick()
    expect(directory.textContent).toContain('Lesson second')
    expect(directory.textContent).not.toContain('Lesson available')
    get('.quiz-course:last-child .course-toggle').click()
    await nextTick()
    expect(directory.querySelector('li')).toBeNull()
  })

  it('retains an existing score but links to unfinished viewing after a lesson grows', async () => {
    const data = program()
    data.courses[0].lessons = [lesson('longer', { video_complete: false, quiz_score: 0 })]
    training.fetchTrainingProgram.mockResolvedValue(data)
    await mount()
    await expandFirstCourse()
    expect(get('.quiz-score').textContent).toContain('0 / 20')
    expect(get('.locked a').getAttribute('href')).toBe('/certification/courses/longer')
    expect(root.querySelector('.quiz-row button')).toBeNull()
  })

  it('opens only one inline quiz, refreshes paused progress and updates the score without reloading', async () => {
    training.advanceLessonQuiz
      .mockResolvedValueOnce(step(1))
      .mockResolvedValueOnce(step(2))
      .mockResolvedValueOnce(step(20))
      .mockResolvedValueOnce({ total: 20, correct: 17 })
    await mount()
    await expandFirstCourse()
    get('li:nth-child(2) button').click()
    await settle()
    expect(get('legend').textContent).toBe('Quiz question 1')
    expect(get('.feature button').disabled).toBe(true)
    get('.feature button').click()
    expect(api.startCertAttempt).not.toHaveBeenCalled()
    get('input[value="0"]').click()
    await nextTick()
    get('[type=submit]').click()
    await settle()
    expect(get('legend').textContent).toBe('Quiz question 2')
    get('li:nth-child(3) button').click()
    await settle()
    expect(root.querySelectorAll('.lesson-quiz')).toHaveLength(1)
    expect(get('legend').textContent).toBe('Quiz question 20')
    expect(get('li:nth-child(2) .row-actions').textContent).toContain('certification.resume')
    get('input[value="1"]').click()
    await nextTick()
    get('[type=submit]').click()
    await settle()
    expect(training.advanceLessonQuiz).toHaveBeenLastCalledWith(
      'partial',
      expect.any(AbortSignal),
      {
        token: 'item-20',
        choice: 1,
      }
    )
    expect(get('li:nth-child(3) .quiz-score').textContent).toContain('17 / 20')
    expect(get('.tc-ring').textContent).toContain('50%')
    expect(root.querySelector('.inline-quiz')).toBeNull()
    expect(training.fetchTrainingProgram).toHaveBeenCalledOnce()
    get('.feature button').click()
    await settle()
    expect(root.querySelector('.quiz-directory')).toBeNull()
    expect(get('legend').textContent).toBe('Stem 1')
  })

  it('isolates the directory error and retries it without disturbing the standalone exam', async () => {
    training.fetchTrainingProgram.mockRejectedValueOnce(new Error('offline'))
    await mount()
    expect(get('.feature button').disabled).toBe(false)
    get('.quiz-directory [role=alert] button').click()
    await settle()
    expect(get('.course-toggle').getAttribute('aria-expanded')).toBe('false')
    expect(get('.quiz-directory').textContent).toContain('First course')
    expect(api.fetchCertHome).toHaveBeenCalledOnce()
  })

  it('keeps quizzes usable after an unlocked exam error, but hides them on an unresolved resume', async () => {
    api.fetchCertHome.mockRejectedValueOnce(new Error('offline')).mockResolvedValue(home('sitting'))
    api.beatCertAttempt.mockRejectedValueOnce(new Error('offline'))
    await mount()
    await expandFirstCourse()
    get('li:nth-child(2) button').click()
    await settle()
    expect(get('legend').textContent).toBe('Quiz question 1')
    expect(get('.certificate-exam [role=alert] button').disabled).toBe(true)
    get('.open .row-actions button').click()
    await settle()
    get('.certificate-exam [role=alert] button').click()
    await settle()
    expect(certExamLock.value).toBe(true)
    expect(root.querySelector('.quiz-directory')).toBeNull()
  })

  it('prevents quiz starts while checking for an existing exam', async () => {
    const pending = Promise.withResolvers<CertHome>()
    api.fetchCertHome.mockReturnValue(pending.promise)
    api.beatCertAttempt.mockResolvedValue(question(2))
    await mount()
    await expandFirstCourse()
    expect(get('li:nth-child(2) button').disabled).toBe(true)
    expect(root.querySelector('.locked a')).toBeNull()
    pending.resolve(home('sitting'))
    await settle()
    expect(get('legend').textContent).toBe('Stem 2')
    expect(root.querySelector('.quiz-directory')).toBeNull()
  })
})

describe('assessment', () => {
  it('shows terms before starting and links to requirements, never a PDF or answer review', async () => {
    api.beatCertAttempt.mockResolvedValue(question(1, 'c2'))
    api.advanceCertAttempt.mockResolvedValue(result)
    await mount()
    expect(get('.course-space').tabIndex).toBe(0)
    expect(get('.facts').textContent).toContain('50')
    expect(get('.feature').textContent).toContain('trainingCenter.desk.examSource')
    expect(get('.feature').textContent).toMatch(/certification\.lessonDraw.*30.*600.*50/s)
    expect(get('.facts').textContent).toContain('75%')
    expect(get('.facts').textContent).toContain('10')
    expect(get('a').getAttribute('href')).toBe('/certification/certificate')
    get('.feature button').click()
    expect(certExamLock.value).toBe(true)
    await settle()
    expect(root.querySelector('a')).toBeNull()
    expect(get('[type=submit]').disabled).toBe(true)
    get('[value=c2]').click()
    await settle()
    get('[type=submit]').click()
    await settle()
    expect(api.advanceCertAttempt).toHaveBeenCalledWith('sitting', 'c2')
    expect(certExamLock.value).toBe(false)
    expect(root.textContent).toContain('100%')
    expect(root.textContent).not.toMatch(
      /certification\.passed|certification\.certNumber|trainingCenter\.download|Classify/
    )
    expect(get('a').getAttribute('href')).toBe('/certification/certificate')
    get('.outcome button').click()
    await settle()
    expect(get('.feature').textContent).toContain('Mapping')
  })

  it('keeps the lock after a lost start and resumes by id, even when the bank has closed', async () => {
    api.startCertAttempt.mockRejectedValue(new Error('offline'))
    api.fetchCertHome
      .mockResolvedValueOnce(home())
      .mockResolvedValue({ ...home('sitting'), closed: [result] })
    api.beatCertAttempt
      .mockRejectedValueOnce(new Error('offline'))
      .mockResolvedValue(question(2, 'c1'))
    await mount()
    get('.feature button').click()
    await settle()
    expect(certExamLock.value).toBe(true)
    get('[role=alert] button').click()
    await settle()
    expect(certExamLock.value).toBe(true)
    get('[role=alert] button').click()
    await settle()
    expect(api.startCertAttempt).toHaveBeenCalledOnce()
    expect(api.beatCertAttempt).toHaveBeenCalledWith('sitting', null)
    expect(get<HTMLInputElement>('[value=c1]').checked).toBe(true)
    expect(get('[type=submit]').textContent).toContain('certification.submit')
  })

  it('serializes rapid selection and next; a lost advance probes without reusing a choice id', async () => {
    let release: (response: CertQuestionState) => void = () => undefined
    api.beatCertAttempt
      .mockReturnValueOnce(
        new Promise<CertQuestionState>((resolve) => {
          release = resolve
        })
      )
      .mockResolvedValueOnce(question(2))
    api.advanceCertAttempt.mockRejectedValue(new Error('lost response'))
    await mount()
    get('.feature button').click()
    await settle()
    get('[value=c1]').click()
    get('[value=c2]').click()
    await nextTick()
    get('[type=submit]').click()
    await settle()
    expect(api.beatCertAttempt).toHaveBeenCalledOnce()
    expect(api.advanceCertAttempt).not.toHaveBeenCalled()
    release(question(1, 'c1'))
    await settle()
    expect(api.advanceCertAttempt).toHaveBeenCalledWith('sitting', 'c2')
    expect(api.beatCertAttempt.mock.calls).toEqual([
      ['sitting', 'c1'],
      ['sitting', null],
    ])
    expect(get('legend').textContent).toBe('Stem 2')
    expect(root.querySelector('input:checked')).toBeNull()
    expect(get('[type=submit]').disabled).toBe(true)
    expect(document.activeElement).toBe(get('.paper h2'))
  })

  it('retains a disconnected choice and retries; only the server settles the deadline', async () => {
    vi.useFakeTimers({ toFake: ['setInterval', 'clearInterval', 'Date'] })
    api.beatCertAttempt
      .mockRejectedValueOnce(new Error('offline'))
      .mockResolvedValueOnce(question(1, 'c1'))
      .mockResolvedValueOnce({ ...result, ended: 'expired', passed: false, score_percent: 50 })
    api.startCertAttempt.mockResolvedValue({
      ...question(),
      expires_at: new Date(Date.now() + 1500).toISOString(),
    })
    await mount()
    get('.feature button').click()
    await settle()
    get('[value=c1]').click()
    await settle()
    expect(get('[role=alert]').textContent).toContain('certification.syncFailed')
    expect(get('[type=submit]').disabled).toBe(true)
    get('[role=alert] button').click()
    await settle()
    expect(get('[type=submit]').disabled).toBe(false)
    expect(api.beatCertAttempt).toHaveBeenLastCalledWith('sitting', 'c1')
    await vi.advanceTimersByTimeAsync(2000)
    expect(root.textContent).toContain('certification.expired')
    expect(certExamLock.value).toBe(false)
    expect(root.querySelector('a')).toBeNull()
    await vi.advanceTimersByTimeAsync(10000)
    expect(api.beatCertAttempt).toHaveBeenCalledTimes(3)
  })

  it('does not automatically repeat a failed submission on later lease renewals', async () => {
    vi.useFakeTimers({ toFake: ['setInterval', 'clearInterval', 'Date'] })
    api.fetchCertHome.mockResolvedValue(home('sitting'))
    api.beatCertAttempt.mockResolvedValueOnce(question(2, 'c1')).mockResolvedValue(question(2))
    api.advanceCertAttempt.mockRejectedValueOnce(new Error('offline')).mockResolvedValue(result)
    await mount()
    get('[type=submit]').click()
    await settle()
    expect(get('[role=alert]').textContent).toContain('certification.advanceFailed')
    await vi.advanceTimersByTimeAsync(5000)
    expect(api.beatCertAttempt.mock.calls).toEqual(Array(3).fill(['sitting', null]))
    expect(api.advanceCertAttempt).toHaveBeenCalledOnce()
    expect(get<HTMLInputElement>('[value=c1]').checked).toBe(true)
    get('[type=submit]').click()
    await settle()
    expect(root.textContent).toContain('trainingCenter.examPassed')
  })

  it('retains records and retries an unavailable exam without starting a new sitting', async () => {
    const data = home()
    data.certificates.push({
      number: 'MG-T-0000-00000',
      issued_at: '2026-01-01T00:00:00Z',
      title: 'Historical exam',
      status: 'revoked',
    })
    api.fetchCertHome.mockResolvedValueOnce(data)
    api.startCertAttempt.mockRejectedValueOnce(new Error('lesson_bank_unavailable'))
    await mount()
    get('.feature button').click()
    await settle()
    expect(certExamLock.value).toBe(false)
    expect(get('.certificate-exam [role=alert]').textContent).toContain(
      'certification.lessonBankUnavailable'
    )
    expect(root.querySelector('.quiz-directory')).not.toBeNull()
    expect(get('.records').textContent).toContain('Historical exam')
    expect(get('.records').textContent).toContain('certification.verifyRevoked')
    expect(get('.feature').textContent).not.toContain('certification.lessonDraw')
    get('.blocked button').click()
    await settle()
    expect(api.startCertAttempt).toHaveBeenCalledOnce()
    expect(get('.feature').textContent).toContain('certification.start')
  })

  it('retries a failed initial fetch and never unlocks on an unresolved resume', async () => {
    setCertExamLock(true)
    api.fetchCertHome
      .mockRejectedValueOnce(new Error('offline'))
      .mockResolvedValue({ ...home(), closed: [{ ...result, ended: 'abandoned', passed: false }] })
    await mount()
    expect(certExamLock.value).toBe(true)
    get('[role=alert] button').click()
    await settle()
    expect(root.textContent).toContain('certification.abandoned')
    expect(certExamLock.value).toBe(false)
  })
})

describe('assessment management', () => {
  it('keeps issued records accessible when the certificate design cannot load', async () => {
    training.fetchTrainingSettings.mockRejectedValueOnce(new Error('offline'))
    api.fetchCertificateRecords.mockResolvedValueOnce({
      total: 1,
      items: [
        {
          number: 'MG-T-0000-00000',
          issued_at: '2026-01-01T00:00:00Z',
          holder_name: 'Teacher',
          title: 'Historical exam',
          status: 'active',
        },
      ],
    })
    await mount('/records')
    expect(get('[role=alert]').textContent).toContain('trainingCenter.loadFailed')
    expect(get('.records a').getAttribute('href')).toBe('/certificate/MG-T-0000-00000')
    expect(get('.records .revoke').disabled).toBe(false)
  })

  it('clears stale bank readiness on a failed sample and can recheck without saving', async () => {
    api.fetchCertOverlap.mockRejectedValueOnce(new Error('lesson_bank_unavailable'))
    await mount('/manage')
    get('.blueprint .outline-action').click()
    await settle()
    expect(get('.readiness').textContent).toContain('certification.lessonBankUnavailable')
    expect(get('.capacity').textContent).not.toContain('certification.lessonDraw')
    get('.blueprint .outline-action').click()
    await settle()
    expect(api.fetchCertLibrary).toHaveBeenCalledTimes(2)
    expect(api.saveCertBlueprint).not.toHaveBeenCalled()
    expect(get('.readiness').textContent).toContain('certification.ready')
  })

  it('shows the fixed lesson draw and saves only the pass mark and timer', async () => {
    api.fetchCertLibrary.mockRejectedValueOnce(new Error('offline'))
    api.fetchCertOverlap.mockResolvedValue({ draws: 12, max_shared: 6, paper_size: 50 })
    await mount('/manage')
    expect(root.querySelector('form')).toBeNull()
    get('[role=alert] button').click()
    await settle()
    expect(get('h1').textContent).toContain('certification.manageTitle')
    get('.blueprint .outline-action').click()
    await settle()
    expect(root.textContent).toContain('certification.overlapResult')
    expect(root.querySelector('[name=theory_count], [name=platform_count]')).toBeNull()
    expect(get('.capacity').textContent).toMatch(/certification\.lessonDraw.*30.*600.*50/s)
    expect(get('.bank').textContent).toContain('certification.localBankNote')
    expect(get('.blueprint [type=submit]').disabled).toBe(true)
    fill('[name=minutes]', '25')
    await nextTick()
    expect(root.textContent).not.toContain('certification.overlapResult')
    get('.blueprint [type=submit]').click()
    await settle()
    expect(api.saveCertBlueprint).toHaveBeenCalledWith({
      pass_percent: 80,
      time_limit_seconds: 1500,
    })
  })

  it('lets a manager check both languages and the correct option before retiring a question', async () => {
    await mount('/manage')
    fill('input[type=search]', 'question 1 on theory')
    await nextTick()
    expect(root.querySelectorAll('.bank li')).toHaveLength(1)
    get('.bank summary').click()
    expect(get<HTMLDetailsElement>('.bank details').open).toBe(true)
    expect(get('.bank .correct').textContent).toContain('乙')
    expect(get('.bank .correct').textContent).toContain('Second')
    expect(root.querySelectorAll('.bank .correct')).toHaveLength(1)
  })

  it('filters by family and confirms retirement without losing draft settings', async () => {
    await mount('/manage')
    expect(root.querySelectorAll('.bank li')).toHaveLength(6)
    fill('[name=pass_percent]', '90')
    fill('input[type=search]', 'platform-1')
    await nextTick()
    expect(root.querySelectorAll('.bank li')).toHaveLength(1)
    get('.retire').click()
    await nextTick()
    expect(api.retireCertQuestion).not.toHaveBeenCalled()
    get('.confirm').click()
    await settle()
    expect(api.retireCertQuestion).toHaveBeenCalledWith('platform1')
    expect(get<HTMLInputElement>('[name=pass_percent]').value).toBe('90')
  })

  it('validates distinct choices, keeps failed edits, and sends bilingual options with explicit correctness', async () => {
    api.addCertQuestion
      .mockRejectedValueOnce(new Error('bad_question'))
      .mockResolvedValueOnce({ id: 'new' })
    await mount('/manage')
    get('.bank header button').click()
    await nextTick()
    expect(root.querySelector('[name=correct]:checked')).toBeNull()
    fill('.bank input[type=text]', ' family ')
    fill('.bank textarea', ' 分类 ')
    fill('.bank .count select', '2')
    await nextTick()
    const rows = root.querySelectorAll<HTMLInputElement>('.choice input[type=text]')
    expect(rows).toHaveLength(4)
    for (const [index, value] of ['甲', 'A', '甲', 'B'].entries()) {
      rows[index].value = value
      rows[index].dispatchEvent(new Event('input'))
    }
    get('.choice input[type=radio]').click()
    get('.bank [type=submit]').click()
    await settle()
    expect(api.addCertQuestion).not.toHaveBeenCalled()
    expect(root.textContent).toContain('certification.invalidQuestion')
    rows[2].value = '乙'
    rows[2].dispatchEvent(new Event('input', { bubbles: true }))
    get('.bank [type=submit]').click()
    await settle()
    expect(root.textContent).toContain('certification.badQuestion')
    expect(api.addCertQuestion).toHaveBeenCalledWith({
      topic: 'theory',
      family_key: 'family',
      stem_zh: '分类',
      stem_en: '分类',
      choices: [
        { zh: '甲', en: 'A' },
        { zh: '乙', en: 'B' },
      ],
      correct_index: 0,
    })
    get('.bank [type=submit]').click()
    await settle()
    expect(root.querySelector('.bank form')).toBeNull()
    expect(api.addCertQuestion).toHaveBeenCalledTimes(2)
  })
})
