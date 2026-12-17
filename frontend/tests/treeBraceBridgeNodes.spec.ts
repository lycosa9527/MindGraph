import { type Component, createApp, h, nextTick } from 'vue'

import { createPinia, setActivePinia } from 'pinia'

import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import BraceOverlay from '@/components/diagram/BraceOverlay.vue'
import ContextMenu from '@/components/diagram/ContextMenu.vue'
import StepEdge from '@/components/diagram/edges/StepEdge.vue'
import BraceNode from '@/components/diagram/nodes/BraceNode.vue'
import LabelNode from '@/components/diagram/nodes/LabelNode.vue'
import { eventBus } from '@/composables/core/useEventBus'
import { loadLocaleMessages } from '@/i18n'
import { useDiagramStore } from '@/stores/diagram'
import { useUIStore } from '@/stores/ui'
import { DIAGRAM_FOOTER_SEPARATOR_OFFSET_Y } from '@/utils/diagramFooterBand'

const flow = vi.hoisted(() => ({ labelTop: 60 }))

vi.mock('vue-router', async (original) => ({
  ...(await original<typeof import('vue-router')>()),
  useRoute: () => ({ path: '/canvas' }),
}))
vi.mock('@/composables', () => ({
  useLanguage: () => ({ t: String }),
  useNotifications: () => ({ warningKey: vi.fn() }),
}))
vi.mock('@vue-flow/core', async (original) => ({
  ...(await original<typeof import('@vue-flow/core')>()),
  Handle: () => null,
  useVueFlow: () => ({
    viewport: { value: { x: 0, y: 0, zoom: 1 } },
    getNodes: {
      value: [
        {
          id: 'dimension-label',
          position: { x: 0, y: flow.labelTop },
          dimensions: { width: 180, height: 80 },
        },
        { id: 'cat', position: { x: 0, y: 154 }, dimensions: { width: 100, height: 40 } },
      ],
    },
    getEdges: { value: [{ type: 'step', source: 'tree-topic', target: 'cat' }] },
    updateNodeInternals: vi.fn(),
  }),
}))
vi.mock('@/components/diagram/nodes/InlineEditableText.vue', () => ({
  default: {
    props: ['text', 'isEditing'],
    emits: ['editStart', 'close', 'save'],
    template: `<div>
      <button class="start" @click="$emit('editStart')">Edit</button>
      <button v-if="isEditing" class="close" @click="$emit('close')">Close</button>
      <button class="save" @click="$emit('save', text.replace(/Parts|组成部分/, 'New [A]'))">Save</button>
      <button class="gloss" @click="$emit('save', text, 'Gloss')">Gloss</button>
    </div>`,
  },
}))

const unmounts: (() => void)[] = []
function mount(component: Component, props: Record<string, unknown> = {}) {
  const host = document.createElement('div')
  const app = createApp({ render: () => h(component, props) })
  app.component('I18nText', (input: { k: string }) => h('span', input.k))
  app.mount(host)
  unmounts.push(() => app.unmount())
  return host
}

beforeEach(async () => {
  flow.labelTop = 60
  vi.stubGlobal('matchMedia', () => ({ matches: false, addEventListener: vi.fn() }))
  vi.stubGlobal(
    'ResizeObserver',
    class {
      observe() {}
      disconnect() {}
    }
  )
  setActivePinia(createPinia())
  await loadLocaleMessages('en')
  await loadLocaleMessages('zh')
  useUIStore().language = 'zh'
})
afterEach(() => {
  for (const unmount of unmounts.splice(0)) unmount()
  vi.unstubAllGlobals()
})

