import { createApp, defineComponent, nextTick, ref } from 'vue'

import { describe, expect, it } from 'vitest'

import { useSidebarNavIconMotion } from '@/composables/sidebar/useSidebarNavIconMotion'

const Host = defineComponent({
  setup() {
    const navRoot = ref<HTMLElement | null>(null)
    useSidebarNavIconMotion(navRoot)
    return { navRoot }
  },
  template: `
    <div ref="navRoot">
      <div class="nav-item">
        <svg
          class="nav-icon"
          viewBox="0 0 24 24"
          fill="currentColor"
          data-nav-motion="mindmate"
        >
          <g data-l="front">
            <path d="M14 22.5L11.2 19H6V7H23V18H16.8L14 22.5Z" />
          </g>
          <g data-l="back">
            <path d="M2 2H19V4H3V15H1V3Z" />
          </g>
        </svg>
      </div>
    </div>
  `,
})

describe('useSidebarNavIconMotion', () => {
  it('plays Kubai hover motion on the existing icon without changing fill', async () => {
    const root = document.createElement('div')
    document.body.appendChild(root)
    const app = createApp(Host)
    app.mount(root)
    await nextTick()
    await new Promise((resolve) => {
      requestAnimationFrame(() => resolve(undefined))
    })

    const item = root.querySelector('.nav-item')
    const svg = root.querySelector('svg.nav-icon')
    const front = svg?.querySelector('[data-l="front"]')
    expect(item).toBeTruthy()
    expect(svg?.getAttribute('fill')).toBe('currentColor')
    expect(front).toBeTruthy()

    item?.dispatchEvent(new PointerEvent('pointerenter', { pointerType: 'mouse', bubbles: true }))
    await new Promise((resolve) => {
      setTimeout(resolve, 80)
    })

    expect(front?.getAttribute('transform')).toBeTruthy()
    expect(svg?.getAttribute('fill')).toBe('currentColor')

    item?.dispatchEvent(new PointerEvent('pointerleave', { pointerType: 'mouse', bubbles: true }))
    app.unmount()
    root.remove()
  })
})
