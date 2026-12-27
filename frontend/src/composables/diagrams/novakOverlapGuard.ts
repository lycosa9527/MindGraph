/**
 * Real-DOM post-measure zero-overlap & phrase-anchoring guard for Novak bipartite concept maps.
 *
 * Backend Sugiyama coordinates already avoid overlaps using estimated text widths,
 * but real browser fonts, bold glyphs, and KaTeX formulas can measure wider than
 * estimated. Running this lightweight pass once after Vue Flow measures actual
 * DOM dimensions guarantees 0 overlapping nodes while keeping linking phrases
 * anchored near their connected concept nodes.
 */
import type { NodeDimensionsMap } from '@/composables/diagrams/conceptMapHandles'
import type { Connection, DiagramNode } from '@/types'

export interface NodePositionPatch {
  id: string
  x: number
  y: number
}

interface MeasuredBox {
  id: string
  type: DiagramNode['type']
  isFocus: boolean
  isRoot: boolean
  isCrossLink: boolean
  branchGroup: string | null
  level: number | null
  x: number
  y: number
  width: number
  height: number
  origX: number
  origY: number
}

const ROW_CLUSTER_TOLERANCE_PX = 24
const SAME_BASELINE_SNAP_TOLERANCE_PX = 12
const CONCEPT_MIN_H_GAP_PX = 30
const PHRASE_MIN_H_GAP_PX = 22
const PAIRWISE_CLEARANCE_PX = 14
const FOCUS_TO_ROOT_MIN_GAP_PX = 30

function rayBoxBorderPoint(
  box: Pick<MeasuredBox, 'x' | 'y' | 'width' | 'height'>,
  targetX: number,
  targetY: number
): { x: number; y: number } {
  const cx = box.x + box.width / 2
  const cy = box.y + box.height / 2
  const dx = targetX - cx
  const dy = targetY - cy
  const hw = Math.max(1, box.width / 2)
  const hh = Math.max(1, box.height / 2)
  const denom = Math.max(Math.abs(dx) / hw, Math.abs(dy) / hh)
  if (denom <= 1e-6) return { x: cx, y: cy }
  const t = Math.min(1, 1 / denom)
  return { x: cx + dx * t, y: cy + dy * t }
}

function visibleSegmentBalancePenalty(
  cand: Pick<MeasuredBox, 'x' | 'y' | 'width' | 'height'>,
  a: MeasuredBox,
  b: MeasuredBox
): number {
  const pCx = cand.x + cand.width / 2
  const pCy = cand.y + cand.height / 2
  const aExit = rayBoxBorderPoint(a, pCx, pCy)
  const pInA = rayBoxBorderPoint(cand, aExit.x, aExit.y)
  const bExit = rayBoxBorderPoint(b, pCx, pCy)
  const pInB = rayBoxBorderPoint(cand, bExit.x, bExit.y)
  const seg1 = Math.hypot(pInA.x - aExit.x, pInA.y - aExit.y)
  const seg2 = Math.hypot(bExit.x - pInB.x, bExit.y - pInB.y)
  const shortSeg = Math.min(seg1, seg2)
  const longSeg = Math.max(seg1, seg2)
  let penalty = 0
  if (shortSeg < 20) penalty += (20 - shortSeg) * 18
  const ratio = longSeg / Math.max(8, shortSeg)
  if (ratio > 1.85) penalty += (ratio - 1.85) * 45
  return penalty
}

function segmentIntersectsBox(
  x1: number,
  y1: number,
  x2: number,
  y2: number,
  box: MeasuredBox,
  shrink = 2
): boolean {
  const left = box.x + shrink
  const top = box.y + shrink
  const right = box.x + box.width - shrink
  const bottom = box.y + box.height - shrink
  if (left >= right || top >= bottom) return false

  const dx = x2 - x1
  const dy = y2 - y1
  let t0 = 0
  let t1 = 1
  const checks: Array<[number, number]> = [
    [-dx, x1 - left],
    [dx, right - x1],
    [-dy, y1 - top],
    [dy, bottom - y1],
  ]
  for (const [pVal, qVal] of checks) {
    if (Math.abs(pVal) < 1e-9) {
      if (qVal < 0) return false
    } else {
      const r = qVal / pVal
      if (pVal < 0) {
        if (r > t1) return false
        if (r > t0) t0 = r
      } else {
        if (r < t0) return false
        if (r < t1) t1 = r
      }
    }
  }
  return t0 <= t1
}

