/**
 * MindManager `.mmap` (zip of Document.xml) and uncompressed `.xmmap`.
 * Reads the topic tree, level-1 side (Offset CX), the first web link, a raster
 * image, and relationship lines. Notes, tasks, and subtree boundaries have no
 * canvas equivalent and are left behind.
 */
import type { NativeLink, NativeNode } from './mindMapFileImportNative'
import { assembleNativeMindMap } from './mindMapFileImportNative'
import {
  MAX_IMPORT_DEPTH,
  type ParseBudget,
  bytesToImageDataUrl,
  childElements,
  decodeXmlBytes,
  finiteNumber,
  localAttr,
  parseFailed,
  parseXml,
  takeNode,
  unzipEntries,
  zipEntry,
} from './mindMapFileImportShared'

/**
 * Stock IconType names from MindManager's urn:mindjet:* set
 * (dannbleeker/mindmap-studio). Unknown names are skipped so a raw
 * identifier is not pasted onto the topic.
 */
const MMAP_ICON: Record<string, string> = {
  priority1: '1️⃣',
  priority2: '2️⃣',
  priority3: '3️⃣',
  priority4: '4️⃣',
  priority5: '5️⃣',
  priority6: '6️⃣',
  priority7: '7️⃣',
  priority8: '8️⃣',
  priority9: '9️⃣',
  thumbsup: '👍',
  thumbsdown: '👎',
  flag: '🚩',
  flagred: '🚩',
  flaggreen: '🚩',
  flagblue: '🚩',
  flagorange: '🚩',
  flagpurple: '🚩',
  smileyhappy: '🙂',
  smileyneutral: '😐',
  smileysad: '🙁',
  check: '✅',
  tick: '✅',
  taskcomplete: '✅',
  yes: '✅',
  cross: '❌',
  no: '❌',
  cancel: '❌',
  star: '⭐',
  important: '❗',
  exclamation: '❗',
  question: '❓',
  help: '❓',
  idea: '💡',
  arrowup: '⬆️',
  arrowdown: '⬇️',
  arrowleft: '⬅️',
  arrowright: '➡️',
}

function ownNamed(topic: Element, name: string): Element[] {
  const out: Element[] = []
  const visit = (el: Element): void => {
    for (const child of el.children) {
      if (
        child.localName === 'SubTopics' ||
        child.localName === 'FloatingTopics' ||
        child.localName === 'NotesGroup'
      ) {
        continue
      }
      if (child.localName === name) out.push(child)
      else visit(child)
    }
  }
  visit(topic)
  return out
}

function topicText(topic: Element): string {
  const text = childElements(topic, 'Text')[0]
  if (!text) return ''
  return localAttr(text, 'PlainText') ?? text.textContent ?? ''
}

function topicHref(topic: Element): string | undefined {
  for (const link of ownNamed(topic, 'Hyperlink')) {
    const url = localAttr(link, 'Url') ?? ''
    if (!url || /^mmarch:|^mmap:/i.test(url)) continue
    return url
  }
  return undefined
}

function topicIcon(topic: Element): string | undefined {
  for (const icon of ownNamed(topic, 'Icon')) {
    const type = (localAttr(icon, 'IconType') ?? '').replace(/^urn:mindjet:/i, '').toLowerCase()
    const glyph = MMAP_ICON[type]
    if (glyph) return glyph
  }
  return undefined
}

function topicImage(topic: Element, files: Record<string, Uint8Array>): string | undefined {
  for (const image of ownNamed(topic, 'OneImage')) {
    for (const uri of image.getElementsByTagName('*')) {
      if (uri.localName !== 'Uri') continue
      const path = (uri.textContent ?? '').replace(/^mmarch:\/\//i, '').replace(/^\/+/, '')
      if (!path) continue
      const url = bytesToImageDataUrl(zipEntry(files, path))
      if (url) return url
    }
  }
  return undefined
}

function topicNodes(topic: Element, name: string): Element[] {
  return childElements(topic, name).flatMap((group) => childElements(group, 'Topic'))
}

function readTopic(
  topic: Element,
  files: Record<string, Uint8Array>,
  depth: number,
  budget: ParseBudget
): NativeNode {
  takeNode(budget)
  if (depth > MAX_IMPORT_DEPTH) throw parseFailed()
  const children = [...topicNodes(topic, 'SubTopics'), ...topicNodes(topic, 'FloatingTopics')].map(
    (child) => readTopic(child, files, depth + 1, budget)
  )
  const cx =
    depth === 1
      ? ownNamed(topic, 'Offset').map((offset) => finiteNumber(localAttr(offset, 'CX')))
      : []
  const x = cx.find((value) => value != null) ?? null
  return {
    id: localAttr(topic, 'OId') ?? '',
    text: topicText(topic),
    href: topicHref(topic),
    icon: topicIcon(topic),
    imageUrl: topicImage(topic, files),
    x,
    children,
  }
}

function relationshipLinks(map: Element): NativeLink[] {
  const links: NativeLink[] = []
  for (const group of childElements(map, 'Relationships')) {
    for (const rel of childElements(group, 'Relationship')) {
      const ends = childElements(rel, 'ConnectionGroup').flatMap((connectionGroup) => {
        const connection = childElements(connectionGroup, 'Connection')[0]
        const ref = connection ? childElements(connection, 'ObjectReference')[0] : undefined
        const id = ref ? (localAttr(ref, 'OIdRef') ?? '') : ''
        return id ? [id] : []
      })
      if (ends.length < 2) continue
      links.push({ fromId: ends[0], toId: ends[1], label: topicText(rel) })
    }
  }
  return links
}

function sideFromOffset(x: number | null | undefined): 'left' | 'right' | null {
  if (x == null || x === 0) return null
  return x < 0 ? 'left' : 'right'
}

function decodeMmapXml(
  text: string,
  files: Record<string, Uint8Array>,
  fallbackTopic: string
): Record<string, unknown> {
  const doc = parseXml(text)
  const map = doc.documentElement
  if (!map || map.localName !== 'Map') throw parseFailed()
  const one = childElements(map, 'OneTopic')[0]
  const topics = one ? childElements(one, 'Topic') : childElements(map, 'Topic')
  if (topics.length === 0) throw parseFailed()
  const budget: ParseBudget = { count: 0 }
  const root = readTopic(topics[0], files, 0, budget)
  const extraRoots = topics.slice(1).map((topic) => readTopic(topic, files, 1, budget))
  const floating = childElements(map, 'FloatingTopics').flatMap((group) =>
    childElements(group, 'Topic').map((topic) => readTopic(topic, files, 1, budget))
  )
  const placed = [...root.children, ...extraRoots, ...floating].map((node) => ({
    node,
    side: sideFromOffset(node.x),
  }))
  return assembleNativeMindMap({
    topic: root.text,
    topicId: root.id,
    topicHref: root.href,
    topicIcon: root.icon,
    topicImageUrl: root.imageUrl,
    placed,
    links: relationshipLinks(map),
    fallbackTopic,
  })
}

export function decodeMmap(buffer: ArrayBuffer, fallbackTopic: string): Record<string, unknown> {
  const bytes = new Uint8Array(buffer)
  if (bytes.length >= 2 && bytes[0] === 0x50 && bytes[1] === 0x4b) {
    const files = unzipEntries(buffer)
    const xml = zipEntry(files, 'document.xml')
    if (!xml) throw parseFailed()
    return decodeMmapXml(decodeXmlBytes(xml), files, fallbackTopic)
  }
  return decodeMmapXml(decodeXmlBytes(bytes), {}, fallbackTopic)
}
