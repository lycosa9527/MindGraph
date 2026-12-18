import { type App, createApp, h, nextTick, reactive, ref } from 'vue'

import { afterEach, describe, expect, it, vi } from 'vitest'

import ClipObservationOverlay from '@/components/clipTeaching/ClipObservationOverlay.vue'
import ClipTeachingComments from '@/components/clipTeaching/ClipTeachingComments.vue'
import { isPlayableObservation } from '@/utils/clipObservation'
import type { ClipComment, ClipLessonDetail, ClipMark } from '@/utils/clipTeachingApi'

const api = vi.hoisted(() => ({
  addClipComment: vi.fn(),
  deleteClipComment: vi.fn(),
  errorKey: vi.fn(),
  successKey: vi.fn(),
  copyTextToClipboard: vi.fn(),
}))
vi.mock('@/utils/clipTeachingApi', () => api)
vi.mock('@/utils/copyTextToClipboard', () => api)
vi.mock('@/composables/core/useLanguage', () => ({ useLanguage: () => ({ t: (k: string) => k }) }))
vi.mock('@/composables/core/useNotifications', () => ({ useNotifications: () => api }))
vi.mock('@/components/common/I18nText.vue', () => ({
  default: {
    props: ['k'],
    render(this: { k: string }) {
      return this.k
    },
  },
}))

const lesson: ClipLessonDetail = {
  id: 'lesson',
  organization_id: 1,
  owner_id: 1,
  owner_name: 'A',
  is_owner: false,
  can_manage: false,
  editing_finished: true,
  title: 'Class',
  source_version: 2,
  revision: 1,
  has_video: true,
  video_storage: 'local',
  video_status: null,
  vod_media_id: null,
  has_deck: false,
  preview_status: 'none',
  created_at: null,
  updated_at: null,
  duration_ms: 12000,
  trim_start_ms: 0,
  trim_end_ms: null,
  chapters: [],
  slices: [
    { id: 'first', title: 'First', start_ms: 1000, end_ms: 4000 },
    { id: 'second', title: 'Repeated', start_ms: 1000, end_ms: 4000 },
    { id: 'open', title: 'Final', start_ms: 9000, end_ms: null },
  ],
}
const pin: ClipMark = { kind: 'pin', x: 0.2, y: 0.5, x2: 0.2, y2: 0.5 }
const comment: ClipComment = {
  id: 1,
  user_id: 1,
  author_name: 'A',
  body: 'Observation',
  can_delete: false,
  created_at: null,
  slice_id: 'second',
  source_version: 2,
  start_ms: 2000,
  end_ms: 4000,
  tags: ['A'],
  marks: [pin],
  replies: [],
}

describe('playable observations', () => {
  it('binds a half-open point or contained range to a single occurrence and recording', () => {
    const playable = (patch: Partial<ClipComment>) =>
      isPlayableObservation({ ...comment, ...patch }, lesson, 12000)
    expect(playable({})).toBe(true)
    expect(playable({ start_ms: 1000, end_ms: null })).toBe(true)
    expect(playable({ start_ms: 4000, end_ms: null })).toBe(false)
    expect(playable({ start_ms: 999 })).toBe(false)
    expect(playable({ end_ms: 2000 })).toBe(false)
    expect(playable({ end_ms: 4001 })).toBe(false)
    expect(playable({ source_version: 1 })).toBe(false)
    expect(playable({ slice_id: null, start_ms: null, end_ms: null })).toBe(false)
    expect(
      isPlayableObservation(comment, { ...lesson, slices: lesson.slices.slice(0, 1) }, 12000)
    ).toBe(false)
    expect(
      isPlayableObservation(comment, { ...lesson, slices: [...lesson.slices].reverse() }, 12000)
    ).toBe(true)
  })

  it('clamps an open slice to the available recording', () => {
    const note = { ...comment, slice_id: 'open', start_ms: 11000, end_ms: 12000 }
    expect(isPlayableObservation(note, lesson, 12000)).toBe(true)
    expect(isPlayableObservation(note, lesson, 11999)).toBe(false)
    expect(isPlayableObservation(note, lesson, 0)).toBe(true)
    expect(isPlayableObservation(note, { ...lesson, has_video: false }, 12000)).toBe(false)
  })
})

let app: App
const host = document.createElement('div')
afterEach(() => {
  app?.unmount()
  host.remove()
})

function mountPanel(comments: ClipComment[] = [comment]) {
  const props = reactive({
    lesson: { ...lesson },
    comments,
    selectedId: null as number | null,
    clock: { sliceId: 'second', sourceMs: 2000, sequenceMs: 4000 },
    duration: 12000,
  })
  const panel = ref<InstanceType<typeof ClipTeachingComments>>()
  const events = {
    onPause: vi.fn(),
    onDrawing: vi.fn(),
    onSelect: vi.fn(),
    onFilter: vi.fn(),
    onUpdated: vi.fn((items: ClipComment[]) => {
      props.comments = items
    }),
  }
  app = createApp(() => h(ClipTeachingComments, { ...props, ...events, ref: panel }))
  document.body.append(host)
  app.mount(host)
  if (!panel.value) throw new Error('Discussion panel did not mount')
  return { props, events, panel: panel.value }
}