function countPhraseRayPiercings(
  candCx: number,
  candCy: number,
  a: MeasuredBox,
  b: MeasuredBox,
  conceptBoxes: readonly MeasuredBox[]
): number {
  const aCx = a.x + a.width / 2
  const aCy = a.y + a.height / 2
  const bCx = b.x + b.width / 2
  const bCy = b.y + b.height / 2
  let count = 0
  for (const obs of conceptBoxes) {
    if (obs.id === a.id || obs.id === b.id || obs.isFocus) continue
    if (segmentIntersectsBox(aCx, aCy, candCx, candCy, obs, 2)) count += 1
    if (segmentIntersectsBox(candCx, candCy, bCx, bCy, obs, 2)) count += 1
  }
  return count
}

function segmentsProperlyIntersect(
  x1: number,
  y1: number,
  x2: number,
  y2: number,
  x3: number,
  y3: number,
  x4: number,
  y4: number
): boolean {
  const cross = (ox: number, oy: number, ax: number, ay: number, bx: number, by: number): number =>
    (ax - ox) * (by - oy) - (ay - oy) * (bx - ox)
  const d1 = cross(x3, y3, x4, y4, x1, y1)
  const d2 = cross(x3, y3, x4, y4, x2, y2)
  const d3 = cross(x1, y1, x2, y2, x3, y3)
  const d4 = cross(x1, y1, x2, y2, x4, y4)
  return (
    ((d1 > 1e-6 && d2 < -1e-6) || (d1 < -1e-6 && d2 > 1e-6)) &&
    ((d3 > 1e-6 && d4 < -1e-6) || (d3 < -1e-6 && d4 > 1e-6))
  )
}

function countArchBoxPiercings(
  pCx: number,
  pCy: number,
  a: MeasuredBox,
  b: MeasuredBox,
  conceptBoxes: readonly MeasuredBox[]
): number {
  const aCx = a.x + a.width / 2
  const aCy = a.y + a.height / 2
  const bCx = b.x + b.width / 2
  const bCy = b.y + b.height / 2
  const vx = bCx - aCx
  const vy = bCy - aCy
  const lenSq = vx * vx + vy * vy
  if (lenSq < 1) return 0
  const projT = ((pCx - aCx) * vx + (pCy - aCy) * vy) / lenSq
  const u = Math.max(0.25, Math.min(0.75, projT))
  const denom = 2 * u * (1 - u)
  const ctrlX = (pCx - (1 - u) * (1 - u) * aCx - u * u * bCx) / denom
  const ctrlY = (pCy - (1 - u) * (1 - u) * aCy - u * u * bCy) / denom

  // Sample the quadratic arch Q(t) into 8 polyline chords for accurate box-piercing checks.
  const pts: Array<{ x: number; y: number }> = []
  const steps = 8
  for (let i = 0; i <= steps; i += 1) {
    const t = i / steps
    const mt = 1 - t
    pts.push({
      x: mt * mt * aCx + 2 * mt * t * ctrlX + t * t * bCx,
      y: mt * mt * aCy + 2 * mt * t * ctrlY + t * t * bCy,
    })
  }
  let pierced = 0
  for (const box of conceptBoxes) {
    if (box.id === a.id || box.id === b.id || box.isFocus) continue
    for (let i = 0; i < steps; i += 1) {
      if (segmentIntersectsBox(pts[i].x, pts[i].y, pts[i + 1].x, pts[i + 1].y, box, 2)) {
        pierced += 1
        break
      }
    }
  }
  return pierced
}

function resolveBoxSize(
  node: DiagramNode,
  nodeDimensions?: NodeDimensionsMap
): { width: number; height: number } {
  const measured = nodeDimensions?.[node.id]
  const estW = typeof node.data?.estimatedWidth === 'number' ? node.data.estimatedWidth : undefined
  const estH =
    typeof node.data?.estimatedHeight === 'number' ? node.data.estimatedHeight : undefined
  const isPhrase = node.type === 'linking_phrase'
  const width = measured?.width ?? node.style?.width ?? estW ?? (isPhrase ? 80 : 120)
  const height = measured?.height ?? node.style?.height ?? estH ?? (isPhrase ? 26 : 40)
  return { width, height }
}

