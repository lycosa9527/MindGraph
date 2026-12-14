/**
 * Turn a parsed topic tree into a mind-map spec the canvas can load:
 * left/right branches, summary braces, link/image/icon adornments, and
 * relationship lines keyed by path.
 */
import type { MindMapNodeAdornment, MindMapSummaryChildSpec, MindMapSummarySpec } from '@/types'
import { sanitizeMindMapHref, sanitizeMindMapImageUrl } from '@/utils/mindMapAdornments'

import {
  type ImportBranch,
  type PlacedBranch,
  branchOf,
  cleanLabel,
  specFromPlaced,
} from './mindMapFileImportShared'

export interface NativeRange {
  text: string
  start: number
  end: number
  children?: NativeNode[]
}

export interface NativeNode {
  id: string
  text: string
  children: NativeNode[]
  href?: string
  imageUrl?: string
  icon?: string
  /** File X, used only to choose a left/right side for level-1 branches. */
  x?: number | null
  /** Inclusive indexes into `children` (attached topics occupy the front of the list). */
  summaries?: NativeRange[]
}

export interface NativeLink {
  fromId: string
  toId: string
  label: string
}

export interface NativePlaced {
  side: 'left' | 'right' | null
  node: NativeNode
}

interface AssembleInput {
  topic: string
  topicId?: string
  topicHref?: string
  topicImageUrl?: string
  topicIcon?: string
  placed: NativePlaced[]
  /** Inclusive indexes into `placed` (file order, before the left/right split). */
  rootRanges?: NativeRange[]
  links?: NativeLink[]
  fallbackTopic: string
}

function normalizeHref(raw: string): string {
  const trimmed = raw.trim()
  if (/^[a-z][a-z0-9+.-]*:/i.test(trimmed)) return trimmed
  if (trimmed.includes('.')) return `https://${trimmed.replace(/^\/+/, '')}`
  return trimmed
}

function adornmentOf(href?: string, imageUrl?: string, icon?: string): MindMapNodeAdornment | null {
  const next: MindMapNodeAdornment = {}
  const safeHref = href ? sanitizeMindMapHref(normalizeHref(href)) : null
  const safeImage = imageUrl ? sanitizeMindMapImageUrl(imageUrl) : null
  const safeIcon = icon?.trim() ?? ''
  if (safeHref) next.href = safeHref
  if (safeImage) next.imageUrl = safeImage
  if (safeIcon) next.icon = safeIcon
  return Object.keys(next).length > 0 ? next : null
}

function summaryChildren(nodes: NativeNode[] | undefined): MindMapSummaryChildSpec[] | undefined {
  if (!nodes || nodes.length === 0) return undefined
  return nodes.map((node) => {
    const children = summaryChildren(node.children)
    const text = cleanLabel(node.text)
    return children ? { text, children } : { text }
  })
}

function pathsAreBrace(paths: string[]): boolean {
  if (paths.length === 0) return false
  const slash = paths[0].lastIndexOf('/')
  if (slash < 0) return false
  const parent = paths[0].slice(0, slash)
  const indexes: number[] = []
  for (const path of paths) {
    const cut = path.lastIndexOf('/')
    if (cut < 0 || path.slice(0, cut) !== parent) return false
    const index = Number(path.slice(cut + 1))
    if (!Number.isInteger(index)) return false
    indexes.push(index)
  }
  const ordered = [...indexes].sort((left, right) => left - right)
  for (let index = 1; index < ordered.length; index += 1) {
    if (ordered[index] !== ordered[0] + index) return false
  }
  return true
}

function pushRange(
  summaries: MindMapSummarySpec[],
  seq: { n: number },
  pathsForIndex: (index: number) => string | null,
  childCount: number,
  range: NativeRange
): void {
  if (range.start > range.end) return
  const covered: string[] = []
  for (let index = range.start; index <= range.end; index += 1) {
    if (index < 0 || index >= childCount) continue
    const path = pathsForIndex(index)
    if (path) covered.push(path)
  }
  if (!pathsAreBrace(covered)) return
  seq.n += 1
  const children = summaryChildren(range.children)
  const spec: MindMapSummarySpec = {
    id: `import-summary-${seq.n}`,
    text: cleanLabel(range.text),
    coveredPaths: covered,
  }
  if (children) spec.children = children
  summaries.push(spec)
}

