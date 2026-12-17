/**
 * iMindMap `.imx` (zip of `data.xml`, an mxGraph document).
 * Branch edges carry the topic label; a labelless edge points at a branch box.
 * A second floating idea becomes a branch of the larger tree. Web links and
 * PNGs on a topic, an image cell, or an appcell become adornments.
 * Notes and task fields are not imported.
 */
import type { NativeNode } from './mindMapFileImportNative'
import { assembleNativeMindMap } from './mindMapFileImportNative'
import {
  MAX_IMPORT_DEPTH,
  type ParseBudget,
  bytesToImageDataUrl,
  childElements,
  decodeXmlBytes,
  finiteNumber,
  parseFailed,
  parseXml,
  takeNode,
  unzipEntries,
  zipEntry,
} from './mindMapFileImportShared'

const TOPIC_TAGS = new Set(['floatingIdea'])

interface Draft {
  id: string
  text: string
  x: number | null
  order: number
  seq: number
  sourceId: string | null
  href?: string
  imageUrl?: string
  children: Draft[]
  linked: boolean
}

function cellProp(el: Element, suffix: string): string {
  for (const node of el.getElementsByTagName('*')) {
    if (node.localName !== 'property') continue
    const key = node.getAttribute('key') ?? ''
    if (!key.endsWith(suffix)) continue
    const text = node.textContent ?? ''
    if (text.trim()) return text
  }
  return ''
}

function cellOrder(el: Element): number {
  const raw = cellProp(el, 'cell.order')
  const value = Number(raw)
  return Number.isFinite(value) ? value : Number.MAX_SAFE_INTEGER
}

function walkElements(el: Element, visit: (node: Element) => void): void {
  for (const child of el.children) {
    visit(child)
    walkElements(child, visit)
  }
}

function cellHref(el: Element): string | undefined {
  let found: string | undefined
  walkElements(el, (node) => {
    if (found || node.localName !== 'hyperlink') return
    let link = ''
    let kind = ''
    walkElements(node, (child) => {
      if (child.localName === 'link' && !link) link = (child.textContent ?? '').trim()
      if (child.localName === 'linkType') kind = (child.textContent ?? '').trim().toLowerCase()
    })
    if (link && kind !== 'child' && kind !== 'file') found = link
  })
  return found
}

function absoluteX(el: Element): number | null {
  const geometry = childElements(el, 'mxGeometry')[0]
  if (!geometry || geometry.getAttribute('relative') === '1') return null
  return finiteNumber(geometry.getAttribute('x'))
}

function styleImageId(style: string): string | null {
  const match = /(?:^|;)image=([^;]+)/.exec(style)
  const id = match?.[1]?.trim() ?? ''
  return id || null
}

function imageUrl(files: Record<string, Uint8Array>, imageId: string): string | undefined {
  const bytes = zipEntry(files, `data/${imageId}`) ?? zipEntry(files, imageId)
  return bytesToImageDataUrl(bytes) ?? undefined
}

function makeDraft(el: Element, seq: number, sourceId: string | null, x: number | null): Draft {
  return {
    id: el.getAttribute('id') ?? `imx-${seq}`,
    text: cellProp(el, 'cell.text'),
    x,
    order: cellOrder(el),
    seq,
    sourceId,
    href: cellHref(el),
    children: [],
    linked: false,
  }
}

function subtreeCount(draft: Draft, seen: Set<string>): number {
  if (seen.has(draft.id)) return 0
  seen.add(draft.id)
  return 1 + draft.children.reduce((sum, child) => sum + subtreeCount(child, seen), 0)
}

function reaches(ancestor: Draft, id: string, seen: Set<string>): boolean {
  if (ancestor.id === id) return true
  if (seen.has(ancestor.id)) return false
  seen.add(ancestor.id)
  return ancestor.children.some((child) => reaches(child, id, seen))
}

