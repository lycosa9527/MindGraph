/**
 * Parse local files chosen from My library into a diagram spec.
 * Mind diagrams come from Markdown, XMind, MindManager, or CmapTools.
 * Every saved import is laid out and round-tripped through `.mg`.
 */
import { VALID_DIAGRAM_TYPES } from '@/composables/canvasPage/diagramTypeMaps'
import { specHasSecondaryText } from '@/diagramBilingual/mirror'
import { loadSpecForDiagramType } from '@/stores/specLoader'
import type { DiagramType } from '@/types'
import { CMAP_PARSE_FAILED, decodeCmapToConceptMapSpec } from '@/utils/cmapImport'
import {
  MG_FILE_NOT_ENCRYPTED,
  decodeMgFileToJsonText,
  encodeMgFileContents,
} from '@/utils/mgInterchange'
import {
  MINDMAP_FILE_PARSE_FAILED,
  decodeMindMapInterchangeToSpec,
  isMindMapInterchangeExtension,
} from '@/utils/mindMapFileImport'
import {
  type ImportBranch,
  type PlacedBranch,
  branchOf,
  cleanLabel,
  specFromPlaced,
} from '@/utils/mindMapFileImportShared'

export type LibraryImportKind = 'mg' | 'mindmap' | 'sketch'

export const LIBRARY_IMPORT_MAX_BYTES = 20 * 1024 * 1024

const DOCUMENT_NODE_LIMIT = 200
const DOCUMENT_LABEL_LIMIT = 80

const KIND_EXTENSIONS: Record<LibraryImportKind, readonly string[]> = {
  mg: ['mg'],
  mindmap: ['md', 'markdown', 'xmind', 'mmap', 'xmmap', 'cmap'],
  sketch: ['jpg', 'jpeg', 'png', 'webp'],
}

const SKETCH_ACCEPT = 'image/jpeg,image/png,image/webp,.jpg,.jpeg,.png,.webp'

export class LibraryImportError extends Error {
  readonly messageKey: string

  constructor(messageKey: string) {
    super(messageKey)
    this.messageKey = messageKey
  }
}

export function libraryImportAccept(kind: LibraryImportKind): string {
  if (kind === 'sketch') return SKETCH_ACCEPT
  return KIND_EXTENSIONS[kind].map((ext) => `.${ext}`).join(',')
}

export function libraryImportExtension(fileName: string): string {
  const base = fileName.replace(/^.*[/\\]/, '')
  const dot = base.lastIndexOf('.')
  if (dot < 0 || dot === base.length - 1) return ''
  return base.slice(dot + 1).toLowerCase()
}

function fileStem(fileName: string): string {
  const base = fileName.replace(/^.*[/\\]/, '')
  const dot = base.lastIndexOf('.')
  const stem = dot > 0 ? base.slice(0, dot) : base
  return cleanLabel(stem)
}

function clipDocumentLabel(raw: string): string {
  const label = cleanLabel(raw)
  if (label.length <= DOCUMENT_LABEL_LIMIT) return label
  return `${label.slice(0, DOCUMENT_LABEL_LIMIT)}…`
}

function isImportedMindMapTree(spec: Record<string, unknown>): boolean {
  if (typeof spec.topic !== 'string' || spec.topic.trim().length === 0) return false
  const buckets = [spec.children, spec.leftBranches, spec.rightBranches]
  if (!buckets.some((bucket) => Array.isArray(bucket))) return false
  return buckets.every((bucket) => bucket === undefined || Array.isArray(bucket))
}

function isValidMindGraphExport(obj: unknown): obj is Record<string, unknown> {
  if (!obj || typeof obj !== 'object') return false
  const spec = obj as Record<string, unknown>
  const type = spec.type as DiagramType | undefined
  if (!type || !VALID_DIAGRAM_TYPES.includes(type)) return false
  if (!Array.isArray(spec.nodes) || !Array.isArray(spec.connections)) return false
  if (spec.nodes.length === 0) return false
  return true
}

