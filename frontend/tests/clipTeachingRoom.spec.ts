import { type App, createApp, nextTick, reactive } from 'vue'

import { afterEach, describe, expect, it, vi } from 'vitest'

import ClipTeachingListPage from '@/pages/ClipTeachingListPage.vue'
import ClipTeachingPage from '@/pages/ClipTeachingPage.vue'
import {
  pathForLockedClientShell,
  shouldSkipMobileRouteRedirect,
} from '@/utils/mobileRouteRedirect'

const api = vi.hoisted(() => ({
  listClipLessons: vi.fn(),
  fetchClipLesson: vi.fn(),
  fetchClipWaveform: vi.fn(),
  fetchClipAnalysis: vi.fn(),
  startClipAnalysis: vi.fn(),
  addClipComment: vi.fn(),
  listClipComments: vi.fn(),
  seek: vi.fn(),
  pause: vi.fn(),
}))
const route = reactive({ params: { id: 'lesson' }, query: { observation: '7' } })
let advance: (sliceId: string, sourceMs: number, sequenceMs: number) => void
vi.mock('@/utils/clipTeachingApi', () => api)
vi.mock('@/stores/auth', () => ({ useAuthStore: () => ({ user: { id: 'teacher' } }) }))
vi.mock('vue-router', () => ({
  useRoute: () => route,
  useRouter: () => ({ push: vi.fn() }),
  onBeforeRouteLeave: vi.fn(),
  onBeforeRouteUpdate: vi.fn(),
}))
vi.mock('@/composables/core/useLanguage', () => ({
  useLanguage: () => ({ t: (key: string) => key }),
}))
vi.mock('@/composables/core/useNotifications', () => ({ useNotifications: () => ({}) }))
vi.mock('@/components/common/I18nText.vue', () => ({
  default: { props: ['k'], template: '<span>{{k}}</span>' },
}))
vi.mock('@/components/clipTeaching/ClipTeachingSlideStrip.vue', () => ({
  default: { template: '<div class="slides" />' },
}))
vi.mock('@/components/clipTeaching/ClipTeachingPlayer.vue', () => ({
  default: {
    props: ['markers', 'chapters', 'caption', 'sourceMode', 'slices'],
    emits: ['time', 'duration', 'marker', 'chapter'],
    methods: { seek: api.seek, pause: api.pause },
    mounted(this: {
      sourceMode: boolean
      slices: { id: string }[]
      $emit: (name: string, value: unknown) => void
    }) {
      advance = (sliceId, sourceMs, sequenceMs) =>
        this.$emit('time', { sliceId, sourceMs, sequenceMs })
      this.$emit(
        'time',
        this.sourceMode
          ? { sliceId: '', sourceMs: 2500, sequenceMs: 2500 }
          : this.slices.length === 1
            ? { sliceId: this.slices[0].id, sourceMs: 2500, sequenceMs: 2500 }
            : { sliceId: 'repeat', sourceMs: 2500, sequenceMs: 3500 }
      )
      this.$emit('duration', 9000)
    },
    template: `<div class="player">
    <slot />
    <span class="caption">{{ caption }}</span>
    <button class="chapter" v-for="row in chapters" :key="row.id" @click="$emit('chapter',row.id)">{{row.ms}}</button>
    <button v-for="marker in markers" :key="marker.id" @click="$emit('marker',marker.id)">{{marker.ms}}</button>
  </div>`,
  },
}))

const lesson = {
  id: 'lesson',
  title: 'Questions',
  owner_name: 'Lee',
  is_owner: true,
  can_manage: false,
  source_version: 2,
  revision: 3,
  editing_finished: true,
  has_video: true,
  video_storage: 'local',
  has_deck: false,
  preview_status: 'none',
  slices: [
    { id: 'first', title: 'First', start_ms: 1000, end_ms: 3000 },
    { id: 'repeat', title: 'Repeat', start_ms: 1000, end_ms: 3000 },
  ],
}
const analysis = {
  source_version: 2,
  revision: 3,
  editing_finished: true,
  timebase: 'sequence',
  status: 'idle',
  cues: [],
  activities: [],
}
const note = {
  id: 7,
  author_name: 'Jo',
  body: 'Wait for it',
  slice_id: 'repeat',
  source_version: 2,
  start_ms: 2500,
  end_ms: 3000,
  tags: ['Wait'],
  marks: [{ kind: 'pin', x: 0.25, y: 0.5, x2: 0.25, y2: 0.5 }],
  replies: [],
}