function button(key: string): HTMLButtonElement {
  const found = [...host.querySelectorAll('button')].find(
    (item) => item.textContent.includes(key) || item.getAttribute('aria-label') === key
  )
  if (!found) throw new Error(`Missing action: ${key}`)
  return found
}

async function enter(selector: string, text: string) {
  const input = host.querySelector<HTMLInputElement | HTMLTextAreaElement>(selector)
  if (!input) throw new Error(`Missing input: ${selector}`)
  input.value = text
  input.dispatchEvent(new Event('input'))
  await nextTick()
}

describe('observation panel', () => {
  it('captures the source occurrence and bounds the replay while displaying sequence time', async () => {
    const { panel, events } = mountPanel([])
    panel.start()
    await nextTick()
    expect(events.onPause).toHaveBeenCalled()
    expect(host.querySelector('strong')?.textContent).toContain('0:04')
    button('clipTeaching.note.range').click()
    button('clipTeaching.note.wait').click()
    await nextTick()
    await enter('input[type="number"]', '2.001')
    expect(button('clipTeaching.commentSend').disabled).toBe(true)
    await enter('input[type="number"]', '2')
    await enter('input[placeholder]', '  custom ')
    api.addClipComment.mockResolvedValueOnce([comment])
    button('clipTeaching.commentSend').click()
    await vi.waitFor(() => expect(events.onUpdated).toHaveBeenCalledWith([comment]))
    expect(api.addClipComment).toHaveBeenCalledWith('lesson', '', null, {
      slice_id: 'second',
      source_version: 2,
      start_ms: 2000,
      end_ms: 4000,
      tags: ['clipTeaching.note.wait', 'custom'],
      marks: [],
    })
    expect(host.querySelector('textarea')).toBeNull()
    expect(events.onDrawing).toHaveBeenLastCalledWith(null)
  })

  it('accepts a marks-only draft, rejects off-frame input and hides obsolete footage', async () => {
    const { panel, props, events } = mountPanel()
    button('clipTeaching.note.observe').click()
    await nextTick()
    button('clipTeaching.note.pin').click()
    panel.addMark(pin)
    await nextTick()
    expect(events.onDrawing).toHaveBeenLastCalledWith({ tool: 'pin', marks: [pin] })
    expect(button('clipTeaching.commentSend').disabled).toBe(false)
    props.clock.sliceId = 'first'
    await nextTick()
    panel.addMark(pin)
    expect(events.onDrawing).toHaveBeenLastCalledWith(null)
    expect(button('clipTeaching.note.pin').disabled).toBe(true)
    expect(button('clipTeaching.commentSend').disabled).toBe(false)
    props.lesson.source_version++
    await nextTick()
    expect(button('clipTeaching.commentSend').disabled).toBe(true)
    expect(host.querySelector('.timestamp')).toBeNull()
    expect(host.textContent).toContain('Observation')
    expect(host.textContent).toContain('clipTeaching.note.stale')
  })

  it('uses the last pause update for a point, supports undo and posts only the remaining marks', async () => {
    const { panel, props, events } = mountPanel([])
    panel.start()
    props.clock.sourceMs = 2016
    await new Promise(requestAnimationFrame)
    await nextTick()
    expect(host.querySelector('strong')?.textContent).toContain('0:04.016')
    button('clipTeaching.note.pin').click()
    panel.addMark(pin)
    panel.addMark({ ...pin, x: 0.1, x2: 0.1 })
    await nextTick()
    button('clipTeaching.note.undo').click()
    await nextTick()
    expect(events.onDrawing).toHaveBeenLastCalledWith({ tool: 'pin', marks: [pin] })
    api.addClipComment.mockResolvedValueOnce([comment])
    button('clipTeaching.commentSend').click()
    await vi.waitFor(() => expect(events.onUpdated).toHaveBeenCalledWith([comment]))
    expect(api.addClipComment).toHaveBeenCalledWith('lesson', '', null, {
      slice_id: 'second',
      source_version: 2,
      start_ms: 2016,
      end_ms: null,
      tags: [],
      marks: [pin],
    })
  })

  it('releases the drawing lock before selection and preserves an unsent draft', async () => {
    const { panel, events } = mountPanel()
    panel.start()
    await nextTick()
    await enter('textarea', 'note')
    button('clipTeaching.note.pin').click()
    panel.addMark(pin)
    await nextTick()
    button('0:04').click()
    expect(events.onSelect).toHaveBeenCalledWith(comment)
    expect(events.onDrawing).toHaveBeenLastCalledWith(null)
    const draws = events.onDrawing.mock.invocationCallOrder
    expect(draws[draws.length - 1]).toBeLessThan(events.onSelect.mock.invocationCallOrder[0])
    expect(host.querySelector('textarea')?.value).toBe('note')
  })

  it('filters the timeline, reveals linked threads, and shares an organization URL', async () => {
    const { props, events } = mountPanel([comment, { ...comment, id: 2, tags: ['B'] }])
    const select = host.querySelector('select')
    if (!select) throw new Error('Missing tag filter')
    select.value = 'B'
    select.dispatchEvent(new Event('change'))
    await nextTick()
    expect(events.onFilter).toHaveBeenCalledWith('B')
    expect(host.querySelector('[data-thread="1"]')).toBeNull()
    props.selectedId = 1
    await nextTick()
    const selected = host.querySelector('[aria-current="true"]')
    if (!selected) throw new Error('Missing linked thread')
    expect(selected.getAttribute('data-thread')).toBe('1')
    selected.scrollIntoView = vi.fn()
    await nextTick()
    expect(selected.scrollIntoView).toHaveBeenCalledWith({ block: 'nearest' })
    expect(events.onFilter).toHaveBeenLastCalledWith('')
    button('clipTeaching.note.copy').click()
    expect(api.copyTextToClipboard).toHaveBeenCalledWith(
      `${location.origin}/clip-teaching/lesson?observation=1`
    )
  })

  it('retains a failed general note and submits plain one-level replies', async () => {
    const { events } = mountPanel()
    button('clipTeaching.note.general').click()
    await nextTick()
    await enter('textarea', '  general  ')
    api.addClipComment.mockRejectedValueOnce(new Error('offline'))
    button('clipTeaching.commentSend').click()
    await vi.waitFor(() => expect(api.errorKey).toHaveBeenCalled())
    expect(events.onUpdated).not.toHaveBeenCalled()
    expect(api.addClipComment).toHaveBeenCalledWith('lesson', 'general', null, undefined)
    expect(host.querySelector('textarea')?.value).toBe('  general  ')
    button('clipTeaching.note.cancel').click()
    button('clipTeaching.reply').click()
    await nextTick()
    await enter('.reply-box textarea', 'reply')
    api.addClipComment.mockResolvedValueOnce([comment])
    button('clipTeaching.commentSend').click()
    await vi.waitFor(() => expect(events.onUpdated).toHaveBeenCalledWith([comment]))
    expect(api.addClipComment).toHaveBeenLastCalledWith('lesson', 'reply', 1)
  })

  it('only offers moderation for permitted comments and replies', async () => {
    const { events } = mountPanel([
      { ...comment, replies: [{ ...comment, id: 2, can_delete: true }] },
    ])
    expect(host.querySelectorAll('[aria-label="clipTeaching.deleteComment"]')).toHaveLength(1)
    vi.spyOn(window, 'confirm').mockReturnValueOnce(false).mockReturnValueOnce(true)
    button('clipTeaching.deleteComment').click()
    expect(api.deleteClipComment).not.toHaveBeenCalled()
    api.deleteClipComment.mockResolvedValueOnce([comment])
    button('clipTeaching.deleteComment').click()
    await vi.waitFor(() => expect(events.onUpdated).toHaveBeenCalledWith([comment]))
    expect(api.deleteClipComment).toHaveBeenCalledWith('lesson', 2)
  })
})

