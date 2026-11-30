/**
 * Import XMind (`.xmind`), FreeMind / Freeplane (`.mm`), and EdrawMind (`.emmx`)
 * into a mind-map spec (`topic` + branches). Styles, images, notes, and summary braces are dropped.
 * Summary, floating, and callout topic text is kept as a branch.
 * Layout keeps an explicit left/right when the file records one.
 */
import { unzipSync } from 'fflate'

/** Thrown when bytes are not a recognizable mind-map interchange file. */
export const MINDMAP_FILE_PARSE_FAILED = 'MINDMAP_FILE_PARSE_FAILED'

export type MindMapInterchangeExtension = 'xmind' | 'mm' | 'emmx'

const MAX_IMPORT_NODES = 4000
const MAX_IMPORT_DEPTH = 64

interface ImportBranch {
  text: string
  children?: ImportBranch[]
}

interface PlacedBranch {
  side: 'left' | 'right' | null
  branch: ImportBranch
}

interface ParseBudget {
  count: number
}

interface XmindTopic {
  title?: unknown
  structureClass?: unknown
  position?: { x?: unknown }
  children?: { attached?: unknown; detached?: unknown; summary?: unknown }
}

interface XmindSheet {
  title?: unknown
  rootTopic?: XmindTopic
  topic?: XmindTopic
}

function parseFailed(): Error {
  return new Error(MINDMAP_FILE_PARSE_FAILED)
}

function takeNode(budget: ParseBudget): void {
  budget.count += 1
  if (budget.count > MAX_IMPORT_NODES) throw parseFailed()
}

function cleanLabel(raw: string): string {
  return raw
    .replace(/\u00a0/g, ' ')
    .replace(/\s+/g, ' ')
    .trim()
}

function fileStem(fileName: string): string {
  const base = fileName.replace(/^.*[/\\]/, '')
  const dot = base.lastIndexOf('.')
  const stem = dot > 0 ? base.slice(0, dot) : base
  return cleanLabel(stem)
}

function branchOf(text: string, children: ImportBranch[]): ImportBranch {
  const label = cleanLabel(text)
  if (children.length === 0) return { text: label }
  return { text: label, children }
}

function specFromPlaced(
  topic: string,
  placed: PlacedBranch[],
  fallbackTopic: string
): Record<string, unknown> {
  const topicText = cleanLabel(topic) || fileStem(fallbackTopic) || 'Mind map'
  const knowsSide = placed.some((item) => item.side !== null)
  if (!knowsSide) {
    return {
      type: 'mind_map',
      topic: topicText,
      children: placed.map((item) => item.branch),
    }
  }
  const leftBranches: ImportBranch[] = []
  const rightBranches: ImportBranch[] = []
  for (const item of placed) {
    if (item.side === 'left') leftBranches.push(item.branch)
    else rightBranches.push(item.branch)
  }
  return {
    type: 'mind_map',
    topic: topicText,
    leftBranches,
    rightBranches,
    preserveLeftRight: true,
  }
}

function decodeXmlBytes(bytes: Uint8Array): string {
  if (bytes.length >= 2 && bytes[0] === 0xff && bytes[1] === 0xfe) {
    return new TextDecoder('utf-16le').decode(bytes)
  }
  if (bytes.length >= 2 && bytes[0] === 0xfe && bytes[1] === 0xff) {
    return new TextDecoder('utf-16be').decode(bytes)
  }
  const text = new TextDecoder('utf-8').decode(bytes)
  return text.charCodeAt(0) === 0xfeff ? text.slice(1) : text
}

function parseXml(text: string): Document {
  const doc = new DOMParser().parseFromString(text, 'text/xml')
  const root = doc.documentElement
  if (!root || root.localName === 'parsererror') throw parseFailed()
  return doc
}

function localAttr(el: Element, name: string): string | null {
  for (const attr of el.attributes) {
    if (attr.localName === name) return attr.value
  }
  return null
}

function childElements(el: Element, name: string): Element[] {
  const out: Element[] = []
  for (const child of el.children) {
    if (child.localName === name) out.push(child)
  }
  return out
}

function elementsByLocalName(root: ParentNode, name: string): Element[] {
  const out: Element[] = []
  let start: Element | null = null
  if (root instanceof Document) start = root.documentElement
  else if (root instanceof Element) start = root
  const visit = (el: Element | null): void => {
    let current = el
    while (current) {
      if (current.localName === name) out.push(current)
      visit(current.firstElementChild)
      current = current.nextElementSibling
    }
  }
  if (start) visit(start)
  return out
}

