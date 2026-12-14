/**
 * Import XMind, MindManager, iMindMap, FreeMind / Freeplane, and EdrawMind
 * into a mind-map spec. XMind summaries, links, images, and relationship lines
 * use the canvas's own braces, adornments, and association lines.
 * Notes and tasks are not part of the canvas model.
 * Layout keeps an explicit left/right when the file records one.
 */
import { decodeImx } from './mindMapFileImportImx'
import { decodeMmap } from './mindMapFileImportMmap'
import {
  type ImportBranch,
  MAX_IMPORT_DEPTH,
  MINDMAP_FILE_PARSE_FAILED,
  type ParseBudget,
  type PlacedBranch,
  branchOf,
  childElements,
  cleanLabel,
  decodeXmlBytes,
  elementsByLocalName,
  finiteNumber,
  parseFailed,
  parseXml,
  specFromPlaced,
  takeNode,
  unzipEntries,
  zipEntry,
} from './mindMapFileImportShared'
import { decodeXmind } from './mindMapFileImportXmind'

export { MINDMAP_FILE_PARSE_FAILED }

export type MindMapInterchangeExtension = 'xmind' | 'mmap' | 'xmmap' | 'imx' | 'mm' | 'emmx'

function freemindText(node: Element): string {
  for (const child of childElements(node, 'richcontent')) {
    const kind = (child.getAttribute('TYPE') ?? child.getAttribute('type') ?? '').toLowerCase()
    if (kind !== 'node') continue
    const text = cleanLabel(child.textContent ?? '')
    if (text) return text
  }
  return node.getAttribute('TEXT') ?? node.getAttribute('text') ?? ''
}

function freemindSide(node: Element): 'left' | 'right' | null {
  const raw = (node.getAttribute('POSITION') ?? node.getAttribute('position') ?? '').toLowerCase()
  if (raw === 'left' || raw === 'top_or_left') return 'left'
  if (raw === 'right' || raw === 'bottom_or_right') return 'right'
  return null
}

function freemindBranch(node: Element, depth: number, budget: ParseBudget): ImportBranch {
  takeNode(budget)
  if (depth > MAX_IMPORT_DEPTH) throw parseFailed()
  const children = childElements(node, 'node').map((kid) => freemindBranch(kid, depth + 1, budget))
  return branchOf(freemindText(node), children)
}

function decodeFreeMind(buffer: ArrayBuffer, fallbackTopic: string): Record<string, unknown> {
  const doc = parseXml(decodeXmlBytes(new Uint8Array(buffer)))
  const map = doc.documentElement
  if (!map || (map.localName !== 'map' && map.localName !== 'node')) throw parseFailed()
  const root = map.localName === 'node' ? map : childElements(map, 'node')[0]
  if (!root) throw parseFailed()
  const budget: ParseBudget = { count: 0 }
  takeNode(budget)
  const placed = childElements(root, 'node').map((kid) => ({
    side: freemindSide(kid),
    branch: freemindBranch(kid, 1, budget),
  }))
  return specFromPlaced(freemindText(root), placed, fallbackTopic)
}

interface EmmxShape {
  id: string
  type: string
  text: string
  childIds: string[]
  superId: string
  coveredIds: string[]
  x: number | null
}

function isEmmxBranchShape(shape: EmmxShape): boolean {
  const type = shape.type.toLowerCase()
  return (
    type !== 'mmconnector' &&
    type !== 'image' &&
    type !== 'boundary' &&
    type !== 'relationship' &&
    type !== 'summary'
  )
}

function walkOwn(shape: Element, visit: (el: Element) => void): void {
  for (const child of shape.children) {
    const name = child.localName
    if (name === 'Shape' || name === 'Note' || name === 'Comment') continue
    visit(child)
    walkOwn(child, visit)
  }
}

function emmxText(shape: Element): string {
  const readTag = (tag: string): string => {
    const parts: string[] = []
    walkOwn(shape, (el) => {
      if (el.localName !== tag) return
      const text = cleanLabel(el.textContent ?? '')
      if (text) parts.push(text)
    })
    return parts.join(' ')
  }
  return readTag('tp') || readTag('pp')
}

function emmxAttrIds(shape: Element, tag: string): string[] {
  const ids: string[] = []
  walkOwn(shape, (el) => {
    if (el.localName !== tag) return
    const raw = el.getAttribute('V') ?? el.getAttribute('v') ?? ''
    for (const part of raw.split(/[;,]/)) {
      const id = part.trim()
      if (id) ids.push(id)
    }
  })
  return ids
}

/** Summary braces, floating topics, and callouts are not listed on the parent's SubLevel. */
function linkEmmxLooseTopics(shapes: EmmxShape[], root: EmmxShape): void {
  const byId = new Map(shapes.map((shape) => [shape.id, shape]))
  const linked = new Set(shapes.filter(isEmmxBranchShape).flatMap((shape) => shape.childIds))
  const adopt = (host: EmmxShape, childId: string): void => {
    host.childIds.push(childId)
    linked.add(childId)
  }
  for (const shape of shapes) {
    if (shape.type.toLowerCase() !== 'summary') continue
    const topicId = shape.childIds.find((id) => {
      const child = byId.get(id)
      return child != null && isEmmxBranchShape(child)
    })
    if (!topicId || linked.has(topicId)) continue
    const covered = shape.coveredIds
      .map((id) => byId.get(id))
      .find((item): item is EmmxShape => item != null)
    const parent = covered ? byId.get(covered.superId) : undefined
    adopt(parent && isEmmxBranchShape(parent) ? parent : root, topicId)
  }
  for (const shape of shapes) {
    const type = shape.type.toLowerCase()
    if (type !== 'floating' && type !== 'callout') continue
    if (shape.id === root.id || linked.has(shape.id) || !isEmmxBranchShape(shape)) continue
    const parent = byId.get(shape.superId)
    adopt(parent && isEmmxBranchShape(parent) ? parent : root, shape.id)
  }
}

