import { createApp, nextTick } from 'vue'

import { createPinia } from 'pinia'

import { describe, expect, it, vi } from 'vitest'

import MindmateHomeModeSwitch from '@/components/mindmate/MindmateHomeModeSwitch.vue'
import { i18n } from '@/i18n'

async function mountSwitch(): Promise<{ root: HTMLElement; app: ReturnType<typeof createApp> }> {
  vi.stubGlobal(
    'matchMedia',
    vi.fn(() => ({
      matches: false,
      addEventListener: vi.fn(),
      removeEventListener: vi.fn(),
    }))
  )
  const root = document.createElement('div')
  document.body.appendChild(root)
  const app = createApp(MindmateHomeModeSwitch, { mode: 'dialogue' })
  app.use(createPinia())
  app.use(i18n)
  app.mount(root)
  await nextTick()
  return { root, app }
}

describe('MindmateHomeModeSwitch icons', () => {
  it('uses Kubai line message-circle and user-group with hover motion', async () => {
    const { root, app } = await mountSwitch()
    const buttons = [...root.querySelectorAll('.mm-home-mode__btn')]
    const dialogueIcon = buttons[0]?.querySelector('svg.mm-home-mode__icon')
    const seminarIcon = buttons[1]?.querySelector('svg.mm-home-mode__icon')

    expect(dialogueIcon?.classList.contains('kubai-line')).toBe(true)
    expect(dialogueIcon?.classList.contains('kubai-icon-message-circle')).toBe(true)
    expect(seminarIcon?.classList.contains('kubai-line')).toBe(true)
    expect(seminarIcon?.classList.contains('kubai-icon-user-group')).toBe(true)
    expect(seminarIcon?.classList.contains('mm-home-mode__icon--seminar')).toBe(true)
    expect(seminarIcon?.getAttribute('width')).toBe('20')
    expect(seminarIcon?.getAttribute('height')).toBe('20')

    buttons[0]?.dispatchEvent(
      new PointerEvent('pointerenter', { pointerType: 'mouse', bubbles: true })
    )
    await new Promise((resolve) => {
      setTimeout(resolve, 80)
    })

    expect(
      [...(dialogueIcon?.querySelectorAll('[data-l]') ?? [])].some((node) =>
        Boolean(node.getAttribute('transform'))
      )
    ).toBe(true)

    buttons[0]?.dispatchEvent(
      new PointerEvent('pointerleave', { pointerType: 'mouse', bubbles: true })
    )
    app.unmount()
    root.remove()
  })
})
