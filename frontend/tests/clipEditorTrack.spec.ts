import { type App, createApp, h, nextTick, reactive } from 'vue'

import { afterEach, describe, expect, it, vi } from 'vitest'

import ClipEditorTrack from '@/components/clipTeaching/ClipEditorTrack.vue'
import type { ClipSlice } from '@/utils/clipTeachingApi'
import { clipSequence } from '@/utils/clipTeachingTimeline'

vi.mock('@/composables/core/useLanguage', () => ({
  useLanguage: () => ({ t: (key: string) => key }),
}))
vi.mock('@/components/common/I18nText.vue', () => ({
  default: { props: ['k'], template: '<span>{{ k }}</span>' },
}))

const slices: ClipSlice[] = [
  { id: 'a', title: 'First', start_ms: 500, end_ms: 2500 },
  { id: 'b', title: 'Again', start_ms: 500, end_ms: 2500 },
  { id: 'c', title: 'Last', start_ms: 4000, end_ms: null },
]

const root = document.createElement('div')
let app: App

function mount(clips = slices, duration = 10000) {
  const state = reactive({
    slices: clips,
    spans: clipSequence(clips, duration),
    position: 3000,
    active: 1,
    zoom: 1,
    videoHidden: undefined as boolean | undefined,
    audioMuted: undefined as boolean | undefined,
  })
  const select = vi.fn()
  const move = vi.fn()
  app = createApp({
    render: () =>
      h(ClipEditorTrack, {
        ...state,
        onSelect: select,
        onMove: move,
        'onUpdate:zoom': (value: number) => (state.zoom = value),
        'onUpdate:videoHidden': (value: boolean) => (state.videoHidden = value),
        'onUpdate:audioMuted': (value: boolean) => (state.audioMuted = value),
      }),
  })
  app.mount(document.body.appendChild(root))
  return { state, select, move }
}

function el(selector: string) {
  const element = root.querySelector<HTMLElement>(selector)
  if (!element) throw new Error(`Missing ${selector}`)
  return element
}

function input(selector: string, ms: number) {
  const control = el(selector) as HTMLInputElement
  control.value = String(ms)
  control.dispatchEvent(new Event('input', { bubbles: true }))
}

function key(selector: string, key: string, modifiers: KeyboardEventInit = {}) {
  const event = new KeyboardEvent('keydown', { key, ...modifiers, bubbles: true, cancelable: true })
  el(selector).dispatchEvent(event)
  expect(event.defaultPrevented).toBe(true)
}

afterEach(() => {
  app.unmount()
  root.remove()
})