function finiteNumber(value: unknown): number | null {
  if (typeof value === 'number' && Number.isFinite(value)) return value
  if (typeof value !== 'string' || value.trim() === '') return null
  const parsed = Number(value)
  return Number.isFinite(parsed) ? parsed : null
}

/** Map-style files use X sign. Logic / tree files pin every branch to one side. */
function structureForcedSide(structureClass: string): 'left' | 'right' | 'position' {
  const value = structureClass.toLowerCase()
  if (value.includes('logic.left') || value.includes('tree.left')) return 'left'
  if (
    value.includes('logic.right') ||
    value.includes('tree.right') ||
    value.includes('org-chart') ||
    value.includes('fishbone') ||
    value.includes('timeline') ||
    value.includes('spreadsheet')
  ) {
    return 'right'
  }
  return 'position'
}

function sideFromX(
  forced: 'left' | 'right' | 'position',
  x: number | null
): 'left' | 'right' | null {
  if (forced === 'left' || forced === 'right') return forced
  if (x == null || x === 0) return null
  return x < 0 ? 'left' : 'right'
}

function unzipEntries(buffer: ArrayBuffer): Record<string, Uint8Array> {
  try {
    return unzipSync(new Uint8Array(buffer), {
      filter(file) {
        const name = file.name.replace(/\\/g, '/').toLowerCase()
        return (
          name.endsWith('content.json') || name.endsWith('content.xml') || name.endsWith('page.xml')
        )
      },
    })
  } catch {
    throw parseFailed()
  }
}

function zipEntry(files: Record<string, Uint8Array>, suffix: string): Uint8Array | null {
  const target = suffix.toLowerCase()
  const name = Object.keys(files).find((key) =>
    key.replace(/\\/g, '/').toLowerCase().endsWith(target)
  )
  return name ? files[name] : null
}

function asTopics(value: unknown): XmindTopic[] {
  if (!Array.isArray(value)) return []
  return value.filter((item): item is XmindTopic => item !== null && typeof item === 'object')
}

function xmindJsonKids(raw: XmindTopic): XmindTopic[] {
  return [
    ...asTopics(raw.children?.attached),
    ...asTopics(raw.children?.detached),
    ...asTopics(raw.children?.summary),
  ]
}

function xmindJsonBranch(raw: XmindTopic, depth: number, budget: ParseBudget): ImportBranch {
  takeNode(budget)
  if (depth > MAX_IMPORT_DEPTH) throw parseFailed()
  return branchOf(
    typeof raw.title === 'string' ? raw.title : '',
    xmindJsonKids(raw).map((kid) => xmindJsonBranch(kid, depth + 1, budget))
  )
}

function xmindJsonRoot(sheet: XmindSheet): XmindTopic | null {
  if (sheet.rootTopic && typeof sheet.rootTopic === 'object') return sheet.rootTopic
  if (sheet.topic && typeof sheet.topic === 'object') return sheet.topic
  return null
}

function xmindJsonSheets(parsed: unknown): XmindSheet[] {
  if (Array.isArray(parsed)) {
    return parsed.filter((item): item is XmindSheet => item !== null && typeof item === 'object')
  }
  if (!parsed || typeof parsed !== 'object') return []
  const record = parsed as Record<string, unknown>
  if (Array.isArray(record.sheets)) {
    return record.sheets.filter(
      (item): item is XmindSheet => item !== null && typeof item === 'object'
    )
  }
  return [record as XmindSheet]
}

function decodeXmindJson(text: string, fallbackTopic: string): Record<string, unknown> {
  let parsed: unknown
  try {
    parsed = JSON.parse(text) as unknown
  } catch {
    throw parseFailed()
  }
  const sheets = xmindJsonSheets(parsed)
    .map((sheet) => ({ sheet, root: xmindJsonRoot(sheet) }))
    .filter((item): item is { sheet: XmindSheet; root: XmindTopic } => item.root !== null)
  if (sheets.length === 0) throw parseFailed()

  const budget: ParseBudget = { count: 0 }
  const first = sheets[0]
  takeNode(budget)
  const forced = structureForcedSide(
    typeof first.root.structureClass === 'string' ? first.root.structureClass : ''
  )
  const placed: PlacedBranch[] = xmindJsonKids(first.root).map((kid) => ({
    side: sideFromX(forced, finiteNumber(kid.position?.x)),
    branch: xmindJsonBranch(kid, 1, budget),
  }))
  for (const extra of sheets.slice(1)) {
    const extraBranch = xmindJsonBranch(extra.root, 1, budget)
    if (!extraBranch.text && !extraBranch.children) continue
    if (!extraBranch.text && typeof extra.sheet.title === 'string') {
      extraBranch.text = cleanLabel(extra.sheet.title)
    }
    placed.push({ side: null, branch: extraBranch })
  }
  const topic = typeof first.root.title === 'string' ? first.root.title : ''
  return specFromPlaced(topic, placed, fallbackTopic)
}