describe('frame overlay', () => {
  it('uses visible-image coordinates, clamps drags, ignores cancellations and renders percentages', async () => {
    const tool = ref<ClipMark['kind'] | null>('box')
    const marks = ref<ClipMark[]>([])
    app = createApp(() =>
      h(ClipObservationOverlay, {
        tool: tool.value,
        marks: marks.value,
        onAdd: (mark: ClipMark) => marks.value.push(mark),
      })
    )
    app.mount(host)
    const svg = host.querySelector('svg')
    if (!svg) throw new Error('Missing overlay')
    svg.setPointerCapture = vi.fn()
    vi.spyOn(svg, 'getBoundingClientRect').mockReturnValue(new DOMRect(50, 20, 200, 100))
    const pointer = (type: string, clientX: number, clientY: number, pointerId = 2) =>
      svg.dispatchEvent(new PointerEvent(type, { pointerId, clientX, clientY }))
    pointer('pointerdown', 200, 70)
    pointer('pointerup', 300, 40, 3)
    expect(marks.value).toHaveLength(0)
    pointer('pointerup', -10, 200)
    expect(marks.value).toEqual([{ kind: 'box', x: 0.75, y: 0.5, x2: 0, y2: 1 }])
    tool.value = 'arrow'
    await nextTick()
    expect(svg.querySelector('rect')?.getAttribute('width')).toBe('75%')
    pointer('pointerdown', 90, 70)
    pointer('pointercancel', 200, 120)
    pointer('pointerup', 200, 120)
    expect(marks.value).toHaveLength(1)
    pointer('pointerdown', 90, 70)
    pointer('pointermove', 120, 90)
    pointer('pointerup', 250, 20)
    expect(marks.value[1]).toEqual({ ...pin, kind: 'arrow', x2: 1, y2: 0 })
    tool.value = 'pin'
    await nextTick()
    pointer('pointerdown', 90, 70)
    pointer('pointerup', 90, 70)
    expect(marks.value[2]).toEqual(pin)
    tool.value = null
    await nextTick()
    expect(svg.querySelector('circle')?.getAttribute('cx')).toBe('20%')
    expect(svg.classList.contains('drawing')).toBe(false)
  })
})
