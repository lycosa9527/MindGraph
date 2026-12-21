import { createApp, nextTick } from 'vue'

import { createPinia, setActivePinia } from 'pinia'

import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import MindClassroomLectureOverlay from '@/components/canvas/MindClassroomLectureOverlay.vue'
import { useMindClassroomStore } from '@/stores/mindClassroom'

vi.mock('@/composables/core/useLanguage', () => ({
  useLanguage: () => ({ t: (key: string) => key }),
}))
vi.mock('@/components/common/I18nText.vue', () => ({
  default: { props: { k: String }, template: '<span>{{ k }}</span>' },
}))
vi.mock('@/components/kitty/KittyBlackCatMascot.vue', () => ({
  default: { template: '<div class="kitty-stub" />' },
}))

const LONG_CAPTION =
  '同学们好。今天我们围绕主题来学习。整张图主要包括若干分支。先看全局，再逐支梳理，并把每一支在整体中的作用讲清楚。'

describe('MindClassroomLectureOverlay caption layout', () => {
  let root: HTMLDivElement
  let app: ReturnType<typeof createApp> | undefined
  let pinia: ReturnType<typeof createPinia>

  beforeEach(() => {
    pinia = createPinia()
    setActivePinia(pinia)
    vi.stubGlobal(
      'matchMedia',
      vi.fn(() => ({
        matches: false,
        media: '',
        onchange: null,
        addEventListener: vi.fn(),
        removeEventListener: vi.fn(),
        addListener: vi.fn(),
        removeListener: vi.fn(),
        dispatchEvent: vi.fn(),
      }))
    )
    useMindClassroomStore().beginSession(
      [
        {
          id: 'overview-0',
          kind: 'overview',
          title: '开场',
          caption: LONG_CAPTION,
          bullets: [],
          focusNodeIds: ['topic'],
          dwellMs: 2200,
          themeIndex: 0,
        },
      ],
      'canvas_tour'
    )
    root = document.createElement('div')
    document.body.append(root)
  })

  afterEach(() => {
    app?.unmount()
    root.remove()
    vi.unstubAllGlobals()
  })

  async function mountOverlay(): Promise<void> {
    app = createApp(MindClassroomLectureOverlay)
    app.use(pinia)
    app.mount(root)
    await nextTick()
  }

  it('starts with a short caption and Short / Minimize controls', async () => {
    await mountOverlay()
    const caption = root.querySelector('[data-testid="mind-classroom-caption"]')
    const text = root.querySelector('.mc-lecture-overlay__text')
    expect(caption).not.toBeNull()
    expect(root.querySelector('.mc-lecture-overlay--short')).not.toBeNull()
    expect(text?.classList.contains('mc-lecture-overlay__text--short')).toBe(true)
    expect(root.querySelector('.mc-lecture-overlay__title')?.textContent).toContain('开场')
    expect(root.querySelector('.mc-lecture-overlay__meta')).toBeNull()
    expect(root.querySelector('[data-testid="mind-classroom-caption-short"]')).not.toBeNull()
    expect(root.querySelector('[data-testid="mind-classroom-caption-minimize"]')).not.toBeNull()
  })

  it('expands the full caption, then hides the card while keeping playback', async () => {
    await mountOverlay()
    root.querySelector<HTMLButtonElement>('[data-testid="mind-classroom-caption-short"]')?.click()
    await nextTick()
    expect(root.querySelector('.mc-lecture-overlay__title')?.textContent).toContain('开场')
    expect(
      root
        .querySelector('.mc-lecture-overlay__text')
        ?.classList.contains('mc-lecture-overlay__text--short')
    ).toBe(false)

    root
      .querySelector<HTMLButtonElement>('[data-testid="mind-classroom-caption-minimize"]')
      ?.click()
    await nextTick()
    expect(root.querySelector('[data-testid="mind-classroom-caption"]')).toBeNull()
    expect(root.querySelector('.mc-lecture-overlay__controls')).not.toBeNull()
    expect(root.querySelector('[aria-live="polite"]')?.textContent).toContain(LONG_CAPTION)
    expect(
      root
        .querySelector('[data-testid="mind-classroom-caption-minimize"]')
        ?.getAttribute('aria-pressed')
    ).toBe('true')

    root
      .querySelector<HTMLButtonElement>('[data-testid="mind-classroom-caption-minimize"]')
      ?.click()
    await nextTick()
    expect(root.querySelector('[data-testid="mind-classroom-caption"]')).not.toBeNull()
    expect(root.querySelector('.mc-lecture-overlay__title')?.textContent).toContain('开场')
    expect(root.querySelector('.mc-lecture-overlay--short')).toBeNull()
  })
})