export function isValidImportedDiagramSpec(obj: unknown): obj is Record<string, unknown> {
  if (!obj || typeof obj !== 'object') return false
  const spec = obj as Record<string, unknown>
  const type = spec.type as DiagramType | undefined
  if (!type || !VALID_DIAGRAM_TYPES.includes(type)) return false
  if (type === 'concept_map') {
    const units = spec.concept_units
    const unitsOk =
      Array.isArray(units) &&
      units.length > 0 &&
      units.every(
        (unit: unknown) =>
          unit !== null &&
          typeof unit === 'object' &&
          typeof (unit as { id?: unknown }).id === 'string' &&
          typeof (unit as { label?: unknown }).label === 'string'
      )
    const relationshipsOk = Array.isArray(spec.relationships)
    const topicOk = typeof spec.topic === 'string' && spec.topic.length > 0
    if (unitsOk && relationshipsOk && topicOk) return true
    const conceptsOkLegacy = Array.isArray(spec.concepts) && spec.concepts.length > 0
    return conceptsOkLegacy && relationshipsOk && topicOk
  }
  if ((type === 'mind_map' || type === 'mindmap') && isImportedMindMapTree(spec)) {
    return true
  }
  return isValidMindGraphExport(obj)
}

interface OutlineNode {
  text: string
  children: OutlineNode[]
}

interface OutlineItem {
  level: number
  text: string
}

function takeOutlineNode(count: { value: number }): void {
  count.value += 1
  if (count.value > DOCUMENT_NODE_LIMIT) {
    throw new LibraryImportError('sidebar.libraryImport.tooManyNodes')
  }
}

function attachOutline(items: OutlineItem[], fallbackTopic: string): Record<string, unknown> {
  const count = { value: 0 }
  const roots: OutlineNode[] = []
  const stack: { level: number; node: OutlineNode }[] = []
  let topic = ''

  for (const item of items) {
    const text = clipDocumentLabel(item.text)
    if (!text) continue
    takeOutlineNode(count)
    if (!topic && item.level <= 1) {
      topic = text
      continue
    }
    const node: OutlineNode = { text, children: [] }
    while (stack.length > 0 && stack[stack.length - 1].level >= item.level) {
      stack.pop()
    }
    const parent = stack[stack.length - 1]
    if (parent) parent.node.children.push(node)
    else roots.push(node)
    stack.push({ level: item.level, node })
  }

  if (!topic) {
    topic = clipDocumentLabel(fallbackTopic) || 'Mind map'
  }
  if (roots.length === 0 && topic === clipDocumentLabel(fallbackTopic)) {
    throw new LibraryImportError('sidebar.libraryImport.emptyDocument')
  }

  const placed: PlacedBranch[] = roots.map((node) => ({
    side: null,
    branch: outlineToBranch(node),
  }))
  return specFromPlaced(topic, placed, fallbackTopic)
}

function outlineToBranch(node: OutlineNode): ImportBranch {
  return branchOf(
    node.text,
    node.children.map((child) => outlineToBranch(child))
  )
}

function markdownItems(text: string): OutlineItem[] {
  const items: OutlineItem[] = []
  let headingLevel = 0
  for (const rawLine of text.replace(/^\uFEFF/, '').split(/\r?\n/)) {
    const line = rawLine.replace(/\t/g, '  ')
    if (!line.trim()) continue
    const heading = /^(#{1,6})\s+(.+)$/.exec(line.trim())
    if (heading) {
      headingLevel = heading[1].length
      items.push({ level: headingLevel, text: heading[2] })
      continue
    }
    const list = /^(\s*)(?:[-*+]|\d+[.)])\s+(.+)$/.exec(line)
    if (list) {
      const indent = Math.floor(list[1].length / 2)
      items.push({ level: headingLevel + indent + 1, text: list[2] })
      continue
    }
    items.push({ level: Math.max(headingLevel, 1) + 1, text: line.trim() })
  }
  return items
}

function plainItems(text: string): OutlineItem[] {
  const items: OutlineItem[] = []
  for (const rawLine of text.replace(/^\uFEFF/, '').split(/\r?\n/)) {
    const line = rawLine.replace(/\t/g, '  ')
    if (!line.trim()) continue
    const indent = Math.floor((/^\s*/.exec(line)?.[0].length ?? 0) / 2)
    items.push({ level: indent + 1, text: line.trim() })
  }
  return items
}

