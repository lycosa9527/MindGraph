import { createApp, h, nextTick, ref } from 'vue'

import { describe, expect, it } from 'vitest'

import TrainingAnimTargetMenu from '@/components/training/TrainingAnimTargetMenu.vue'

describe('training animation target menu', () => {
  it('opens at the cursor, outside the transformed slide', async () => {
    const frame = document.createElement('div')
    frame.style.transform = 'translateZ(0)'
    frame.style.overflow = 'hidden'
    frame.innerHTML =
      '<div class="mm-toolbar"><button type="button" data-testid="mindmap-ribbon-zoom-in">+</button></div>'
    document.body.append(frame)
    const host = document.createElement('div')
    frame.append(host)
    const root = ref<HTMLElement | null>(frame)
    const app = createApp({
      setup() {
        return () => h(TrainingAnimTargetMenu, { root: root.value })
      },
    })
    app.mount(host)
    const button = frame.querySelector('button')
    if (!button) throw new Error('button missing')

    button.dispatchEvent(
      new MouseEvent('contextmenu', { bubbles: true, cancelable: true, clientX: 420, clientY: 260 })
    )
    await nextTick()
    const menu = document.body.querySelector('.anim-target-menu')
    if (!(menu instanceof HTMLElement)) throw new Error('menu missing')
    expect(frame.contains(menu)).toBe(false)
    expect(menu.style.left).toBe('420px')
    expect(menu.style.top).toBe('260px')

    button.dispatchEvent(
      new MouseEvent('contextmenu', { bubbles: true, cancelable: true, clientX: 88, clientY: 140 })
    )
    await nextTick()
    expect(menu.style.left).toBe('88px')
    expect(menu.style.top).toBe('140px')

    app.unmount()
    frame.remove()
  })
})