function toNative(
  draft: Draft,
  depth: number,
  budget: ParseBudget,
  stack: Set<string>
): NativeNode {
  takeNode(budget)
  if (depth > MAX_IMPORT_DEPTH || stack.has(draft.id)) throw parseFailed()
  stack.add(draft.id)
  const children = [...draft.children].sort(
    (left, right) => left.order - right.order || left.seq - right.seq
  )
  const node: NativeNode = {
    id: draft.id,
    text: draft.text,
    href: draft.href,
    imageUrl: draft.imageUrl,
    x: draft.x,
    children: children.map((child) => toNative(child, depth + 1, budget, stack)),
  }
  stack.delete(draft.id)
  return node
}

function sideAgainst(x: number | null, rootX: number | null): 'left' | 'right' | null {
  if (x == null || rootX == null || x === rootX) return null
  return x < rootX ? 'left' : 'right'
}

export function decodeImx(buffer: ArrayBuffer, fallbackTopic: string): Record<string, unknown> {
  const files = unzipEntries(buffer)
  const xml = zipEntry(files, 'data.xml')
  if (!xml) throw parseFailed()
  const doc = parseXml(decodeXmlBytes(xml))
  const model = doc.documentElement
  if (!model || model.localName !== 'mmGraphModel') throw parseFailed()
  const root = childElements(model, 'root')[0]
  if (!root) throw parseFailed()

  const cells = [...root.children]
  const byId = new Map(cells.map((el) => [el.getAttribute('id') ?? '', el]))
  const drafts = new Map<string, Draft>()
  const anchor = new Map<string, Draft>()

  cells.forEach((el, seq) => {
    if (TOPIC_TAGS.has(el.localName) || el.localName === 'branchBox') {
      const draft = makeDraft(el, seq, null, absoluteX(el))
      drafts.set(draft.id, draft)
    }
  })

  cells.forEach((el, seq) => {
    if (el.localName !== 'branch') return
    const text = cellProp(el, 'cell.text')
    const sourceId = el.getAttribute('source')
    const target = byId.get(el.getAttribute('target') ?? '')
    if (text.trim()) {
      const draft = makeDraft(el, seq, sourceId, target ? absoluteX(target) : null)
      draft.text = text
      drafts.set(draft.id, draft)
      if (target?.localName === 'branchNode') anchor.set(target.getAttribute('id') ?? '', draft)
      return
    }
    if (!target || (target.localName !== 'branchBox' && !TOPIC_TAGS.has(target.localName))) return
    const id = target.getAttribute('id') ?? ''
    const existing = drafts.get(id) ?? makeDraft(target, seq, sourceId, absoluteX(target))
    existing.sourceId = sourceId
    drafts.set(id, existing)
  })

  for (const draft of drafts.values()) {
    if (!draft.sourceId) continue
    const source = byId.get(draft.sourceId)
    const anchored = source?.localName === 'branchNode' ? anchor.get(draft.sourceId) : undefined
    const parent = drafts.get(draft.sourceId) ?? anchored
    if (!parent || parent.id === draft.id || reaches(draft, parent.id, new Set())) continue
    parent.children.push(draft)
    draft.linked = true
  }

  const loose = [...drafts.values()].filter((draft) => !draft.linked)
  if (loose.length === 0) throw parseFailed()
  loose.sort((left, right) => subtreeCount(right, new Set()) - subtreeCount(left, new Set()))
  const primary = loose[0]
  for (const extra of loose.slice(1)) {
    if (reaches(primary, extra.id, new Set()) || reaches(extra, primary.id, new Set())) continue
    primary.children.push(extra)
  }

  for (const el of cells) {
    const imageId = styleImageId(el.getAttribute('style') ?? '')
    if (!imageId) continue
    const host =
      drafts.get(el.getAttribute('id') ?? '') ?? drafts.get(el.getAttribute('parent') ?? '')
    if (host && !host.imageUrl) host.imageUrl = imageUrl(files, imageId)
  }

  const budget: ParseBudget = { count: 0 }
  const topic = toNative(primary, 0, budget, new Set())
  return assembleNativeMindMap({
    topic: topic.text,
    topicId: topic.id,
    topicHref: topic.href,
    topicImageUrl: topic.imageUrl,
    placed: topic.children.map((node) => ({
      node,
      side: sideAgainst(node.x ?? null, topic.x ?? null),
    })),
    fallbackTopic,
  })
}
