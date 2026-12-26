import { onMounted, onUnmounted } from 'vue'

import { useVueFlow } from '@vue-flow/core'

import {
  type CanvasClipboardStore,
  handleCanvasCopyEvent,
  handleCanvasCutEvent,
  handleCanvasPasteEvent,
} from '@/composables/canvasPage/canvasClipboardEvents'
import { useDiagramSession } from '@/composables/diagram/useDiagramSession'
import { useMindMapMultiLinePaste } from '@/composables/mindMap/useMindMapMultiLinePaste'

interface ClipboardOwner {
  store: CanvasClipboardStore
  canvasSelectedIds: () => string[]
  pasteForeignText: (event: ClipboardEvent) => boolean
  enabled: () => boolean
}

let owner: ClipboardOwner | null = null
let listening = false

function onCopy(event: ClipboardEvent): void {
  if (!owner?.enabled()) return
  handleCanvasCopyEvent(event, owner.store, owner.canvasSelectedIds())
}

function onCut(event: ClipboardEvent): void {
  if (!owner?.enabled()) return
  handleCanvasCutEvent(event, owner.store, owner.canvasSelectedIds())
}

function onPaste(event: ClipboardEvent): void {
  if (!owner?.enabled()) return
  const handled = handleCanvasPasteEvent(event, owner.store, owner.pasteForeignText)
  if (handled) event.stopImmediatePropagation()
}

function startListening(): void {
  if (listening) return
  window.addEventListener('copy', onCopy, true)
  window.addEventListener('cut', onCut, true)
  window.addEventListener('paste', onPaste, true)
  listening = true
}

function stopListening(): void {
  if (!listening) return
  window.removeEventListener('copy', onCopy, true)
  window.removeEventListener('cut', onCut, true)
  window.removeEventListener('paste', onPaste, true)
  listening = false
}

/** One window-level clipboard owner for the active editable canvas. */
export function useCanvasClipboardEvents(options: {
  ownsClipboard: () => boolean
  enabled: () => boolean
}): void {
  const diagramStore = useDiagramSession()
  const { getSelectedNodes } = useVueFlow(diagramStore.vueFlowId)
  const { handlePaste: handleMindMapMultiLinePaste } = useMindMapMultiLinePaste()

  const nextOwner: ClipboardOwner = {
    store: diagramStore,
    canvasSelectedIds: () => getSelectedNodes.value.map((node) => node.id),
    pasteForeignText: handleMindMapMultiLinePaste,
    enabled: options.enabled,
  }

  onMounted(() => {
    if (!options.ownsClipboard()) return
    owner = nextOwner
    startListening()
  })

  onUnmounted(() => {
    if (owner === nextOwner) owner = null
    if (!owner) stopListening()
  })
}
