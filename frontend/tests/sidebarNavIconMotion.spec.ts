import { createApp, defineComponent, nextTick, ref } from 'vue'

import { describe, expect, it } from 'vitest'

import DiscussLineIcon from '@/components/sidebar/DiscussLineIcon.vue'
import FrostedFolderIcon from '@/components/sidebar/FrostedFolderIcon.vue'
import LearningSpaceNavIcon from '@/components/sidebar/LearningSpaceNavIcon.vue'
import MindMapNavIcon from '@/components/sidebar/MindMapNavIcon.vue'
import { useSidebarNavIconMotion } from '@/composables/sidebar/useSidebarNavIconMotion'

const Host = defineComponent({
  components: {
    DiscussLineIcon,
    FrostedFolderIcon,
    LearningSpaceNavIcon,
    MindMapNavIcon,
  },
  setup() {
    const navRoot = ref<HTMLElement | null>(null)
    useSidebarNavIconMotion(navRoot)
    return { navRoot }
  },
  template: `
    <div ref="navRoot">
      <div class="nav-item" data-nav="mindgraph">
        <MindMapNavIcon class="nav-icon" />
      </div>
      <div class="nav-item" data-nav="mindmate">
        <DiscussLineIcon class="nav-icon" />
      </div>
      <div class="nav-item" data-nav="learning-space">
        <LearningSpaceNavIcon class="nav-icon" />
      </div>
      <div class="nav-item" data-nav="library">
        <FrostedFolderIcon class="nav-icon" />
      </div>
      <div class="nav-item" data-nav="nav">
        <svg
          class="nav-icon"
          viewBox="0 0 24 24"
          fill="currentColor"
        >
          <path d="M4 4h16v16H4z" />
        </svg>
      </div>
    </div>
  `,
})

async function mountHost(): Promise<{
  root: HTMLDivElement
  app: ReturnType<typeof createApp>
}> {
  const root = document.createElement('div')
  document.body.appendChild(root)
  const app = createApp(Host)
  app.mount(root)
  await nextTick()
  await new Promise((resolve) => {
    requestAnimationFrame(() => resolve(undefined))
  })
  return { root, app }
}

function hover(item: Element | null): void {
  item?.dispatchEvent(new PointerEvent('pointerenter', { pointerType: 'mouse', bubbles: true }))
}

describe('useSidebarNavIconMotion', () => {
  it('plays Kubai hover motion on every sidebar nav icon without changing fill', async () => {
    const { root, app } = await mountHost()

    const mindmate = root.querySelector('[data-nav="mindmate"]')
    const mindmateSvg = mindmate?.querySelector('svg.nav-icon')
    const front = mindmateSvg?.querySelector('[data-l="front"]')
    expect(mindmateSvg?.getAttribute('fill')).toBe('currentColor')
    expect(front).toBeTruthy()

    hover(mindmate)
    await new Promise((resolve) => {
      setTimeout(resolve, 80)
    })

    expect(front?.getAttribute('transform')).toBeTruthy()
    expect(mindmateSvg?.getAttribute('fill')).toBe('currentColor')

    const learning = root.querySelector('[data-nav="learning-space"]')
    const book = learning?.querySelector('[data-l="book"]')
    const sparkle = learning?.querySelector('[data-l="sparkle"]')
    hover(learning)
    await new Promise((resolve) => {
      setTimeout(resolve, 80)
    })
    expect(book?.getAttribute('transform')).toBeTruthy()
    expect(sparkle?.getAttribute('transform')).toBeTruthy()

    for (const name of ['mindgraph', 'library', 'nav']) {
      const item = root.querySelector(`[data-nav="${name}"]`)
      const layer = item?.querySelector('[data-l="all"]')
      hover(item)
      await new Promise((resolve) => {
        setTimeout(resolve, 80)
      })
      expect(layer?.getAttribute('transform'), name).toBeTruthy()
    }

    app.unmount()
    root.remove()
  })
})