describe('tree and brace painted bounds', () => {
  it.each([50, 150])(
    'interrupts the tree stem and routes below the classification label to x=%s',
    (targetX) => {
      const host = mount(StepEdge, {
        id: 'edge',
        source: 'tree-topic',
        target: 'cat',
        sourceX: 50,
        sourceY: 50,
        targetX,
        targetY: 154,
        sourcePosition: 'bottom',
        targetPosition: 'top',
        data: { diagramType: 'tree_map' },
        selected: false,
        animated: false,
        updatable: false,
        selectable: true,
        events: {},
      })
      const d = host.querySelector('path')?.getAttribute('d')
      expect(d).toContain('L 50 60 M 50 140')
      if (targetX !== 50) expect(d).toContain('L 50 147 L 150 147')
    }
  )

  it('clears a dimension label below the last brace part', () => {
    flow.labelTop = 220
    useDiagramStore().loadFromSpec(
      { whole: 'Car', parts: [], dimension: 'Parts', alternative_dimensions: ['Structure'] },
      'brace_map'
    )
    const host = mount(BraceOverlay)
    expect(Number(host.querySelector('line')?.getAttribute('y1'))).toBe(
      300 + DIAGRAM_FOOTER_SEPARATOR_OFFSET_Y
    )
  })
})

function mountNode(component: Component, diagramType: string, label = 'Parts') {
  const type = component === LabelNode ? 'label' : 'brace'
  return mount(component, {
    id: type === 'label' ? 'dimension-label' : 'part',
    type,
    data: { label, diagramType, nodeType: type },
    selected: false,
    connectable: false,
    position: { x: 0, y: 0 },
    dimensions: { width: 120, height: 40 },
    dragging: false,
    resizing: false,
    isValidTargetPos: () => false,
    isValidSourcePos: () => false,
    zIndex: 1,
    events: {},
  })
}

describe('dimension and brace editing', () => {
  it.each(['tree_map', 'brace_map'])(
    'saves only the edited %s value and preserves raw text on gloss edits',
    (type) => {
      const emit = vi.spyOn(eventBus, 'emit')
      const host = mountNode(LabelNode, type)
      host.querySelector<HTMLButtonElement>('.save')?.click()
      expect(emit).toHaveBeenCalledWith('node:text_updated', {
        nodeId: 'dimension-label',
        text: 'New [A]',
      })
      host.querySelector<HTMLButtonElement>('.gloss')?.click()
      expect(emit).toHaveBeenCalledWith('node:text_updated', {
        nodeId: 'dimension-label',
        text: 'Parts',
        textSecondary: 'Gloss',
      })
      mountNode(LabelNode, type, '').querySelector<HTMLButtonElement>('.gloss')?.click()
      expect(emit).toHaveBeenCalledWith('node:text_updated', {
        nodeId: 'dimension-label',
        text: '',
        textSecondary: 'Gloss',
      })
    }
  )

  it.each([BraceNode, LabelNode])('exits an unchanged edit on close', async (component) => {
    const host = mountNode(component, 'brace_map')
    host.querySelector<HTMLButtonElement>('.start')?.click()
    await nextTick()
    const close = host.querySelector<HTMLButtonElement>('.close')
    expect(close).not.toBeNull()
    close?.click()
    await nextTick()
    expect(host.querySelector('.close')).toBeNull()
  })
})

describe('bridge context deletion', () => {
  it('preflights both locks, then deletes exactly the clicked pair', () => {
    const store = useDiagramStore()
    store.loadFromSpec(
      {
        analogies: [
          { left: 'A', right: 'B' },
          { left: 'C', right: 'D' },
        ],
      },
      'bridge_map'
    )
    const [left, right] = store.data?.nodes.filter((node) => node.data?.pairIndex === 0) ?? []
    store.setCollabSessionActive(true)
    store.setCollabForeignLockedNodeIds([right.id])
    mount(ContextMenu, { visible: true, x: 0, y: 0, target: 'node', node: left })
    const action = [...document.querySelectorAll<HTMLElement>('.context-menu-item')].find((item) =>
      item.textContent?.includes('diagram.contextMenu.delete')
    )
    expect(action).toBeDefined()
    action?.click()
    expect(store.data?.nodes).toHaveLength(5)
    store.setCollabForeignLockedNodeIds([])
    action?.click()
    expect(store.data?.nodes.map((node) => node.text)).toEqual(['', 'C', 'D'])
  })
})
