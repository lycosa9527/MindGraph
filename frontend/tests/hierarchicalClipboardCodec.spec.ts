import { describe, expect, it } from 'vitest'

import {
  parseHierarchicalClipboardText,
  resolveCanvasPasteIntent,
  serializeHierarchicalClipboard,
} from '@/stores/diagram/hierarchicalClipboardCodec'
import type { HierarchicalClipboard } from '@/stores/diagram/hierarchicalClipboardTypes'

const sampleClip: HierarchicalClipboard = {
  sourceDiagramType: 'mindmap',
  sourceNodeIds: ['branch-r-1-0'],
  payload: {
    kind: 'mindmap_branches',
    branches: [{ text: '历史', children: [{ text: '唐朝' }] }],
  },
}

describe('hierarchicalClipboardCodec', () => {
  it('round-trips a clipboard payload', () => {
    const text = serializeHierarchicalClipboard(sampleClip)
    expect(parseHierarchicalClipboardText(text)).toEqual(sampleClip)
  })

  it('rejects ordinary pasted text', () => {
    expect(parseHierarchicalClipboardText('历史\n唐朝')).toBeNull()
  })

  it('prefers a fresh node payload over in-memory nodes', () => {
    const text = serializeHierarchicalClipboard(sampleClip)
    expect(resolveCanvasPasteIntent(text, true)).toEqual({ kind: 'nodes', clip: sampleClip })
  })

  it('treats unrelated clipboard text as foreign even when nodes were copied earlier', () => {
    expect(resolveCanvasPasteIntent('new outline', true)).toEqual({
      kind: 'foreign',
      text: 'new outline',
    })
  })

  it('falls back to in-memory nodes when the paste event has no text', () => {
    expect(resolveCanvasPasteIntent('', true)).toEqual({ kind: 'nodes', clip: null })
  })

  it('does not reuse in-memory nodes when the clipboard has whitespace', () => {
    expect(resolveCanvasPasteIntent('   ', true)).toEqual({ kind: 'foreign', text: '   ' })
  })

  it('rejects a prefixed payload that is missing its branch list', () => {
    expect(
      parseHierarchicalClipboardText(
        'MINDGRAPH_CLIPBOARD_V1\n{"sourceDiagramType":"mindmap","payload":{"kind":"mindmap_branches"}}'
      )
    ).toBeNull()
  })
})
