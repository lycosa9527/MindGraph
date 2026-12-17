/**
 * XMind Zen (`content.json`) and XMind 8 (`content.xml`).
 * Summary ranges become canvas braces. Unscoped summary text stays a branch.
 * Links, raster images, and stock markers become node adornments.
 * Notes and theme styling are not part of the canvas model.
 */
import { sanitizeMindMapImageUrl } from '@/utils/mindMapAdornments'

import {
  type NativeNode,
  type NativePlaced,
  type NativeRange,
  assembleNativeMindMap,
} from './mindMapFileImportNative'
import {
  MAX_IMPORT_DEPTH,
  type ParseBudget,
  bytesToImageDataUrl,
  childElements,
  decodeXmlBytes,
  elementsByLocalName,
  finiteNumber,
  localAttr,
  parseFailed,
  parseXml,
  takeNode,
  unzipEntries,
  zipEntry,
} from './mindMapFileImportShared'

/**
 * Stock marker ids from XMind's MarkerId list (zhuifengshen/xmind).
 * Month, weekday, and c_symbol stickers have no single canvas glyph.
 */
const MARKER_ICON: Record<string, string> = {
  'priority-1': '🔴',
  'priority-2': '🟠',
  'priority-3': '🟡',
  'priority-4': '4️⃣',
  'priority-5': '5️⃣',
  'priority-6': '6️⃣',
  'priority-7': '7️⃣',
  'priority-8': '8️⃣',
  'priority-9': '9️⃣',
  'star-red': '⭐',
  'star-orange': '⭐',
  'star-yellow': '⭐',
  'star-blue': '⭐',
  'star-green': '⭐',
  'star-purple': '⭐',
  'smiley-smile': '😊',
  'smiley-laugh': '😄',
  'smiley-angry': '😠',
  'smiley-cry': '😢',
  'smiley-surprise': '😲',
  'smiley-boring': '😑',
  'task-start': '▶',
  'task-oct': '◔',
  'task-quarter': '◔',
  'task-3oct': '◑',
  'task-half': '◑',
  'task-5oct': '◕',
  'task-3quar': '◕',
  'task-7oct': '◕',
  'task-done': '✅',
  'flag-red': '🚩',
  'flag-orange': '🚩',
  'flag-yellow': '🚩',
  'flag-blue': '🚩',
  'flag-green': '🚩',
  'flag-purple': '🚩',
  'people-red': '👤',
  'people-orange': '👤',
  'people-yellow': '👤',
  'people-blue': '👤',
  'people-green': '👤',
  'people-purple': '👤',
  'arrow-up': '⬆️',
  'arrow-up-right': '↗️',
  'arrow-right': '➡️',
  'arrow-down-right': '↘️',
  'arrow-down': '⬇️',
  'arrow-down-left': '↙️',
  'arrow-left': '⬅️',
  'arrow-up-left': '↖️',
  'arrow-refresh': '🔄',
  'symbol-plus': '➕',
  'symbol-minus': '➖',
  'symbol-question': '❓',
  'symbol-info': 'ℹ️',
  'symbol-attention': '⚠️',
  'symbol-wrong': '❌',
  'symbol-right': '✅',
  'symbol-pause': '⏸',
}

function lookupMarker(raw: string): string | undefined {
  const id = raw.trim().toLowerCase()
  if (!id) return undefined
  return MARKER_ICON[id] ?? MARKER_ICON[id.split('.').pop() ?? '']
}

interface XmindTopic {
  id?: unknown
  title?: unknown
  href?: unknown
  structureClass?: unknown
  position?: { x?: unknown }
  image?: { src?: unknown }
  markers?: unknown
  children?: { attached?: unknown; detached?: unknown; summary?: unknown; callout?: unknown }
  summaries?: unknown
  boundaries?: unknown
}

interface XmindSheet {
  title?: unknown
  rootTopic?: XmindTopic
  topic?: XmindTopic
  relationships?: unknown
}

interface XmindLink {
  fromId: string
  toId: string
  label: string
}

function asTopics(value: unknown): XmindTopic[] {
  if (!Array.isArray(value)) return []
  return value.filter((item): item is XmindTopic => item !== null && typeof item === 'object')
}