describe('linked editor tracks', () => {
  it('aligns even a 1 ms cut, durations, selection and one sequence playhead', () => {
    mount([
      { ...slices[0], end_ms: 501 },
      { ...slices[1], start_ms: 1, end_ms: 10000 },
    ])
    expect(root.querySelectorAll('.track button')).toHaveLength(2)
    for (const lane of ['.track', '.audio-track']) {
      const first = el(`${lane} button`)
      const second = el(`${lane} button:nth-child(2)`)
      expect(first.style.width).toBe('0.01%')
      expect(first.textContent).toContain('0:00.001')
      expect(second.style.left).toBe('0.01%')
      expect(second.style.width).toBe('99.99%')
      expect(second.textContent).toContain('2. Again')
      expect(second.getAttribute('aria-pressed')).toBe('true')
    }
    expect(root.querySelectorAll('.cursor')).toHaveLength(1)
    expect(el('.cursor').style.left).toBe('30%')
  })

  it('maps exact cuts to the next occurrence and clamps the end to a playable frame', () => {
    const { select } = mount()
    input('.ruler input', 2000)
    expect(select).toHaveBeenLastCalledWith(slices[1], 500)
    input('.ruler input', 4000)
    expect(select).toHaveBeenLastCalledWith(slices[2], 4000)
    input('.ruler input', 10000)
    expect(select).toHaveBeenLastCalledWith(slices[2], 9999)
    key('.ruler input', 'Home')
    expect(select).toHaveBeenLastCalledWith(slices[0], 500)
    key('.ruler input', 'ArrowRight')
    expect(select).toHaveBeenLastCalledWith(slices[2], 4000)
    key('.ruler input', 'ArrowLeft', { shiftKey: true })
    expect(select).toHaveBeenLastCalledWith(slices[1], 1499)
  })

  it('seeks from either lane, retaining the occurrence and exact local offset', () => {
    const { select } = mount()
    for (const lane of ['.track', '.audio-track']) {
      const clip = el(`${lane} button:nth-child(2)`)
      vi.spyOn(clip, 'getBoundingClientRect').mockReturnValue(new DOMRect(100, 0, 200, 40))
      clip.dispatchEvent(new MouseEvent('click', { detail: 1, clientX: 250 }))
      expect(select).toHaveBeenLastCalledWith(slices[1], 2000)
      clip.dispatchEvent(new MouseEvent('click', { detail: 1, clientX: 300 }))
      expect(select).toHaveBeenLastCalledWith(slices[1], 2499)
      clip.click()
      expect(select).toHaveBeenLastCalledWith(slices[1], 500)
    }
  })

  it('highlights the linked pair and emits a single move for drag or Alt+Arrow', async () => {
    const { move } = mount()
    el('.audio-track button').dispatchEvent(new Event('dragstart'))
    el('.track button:last-child').dispatchEvent(new Event('dragover'))
    await nextTick()
    expect(root.querySelectorAll('.moving')).toHaveLength(2)
    expect(root.querySelectorAll('.target')).toHaveLength(2)
    el('.track button:last-child').dispatchEvent(new Event('drop'))
    await nextTick()
    expect(root.querySelector('.moving,.target')).toBeNull()
    expect(move).toHaveBeenCalledExactlyOnceWith(0, 2)
    key('.audio-track button:nth-child(2)', 'ArrowLeft', { altKey: true })
    key('.track button:last-child', 'ArrowRight', { altKey: true })
    expect(move).toHaveBeenCalledTimes(2)
    expect(move).toHaveBeenLastCalledWith(1, 0)
  })

  it('keeps independent preview toggles in sync without changing the edit', async () => {
    const { state, select, move } = mount()
    const video = el('.headers button')
    const audio = el('.headers button:last-child')
    expect(video.getAttribute('aria-pressed')).toBe('false')
    expect(audio.getAttribute('aria-pressed')).toBe('false')
    video.click()
    await nextTick()
    expect(state.videoHidden).toBe(true)
    expect(video.title).toContain('clipTeaching.editor.showVideo')
    expect(audio.title).toContain('clipTeaching.mute')
    audio.click()
    await nextTick()
    expect(state.audioMuted).toBe(true)
    expect(audio.title).toContain('clipTeaching.unmute')
    state.videoHidden = false
    await nextTick()
    expect(video.title).toContain('clipTeaching.editor.hideVideo')
    expect(audio.getAttribute('aria-pressed')).toBe('true')
    expect(select).not.toHaveBeenCalled()
    expect(move).not.toHaveBeenCalled()
  })

  it('zooms both lanes and follows playback inside one long clip', async () => {
    vi.spyOn(HTMLElement.prototype, 'offsetWidth', 'get').mockReturnValue(400)
    const { state } = mount()
    const viewport = el('.scroller')
    Object.defineProperty(viewport, 'clientWidth', { value: 400 })
    await nextTick()
    expect(el('.ruler span:nth-child(2)').textContent).toBe('0:05')
    expect(el('.ruler span:nth-child(2)').style.left).toBe('50%')
    state.active = 2
    state.position = 5000
    input('.bar input', 3)
    await nextTick()
    for (const selector of ['.track', '.audio-track', '.ruler', '.playhead-layer']) {
      expect(el(selector).style.width).toBe('300%')
    }
    expect(el('.ruler span:nth-child(2)').textContent).toBe('0:01')
    expect(el('.ruler span:nth-child(2)').style.left).toBe('10%')
    expect(viewport.scrollLeft).toBe(400)
    state.position = 8000
    await nextTick()
    expect(viewport.scrollLeft).toBeCloseTo(760)
  })

  it('leaves unresolved cuts selectable without fabricating a timescale', async () => {
    const { state, select } = mount(slices, 0)
    expect(root.querySelector('.ruler input,.cursor,output')).toBeNull()
    el('.audio-track button:last-child').click()
    expect(select).toHaveBeenLastCalledWith(slices[2], 4000)
    state.slices = []
    state.spans = []
    await nextTick()
    expect(root.querySelector('.lane')).toBeNull()
    expect(root.textContent).toContain('clipTeaching.editor.empty')
  })
})
