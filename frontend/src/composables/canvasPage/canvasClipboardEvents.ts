/**
 * Canvas copy / cut / paste.
 * One owner handles keyboard, Edit menu, ribbon, and context-menu paste so a
 * paste cannot run twice and OS clipboard text can replace stale nodes.
 */
import { resolveDiagramDeleteNodeIds } from '@/composables/canvasPage/diagramDeleteKey'
import {
  resolveCanvasPasteIntent,
  writeHierarchicalClipboardEvent,
} from '@/stores/diagram/hierarchicalClipboardCodec'
import type { HierarchicalClipboard } from '@/stores/diagram/hierarchicalClipboardTypes'
import { isDiagramPresentationReadOnly } from '@/stores/diagram/presentationReadOnlyGuard'

export interface CanvasClipboardStore {
  type: string | null
  selectedNodes: string[]
  canPaste: boolean
  isReadonly?: boolean
  selectNodes: (nodeIds: string | string[]) => boolean
  copySelectedNodes: (explicitNodeIds?: string[]) => boolean
  cutSelectedNodes: (explicitNodeIds?: string[]) => boolean
  pasteClipboardAt: (options: {
    anchorNodeId?: string
    flowPosition?: { x: number; y: number }
  }) => boolean
  pasteFromClipboardText: (
    clipboardText: string,
    options: { anchorNodeId?: string; flowPosition?: { x: number; y: number } }
  ) => boolean
  readHierarchicalClipboard: () => HierarchicalClipboard | null
}

export interface SystemClipboardRead {
  available: boolean
  text: string
}

export function isCanvasClipboardEditableTarget(target: EventTarget | null): boolean {
  if (!(target instanceof Element)) return false
  if (target.closest('input, textarea, select')) return true
  if (target instanceof HTMLElement && target.isContentEditable) return true
  return Boolean(
    target.closest('.inline-edit-input, .inline-edit-wrapper, [contenteditable="true"]')
  )
}

export function isCanvasClipboardScope(event: ClipboardEvent): boolean {
  if (isCanvasClipboardEditableTarget(event.target)) return false
  if (isCanvasClipboardEditableTarget(document.activeElement)) return false
  const target = event.target
  if (target === document || target === document.body || target === document.documentElement) {
    return true
  }
  if (!(target instanceof Element)) return false
  if (target.closest('.sidebar-outline')) {
    return event.type === 'paste' && Boolean(target.closest('.sidebar-outline__scroll'))
  }
  return Boolean(target.closest('.diagram-canvas, .vue-flow'))
}

export function shouldIgnoreCanvasClipboardEvent(event: ClipboardEvent): boolean {
  return !isCanvasClipboardScope(event)
}

export function syncCanvasClipboardSelection(
  store: CanvasClipboardStore,
  canvasSelectedIds: readonly string[]
): string[] {
  const ids = resolveDiagramDeleteNodeIds(canvasSelectedIds, store.selectedNodes)
  if (ids.length === 0) return []
  const current = store.selectedNodes
  const sameSelection =
    current.length === ids.length && ids.every((id, index) => current[index] === id)
  if (!sameSelection) store.selectNodes(ids)
  return ids
}

export function handleCanvasCopyEvent(
  event: ClipboardEvent,
  store: CanvasClipboardStore,
  canvasSelectedIds: readonly string[]
): boolean {
  if (shouldIgnoreCanvasClipboardEvent(event)) return false
  if (isDiagramPresentationReadOnly(store)) return false
  const ids = syncCanvasClipboardSelection(store, canvasSelectedIds)
  if (ids.length === 0) return false
  if (!store.copySelectedNodes(ids)) return false
  const clip = store.readHierarchicalClipboard()
  if (!clip) return false
  return writeHierarchicalClipboardEvent(event, clip)
}

export function handleCanvasCutEvent(
  event: ClipboardEvent,
  store: CanvasClipboardStore,
  canvasSelectedIds: readonly string[]
): boolean {
  if (shouldIgnoreCanvasClipboardEvent(event)) return false
  if (isDiagramPresentationReadOnly(store)) return false
  const ids = syncCanvasClipboardSelection(store, canvasSelectedIds)
  if (ids.length === 0) return false
  if (!store.cutSelectedNodes(ids)) return false
  const clip = store.readHierarchicalClipboard()
  if (!clip) return false
  return writeHierarchicalClipboardEvent(event, clip)
}

export function handleCanvasPasteEvent(
  event: ClipboardEvent,
  store: CanvasClipboardStore,
  pasteForeignText?: (event: ClipboardEvent) => boolean
): boolean {
  if (event.defaultPrevented) return false
  if (shouldIgnoreCanvasClipboardEvent(event)) return false
  if (isDiagramPresentationReadOnly(store)) return false

  const clipboardText = event.clipboardData?.getData('text/plain') ?? ''
  const intent = resolveCanvasPasteIntent(clipboardText, store.canPaste)
  if (intent.kind === 'none') return false
  if (intent.kind === 'foreign') {
    return pasteForeignText?.(event) ?? false
  }

  event.preventDefault()
  event.stopPropagation()
  const anchor = store.selectedNodes[0]
  return store.pasteFromClipboardText(clipboardText, { anchorNodeId: anchor })
}

export async function readSystemClipboard(): Promise<SystemClipboardRead> {
  try {
    if (typeof navigator !== 'undefined' && navigator.clipboard?.readText) {
      return { available: true, text: await navigator.clipboard.readText() }
    }
  } catch {
    return { available: false, text: '' }
  }
  return { available: false, text: '' }
}

export async function pasteCanvasClipboardFromSystem(
  store: CanvasClipboardStore,
  options: { anchorNodeId?: string; flowPosition?: { x: number; y: number } }
): Promise<boolean> {
  const clipboard = await readSystemClipboard()
  if (clipboard.available) {
    return store.pasteFromClipboardText(clipboard.text, options)
  }
  return store.pasteClipboardAt(options)
}