function walkNode(
  node: NativeNode,
  path: string,
  idToPath: Map<string, string>,
  adornments: Record<string, MindMapNodeAdornment>,
  summaries: MindMapSummarySpec[],
  seq: { n: number }
): ImportBranch {
  if (node.id) idToPath.set(node.id, path)
  const adornment = adornmentOf(node.href, node.imageUrl, node.icon)
  if (adornment) adornments[path] = adornment
  const children = node.children.map((child, index) =>
    walkNode(child, `${path}/${index}`, idToPath, adornments, summaries, seq)
  )
  for (const range of node.summaries ?? []) {
    pushRange(summaries, seq, (index) => `${path}/${index}`, node.children.length, range)
  }
  return branchOf(node.text, children)
}

/**
 * A file with no recorded sides is split like `distributeBranchesClockwise`:
 * the first half stays on the right, and the second half is reversed onto the left.
 * Path keys have to use that order or links and braces miss their topics.
 */
function clockwisePaths(count: number): string[] {
  const mid = Math.ceil(count / 2)
  const paths = Array.from({ length: count }, (_, index) => `r/${index}`)
  const leftCount = count - mid
  for (let index = 0; index < leftCount; index += 1) {
    const layoutIndex = leftCount - 1 - index
    paths[mid + index] = `l/${mid + layoutIndex}`
  }
  return paths
}

function l1Paths(placed: NativePlaced[]): string[] {
  if (!placed.some((item) => item.side !== null)) return clockwisePaths(placed.length)
  let rightCount = 0
  for (const item of placed) if (item.side !== 'left') rightCount += 1
  let rightIndex = 0
  let leftIndex = 0
  return placed.map((item) => {
    if (item.side === 'left') {
      const path = `l/${rightCount + leftIndex}`
      leftIndex += 1
      return path
    }
    const path = `r/${rightIndex}`
    rightIndex += 1
    return path
  })
}

/** Build the canvas spec. Relationship ends are path keys resolved after layout. */
export function assembleNativeMindMap(input: AssembleInput): Record<string, unknown> {
  const idToPath = new Map<string, string>()
  const adornments: Record<string, MindMapNodeAdornment> = {}
  const summaries: MindMapSummarySpec[] = []
  const seq = { n: 0 }
  if (input.topicId) idToPath.set(input.topicId, 'topic')
  const topicAdornment = adornmentOf(input.topicHref, input.topicImageUrl, input.topicIcon)
  if (topicAdornment) adornments.topic = topicAdornment

  const paths = l1Paths(input.placed)
  const placed: PlacedBranch[] = input.placed.map((item, index) => ({
    side: item.side,
    branch: walkNode(item.node, paths[index], idToPath, adornments, summaries, seq),
  }))
  for (const range of input.rootRanges ?? []) {
    pushRange(summaries, seq, (index) => paths[index] ?? null, input.placed.length, range)
  }

  const associations: { sourcePath: string; targetPath: string; label?: string }[] = []
  const seen = new Set<string>()
  for (const link of input.links ?? []) {
    const sourcePath = idToPath.get(link.fromId)
    const targetPath = idToPath.get(link.toId)
    if (!sourcePath || !targetPath || sourcePath === targetPath) continue
    const key = `${sourcePath}\0${targetPath}`
    if (seen.has(key)) continue
    seen.add(key)
    const label = cleanLabel(link.label)
    associations.push(label ? { sourcePath, targetPath, label } : { sourcePath, targetPath })
  }

  const spec = specFromPlaced(input.topic, placed, input.fallbackTopic)
  if (Object.keys(adornments).length > 0) spec._mindmap_adornments = adornments
  if (summaries.length > 0) spec._mindmap_summaries = summaries
  if (associations.length > 0) spec._mindmap_import_associations = associations
  return spec
}