/** Map position lives on the shape's own Transform (`CX` in EdrawMind, `X` in older files). */
function shapeAnchor(shape: Element): number | null {
  for (const child of shape.children) {
    if (child.localName !== 'Transform') continue
    const read = (names: readonly string[]): number | null => {
      for (const grand of child.children) {
        if (!names.includes(grand.localName)) continue
        const value = finiteNumber(
          grand.getAttribute('V') ?? grand.getAttribute('v') ?? grand.textContent
        )
        if (value != null) return value
      }
      return null
    }
    return read(['CX', 'cx', 'PinX']) ?? read(['X', 'x'])
  }
  return null
}

function readEmmxShapes(doc: Document): EmmxShape[] {
  return elementsByLocalName(doc, 'Shape').map((shape) => ({
    id: (shape.getAttribute('ID') ?? shape.getAttribute('id') ?? '').trim(),
    type: (shape.getAttribute('Type') ?? shape.getAttribute('type') ?? '').trim(),
    text: emmxText(shape),
    childIds: emmxAttrIds(shape, 'SubLevel'),
    superId: emmxAttrIds(shape, 'Super')[0] ?? '',
    coveredIds: emmxAttrIds(shape, 'Shapes'),
    x: shapeAnchor(shape),
  }))
}

function pickEmmxRoot(shapes: EmmxShape[]): EmmxShape | null {
  const topics = shapes.filter(isEmmxBranchShape)
  const mains = topics.filter((shape) => shape.type.toLowerCase() === 'mainidea')
  if (mains.length > 0) return mains[0]
  const childIds = new Set(topics.flatMap((shape) => shape.childIds))
  return topics.find((shape) => shape.id && !childIds.has(shape.id)) ?? topics[0] ?? null
}

function emmxBranch(
  id: string,
  shapes: Map<string, EmmxShape>,
  stack: Set<string>,
  seen: Set<string>,
  budget: ParseBudget
): ImportBranch | null {
  if (stack.has(id) || seen.has(id)) return null
  const shape = shapes.get(id)
  if (!shape || !isEmmxBranchShape(shape)) return null
  takeNode(budget)
  if (stack.size > MAX_IMPORT_DEPTH) throw parseFailed()
  seen.add(id)
  stack.add(id)
  const children = shape.childIds
    .map((childId) => emmxBranch(childId, shapes, stack, seen, budget))
    .filter((child): child is ImportBranch => child !== null)
  stack.delete(id)
  return branchOf(shape.text, children)
}

function emmxBranchSide(child: EmmxShape, rootAnchor: number | null): 'left' | 'right' | null {
  if (child.x == null) return null
  if (rootAnchor == null) {
    if (child.x === 0) return null
    return child.x < 0 ? 'left' : 'right'
  }
  if (child.x === rootAnchor) return null
  return child.x < rootAnchor ? 'left' : 'right'
}

function decodeEmmx(buffer: ArrayBuffer, fallbackTopic: string): Record<string, unknown> {
  const xml = zipEntry(unzipEntries(buffer), 'page.xml')
  if (!xml) throw parseFailed()
  const shapes = readEmmxShapes(parseXml(decodeXmlBytes(xml))).filter((shape) => shape.id)
  const root = pickEmmxRoot(shapes)
  if (!root) throw parseFailed()
  linkEmmxLooseTopics(shapes, root)
  const byId = new Map(shapes.map((shape) => [shape.id, shape]))
  const budget: ParseBudget = { count: 0 }
  const stack = new Set<string>([root.id])
  const seen = new Set<string>([root.id])
  takeNode(budget)
  const placed: PlacedBranch[] = []
  for (const childId of root.childIds) {
    const child = byId.get(childId)
    const branch = emmxBranch(childId, byId, stack, seen, budget)
    if (!child || !branch) continue
    placed.push({ side: emmxBranchSide(child, root.x), branch })
  }
  return specFromPlaced(root.text, placed, fallbackTopic)
}

export function isMindMapInterchangeExtension(
  extension: string
): extension is MindMapInterchangeExtension {
  return (
    extension === 'xmind' ||
    extension === 'mmap' ||
    extension === 'xmmap' ||
    extension === 'imx' ||
    extension === 'mm' ||
    extension === 'emmx'
  )
}

/** Build a mind-map spec. `fallbackTopic` is the file name, used when the root title is empty. */
export function decodeMindMapInterchangeToSpec(
  extension: MindMapInterchangeExtension,
  buffer: ArrayBuffer,
  fallbackTopic: string
): Record<string, unknown> {
  if (extension === 'xmind') return decodeXmind(buffer, fallbackTopic)
  if (extension === 'mmap' || extension === 'xmmap') return decodeMmap(buffer, fallbackTopic)
  if (extension === 'imx') return decodeImx(buffer, fallbackTopic)
  if (extension === 'mm') return decodeFreeMind(buffer, fallbackTopic)
  return decodeEmmx(buffer, fallbackTopic)
}