export function mindMapSpecFromDocumentText(
  text: string,
  fallbackTopic: string
): Record<string, unknown> {
  const trimmed = text.trim()
  if (!trimmed) {
    throw new LibraryImportError('sidebar.libraryImport.emptyDocument')
  }
  const looksMarkdown = /^(#{1,6}\s+|(\s*)([-*+]|\d+[.)])\s+)/m.test(trimmed)
  const items = looksMarkdown ? markdownItems(trimmed) : plainItems(trimmed)
  if (items.length === 0) {
    throw new LibraryImportError('sidebar.libraryImport.emptyDocument')
  }
  return attachOutline(items, fallbackTopic)
}

function diagramTypeOf(spec: Record<string, unknown>): DiagramType {
  const raw = typeof spec.type === 'string' ? spec.type : 'mind_map'
  if (raw === 'mind_map' || raw === 'mindmap') return 'mindmap'
  if (VALID_DIAGRAM_TYPES.includes(raw as DiagramType)) return raw as DiagramType
  throw new LibraryImportError('sidebar.libraryImport.invalidFile')
}

function bytesToArrayBuffer(bytes: Uint8Array): ArrayBuffer {
  return bytes.buffer.slice(bytes.byteOffset, bytes.byteOffset + bytes.byteLength) as ArrayBuffer
}

/** Lay the imported spec out, then encode and decode it as a `.mg` diagram. */
export async function convertLibraryImportSpecToMg(
  spec: Record<string, unknown>
): Promise<Record<string, unknown>> {
  const diagramType = diagramTypeOf(spec)
  const loaded = loadSpecForDiagramType(spec, diagramType, { mindMapCanvasMode: 'legacy' })
  if (loaded.nodes.length === 0) {
    throw new LibraryImportError('sidebar.libraryImport.invalidFile')
  }
  const materialized: Record<string, unknown> = {
    ...spec,
    type: diagramType === 'mindmap' ? 'mind_map' : diagramType,
    nodes: loaded.nodes,
    connections: loaded.connections,
    ...(loaded.metadata ?? {}),
  }
  const version = specHasSecondaryText(materialized) ? '2.0' : '1.1'
  const encoded = await encodeMgFileContents(JSON.stringify(materialized), version)
  const text = await decodeMgFileToJsonText(bytesToArrayBuffer(encoded))
  const parsed = JSON.parse(text) as unknown
  if (!isValidMindGraphExport(parsed) && !isValidImportedDiagramSpec(parsed)) {
    throw new LibraryImportError('sidebar.libraryImport.failed')
  }
  return parsed as Record<string, unknown>
}

async function parseMindMapFile(file: File, extension: string): Promise<Record<string, unknown>> {
  if (extension === 'md' || extension === 'markdown') {
    return mindMapSpecFromDocumentText(await file.text(), fileStem(file.name))
  }
  if (extension === 'cmap') {
    const spec = decodeCmapToConceptMapSpec(await file.arrayBuffer())
    if (!isValidImportedDiagramSpec(spec)) {
      throw new LibraryImportError('sidebar.libraryImport.invalidFile')
    }
    return spec
  }
  if (!isMindMapInterchangeExtension(extension)) {
    throw new LibraryImportError('sidebar.libraryImport.invalidFile')
  }
  const spec = decodeMindMapInterchangeToSpec(extension, await file.arrayBuffer(), file.name)
  if (!isValidImportedDiagramSpec(spec)) {
    throw new LibraryImportError('sidebar.libraryImport.invalidFile')
  }
  return spec
}

async function parseMgFile(file: File): Promise<Record<string, unknown>> {
  const text = await decodeMgFileToJsonText(await file.arrayBuffer())
  const parsed = JSON.parse(text) as unknown
  if (!isValidImportedDiagramSpec(parsed)) {
    throw new LibraryImportError('sidebar.libraryImport.invalidFile')
  }
  return parsed
}

export function libraryImportTitle(spec: Record<string, unknown>, fileName: string): string {
  if (typeof spec.topic === 'string' && spec.topic.trim()) return spec.topic.trim()
  if (typeof spec.title === 'string' && spec.title.trim()) return spec.title.trim()
  return fileStem(fileName)
}

export async function parseLibraryImportFile(
  file: File,
  kind: LibraryImportKind
): Promise<Record<string, unknown>> {
  if (kind === 'sketch') {
    throw new LibraryImportError('sidebar.libraryImport.invalidFile')
  }
  if (file.size > LIBRARY_IMPORT_MAX_BYTES) {
    throw new LibraryImportError('sidebar.libraryImport.tooLarge')
  }
  const extension = libraryImportExtension(file.name)
  if (!KIND_EXTENSIONS[kind].includes(extension)) {
    throw new LibraryImportError('sidebar.libraryImport.invalidFile')
  }

  try {
    if (kind === 'mg') return await parseMgFile(file)
    return await parseMindMapFile(file, extension)
  } catch (error) {
    if (error instanceof LibraryImportError) throw error
    if (error instanceof Error) {
      if (
        error.message === MG_FILE_NOT_ENCRYPTED ||
        error.message === MINDMAP_FILE_PARSE_FAILED ||
        error.message === CMAP_PARSE_FAILED
      ) {
        throw new LibraryImportError('sidebar.libraryImport.invalidFile')
      }
    }
    throw new LibraryImportError('sidebar.libraryImport.failed')
  }
}