function requiredHorizontalGap(a: MeasuredBox, b: MeasuredBox): number {
  if (a.type === 'linking_phrase' && b.type === 'linking_phrase') {
    return PHRASE_MIN_H_GAP_PX
  }
  return CONCEPT_MIN_H_GAP_PX
}

function clusterByRow(items: MeasuredBox[]): MeasuredBox[][] {
  const byCenterY = [...items].sort((a, b) => a.y + a.height / 2 - (b.y + b.height / 2))
  const rows: MeasuredBox[][] = []
  for (const box of byCenterY) {
    const cy = box.y + box.height / 2
    const lastRow = rows[rows.length - 1]
    if (!lastRow) {
      rows.push([box])
      continue
    }
    const rowMeanY =
      lastRow.reduce((acc, item) => acc + item.y + item.height / 2, 0) / lastRow.length
    if (Math.abs(cy - rowMeanY) <= ROW_CLUSTER_TOLERANCE_PX) {
      lastRow.push(box)
    } else {
      rows.push([box])
    }
  }
  return rows
}

/**
 * Resolve any horizontal or 2D bounding-box overlaps using actual measured node
 * sizes, and keep inline / same-row linking phrases centered between their endpoints.
 * Returns only the nodes whose positions changed (empty when already clean).
 */
