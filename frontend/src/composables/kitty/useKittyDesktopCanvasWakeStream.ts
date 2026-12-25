/**
 * Canvas wake SSE — verified Kitty edits and WorkBuddy canvas commands must
 * reach the open canvas tab even when another desktop tab holds poll leadership.
 */
import { type ComputedRef, onUnmounted, watch } from 'vue'

import { createKittyDesktopWakeStream } from '@/composables/kitty/createKittyDesktopWakeStream'
import {
  emitKittyDesktopCanvasAction,
  emitKittyDesktopDiagramUpdate,
} from '@/composables/kitty/kittyDesktopWakeFanout'

export function useKittyDesktopCanvasWakeStream(options: { enabled: ComputedRef<boolean> }): void {
  let stopStream: (() => void) | null = null

  function stop(): void {
    if (stopStream == null) {
      return
    }
    stopStream()
    stopStream = null
  }

  function start(): void {
    stop()
    if (!options.enabled.value) {
      return
    }
    stopStream = createKittyDesktopWakeStream({
      shouldReconnect: () => options.enabled.value,
      onMobileActive: () => {
        /* poll leader owns mobile_active pairing */
      },
      onDiagramUpdate: (payload) => {
        emitKittyDesktopDiagramUpdate(payload, 'desktop')
      },
      onCanvasAction: (payload) => {
        emitKittyDesktopCanvasAction(payload, 'desktop')
      },
    })
  }

  watch(
    () => options.enabled.value,
    (on) => {
      if (on) {
        start()
        return
      }
      stop()
    },
    { immediate: true }
  )

  onUnmounted(() => {
    stop()
  })
}
