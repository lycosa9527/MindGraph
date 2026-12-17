import { type Component, createApp, h, nextTick } from 'vue'

import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import FlowNode from '@/components/diagram/nodes/FlowNode.vue'
import FlowSubstepNode from '@/components/diagram/nodes/FlowSubstepNode.vue'
import TopicNodeDiagram from '@/components/diagram/nodes/TopicNodeDiagram.vue'
import { eventBus } from '@/composables/core/useEventBus'
import { createDiagramViewBus } from '@/stores/diagram/diagramViewBus'

const viewBus = createDiagramViewBus()
vi.mock('@/composables/diagram/useDiagramSession', () => ({
  useDiagramSession: () => ({
    viewBus,
    vueFlowNodes: [],
    selectNodes: vi.fn(),
    setNodeDimensions: vi.fn(),
  }),
}))
vi.mock('@/composables', () => ({ useLanguage: () => ({ t: String }) }))
vi.mock('@/composables/core/useTheme', () => ({ useTheme: () => ({ getNodeStyle: () => ({}) }) }))
vi.mock('@/composables/core/useEventBus', () => ({ eventBus: { emit: vi.fn() } }))
vi.mock('@/stores', async () => {
  const { ref } = await import('vue')
  return { useLLMResultsStore: () => ({ isGenerating: ref(false) }) }
})
vi.mock('@vue-flow/core', async (importOriginal) => ({
  ...(await importOriginal<typeof import('@vue-flow/core')>()),
  Handle: () => null,
  useVueFlow: () => ({ updateNodeInternals: vi.fn() }),
}))
vi.mock('@/components/shared/LlmPhaseRing.vue', () => ({
  default: { template: '<div><slot /></div>' },
}))
vi.mock('@/components/diagram/nodes/InlineEditableText.vue', () => ({
  default: {
    props: ['isEditing'],
    emits: ['editStart', 'widthChange', 'cancel', 'close'],
    template: `<div>
      <button class="start" @click="$emit('editStart'); $emit('widthChange', 200)">Edit</button>
      <button v-if="isEditing" class="close" @click="$emit('close')">Close</button>
      <button v-if="isEditing" class="cancel" @click="$emit('cancel')">Cancel</button>
    </div>`,
  },
}))

beforeEach(() => {
  vi.stubGlobal(
    'ResizeObserver',
    class {
      observe() {}
      disconnect() {}
    }
  )
  vi.stubGlobal('requestAnimationFrame', (fn: FrameRequestCallback) => fn(0))
  vi.spyOn(HTMLElement.prototype, 'offsetWidth', 'get').mockImplementation(function (
    this: HTMLElement
  ) {
    return parseInt(this.style.width) || 120
  })
  vi.spyOn(HTMLElement.prototype, 'offsetHeight', 'get').mockReturnValue(48)
})

afterEach(() => {
  viewBus.clear()
  vi.unstubAllGlobals()
})

function mount(component: Component, type: string, diagramType: string) {
  const host = document.createElement('div')
  const app = createApp({
    render: () =>
      h(component, {
        id: type === 'topic' ? 'event' : 'step',
        type,
        data: { label: 'A', diagramType, nodeType: type },
        selected: false,
        connectable: false,
        position: { x: 0, y: 0 },
        dimensions: { width: 120, height: 48 },
        dragging: false,
        resizing: false,
        isValidTargetPos: () => false,
        isValidSourcePos: () => false,
        zIndex: 0,
        label: 'A',
        events: {},
      }),
  })
  app.mount(host)
  async function click(selector: string) {
    const button = host.querySelector<HTMLButtonElement>(selector)
    if (!button) throw new Error(`Missing ${selector}`)
    button.click()
    await nextTick()
  }
  return { host, app, click }
}

describe('Flow inline edit completion', () => {
  it.each([
    { component: FlowNode, type: 'flow', diagramType: 'flow_map' },
    { component: FlowSubstepNode, type: 'flowSubstep', diagramType: 'flow_map' },
    { component: FlowNode, type: 'flow', diagramType: 'multi_flow_map' },
  ])('exits an unchanged $diagramType $type edit', async ({ component, type, diagramType }) => {
    const { host, app, click } = mount(component, type, diagramType)
    try {
      await click('.start')
      await click('.close')
      expect(host.querySelector('.close')).toBeNull()
      expect(eventBus.emit).not.toHaveBeenCalled()
    } finally {
      app.unmount()
    }
  })

  it.each(['cancel', 'close'])(
    'restores event width on %s in the owning session',
    async (action) => {
      const changed = vi.fn()
      viewBus.on('multi_flow_map:topic_width_changed', changed)
      const { app, click } = mount(TopicNodeDiagram, 'topic', 'multi_flow_map')
      try {
        expect(changed).toHaveBeenLastCalledWith({ nodeId: 'event', width: 120 })
        await click('.start')
        expect(changed).toHaveBeenLastCalledWith({ nodeId: 'event', width: 248 })
        await click(`.${action}`)
        expect(changed).toHaveBeenLastCalledWith({ nodeId: 'event', width: 120 })
        expect(eventBus.emit).not.toHaveBeenCalled()
      } finally {
        app.unmount()
      }
    }
  )
})
