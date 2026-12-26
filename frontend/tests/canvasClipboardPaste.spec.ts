import { createPinia, setActivePinia } from 'pinia'

import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import {
  handleCanvasCopyEvent,
  handleCanvasPasteEvent,
  isCanvasClipboardScope,
} from '@/composables/canvasPage/canvasClipboardEvents'
import { useDiagramStore } from '@/stores/diagram'
import { serializeHierarchicalClipboard } from '@/stores/diagram/hierarchicalClipboardCodec'

function mindMapBranch(store: ReturnType<typeof useDiagramStore>) {
  const branch = store.data?.nodes.find(
    (node) => node.type === 'branch' && String(node.text ?? '').trim().length > 0
  )
  if (!branch) throw new Error('expected a branch node in default mind map template')
  return branch
}

function clipboardEvent(
  type: 'copy' | 'paste',
  text = '',
  target: EventTarget = document.body
): ClipboardEvent {
  const event = new Event(type, { bubbles: true, cancelable: true }) as ClipboardEvent
  const data = {
    getData: (format: string) => (format === 'text/plain' ? text : ''),
    setData: vi.fn(),
  }
  Object.defineProperty(event, 'clipboardData', { value: data })
  Object.defineProperty(event, 'target', { value: target })
  return event
}

describe('canvas clipboard paste', () => {
  beforeEach(() => {
    vi.stubGlobal('matchMedia', () => ({
      matches: false,
      addEventListener: vi.fn(),
      removeEventListener: vi.fn(),
    }))
    setActivePinia(createPinia())
  })

  afterEach(() => {
    vi.unstubAllGlobals()
  })

  it('clears copied nodes when the diagram session resets', () => {
    const store = useDiagramStore()
    store.loadDefaultTemplate('mindmap')
    const branch = mindMapBranch(store)
    store.selectNodes(branch.id)
    expect(store.copySelectedNodes()).toBe(true)
    expect(store.canPaste).toBe(true)

    store.reset()
    expect(store.canPaste).toBe(false)
    expect(store.readHierarchicalClipboard()).toBeNull()
  })

  it('copies the newly selected branch instead of the previous clipboard', () => {
    const store = useDiagramStore()
    store.loadDefaultTemplate('mindmap')
    const branches = (store.data?.nodes ?? []).filter(
      (node) => node.type === 'branch' && String(node.text ?? '').trim().length > 0
    )
    expect(branches.length).toBeGreaterThan(1)
    const first = branches[0]
    const second = branches[1]
    if (!first || !second) throw new Error('expected two branches')

    store.selectNodes(first.id)
    expect(store.copySelectedNodes()).toBe(true)
    store.selectNodes(second.id)
    expect(store.copySelectedNodes()).toBe(true)

    const clip = store.readHierarchicalClipboard()
    expect(clip?.payload.kind).toBe('mindmap_branches')
    if (clip?.payload.kind === 'mindmap_branches') {
      expect(clip.payload.branches[0]?.text).toBe(second.text)
    }
  })

  it('does not paste stale nodes when the OS clipboard has newer text', () => {
    const store = useDiagramStore()
    store.loadDefaultTemplate('mindmap')
    const branch = mindMapBranch(store)
    store.selectNodes(branch.id)
    expect(store.copySelectedNodes()).toBe(true)
    const before = store.data?.nodes.length ?? 0

    expect(store.pasteFromClipboardText('brand new outline', { anchorNodeId: 'topic' })).toBe(false)
    expect(store.data?.nodes.length).toBe(before)
  })

  it('pastes a node payload from clipboard text after a session reset', () => {
    const store = useDiagramStore()
    store.loadDefaultTemplate('mindmap')
    const branch = mindMapBranch(store)
    store.selectNodes(branch.id)
    expect(store.copySelectedNodes()).toBe(true)
    const clip = store.readHierarchicalClipboard()
    if (!clip) throw new Error('expected clipboard')
    const text = serializeHierarchicalClipboard(clip)
    const before = store.data?.nodes.length ?? 0

    store.reset()
    store.loadDefaultTemplate('mindmap')
    store.selectNodes('topic')
    expect(store.canPaste).toBe(false)
    expect(store.pasteFromClipboardText(text, { anchorNodeId: 'topic' })).toBe(true)
    expect((store.data?.nodes.length ?? 0) > before).toBe(true)
  })

  it('pastes nodes once when copy and paste events run', () => {
    const store = useDiagramStore()
    store.loadDefaultTemplate('mindmap')
    const branch = mindMapBranch(store)
    store.selectNodes(branch.id)

    const copyEvent = clipboardEvent('copy')
    expect(handleCanvasCopyEvent(copyEvent, store, [branch.id])).toBe(true)
    const written = vi.mocked(copyEvent.clipboardData?.setData).mock.calls[0]?.[1]
    expect(typeof written).toBe('string')

    const before = store.data?.nodes.length ?? 0
    const pasteEvent = clipboardEvent('paste', String(written ?? ''))
    expect(handleCanvasPasteEvent(pasteEvent, store)).toBe(true)
    const afterFirst = store.data?.nodes.length ?? 0
    expect(afterFirst).toBeGreaterThan(before)

    expect(handleCanvasPasteEvent(pasteEvent, store)).toBe(false)
    expect(store.data?.nodes.length).toBe(afterFirst)
  })

  it('ignores clipboard events that belong to page chrome outside the canvas', () => {
    const outside = document.createElement('div')
    const event = clipboardEvent('paste', 'notes', outside)
    expect(isCanvasClipboardScope(event)).toBe(false)
  })

  it('routes outline row paste through the node codec before the plain-text fallback', () => {
    const store = useDiagramStore()
    store.loadDefaultTemplate('mindmap')
    const branch = mindMapBranch(store)
    store.selectNodes(branch.id)
    store.copySelectedNodes()
    const clip = store.readHierarchicalClipboard()
    if (!clip) throw new Error('expected clipboard')
    const outline = document.createElement('aside')
    outline.className = 'sidebar-outline'
    const scroll = outline.appendChild(document.createElement('div'))
    scroll.className = 'sidebar-outline__scroll'
    const row = scroll.appendChild(document.createElement('button'))
    const input = scroll.appendChild(document.createElement('input'))
    const pasteText = vi.fn(() => true)
    const payload = serializeHierarchicalClipboard(clip)
    const count = () => store.data?.nodes.filter((node) => node.text === branch.text).length ?? 0
    const before = count()

    expect(handleCanvasPasteEvent(clipboardEvent('paste', payload, input), store, pasteText)).toBe(
      false
    )
    expect(handleCanvasPasteEvent(clipboardEvent('paste', payload, row), store, pasteText)).toBe(
      true
    )
    expect(count()).toBe(before + 1)
    expect(pasteText).not.toHaveBeenCalled()

    const plain = clipboardEvent('paste', 'One\nTwo', row)
    expect(handleCanvasPasteEvent(plain, store, pasteText)).toBe(true)
    expect(pasteText).toHaveBeenCalledWith(plain)
  })
})