export function resolveNovakMeasuredOverlaps(
  nodes: DiagramNode[],
  nodeDimensions?: NodeDimensionsMap,
  connections?: Connection[]
): NodePositionPatch[] {
  if (nodes.length <= 1) return []

  const boxes: MeasuredBox[] = nodes.map((node) => {
    const { width, height } = resolveBoxSize(node, nodeDimensions)
    const x = node.position?.x ?? 0
    const y = node.position?.y ?? 0
    const isFocus = node.id === 'focus-question' || node.data?.novakRole === 'focus_question'
    const isRoot =
      !isFocus &&
      (node.data?.novakRole === 'root' ||
        (node.type !== 'linking_phrase' && node.data?.level === 0))
    const rawLevel = node.data?.level
    const level = typeof rawLevel === 'number' && Number.isFinite(rawLevel) ? rawLevel : null
    const rawBranch = node.data?.branchGroup
    const branchGroup =
      typeof rawBranch === 'string' && rawBranch.trim().length > 0 ? rawBranch.trim() : null
    return {
      id: node.id,
      type: node.type,
      isFocus,
      isRoot,
      isCrossLink: node.data?.isCrossLink === true,
      branchGroup,
      level,
      x,
      y,
      width,
      height,
      origX: x,
      origY: y,
    }
  })

  const boxById = new Map(boxes.map((box) => [box.id, box]))
  const neighborsByPhrase = new Map<string, string[]>()
  const sourcesByPhrase = new Map<string, string[]>()
  const targetsByPhrase = new Map<string, string[]>()
  if (connections && connections.length > 0) {
    for (const conn of connections) {
      const src = boxById.get(conn.source)
      const tgt = boxById.get(conn.target)
      if (!src || !tgt) continue
      if (src.type === 'linking_phrase' && tgt.type !== 'linking_phrase') {
        const list = neighborsByPhrase.get(src.id) ?? []
        if (!list.includes(tgt.id)) list.push(tgt.id)
        neighborsByPhrase.set(src.id, list)
        const tgts = targetsByPhrase.get(src.id) ?? []
        if (!tgts.includes(tgt.id)) tgts.push(tgt.id)
        targetsByPhrase.set(src.id, tgts)
      } else if (tgt.type === 'linking_phrase' && src.type !== 'linking_phrase') {
        const list = neighborsByPhrase.get(tgt.id) ?? []
        if (!list.includes(src.id)) list.push(src.id)
        neighborsByPhrase.set(tgt.id, list)
        const srcs = sourcesByPhrase.get(tgt.id) ?? []
        if (!srcs.includes(src.id)) srcs.push(src.id)
        sourcesByPhrase.set(tgt.id, srcs)
      }
    }
  }

  // Identify bidirectional 1:1 phrase pairs (A -> p1 -> B and B -> p2 -> A) so Pass 1d
  // preserves their symmetric separation instead of collapsing them onto a shared midpoint.
  const bidirectionalPhraseIds = new Set<string>()
  const directedPairToPhrase = new Map<string, string>()
  for (const [pid, srcs] of sourcesByPhrase.entries()) {
    const tgts = targetsByPhrase.get(pid)
    if (srcs.length === 1 && tgts && tgts.length === 1) {
      const forwardKey = `${srcs[0]}->${tgts[0]}`
      const reverseKey = `${tgts[0]}->${srcs[0]}`
      const opposingPid = directedPairToPhrase.get(reverseKey)
      if (opposingPid) {
        bidirectionalPhraseIds.add(pid)
        bidirectionalPhraseIds.add(opposingPid)
      }
      directedPairToPhrase.set(forwardKey, pid)
    }
  }

  // Pass 1: Resolve non-focus concept rows cleanly while preserving intentional organic
  // vertical staggering (only snap tiny accidental <= 12px jitter back onto one baseline).
  const focusBox = boxes.find((b) => b.isFocus)
  const rootBox = boxes.find((b) => b.isRoot)
  const conceptBoxesOnly = boxes.filter((b) => b.type !== 'linking_phrase')
  const nonFocusConceptBoxes = conceptBoxesOnly.filter((b) => !b.isFocus)
  const phraseBoxesOnly = boxes.filter((b) => b.type === 'linking_phrase')

  const hasExplicitLevels = nonFocusConceptBoxes.every((b) => b.level !== null)
  const conceptRows: MeasuredBox[][] = hasExplicitLevels
    ? Array.from(
        nonFocusConceptBoxes
          .reduce((acc, box) => {
            const key = box.level as number
            const list = acc.get(key) ?? []
            list.push(box)
            acc.set(key, list)
            return acc
          }, new Map<number, MeasuredBox[]>())
          .values()
      )
    : clusterByRow(nonFocusConceptBoxes)

  const alignFocusOverRoot = (): void => {
    if (!focusBox) return
    const anchor = rootBox ?? nonFocusConceptBoxes[0]
    if (!anchor) return
    const anchorCx = anchor.x + anchor.width / 2
    focusBox.x = Math.round((anchorCx - focusBox.width / 2) * 10) / 10
    const maxAllowedFocusY = anchor.y - focusBox.height - FOCUS_TO_ROOT_MIN_GAP_PX
    if (focusBox.y > maxAllowedFocusY) {
      focusBox.y = Math.round(maxAllowedFocusY * 10) / 10
    }
  }

  let anyConceptShifted = false
  for (const row of conceptRows) {
    if (row.length <= 1) continue
    row.sort((a, b) => a.x - b.x)

    const nonFocus = row.filter((b) => !b.isFocus)
    if (nonFocus.length >= 2) {
      const cys = nonFocus.map((item) => item.y + item.height / 2)
      const spreadY = Math.max(...cys) - Math.min(...cys)
      // Preserve intentional organic stagger (> 12px vertical rhythm); only flatten micro-jitter.
      if (spreadY <= SAME_BASELINE_SNAP_TOLERANCE_PX) {
        const avgCenterY = cys.reduce((acc, v) => acc + v, 0) / nonFocus.length
        for (const cb of nonFocus) {
          cb.y = Math.round((avgCenterY - cb.height / 2) * 10) / 10
        }
      }
    }

    const origMeanCenterX = row.reduce((acc, item) => acc + item.x + item.width / 2, 0) / row.length
    let rowShifted = false
    for (let i = 1; i < row.length; i += 1) {
      const prev = row[i - 1]
      const curr = row[i]
      // Skip horizontal pushing between two sub-tiers separated by a full 2-tier trident drop (> 65px).
      if (Math.abs(curr.y + curr.height / 2 - (prev.y + prev.height / 2)) > 65) continue
      const minX = prev.x + prev.width + requiredHorizontalGap(prev, curr)
      if (curr.x < minX) {
        curr.x = minX
        rowShifted = true
      }
    }
    if (rowShifted) {
      anyConceptShifted = true
      const newMeanCenterX =
        row.reduce((acc, item) => acc + item.x + item.width / 2, 0) / row.length
      const deltaX = origMeanCenterX - newMeanCenterX
      for (const item of row) {
        item.x = Math.round((item.x + deltaX) * 10) / 10
      }
    }
  }

  // Pass 1b: Pull drifted same-row linking phrases back under the midpoint of their
  // two connected concepts (forming a clean V-shaped polyline), and re-center phrases
  // when concept rows shifted.
  if (neighborsByPhrase.size > 0) {
    for (const phrase of phraseBoxesOnly) {
      const neighborIds = neighborsByPhrase.get(phrase.id)
      if (!neighborIds || neighborIds.length < 2) continue
      const neighborBoxes = neighborIds
        .map((id) => boxById.get(id))
        .filter((b): b is MeasuredBox => b !== undefined)
      if (neighborBoxes.length < 2) continue

      const minEndX = Math.min(...neighborBoxes.map((b) => b.x))
      const maxEndX = Math.max(...neighborBoxes.map((b) => b.x + b.width))
      const avgCx =
        neighborBoxes.reduce((acc, b) => acc + b.x + b.width / 2, 0) / neighborBoxes.length
      const origPhraseCx = phrase.origX + phrase.width / 2

      const minCy = Math.min(...neighborBoxes.map((b) => b.y + b.height / 2))
      const maxCy = Math.max(...neighborBoxes.map((b) => b.y + b.height / 2))
      const sameExplicitLevel =
        neighborBoxes.every((b) => b.level !== null) &&
        neighborBoxes.every((b) => b.level === neighborBoxes[0].level)
      const endpointsSameRow = sameExplicitLevel || maxCy - minCy <= ROW_CLUSTER_TOLERANCE_PX

      if (endpointsSameRow && (origPhraseCx < minEndX - 50 || origPhraseCx > maxEndX + 50)) {
        const maxBottom = Math.max(...neighborBoxes.map((b) => b.y + b.height))
        phrase.x = Math.round((avgCx - phrase.width / 2) * 10) / 10
        phrase.y = Math.round((maxBottom + 36) * 10) / 10
      } else if (anyConceptShifted) {
        const origMinX = Math.min(...neighborBoxes.map((b) => b.origX))
        const origMaxX = Math.max(...neighborBoxes.map((b) => b.origX + b.width))
        if (origPhraseCx >= origMinX - 48 && origPhraseCx <= origMaxX + 48) {
          const srcs = (sourcesByPhrase.get(phrase.id) ?? [])
            .map((id) => boxById.get(id))
            .filter((b): b is MeasuredBox => b !== undefined)
          const tgts = (targetsByPhrase.get(phrase.id) ?? [])
            .map((id) => boxById.get(id))
            .filter((b): b is MeasuredBox => b !== undefined)
          if (srcs.length === 1 && tgts.length >= 2) {
            const sCx = srcs[0].x + srcs[0].width / 2
            const tMeanCx = tgts.reduce((acc, b) => acc + b.x + b.width / 2, 0) / tgts.length
            phrase.x = Math.round((0.42 * sCx + 0.58 * tMeanCx - phrase.width / 2) * 10) / 10
          } else {
            phrase.x = Math.round((avgCx - phrase.width / 2) * 10) / 10
          }
        }
      }
    }
  }

  // Pass 1c: Resolve overlaps among linking phrases on each phrase row.
  const phraseRows = clusterByRow(phraseBoxesOnly)
  for (const row of phraseRows) {
    if (row.length <= 1) continue
    row.sort((a, b) => a.x - b.x)
    const desiredMeanCenterX =
      row.reduce((acc, item) => acc + item.x + item.width / 2, 0) / row.length
    let rowShifted = false
    for (let i = 1; i < row.length; i += 1) {
      const prev = row[i - 1]
      const curr = row[i]
      const minX = prev.x + prev.width + requiredHorizontalGap(prev, curr)
      if (curr.x < minX) {
        curr.x = minX
        rowShifted = true
      }
    }
    if (rowShifted) {
      const newMeanCenterX =
        row.reduce((acc, item) => acc + item.x + item.width / 2, 0) / row.length
      const deltaX = desiredMeanCenterX - newMeanCenterX
      for (const item of row) {
        item.x = Math.round((item.x + deltaX) * 10) / 10
      }
    }
  }

  // Pass 1d: Snap cross-level 1:1 main-grid linking phrases onto the exact straight ray
  // between their source and target centers (trying t=0.50 first, then staggered points
  // along the same ray) so propositions stay razor-straight and collinear without elbows.
  if (neighborsByPhrase.size > 0) {
    const isClearAt = (
      phraseId: string,
      candX: number,
      candY: number,
      w: number,
      h: number,
      otherBoxes: readonly MeasuredBox[],
      clearance: number
    ): boolean => {
      for (const other of otherBoxes) {
        if (other.id === phraseId) continue
        const ox = Math.min(candX + w, other.x + other.width) - Math.max(candX, other.x) + clearance
        const oy =
          Math.min(candY + h, other.y + other.height) - Math.max(candY, other.y) + clearance
        if (ox > 0 && oy > 0) return false
      }
      return true
    }

    const rayCandidates = [0.5, 0.54, 0.46, 0.58, 0.42, 0.62, 0.38]
    const crossLevelPhrases: Array<{
      phrase: MeasuredBox
      a: MeasuredBox
      b: MeasuredBox
      shouldCurve: boolean
    }> = []

    // Collect directed 1:1 propositions to detect cross-links, upward/cross-branch links,
    // and wide diagonal edges that cross another proposition's chord.
    const directedOneToOne: Array<{
      phrase: MeasuredBox
      src: MeasuredBox
      tgt: MeasuredBox
      srcCx: number
      srcCy: number
      tgtCx: number
      tgtCy: number
      chordLen: number
    }> = []
    for (const phrase of phraseBoxesOnly) {
      const srcs = sourcesByPhrase.get(phrase.id)
      const tgts = targetsByPhrase.get(phrase.id)
      if (!srcs || !tgts || srcs.length !== 1 || tgts.length !== 1) continue
      const src = boxById.get(srcs[0])
      const tgt = boxById.get(tgts[0])
      if (!src || !tgt || src.id === tgt.id) continue
      const srcCx = src.x + src.width / 2
      const srcCy = src.y + src.height / 2
      const tgtCx = tgt.x + tgt.width / 2
      const tgtCy = tgt.y + tgt.height / 2
      directedOneToOne.push({
        phrase,
        src,
        tgt,
        srcCx,
        srcCy,
        tgtCx,
        tgtCy,
        chordLen: Math.hypot(tgtCx - srcCx, tgtCy - srcCy),
      })
    }

    const autoCurvePhraseIds = new Set<string>()
    for (const prop of directedOneToOne) {
      if (
        prop.phrase.isCrossLink ||
        bidirectionalPhraseIds.has(prop.phrase.id) ||
        (prop.src.level !== null && prop.tgt.level !== null && prop.src.level >= prop.tgt.level) ||
        prop.srcCy >= prop.tgtCy - 36 ||
        (prop.src.branchGroup &&
          prop.tgt.branchGroup &&
          prop.src.branchGroup !== prop.tgt.branchGroup &&
          !prop.src.isRoot &&
          !prop.tgt.isRoot)
      ) {
        autoCurvePhraseIds.add(prop.phrase.id)
        continue
      }
      if (Math.abs(prop.tgtCx - prop.srcCx) >= 60) {
        for (const other of directedOneToOne) {
          if (other.phrase.id === prop.phrase.id) continue
          if (
            other.src.id === prop.src.id ||
            other.src.id === prop.tgt.id ||
            other.tgt.id === prop.src.id ||
            other.tgt.id === prop.tgt.id
          ) {
            continue
          }
          if (
            prop.chordLen >= other.chordLen * 0.95 &&
            segmentsProperlyIntersect(
              prop.srcCx,
              prop.srcCy,
              prop.tgtCx,
              prop.tgtCy,
              other.srcCx,
              other.srcCy,
              other.tgtCx,
              other.tgtCy
            )
          ) {
            autoCurvePhraseIds.add(prop.phrase.id)
            break
          }
        }
      }
    }

    const mapCenterX =
      nonFocusConceptBoxes.length > 0
        ? nonFocusConceptBoxes.reduce((acc, b) => acc + b.x + b.width / 2, 0) /
          nonFocusConceptBoxes.length
        : 0

    for (const phrase of phraseBoxesOnly) {
      if (bidirectionalPhraseIds.has(phrase.id)) continue
      const neighborIds = neighborsByPhrase.get(phrase.id)
      if (!neighborIds || neighborIds.length !== 2) continue
      const a = boxById.get(neighborIds[0])
      const b = boxById.get(neighborIds[1])
      if (!a || !b) continue
      // Skip same-level V-dip cross-links so they remain centered below both boxes.
      if (a.level !== null && b.level !== null && a.level === b.level) continue
      const aCy = a.y + a.height / 2
      const bCy = b.y + b.height / 2
      if (Math.abs(bCy - aCy) <= 36) continue

      // Keep outer-corridor bypass phrases outside the main bounding span untouched.
      const minSpanX = Math.min(a.x, b.x) - 48
      const maxSpanX = Math.max(a.x + a.width, b.x + b.width) + 48
      const origCx = phrase.origX + phrase.width / 2
      if (origCx < minSpanX || origCx > maxSpanX) continue

      crossLevelPhrases.push({
        phrase,
        a,
        b,
        shouldCurve: autoCurvePhraseIds.has(phrase.id),
      })
    }

    crossLevelPhrases.sort((left, right) => {
      const lMid = (left.a.x + left.a.width / 2 + left.b.x + left.b.width / 2) / 2
      const rMid = (right.a.x + right.a.width / 2 + right.b.x + right.b.width / 2) / 2
      return lMid - rMid
    })

    for (const { phrase, a, b, shouldCurve } of crossLevelPhrases) {
      const aCx = a.x + a.width / 2
      const aCy = a.y + a.height / 2
      const bCx = b.x + b.width / 2
      const bCy = b.y + b.height / 2
      // Anchor ray endpoints on the exact visible box borders so both stems match in length!
      const aExit = rayBoxBorderPoint(a, bCx, bCy)
      const bEnter = rayBoxBorderPoint(b, aCx, aCy)

      if (shouldCurve) {
        const vx = bCx - aCx
        const vy = bCy - aCy
        const chordLen = Math.hypot(vx, vy)
        if (chordLen > 1) {
          const curCx = phrase.x + phrase.width / 2
          const curCy = phrase.y + phrase.height / 2
          const currentPerp = Math.abs((curCx - aCx) * vy - (curCy - aCy) * vx) / chordLen
          // Already cleanly arched off the straight chord -> preserve its smooth curve.
          if (currentPerp >= 22) {
            continue
          }

          const nx = -vy / chordLen
          const ny = vx / chordLen
          const midX = (aExit.x + bEnter.x) / 2
          const outwardDirX = midX >= mapCenterX ? 1 : -1
          const preferredSign =
            Math.abs(nx) >= 0.25 ? (nx * outwardDirX >= 0 ? 1 : -1) : ny <= 0 ? 1 : -1
          const idealBow = Math.max(28, Math.min(46, chordLen * 0.17))
          const bowLevels = [idealBow, 24, 52]
          const tLevels = [0.5, 0.45, 0.55]

          let bestX = phrase.x
          let bestY = phrase.y
          let bestScore = Number.POSITIVE_INFINITY
          let foundArch = false

          for (const sign of [preferredSign, -preferredSign]) {
            for (const bow of bowLevels) {
              for (const t of tLevels) {
                const candCx = aExit.x + t * (bEnter.x - aExit.x) + sign * nx * bow
                const candCy = aExit.y + t * (bEnter.y - aExit.y) + sign * ny * bow
                const candX = Math.round((candCx - phrase.width / 2) * 10) / 10
                const candY = Math.round((candCy - phrase.height / 2) * 10) / 10
                if (
                  !isClearAt(
                    phrase.id,
                    candX,
                    candY,
                    phrase.width,
                    phrase.height,
                    conceptBoxesOnly,
                    14
                  )
                ) {
                  continue
                }
                if (
                  !isClearAt(
                    phrase.id,
                    candX,
                    candY,
                    phrase.width,
                    phrase.height,
                    phraseBoxesOnly,
                    16
                  )
                ) {
                  continue
                }
                const piercings = countArchBoxPiercings(candCx, candCy, a, b, nonFocusConceptBoxes)
                const score =
                  piercings * 1000 +
                  Math.abs(bow - idealBow) * 0.4 +
                  Math.abs(t - 0.5) * 40 +
                  (sign === preferredSign ? 0 : 18)
                if (score < bestScore) {
                  bestScore = score
                  bestX = candX
                  bestY = candY
                  foundArch = true
                }
              }
            }
          }
          if (foundArch) {
            phrase.x = bestX
            phrase.y = bestY
          }
        }
        continue
      }

      const currentPiercings = countPhraseRayPiercings(
        phrase.x + phrase.width / 2,
        phrase.y + phrase.height / 2,
        a,
        b,
        nonFocusConceptBoxes
      )
      let bestX = phrase.x
      let bestY = phrase.y
      let bestPiercings = currentPiercings
      let bestBalance = visibleSegmentBalancePenalty(phrase, a, b)
      let foundBetter = false

      for (const t of rayCandidates) {
        const candX = Math.round((aExit.x + t * (bEnter.x - aExit.x) - phrase.width / 2) * 10) / 10
        const candY = Math.round((aExit.y + t * (bEnter.y - aExit.y) - phrase.height / 2) * 10) / 10
        if (
          !isClearAt(phrase.id, candX, candY, phrase.width, phrase.height, conceptBoxesOnly, 14)
        ) {
          continue
        }
        if (!isClearAt(phrase.id, candX, candY, phrase.width, phrase.height, phraseBoxesOnly, 16)) {
          continue
        }
        // Never snap an obstacle-avoiding pocket back onto a ray that pierces an unrelated box.
        const candPiercings = countPhraseRayPiercings(
          candX + phrase.width / 2,
          candY + phrase.height / 2,
          a,
          b,
          nonFocusConceptBoxes
        )
        if (candPiercings > currentPiercings) {
          continue
        }
        const candBalance = visibleSegmentBalancePenalty(
          { x: candX, y: candY, width: phrase.width, height: phrase.height },
          a,
          b
        )
        if (
          !foundBetter ||
          candPiercings < bestPiercings ||
          (candPiercings === bestPiercings && candBalance < bestBalance - 0.5)
        ) {
          bestX = candX
          bestY = candY
          bestPiercings = candPiercings
          bestBalance = candBalance
          foundBetter = true
        }
        if (candPiercings === 0 && candBalance === 0 && t === 0.5) {
          break
        }
      }
      if (foundBetter) {
        phrase.x = bestX
        phrase.y = bestY
      }
    }
  }

  // Center the focus-question banner over the real measured root concept box.
  alignFocusOverRoot()

  // Pass 2: Final 2D pairwise safety sweep for any remaining cross-row overlaps.
  for (let pass = 0; pass < 3; pass += 1) {
    let anyMoved = false
    for (let i = 0; i < boxes.length; i += 1) {
      for (let j = i + 1; j < boxes.length; j += 1) {
        const a = boxes[i]
        const b = boxes[j]
        const overlapX =
          Math.min(a.x + a.width, b.x + b.width) - Math.max(a.x, b.x) + PAIRWISE_CLEARANCE_PX
        const overlapY =
          Math.min(a.y + a.height, b.y + b.height) - Math.max(a.y, b.y) + PAIRWISE_CLEARANCE_PX
        if (overlapX <= 0 || overlapY <= 0) continue

        anyMoved = true
        const aCx = a.x + a.width / 2
        const bCx = b.x + b.width / 2
        const aCy = a.y + a.height / 2
        const bCy = b.y + b.height / 2

        if (overlapX <= overlapY) {
          const push = overlapX / 2 + 1
          if (aCx <= bCx) {
            a.x = Math.round((a.x - push) * 10) / 10
            b.x = Math.round((b.x + push) * 10) / 10
          } else {
            a.x = Math.round((a.x + push) * 10) / 10
            b.x = Math.round((b.x - push) * 10) / 10
          }
        } else {
          const push = overlapY / 2 + 1
          if (a.isFocus) {
            b.y = Math.round((b.y + overlapY + 2) * 10) / 10
          } else if (b.isFocus) {
            a.y = Math.round((a.y + overlapY + 2) * 10) / 10
          } else if (aCy <= bCy) {
            a.y = Math.round((a.y - push) * 10) / 10
            b.y = Math.round((b.y + push) * 10) / 10
          } else {
            a.y = Math.round((a.y + push) * 10) / 10
            b.y = Math.round((b.y - push) * 10) / 10
          }
        }
      }
    }
    if (!anyMoved) break
  }

  // Re-lock focus banner centering over root after any Pass-2 micro-shifts.
  alignFocusOverRoot()

  return boxes
    .filter((b) => Math.abs(b.x - b.origX) > 0.5 || Math.abs(b.y - b.origY) > 0.5)
    .map((b) => ({ id: b.id, x: b.x, y: b.y }))
}