function asRecords(value: unknown): Record<string, unknown>[] {
  if (!Array.isArray(value)) return []
  return value.filter(
    (item): item is Record<string, unknown> => item !== null && typeof item === 'object'
  )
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

function markerIcon(markers: unknown): string | undefined {
  for (const marker of asRecords(markers)) {
    const id = typeof marker.markerId === 'string' ? marker.markerId : ''
    const icon = lookupMarker(id)
    if (icon) return icon
  }
  return undefined
}

function imageFromSrc(src: string, files: Record<string, Uint8Array>): string | undefined {
  const direct = sanitizeMindMapImageUrl(src)
  if (direct && !direct.startsWith('xap:')) return direct
  const path = src.replace(/^xap:/i, '').replace(/^\/+/, '')
  const bytes = zipEntry(files, path)
  return bytesToImageDataUrl(bytes) ?? undefined
}

function parseRange(raw: string): { start: number; end: number } | null {
  if (raw.trim().toLowerCase() === 'master') return { start: 0, end: Number.MAX_SAFE_INTEGER }
  const match = raw.match(/\(?\s*(-?\d+)\s*,\s*(-?\d+)\s*\)?/)
  if (!match) return null
  const start = Number(match[1])
  const end = Number(match[2])
  return start <= end ? { start, end } : { start: end, end: start }
}

function clampRangeEnd(end: number, attachedCount: number): number {
  if (end === Number.MAX_SAFE_INTEGER) return attachedCount - 1
  return end
}

function xmindJsonNode(
  raw: XmindTopic,
  files: Record<string, Uint8Array>,
  depth: number,
  budget: ParseBudget
): NativeNode {
  takeNode(budget)
  if (depth > MAX_IMPORT_DEPTH) throw parseFailed()
  const attached = asTopics(raw.children?.attached).map((kid) =>
    xmindJsonNode(kid, files, depth + 1, budget)
  )
  const summaryTopics = asTopics(raw.children?.summary).map((kid) =>
    xmindJsonNode(kid, files, depth + 1, budget)
  )
  const summaryById = new Map(summaryTopics.map((topic) => [topic.id, topic]))
  const used = new Set<string>()
  const summaries: NativeRange[] = []
  for (const item of asRecords(raw.summaries)) {
    const topicId = typeof item.topicId === 'string' ? item.topicId : ''
    const range = parseRange(typeof item.range === 'string' ? item.range : '')
    const topic = summaryById.get(topicId)
    if (!range || !topic) continue
    used.add(topicId)
    summaries.push({
      text: topic.text,
      start: range.start,
      end: clampRangeEnd(range.end, attached.length),
      children: topic.children,
    })
  }
  for (const item of asRecords(raw.boundaries)) {
    const range = parseRange(typeof item.range === 'string' ? item.range : '')
    const title = typeof item.title === 'string' ? item.title : ''
    if (!range || !title.trim()) continue
    const start = range.start
    const end = clampRangeEnd(range.end, attached.length)
    if (summaries.some((summary) => summary.start === start && summary.end === end)) continue
    summaries.push({ text: title, start, end })
  }
  const detached = asTopics(raw.children?.detached).map((kid) =>
    xmindJsonNode(kid, files, depth + 1, budget)
  )
  const callouts = asTopics(raw.children?.callout).map((kid) =>
    xmindJsonNode(kid, files, depth + 1, budget)
  )
  const src = typeof raw.image?.src === 'string' ? raw.image.src : ''
  return {
    id: typeof raw.id === 'string' ? raw.id : '',
    text: typeof raw.title === 'string' ? raw.title : '',
    href: typeof raw.href === 'string' ? raw.href : undefined,
    imageUrl: src ? imageFromSrc(src, files) : undefined,
    icon: markerIcon(raw.markers),
    x: finiteNumber(raw.position?.x),
    children: [
      ...attached,
      ...detached,
      ...callouts,
      ...summaryTopics.filter((topic) => !used.has(topic.id)),
    ],
    summaries,
  }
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

function xmindJsonLinks(sheet: XmindSheet): XmindLink[] {
  return asRecords(sheet.relationships).flatMap((item) => {
    const fromId = typeof item.end1Id === 'string' ? item.end1Id : ''
    const toId = typeof item.end2Id === 'string' ? item.end2Id : ''
    if (!fromId || !toId) return []
    return [{ fromId, toId, label: typeof item.title === 'string' ? item.title : '' }]
  })
}

function sheetTitle(sheet: XmindSheet, node: NativeNode): string {
  if (node.text.trim()) return node.text
  return typeof sheet.title === 'string' ? sheet.title : ''
}

function decodeXmindJson(
  text: string,
  files: Record<string, Uint8Array>,
  fallbackTopic: string
): Record<string, unknown> {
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
  const root = xmindJsonNode(first.root, files, 0, budget)
  const forced = structureForcedSide(
    typeof first.root.structureClass === 'string' ? first.root.structureClass : ''
  )
  const sided = root.children.map((node) => ({
    node,
    side: sideFromX(forced, node.x ?? null),
  }))
  const links = sheets.flatMap((item) => xmindJsonLinks(item.sheet))
  const extras: NativePlaced[] = sheets.slice(1).map((item) => {
    const node = xmindJsonNode(item.root, files, 1, budget)
    if (!node.text.trim() && typeof item.sheet.title === 'string') node.text = item.sheet.title
    return { side: null, node }
  })
  return assembleNativeMindMap({
    topic: sheetTitle(first.sheet, root),
    topicId: root.id,
    topicHref: root.href,
    topicImageUrl: root.imageUrl,
    topicIcon: root.icon,
    placed: [...sided, ...extras],
    rootRanges: root.summaries,
    links,
    fallbackTopic,
  })
}

function xmindXmlTitle(topic: Element): string {
  const title = childElements(topic, 'title')[0]
  return title ? (title.textContent ?? '') : ''
}

function xmindXmlTopics(topic: Element, kind: string): Element[] {
  const out: Element[] = []
  for (const children of childElements(topic, 'children')) {
    for (const topics of childElements(children, 'topics')) {
      const type = (topics.getAttribute('type') ?? 'attached').toLowerCase()
      if (type !== kind) continue
      out.push(...childElements(topics, 'topic'))
    }
  }
  return out
}

function xmindXmlMarker(topic: Element): string | undefined {
  for (const group of childElements(topic, 'marker-refs')) {
    for (const ref of childElements(group, 'marker-ref')) {
      const icon = lookupMarker(localAttr(ref, 'marker-id') ?? '')
      if (icon) return icon
    }
  }
  return undefined
}

function xmindXmlHref(topic: Element): string | undefined {
  const own = localAttr(topic, 'href')
  if (own) return own
  for (const child of topic.children) {
    if (child.localName === 'topic' || child.localName === 'children') continue
    const href = localAttr(child, 'href')
    if (href) return href
  }
  return undefined
}

function xmindXmlImage(topic: Element, files: Record<string, Uint8Array>): string | undefined {
  const images = [...childElements(topic, 'img')]
  for (const child of topic.children) {
    if (child.localName === 'children' || child.localName === 'topic') continue
    images.push(...childElements(child, 'img'))
  }
  for (const img of images) {
    const src = localAttr(img, 'src') ?? ''
    if (!src) continue
    const url = imageFromSrc(src, files)
    if (url) return url
  }
  return undefined
}

function xmindXmlNode(
  topic: Element,
  files: Record<string, Uint8Array>,
  depth: number,
  budget: ParseBudget
): NativeNode {
  takeNode(budget)
  if (depth > MAX_IMPORT_DEPTH) throw parseFailed()
  const attachedEls = xmindXmlTopics(topic, 'attached')
  const attached = attachedEls.map((kid) => xmindXmlNode(kid, files, depth + 1, budget))
  const summaryEls = xmindXmlTopics(topic, 'summary')
  const summaryNodes = summaryEls.map((kid) => xmindXmlNode(kid, files, depth + 1, budget))
  const summaryById = new Map(summaryNodes.map((node) => [node.id, node]))
  const used = new Set<string>()
  const summaries: NativeRange[] = []
  for (const summary of childElements(topic, 'summaries').flatMap((group) =>
    childElements(group, 'summary')
  )) {
    const topicId = localAttr(summary, 'topic-id') ?? ''
    const range = parseRange(localAttr(summary, 'range') ?? '')
    const target = summaryById.get(topicId)
    if (!range || !target) continue
    used.add(topicId)
    summaries.push({
      text: target.text,
      start: range.start,
      end: clampRangeEnd(range.end, attached.length),
      children: target.children,
    })
  }
  for (const boundary of childElements(topic, 'boundaries').flatMap((group) =>
    childElements(group, 'boundary')
  )) {
    const range = parseRange(localAttr(boundary, 'range') ?? '')
    const title = xmindXmlTitle(boundary) || (localAttr(boundary, 'title') ?? '')
    if (!range || !title.trim()) continue
    const start = range.start
    const end = clampRangeEnd(range.end, attached.length)
    if (summaries.some((summary) => summary.start === start && summary.end === end)) continue
    summaries.push({ text: title, start, end })
  }
  const detached = xmindXmlTopics(topic, 'detached').map((kid) =>
    xmindXmlNode(kid, files, depth + 1, budget)
  )
  const callouts = xmindXmlTopics(topic, 'callout').map((kid) =>
    xmindXmlNode(kid, files, depth + 1, budget)
  )
  const position = childElements(topic, 'position')[0]
  return {
    id: localAttr(topic, 'id') ?? '',
    text: xmindXmlTitle(topic),
    href: xmindXmlHref(topic),
    imageUrl: xmindXmlImage(topic, files),
    icon: xmindXmlMarker(topic),
    x: position ? finiteNumber(localAttr(position, 'x')) : null,
    children: [
      ...attached,
      ...detached,
      ...callouts,
      ...summaryNodes.filter((node) => !used.has(node.id)),
    ],
    summaries,
  }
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

function xmindXmlLinks(sheet: Element): XmindLink[] {
  return childElements(sheet, 'relationships').flatMap((group) =>
    childElements(group, 'relationship').flatMap((rel) => {
      const fromId = localAttr(rel, 'end1') ?? ''
      const toId = localAttr(rel, 'end2') ?? ''
      if (!fromId || !toId) return []
      return [{ fromId, toId, label: xmindXmlTitle(rel) || (localAttr(rel, 'title') ?? '') }]
    })
  )
}

function decodeXmindXml(
  text: string,
  files: Record<string, Uint8Array>,
  fallbackTopic: string
): Record<string, unknown> {
  const doc = parseXml(text)
  const sheets = xmindXmlSheets(doc)
    .map((sheet) => ({ sheet, root: xmindXmlRoot(sheet) }))
    .filter((item): item is { sheet: Element; root: Element } => item.root !== null)
  if (sheets.length === 0) throw parseFailed()
  const budget: ParseBudget = { count: 0 }
  const first = sheets[0]
  const root = xmindXmlNode(first.root, files, 0, budget)
  const forced = structureForcedSide(localAttr(first.root, 'structure-class') ?? '')
  const sided = root.children.map((node) => ({
    node,
    side: sideFromX(forced, node.x ?? null),
  }))
  if (sheets.length === 1 && sided.length === 0 && /can not be opened normally/i.test(root.text)) {
    throw parseFailed()
  }
  const extras: NativePlaced[] = sheets.slice(1).flatMap((item) => {
    const node = xmindXmlNode(item.root, files, 1, budget)
    if (!node.text && !node.children.length) return []
    return [{ side: null, node }]
  })
  return assembleNativeMindMap({
    topic: root.text,
    topicId: root.id,
    topicHref: root.href,
    topicImageUrl: root.imageUrl,
    topicIcon: root.icon,
    placed: [...sided, ...extras],
    rootRanges: root.summaries,
    links: sheets.flatMap((item) => xmindXmlLinks(item.sheet)),
    fallbackTopic,
  })
}

export function decodeXmind(buffer: ArrayBuffer, fallbackTopic: string): Record<string, unknown> {
  const files = unzipEntries(buffer)
  const json = zipEntry(files, 'content.json')
  if (json) return decodeXmindJson(decodeXmlBytes(json), files, fallbackTopic)
  const xml = zipEntry(files, 'content.xml')
  if (xml) return decodeXmindXml(decodeXmlBytes(xml), files, fallbackTopic)
  throw parseFailed()
}
