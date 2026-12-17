/**
 * Shared zip / XML helpers for mind-map file import.
 */
import { unzipSync } from 'fflate'

import { MINDMAP_NODE_IMAGE_MAX_DATA_URL_CHARS } from '@/utils/mindMapAdornments'

/** Thrown when bytes are not a recognizable mind-map interchange file. */
export const MINDMAP_FILE_PARSE_FAILED = 'MINDMAP_FILE_PARSE_FAILED'

const MAX_IMPORT_NODES = 4000
export const MAX_IMPORT_DEPTH = 64

export interface ImportBranch {
  text: string
  children?: ImportBranch[]
}

export interface PlacedBranch {
  side: 'left' | 'right' | null
  branch: ImportBranch
}

export interface ParseBudget {
  count: number
}

export function parseFailed(): Error {
  return new Error(MINDMAP_FILE_PARSE_FAILED)
}

export function takeNode(budget: ParseBudget): void {
  budget.count += 1
  if (budget.count > MAX_IMPORT_NODES) throw parseFailed()
}

export function cleanLabel(raw: string): string {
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

export function branchOf(text: string, children: ImportBranch[]): ImportBranch {
  const label = cleanLabel(text)
  if (children.length === 0) return { text: label }
  return { text: label, children }
}

export function specFromPlaced(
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

export function decodeXmlBytes(bytes: Uint8Array): string {
  if (bytes.length >= 2 && bytes[0] === 0xff && bytes[1] === 0xfe) {
    return new TextDecoder('utf-16le').decode(bytes)
  }
  if (bytes.length >= 2 && bytes[0] === 0xfe && bytes[1] === 0xff) {
    return new TextDecoder('utf-16be').decode(bytes)
  }
  const text = new TextDecoder('utf-8').decode(bytes)
  return text.charCodeAt(0) === 0xfeff ? text.slice(1) : text
}

export function parseXml(text: string): Document {
  const doc = new DOMParser().parseFromString(text, 'text/xml')
  const root = doc.documentElement
  if (!root || root.localName === 'parsererror') throw parseFailed()
  return doc
}

export function localAttr(el: Element, name: string): string | null {
  const wanted = name.toLowerCase()
  for (const attr of el.attributes) {
    if (attr.localName.toLowerCase() === wanted) return attr.value
  }
  return null
}

export function childElements(el: Element, name: string): Element[] {
  const out: Element[] = []
  for (const child of el.children) {
    if (child.localName === name) out.push(child)
  }
  return out
}

export function elementsByLocalName(root: ParentNode, name: string): Element[] {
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

export function finiteNumber(value: unknown): number | null {
  if (typeof value === 'number' && Number.isFinite(value)) return value
  if (typeof value !== 'string' || value.trim() === '') return null
  const parsed = Number(value)
  return Number.isFinite(parsed) ? parsed : null
}

function zipNameKept(name: string, originalSize: number): boolean {
  if (name.includes('..')) return false
  if (originalSize > 2_000_000) return false
  if (
    name.endsWith('content.json') ||
    name.endsWith('content.xml') ||
    name.endsWith('page.xml') ||
    name.endsWith('document.xml') ||
    name.endsWith('data.xml')
  ) {
    return true
  }
  if (/\.(png|jpe?g|gif|webp)$/.test(name)) return true
  const dirs = ['bin/', 'data/', 'resources/', 'attachments/']
  return dirs.some((dir) => name.startsWith(dir) || name.includes(`/${dir}`))
}

export function unzipEntries(buffer: ArrayBuffer): Record<string, Uint8Array> {
  try {
    return unzipSync(new Uint8Array(buffer), {
      filter(file) {
        const name = file.name.replace(/\\/g, '/').toLowerCase()
        return zipNameKept(name, file.originalSize)
      },
    })
  } catch {
    throw parseFailed()
  }
}

export function zipEntry(files: Record<string, Uint8Array>, suffix: string): Uint8Array | null {
  const target = suffix.replace(/\\/g, '/').toLowerCase()
  const exact = Object.keys(files).find((key) => key.replace(/\\/g, '/').toLowerCase() === target)
  if (exact) return files[exact]
  const name = Object.keys(files).find((key) =>
    key.replace(/\\/g, '/').toLowerCase().endsWith(target)
  )
  return name ? files[name] : null
}

function imageMime(bytes: Uint8Array): string | null {
  if (bytes[0] === 0x89 && bytes[1] === 0x50 && bytes[2] === 0x4e && bytes[3] === 0x47) {
    return 'image/png'
  }
  if (bytes[0] === 0xff && bytes[1] === 0xd8 && bytes[2] === 0xff) return 'image/jpeg'
  if (bytes[0] === 0x47 && bytes[1] === 0x49 && bytes[2] === 0x46) return 'image/gif'
  if (
    bytes[0] === 0x52 &&
    bytes[1] === 0x49 &&
    bytes[2] === 0x46 &&
    bytes[3] === 0x46 &&
    bytes[8] === 0x57 &&
    bytes[9] === 0x45 &&
    bytes[10] === 0x42 &&
    bytes[11] === 0x50
  ) {
    return 'image/webp'
  }
  return null
}

function toBase64(bytes: Uint8Array): string {
  let binary = ''
  const chunk = 0x8000
  for (let index = 0; index < bytes.length; index += chunk) {
    binary += String.fromCharCode(...bytes.subarray(index, index + chunk))
  }
  return btoa(binary)
}

/** Raster bytes become a canvas image URL. Vector and oversized blobs are skipped. */
export function bytesToImageDataUrl(bytes: Uint8Array | null | undefined): string | null {
  if (!bytes || bytes.length < 12) return null
  const mime = imageMime(bytes)
  if (!mime) return null
  const url = `data:${mime};base64,${toBase64(bytes)}`
  if (url.length > MINDMAP_NODE_IMAGE_MAX_DATA_URL_CHARS) return null
  return url
}
