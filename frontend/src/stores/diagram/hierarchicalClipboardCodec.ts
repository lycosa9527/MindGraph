import type {
  HierarchicalClipboard,
  HierarchicalClipboardPayload,
} from './hierarchicalClipboardTypes'

/** Prefix so canvas paste can tell node payloads from ordinary text. */
export const MINDGRAPH_CLIPBOARD_PREFIX = 'MINDGRAPH_CLIPBOARD_V1\n'

function isRecord(value: unknown): value is Record<string, unknown> {
  return Boolean(value) && typeof value === 'object'
}

function isClipboardPayload(value: unknown): value is HierarchicalClipboardPayload {
  if (!isRecord(value) || typeof value.kind !== 'string') return false
  if (value.kind === 'mindmap_branches') return Array.isArray(value.branches)
  if (value.kind === 'tree_map') return isRecord(value.payload)
  if (value.kind === 'brace_map') return isRecord(value.subtree)
  if (value.kind === 'flow_map') return isRecord(value.payload)
  if (value.kind === 'flat_nodes') return Array.isArray(value.nodes)
  return false
}

export function serializeHierarchicalClipboard(clip: HierarchicalClipboard): string {
  return `${MINDGRAPH_CLIPBOARD_PREFIX}${JSON.stringify(clip)}`
}

export function parseHierarchicalClipboardText(text: string): HierarchicalClipboard | null {
  if (!text.startsWith(MINDGRAPH_CLIPBOARD_PREFIX)) return null
  try {
    const parsed: unknown = JSON.parse(text.slice(MINDGRAPH_CLIPBOARD_PREFIX.length))
    if (!isRecord(parsed)) return null
    if (typeof parsed.sourceDiagramType !== 'string') return null
    if (!isClipboardPayload(parsed.payload)) return null
    const sourceNodeIds = Array.isArray(parsed.sourceNodeIds)
      ? parsed.sourceNodeIds.filter((id): id is string => typeof id === 'string')
      : []
    return {
      sourceDiagramType: parsed.sourceDiagramType as HierarchicalClipboard['sourceDiagramType'],
      payload: parsed.payload,
      sourceNodeIds,
    }
  } catch {
    return null
  }
}

export function writeHierarchicalClipboardEvent(
  event: ClipboardEvent,
  clip: HierarchicalClipboard
): boolean {
  const data = event.clipboardData
  if (!data) return false
  data.setData('text/plain', serializeHierarchicalClipboard(clip))
  event.preventDefault()
  return true
}

export function publishHierarchicalClipboard(clip: HierarchicalClipboard): void {
  const text = serializeHierarchicalClipboard(clip)
  if (typeof navigator === 'undefined' || !navigator.clipboard?.writeText) return
  void navigator.clipboard.writeText(text).catch(() => undefined)
}

export type CanvasPasteIntent =
  | { kind: 'nodes'; clip: HierarchicalClipboard | null }
  | { kind: 'foreign'; text: string }
  | { kind: 'none' }

/**
 * OS clipboard wins when it has content. In-memory nodes are the fallback
 * only when the paste source has no text at all.
 */
export function resolveCanvasPasteIntent(
  clipboardText: string,
  canPaste: boolean
): CanvasPasteIntent {
  const parsed = parseHierarchicalClipboardText(clipboardText)
  if (parsed) return { kind: 'nodes', clip: parsed }
  if (clipboardText.length > 0) return { kind: 'foreign', text: clipboardText }
  if (canPaste) return { kind: 'nodes', clip: null }
  return { kind: 'none' }
}