function xmindXmlTitle(topic: Element): string {
  const title = childElements(topic, 'title')[0]
  return title ? (title.textContent ?? '') : ''
}

function xmindXmlPositionX(topic: Element): number | null {
  const position = childElements(topic, 'position')[0]
  if (!position) return null
  return finiteNumber(localAttr(position, 'x'))
}

function xmindXmlChildren(topic: Element): Element[] {
  const out: Element[] = []
  for (const children of childElements(topic, 'children')) {
    for (const topics of childElements(children, 'topics')) {
      const kind = (topics.getAttribute('type') ?? 'attached').toLowerCase()
      if (kind !== 'attached' && kind !== 'detached' && kind !== 'summary') continue
      out.push(...childElements(topics, 'topic'))
    }
  }
  return out
}

function xmindXmlBranch(topic: Element, depth: number, budget: ParseBudget): ImportBranch {
  takeNode(budget)
  if (depth > MAX_IMPORT_DEPTH) throw parseFailed()
  return branchOf(
    xmindXmlTitle(topic),
    xmindXmlChildren(topic).map((kid) => xmindXmlBranch(kid, depth + 1, budget))
  )
}

function xmindXmlSheets(doc: Document): Element[] {
  const sheets = elementsByLocalName(doc, 'sheet')
  if (sheets.length > 0) return sheets
  const topic = elementsByLocalName(doc, 'topic')[0]
  return topic ? [doc.documentElement] : []
}

function xmindXmlRoot(sheet: Element): Element | null {
  if (sheet.localName === 'topic') return sheet
  const direct = childElements(sheet, 'topic')[0]
  if (direct) return direct
  return elementsByLocalName(sheet, 'topic')[0] ?? null
}

function decodeXmindXml(text: string, fallbackTopic: string): Record<string, unknown> {
  const doc = parseXml(text)
  const sheets = xmindXmlSheets(doc)
    .map((sheet) => ({ sheet, root: xmindXmlRoot(sheet) }))
    .filter((item): item is { sheet: Element; root: Element } => item.root !== null)
  if (sheets.length === 0) throw parseFailed()

  const budget: ParseBudget = { count: 0 }
  const first = sheets[0]
  takeNode(budget)
  const forced = structureForcedSide(localAttr(first.root, 'structure-class') ?? '')
  const placed: PlacedBranch[] = xmindXmlChildren(first.root).map((kid) => ({
    side: sideFromX(forced, xmindXmlPositionX(kid)),
    branch: xmindXmlBranch(kid, 1, budget),
  }))
  for (const extra of sheets.slice(1)) {
    const extraBranch = xmindXmlBranch(extra.root, 1, budget)
    if (!extraBranch.text && !extraBranch.children) continue
    placed.push({ side: null, branch: extraBranch })
  }
  const topic = xmindXmlTitle(first.root)
  if (sheets.length === 1 && placed.length === 0 && /can not be opened normally/i.test(topic)) {
    throw parseFailed()
  }
  return specFromPlaced(topic, placed, fallbackTopic)
}

function decodeXmind(buffer: ArrayBuffer, fallbackTopic: string): Record<string, unknown> {
  const files = unzipEntries(buffer)
  const json = zipEntry(files, 'content.json')
  if (json) return decodeXmindJson(decodeXmlBytes(json), fallbackTopic)
  const xml = zipEntry(files, 'content.xml')
  if (xml) return decodeXmindXml(decodeXmlBytes(xml), fallbackTopic)
  throw parseFailed()
}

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
  return extension === 'xmind' || extension === 'mm' || extension === 'emmx'
}

/** Build a mind-map spec. `fallbackTopic` is the file name, used when the root title is empty. */
export function decodeMindMapInterchangeToSpec(
  extension: MindMapInterchangeExtension,
  buffer: ArrayBuffer,
  fallbackTopic: string
): Record<string, unknown> {
  if (extension === 'xmind') return decodeXmind(buffer, fallbackTopic)
  if (extension === 'mm') return decodeFreeMind(buffer, fallbackTopic)
  return decodeEmmx(buffer, fallbackTopic)
}
