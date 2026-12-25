/**
 * Open canvas holds wake SSE so WorkBuddy / Kitty edits paint on that tab.
 */
import { computed, effectScope, ref } from 'vue'

import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { eventBus } from '@/composables/core/useEventBus'
import { useKittyDesktopCanvasWakeStream } from '@/composables/kitty/useKittyDesktopCanvasWakeStream'

vi.mock('@/composables/kitty/kittyWorkflowTrace', () => ({
  traceKittyWorkflow: vi.fn(),
}))

class FakeEventSource {
  static instances: FakeEventSource[] = []

  readonly url: string
  onopen: ((event: Event) => void) | null = null
  onmessage: ((event: MessageEvent) => void) | null = null
  onerror: ((event: Event) => void) | null = null
  closed = false

  constructor(url: string) {
    this.url = url
    FakeEventSource.instances.push(this)
  }

  close(): void {
    this.closed = true
  }

  emit(payload: Record<string, unknown>): void {
    this.onmessage?.({ data: JSON.stringify(payload) } as MessageEvent)
  }
}

describe('useKittyDesktopCanvasWakeStream', () => {
  beforeEach(() => {
    FakeEventSource.instances = []
    vi.stubGlobal('EventSource', FakeEventSource)
  })

  afterEach(() => {
    vi.unstubAllGlobals()
    eventBus.removeAllListenersForOwner('CanvasWakeStreamSpec')
  })

  it('forwards canvas_action to the canvas apply bus', () => {
    const enabled = ref(true)
    const scope = effectScope()
    const seen: Array<{ action?: string; command?: unknown }> = []
    eventBus.onWithOwner(
      'kitty:desktop_canvas_action',
      (payload) => {
        seen.push({
          action: payload.action,
          command: payload.params?.command,
        })
      },
      'CanvasWakeStreamSpec'
    )

    scope.run(() => {
      useKittyDesktopCanvasWakeStream({ enabled: computed(() => enabled.value) })
    })

    expect(FakeEventSource.instances).toHaveLength(1)
    FakeEventSource.instances[0]?.emit({
      type: 'canvas_action',
      scope: 'lib-1',
      action: 'workbuddy_canvas_command',
      params: { command: 'update_node', node_id: 'n1', new_text: '茶' },
    })

    expect(seen).toEqual([{ action: 'workbuddy_canvas_command', command: 'update_node' }])
    scope.stop()
  })
})