let app: App
const root = document.createElement('div')
async function mount(page: typeof ClipTeachingPage | typeof ClipTeachingListPage) {
  app = createApp(page)
  app.component('RouterLink', { props: { to: String }, template: '<a :href="to"><slot /></a>' })
  app.mount(document.body.appendChild(root))
  await vi.waitFor(() => expect(root.querySelector('h1')?.textContent).toBeTruthy())
  await nextTick()
}
afterEach(() => {
  app.unmount()
  root.remove()
  route.query.observation = '7'
  vi.clearAllMocks()
})

describe('clip teaching review workflow', () => {
  it('opens the exact repeated occurrence from a shared link and keeps a draft across tabs', async () => {
    api.fetchClipAnalysis.mockResolvedValue(analysis)
    api.fetchClipLesson.mockResolvedValue(lesson)
    api.listClipComments.mockResolvedValue([note, { ...note, id: 8, source_version: 1 }])
    await mount(ClipTeachingPage)
    await vi.waitFor(() => expect(api.seek).toHaveBeenCalledWith(3500, true, 4000))
    expect(root.querySelectorAll('header nav button')).toHaveLength(2)
    expect(root.querySelectorAll('aside nav button')).toHaveLength(3)
    expect(root.querySelector('a[href$="/edit"]')).toBeNull()
    expect(root.querySelectorAll('.player button')).toHaveLength(1)
    expect(root.querySelector('.player circle')?.getAttribute('cx')).toBe('25%')
    expect(root.querySelector('[data-thread="8"] .stale')).not.toBeNull()
    expect(root.querySelectorAll('aside .feed-note')).toHaveLength(1)
    expect(root.querySelector('aside .lines [aria-current="true"] .feed-tag')?.textContent).toBe(
      'Wait'
    )
    const player = root.querySelector('.player')
    root.querySelector<HTMLButtonElement>('.below .course-action')?.click()
    await vi.waitFor(() => expect(root.querySelector('textarea')).not.toBeNull())
    const textarea = root.querySelector('textarea')
    if (!textarea) throw Error('No observation field')
    textarea.value = 'Why did they pause?'
    textarea.dispatchEvent(new Event('input'))
    const tabs = root.querySelectorAll<HTMLButtonElement>('header nav button')
    tabs[0].click()
    await nextTick()
    expect(root.querySelectorAll('.player')).toHaveLength(2)
    expect(root.querySelector('aside,.slice-tools')).toBeNull()
    expect(root.querySelector<HTMLInputElement>('#clip-slice-name')?.value).toBe('Repeat')
    tabs[1].click()
    await nextTick()
    expect(root.querySelector('textarea')?.value).toBe('Why did they pause?')
    expect(root.querySelector('.player')).not.toBe(player)
    expect(api.pause).toHaveBeenCalled()
    expect(shouldSkipMobileRouteRedirect('/clip-teaching/lesson')).toBe(true)
    expect(pathForLockedClientShell('/clip-teaching/lesson', 'mobile')).toBeNull()
  })

  it('reuses the course transcript, seeks repeated cues and opens the right activity from its dot', async () => {
    route.query.observation = ''
    api.fetchClipLesson.mockResolvedValue(lesson)
    api.listClipComments.mockResolvedValue([])
    api.fetchClipAnalysis.mockResolvedValue(analysis)
    api.startClipAnalysis.mockResolvedValue({
      ...analysis,
      status: 'ready',
      cues: [
        { start_ms: 100, end_ms: 900, text: 'Question' },
        { start_ms: 1400, end_ms: 1600, text: 'Answer' },
        { start_ms: 2100, end_ms: 2900, text: 'Question' },
        { start_ms: 3400, end_ms: 3600, text: 'Answer' },
      ],
      activities: [
        { start_ms: 100, title: 'Introduction', summary: 'Initial task' },
        { start_ms: 1400, title: 'Response', summary: 'Class exchange' },
        { start_ms: 2100, title: 'Second example', summary: 'Repeated question' },
        { start_ms: 3400, title: 'Reasoning', summary: 'Class exchange' },
      ],
    })
    await mount(ClipTeachingPage)
    expect(api.startClipAnalysis).not.toHaveBeenCalled()
    root.querySelector<HTMLButtonElement>('.slice-tools .audio')?.click()
    await vi.waitFor(() => expect(root.querySelector('.caption')?.textContent).toBe('Answer'))
    expect(api.startClipAnalysis).toHaveBeenCalledWith('lesson', 2, 3, expect.any(AbortSignal))
    const input = root.querySelector<HTMLInputElement>('aside input[type="search"]')
    if (!input) throw new Error('Missing transcript search')
    input.value = 'answer'
    input.dispatchEvent(new Event('input'))
    await nextTick()
    const matches = root.querySelectorAll<HTMLButtonElement>('.lines button')
    expect(matches).toHaveLength(2)
    expect(matches[1].getAttribute('aria-current')).toBe('true')
    matches[1].click()
    expect(api.seek).toHaveBeenLastCalledWith(3400, true)
    const dots = root.querySelectorAll<HTMLButtonElement>('.chapter')
    expect(dots).toHaveLength(4)
    dots[2].click()
    await nextTick()
    expect(api.seek).toHaveBeenLastCalledWith(2100, true)
    expect(root.querySelector('aside nav [aria-pressed="true"]')?.textContent).toContain(
      'clipTeaching.activities'
    )
    expect(root.querySelector('aside [aria-current="step"]')?.textContent).toContain('Reasoning')
  })

  it('keeps tools locked even on a shared link until the saved cut is explicitly finished', async () => {
    api.fetchClipLesson.mockResolvedValue({
      ...lesson,
      editing_finished: false,
      slices: [{ id: 'full', title: 'Video', start_ms: 0, end_ms: null }],
    })
    api.listClipComments.mockResolvedValue([])
    api.fetchClipAnalysis.mockResolvedValue({
      ...analysis,
      status: 'processing',
      stage: 'extracting',
      cues: [],
      activities: [],
    })
    api.startClipAnalysis.mockResolvedValue({
      status: 'processing',
      source_version: 2,
      revision: 3,
    })
    api.addClipComment.mockResolvedValue([])
    await mount(ClipTeachingPage)
    expect(root.querySelector('header [aria-pressed="true"]')?.textContent).toContain(
      'clipTeaching.inline.edit'
    )
    expect(root.querySelector('header nav button:last-child:disabled')).not.toBeNull()
    expect(root.querySelector('aside,.slice-tools,textarea')).toBeNull()
    expect(api.startClipAnalysis).not.toHaveBeenCalled()
    expect(api.fetchClipAnalysis).not.toHaveBeenCalled()
    expect(root.querySelector('.tool-row [aria-label="clipTeaching.editor.split"]')).not.toBeNull()
    expect(root.querySelector('.inline-editor')?.textContent).toContain(
      'clipTeaching.inline.localHint'
    )
    expect(root.querySelectorAll('.player')).toHaveLength(2)
    root.querySelector<HTMLButtonElement>('.finish')?.click()
    await vi.waitFor(() =>
      expect(root.querySelector('.slice-tools .audio')?.textContent).toContain(
        'clipTeaching.editor.extracting'
      )
    )
    expect(api.startClipAnalysis).toHaveBeenCalledExactlyOnceWith('lesson', 2, 3)
    expect(root.querySelectorAll('.player')).toHaveLength(1)
    root.querySelectorAll<HTMLButtonElement>('aside nav button')[2].click()
    await nextTick()
    root.querySelector<HTMLButtonElement>('aside .chips button')?.click()
    await vi.waitFor(() => expect(root.querySelector('textarea')).not.toBeNull())
    expect(root.querySelector('header [aria-pressed="true"]')?.textContent).toContain(
      'clipTeaching.tools.tab'
    )
    root.querySelector<HTMLButtonElement>('.observation-compose .note-primary')?.click()
    await vi.waitFor(() =>
      expect(api.addClipComment).toHaveBeenCalledWith('lesson', '', null, {
        slice_id: 'full',
        start_ms: 2500,
        end_ms: null,
        source_version: 2,
        tags: ['clipTeaching.note.question'],
        marks: [],
      })
    )
  })

  it('replays the current sentence and posts a timed tag on the repeated occurrence', async () => {
    route.query.observation = ''
    api.fetchClipLesson.mockResolvedValue(lesson)
    api.listClipComments.mockResolvedValue([])
    api.fetchClipAnalysis.mockResolvedValue({
      ...analysis,
      status: 'ready',
      cues: [
        { start_ms: 1400, end_ms: 1600, text: 'Student explanation' },
        { start_ms: 3400, end_ms: 3600, text: 'Student explanation' },
      ],
      activities: [{ start_ms: 1200, title: 'Reasoning', summary: 'Thinking aloud' }],
    })
    api.addClipComment.mockResolvedValue([note])
    await mount(ClipTeachingPage)
    const actions = root.querySelectorAll<HTMLButtonElement>(
      '.slice-tools .tool-row:first-child button'
    )
    actions[1].click()
    await nextTick()
    root.querySelectorAll<HTMLButtonElement>('.selection button')[2].click()
    expect(api.seek).toHaveBeenLastCalledWith(3400, true, 3600)
    root.querySelector<HTMLButtonElement>('.slice-tools .presets button')?.click()
    await vi.waitFor(() => expect(root.querySelector('textarea')).not.toBeNull())
    root.querySelector<HTMLButtonElement>('.observation-compose .note-primary')?.click()
    await vi.waitFor(() =>
      expect(api.addClipComment).toHaveBeenCalledWith('lesson', '', null, {
        slice_id: 'repeat',
        start_ms: 2400,
        end_ms: 2600,
        source_version: 2,
        tags: ['clipTeaching.note.question'],
        marks: [],
      })
    )
    await vi.waitFor(() => expect(root.querySelectorAll('aside .lines button')).toHaveLength(3))
    expect(root.querySelector('.selection time')).toBeNull()
    root.querySelector<HTMLButtonElement>('aside .feed-tag')?.click()
    await vi.waitFor(() => expect(api.seek).toHaveBeenLastCalledWith(3500, true, 4000))
    expect(api.startClipAnalysis).not.toHaveBeenCalled()
  })

  it('follows speech and silent annotations together, pausing follow for manual review', async () => {
    route.query.observation = ''
    api.fetchClipLesson.mockResolvedValue(lesson)
    api.listClipComments.mockResolvedValue([note])
    api.fetchClipAnalysis.mockResolvedValue({
      ...analysis,
      status: 'ready',
      cues: [
        { start_ms: 200, end_ms: 800, text: 'Question' },
        { start_ms: 2200, end_ms: 2800, text: 'Question' },
      ],
      activities: [],
    })
    await mount(ClipTeachingPage)
    const list = root.querySelector<HTMLElement>('.lines')
    if (!list) throw Error('Missing transcript')
    const rows = list.querySelectorAll('button')
    expect(rows).toHaveLength(3)
    expect(rows[2].textContent).toContain('Wait')
    Object.defineProperty(rows[1], 'offsetTop', { value: 160 })
    Object.defineProperty(rows[2], 'offsetTop', { value: 300 })
    advance('repeat', 1300, 2300)
    await nextTick()
    expect(list.scrollTop).toBe(160)
    list.dispatchEvent(new Event('wheel'))
    advance('repeat', 2500, 3500)
    await nextTick()
    expect(list.scrollTop).toBe(160)
    expect(rows[2].getAttribute('aria-current')).toBe('true')
    root.querySelector<HTMLButtonElement>('aside .tools button')?.click()
    await nextTick()
    expect(list.scrollTop).toBe(300)
    const search = root.querySelector<HTMLInputElement>('aside input[type="search"]')
    if (!search) throw Error('Missing search')
    search.value = 'wait'
    search.dispatchEvent(new Event('input'))
    await nextTick()
    expect(list.querySelectorAll('button')).toHaveLength(1)
    expect(list.querySelector('.feed-tag')?.textContent).toBe('Wait')
  })

  it('sets start and end from playback and refuses an observation crossing a cut', async () => {
    route.query.observation = ''
    api.fetchClipLesson.mockResolvedValue(lesson)
    api.listClipComments.mockResolvedValue([])
    api.fetchClipAnalysis.mockResolvedValue(analysis)
    await mount(ClipTeachingPage)
    advance('first', 2000, 1000)
    await nextTick()
    const [start, end, replay] = root.querySelectorAll<HTMLButtonElement>('.selection button')
    start.click()
    await nextTick()
    expect(end.disabled).toBe(true)
    advance('repeat', 1500, 2500)
    await nextTick()
    end.click()
    await nextTick()
    expect(replay.disabled).toBe(true)
    expect(root.querySelector('.selection [role="status"]')?.textContent).toContain(
      'clipTeaching.inline.outside'
    )
    advance('first', 2800, 1800)
    await nextTick()
    end.click()
    await nextTick()
    replay.click()
    expect(api.seek).toHaveBeenLastCalledWith(1000, true, 1800)
  })

  it('searches creator and title, and does not show management actions to former owners', async () => {
    api.listClipLessons.mockResolvedValue({
      can_manage: false,
      items: [lesson, { ...lesson, id: 'other', title: 'Math', owner_name: 'Lin' }],
    })
    await mount(ClipTeachingListPage)
    expect(root.querySelector('dialog, .actions, header button')).toBeNull()
    const input = root.querySelector<HTMLInputElement>('input[type="search"]')
    if (!input) throw Error('Missing lesson search')
    for (const term of ['lee', 'QUESTIONS']) {
      input.value = term
      input.dispatchEvent(new Event('input'))
      await nextTick()
      expect(root.querySelectorAll('article')).toHaveLength(1)
      expect(root.querySelector('h3')?.textContent).toBe('Questions')
    }
  })
})
