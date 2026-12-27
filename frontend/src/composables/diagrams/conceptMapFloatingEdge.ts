/**
 * CmapTools-style floating ray-clipped straight edge geometry for Novak concept maps.
 *
 * Instead of forcing every line through 4 fixed side midpoints (which causes bent
 * elbows across linking phrases and bunching/collisions on shared borders), each edge
 * projects a straight ray from source center to target center and clips precisely at
 * each node's rectangular boundary:
 * - Concept boxes: flush border clip (`pad = 0`) so lines and arrowheads sit directly
 *   on the crisp rectangular outline.
 * - Linking phrases: small transparent breathing cushion (`padX = 4`, `padY = 3`) so
 *   1:1 propositions form a single collinear line cleanly interrupted by the text.
 * - Close-ray guard: if multiple edges land within `16px` of each other on the same
 *   side of a concept box, nudges only those colliding contact points apart along the
 *   border (ordered by opposite-endpoint position so lines never cross).
 */

export type BoxSide = 'top' | 'bottom' | 'left' | 'right'

export interface FloatingNodeBox {
  id: string
  x: number
  y: number
  width: number
  height: number
  isLinkingPhrase: boolean
  isCrossLink?: boolean
  isRoot?: boolean
  branchGroup?: string
}

export interface FloatingEdgeLink {
  id: string
  source: string
  target: string
  hasSourceArrow?: boolean
  hasTargetArrow?: boolean
  curveOffset?: { x: number; y: number }
}

export interface ClippedBorderPoint {
  x: number
  y: number
  side: BoxSide
}

export interface FloatingEdgeSegment {
  startX: number
  startY: number
  endX: number
  endY: number
}

export type ConceptMapCurveMode = 'straight' | 'manual' | 'cross_link' | 'bidirectional'

export interface ConceptMapEdgePathResult {
  edgePath: string
  midX: number
  midY: number
  isCurved: boolean
  curveMode: ConceptMapCurveMode
  /** Straight chord midpoint between source and target centers (manual drag anchor). */
  chordMidX: number
  chordMidY: number
}

interface Pt {
  x: number
  y: number
}

const PHRASE_PAD_X = 4
const PHRASE_PAD_Y = 3
const MIN_ENDPOINT_SEPARATION_PX = 16
const CORNER_INSET_PX = 8

/**
 * Intersect the ray from `box`'s center toward `(toX, toY)` with `box`'s outer
 * rectangle (expanded by optional `padX`/`padY`).
 */
export function clipRayToRect(
  box: FloatingNodeBox,
  toX: number,
  toY: number,
  padX = 0,
  padY = 0
): ClippedBorderPoint {
  const cx = box.x + box.width / 2
  const cy = box.y + box.height / 2
  const dx = toX - cx
  const dy = toY - cy

  const hw = Math.max(1, box.width / 2 + padX)
  const hh = Math.max(1, box.height / 2 + padY)

  if (Math.abs(dx) < 1e-6 && Math.abs(dy) < 1e-6) {
    return { x: cx, y: cy + hh, side: 'bottom' }
  }

  const tx = Math.abs(dx) > 1e-6 ? hw / Math.abs(dx) : Number.POSITIVE_INFINITY
  const ty = Math.abs(dy) > 1e-6 ? hh / Math.abs(dy) : Number.POSITIVE_INFINITY

  if (tx <= ty) {
    const side: BoxSide = dx >= 0 ? 'right' : 'left'
    return {
      x: cx + (dx >= 0 ? hw : -hw),
      y: cy + dy * tx,
      side,
    }
  }

  const side: BoxSide = dy >= 0 ? 'bottom' : 'top'
  return {
    x: cx + dx * ty,
    y: cy + (dy >= 0 ? hh : -hh),
    side,
  }
}

function rawEdgeEndpoints(
  srcBox: FloatingNodeBox,
  tgtBox: FloatingNodeBox
): { start: ClippedBorderPoint; end: ClippedBorderPoint } {
  const srcCx = srcBox.x + srcBox.width / 2
  const srcCy = srcBox.y + srcBox.height / 2
  const tgtCx = tgtBox.x + tgtBox.width / 2
  const tgtCy = tgtBox.y + tgtBox.height / 2

  const srcPadX = srcBox.isLinkingPhrase ? PHRASE_PAD_X : 0
  const srcPadY = srcBox.isLinkingPhrase ? PHRASE_PAD_Y : 0
  const tgtPadX = tgtBox.isLinkingPhrase ? PHRASE_PAD_X : 0
  const tgtPadY = tgtBox.isLinkingPhrase ? PHRASE_PAD_Y : 0

  const start = clipRayToRect(srcBox, tgtCx, tgtCy, srcPadX, srcPadY)
  const end = clipRayToRect(tgtBox, srcCx, srcCy, tgtPadX, tgtPadY)
  return { start, end }
}

interface IncidentContact {
  edgeId: string
  role: 'source' | 'target'
  point: ClippedBorderPoint
  otherCenterX: number
  otherCenterY: number
  hasArrow: boolean
}

function spreadCloseContactsOnBoxSide(
  box: FloatingNodeBox,
  side: BoxSide,
  contacts: IncidentContact[]
): Map<string, { x: number; y: number }> {
  const adjusted = new Map<string, { x: number; y: number }>()
  if (contacts.length <= 1) return adjusted

  const horizontalEdge = side === 'top' || side === 'bottom'
  const sorted = [...contacts].sort((a, b) => {
    const coordA = horizontalEdge ? a.point.x : a.point.y
    const coordB = horizontalEdge ? b.point.x : b.point.y
    if (Math.abs(coordA - coordB) > 1e-3) return coordA - coordB
    return horizontalEdge ? a.otherCenterX - b.otherCenterX : a.otherCenterY - b.otherCenterY
  })

  // Only spread when at least one pair is closer than MIN_ENDPOINT_SEPARATION_PX
  // and involves an arrowhead or opposing overlap.
  let hasTightPair = false
  for (let i = 1; i < sorted.length; i += 1) {
    const prev = sorted[i - 1]
    const curr = sorted[i]
    const gap = horizontalEdge ? curr.point.x - prev.point.x : curr.point.y - prev.point.y
    if (gap < MIN_ENDPOINT_SEPARATION_PX) {
      hasTightPair = true
      break
    }
  }
  if (!hasTightPair) return adjusted

  const edgeMin =
    (horizontalEdge ? box.x : box.y) +
    Math.min(CORNER_INSET_PX, (horizontalEdge ? box.width : box.height) * 0.15)
  const edgeMax =
    (horizontalEdge ? box.x + box.width : box.y + box.height) -
    Math.min(CORNER_INSET_PX, (horizontalEdge ? box.width : box.height) * 0.15)
  const available = Math.max(0, edgeMax - edgeMin)
  const step = Math.min(
    MIN_ENDPOINT_SEPARATION_PX,
    sorted.length > 1 ? available / (sorted.length - 1) : 0
  )
  if (step < 2) return adjusted

  const coords = sorted.map((c) => (horizontalEdge ? c.point.x : c.point.y))
  const origMean = coords.reduce((acc, v) => acc + v, 0) / coords.length

  // Forward pass to enforce minimum step spacing.
  for (let i = 1; i < coords.length; i += 1) {
    if (coords[i] < coords[i - 1] + step) {
      coords[i] = coords[i - 1] + step
    }
  }

  // Re-center around original mean and clamp smoothly inside [edgeMin, edgeMax].
  const newMean = coords.reduce((acc, v) => acc + v, 0) / coords.length
  let shift = origMean - newMean
  const shiftedMin = coords[0] + shift
  const shiftedMax = coords[coords.length - 1] + shift
  if (shiftedMin < edgeMin) shift += edgeMin - shiftedMin
  if (shiftedMax > edgeMax) shift -= shiftedMax - edgeMax

  sorted.forEach((contact, idx) => {
    const clamped = Math.max(edgeMin, Math.min(edgeMax, coords[idx] + shift))
    const key = `${contact.edgeId}:${contact.role}`
    adjusted.set(
      key,
      horizontalEdge ? { x: clamped, y: contact.point.y } : { x: contact.point.x, y: clamped }
    )
  })
  return adjusted
}

function resolveSpreadContact(
  edgeId: string,
  role: 'source' | 'target',
  box: FloatingNodeBox,
  rawPoint: ClippedBorderPoint,
  allEdges: readonly FloatingEdgeLink[] | undefined,
  boxLookup: (nodeId: string) => FloatingNodeBox | null
): { x: number; y: number } {
  if (box.isLinkingPhrase || !allEdges || allEdges.length <= 1) {
    return { x: rawPoint.x, y: rawPoint.y }
  }

  const sameSideContacts: IncidentContact[] = []
  for (const link of allEdges) {
    const isSrc = link.source === box.id
    const isTgt = link.target === box.id
    if (!isSrc && !isTgt) continue
    const otherId = isSrc ? link.target : link.source
    const otherBox = boxLookup(otherId)
    if (!otherBox) continue
    const otherCx = otherBox.x + otherBox.width / 2
    const otherCy = otherBox.y + otherBox.height / 2
    const pt = clipRayToRect(box, otherCx, otherCy, 0, 0)
    if (pt.side !== rawPoint.side) continue
    sameSideContacts.push({
      edgeId: link.id,
      role: isSrc ? 'source' : 'target',
      point: pt,
      otherCenterX: otherCx,
      otherCenterY: otherCy,
      hasArrow: isSrc ? Boolean(link.hasSourceArrow) : Boolean(link.hasTargetArrow),
    })
  }

  if (sameSideContacts.length <= 1) {
    return { x: rawPoint.x, y: rawPoint.y }
  }
  const adjusted = spreadCloseContactsOnBoxSide(box, rawPoint.side, sameSideContacts)
  return adjusted.get(`${edgeId}:${role}`) ?? { x: rawPoint.x, y: rawPoint.y }
}

/**
 * Compute live floating straight-line segment endpoints for one Novak concept-map edge.
 */
export function computeConceptMapFloatingSegment(
  edge: FloatingEdgeLink,
  boxLookup: (nodeId: string) => FloatingNodeBox | null,
  allEdges?: readonly FloatingEdgeLink[]
): FloatingEdgeSegment | null {
  const srcBox = boxLookup(edge.source)
  const tgtBox = boxLookup(edge.target)
  if (!srcBox || !tgtBox) return null

  const { start, end } = rawEdgeEndpoints(srcBox, tgtBox)
  const resolvedStart = resolveSpreadContact(edge.id, 'source', srcBox, start, allEdges, boxLookup)
  const resolvedEnd = resolveSpreadContact(edge.id, 'target', tgtBox, end, allEdges, boxLookup)

  // Guard against inverted segments when two boxes momentarily overlap during a drag.
  const centerDx = tgtBox.x + tgtBox.width / 2 - (srcBox.x + srcBox.width / 2)
  const centerDy = tgtBox.y + tgtBox.height / 2 - (srcBox.y + srcBox.height / 2)
  const segDx = resolvedEnd.x - resolvedStart.x
  const segDy = resolvedEnd.y - resolvedStart.y
  if (segDx * centerDx + segDy * centerDy <= 0) {
    return {
      startX: srcBox.x + srcBox.width / 2,
      startY: srcBox.y + srcBox.height / 2,
      endX: tgtBox.x + tgtBox.width / 2,
      endY: tgtBox.y + tgtBox.height / 2,
    }
  }

  return {
    startX: Math.round(resolvedStart.x * 10) / 10,
    startY: Math.round(resolvedStart.y * 10) / 10,
    endX: Math.round(resolvedEnd.x * 10) / 10,
    endY: Math.round(resolvedEnd.y * 10) / 10,
  }
}

const MANUAL_CURVE_MIN_OFFSET_PX = 2
const CROSS_LINK_MIN_PERP_OFFSET_PX = 6

function round1(v: number): number {
  return Math.round(v * 10) / 10
}

function boxCenter(box: FloatingNodeBox): Pt {
  return { x: box.x + box.width / 2, y: box.y + box.height / 2 }
}

function lerpPt(a: Pt, b: Pt, t: number): Pt {
  return { x: a.x + (b.x - a.x) * t, y: a.y + (b.y - a.y) * t }
}

function evalCubic(c0: Pt, c1: Pt, c2: Pt, c3: Pt, t: number): Pt {
  const mt = 1 - t
  const mt2 = mt * mt
  const t2 = t * t
  return {
    x: mt2 * mt * c0.x + 3 * mt2 * t * c1.x + 3 * mt * t2 * c2.x + t2 * t * c3.x,
    y: mt2 * mt * c0.y + 3 * mt2 * t * c1.y + 3 * mt * t2 * c2.y + t2 * t * c3.y,
  }
}

function splitCubicAt(
  c0: Pt,
  c1: Pt,
  c2: Pt,
  c3: Pt,
  t: number
): [[Pt, Pt, Pt, Pt], [Pt, Pt, Pt, Pt]] {
  const p01 = lerpPt(c0, c1, t)
  const p12 = lerpPt(c1, c2, t)
  const p23 = lerpPt(c2, c3, t)
  const p012 = lerpPt(p01, p12, t)
  const p123 = lerpPt(p12, p23, t)
  const p0123 = lerpPt(p012, p123, t)
  return [
    [c0, p01, p012, p0123],
    [p0123, p123, p23, c3],
  ]
}

function extractCubicSubcurve(
  c0: Pt,
  c1: Pt,
  c2: Pt,
  c3: Pt,
  tStart: number,
  tEnd: number
): [Pt, Pt, Pt, Pt] {
  const safeEnd = Math.max(0.01, Math.min(1, tEnd))
  const safeStart = Math.max(0, Math.min(safeEnd - 0.005, tStart))
  const [left] = splitCubicAt(c0, c1, c2, c3, safeEnd)
  const localStart = safeStart / safeEnd
  const [, sub] = splitCubicAt(left[0], left[1], left[2], left[3], localStart)
  return sub
}

function quadraticToCubic(q0: Pt, q1: Pt, q2: Pt): [Pt, Pt, Pt, Pt] {
  return [
    q0,
    { x: q0.x + (2 / 3) * (q1.x - q0.x), y: q0.y + (2 / 3) * (q1.y - q0.y) },
    { x: q2.x + (2 / 3) * (q1.x - q2.x), y: q2.y + (2 / 3) * (q1.y - q2.y) },
    q2,
  ]
}

function pointInsideBox(pt: Pt, box: FloatingNodeBox, padX: number, padY: number): boolean {
  return (
    pt.x >= box.x - padX &&
    pt.x <= box.x + box.width + padX &&
    pt.y >= box.y - padY &&
    pt.y <= box.y + box.height + padY
  )
}

function findCurveExitParam(
  c0: Pt,
  c1: Pt,
  c2: Pt,
  c3: Pt,
  box: FloatingNodeBox,
  padX: number,
  padY: number
): number {
  let tIn = 0
  let tOut = 1
  let foundOutside = false
  for (let i = 1; i <= 20; i += 1) {
    const t = i / 20
    if (!pointInsideBox(evalCubic(c0, c1, c2, c3, t), box, padX, padY)) {
      tOut = t
      tIn = (i - 1) / 20
      foundOutside = true
      break
    }
  }
  if (!foundOutside) return 1
  for (let iter = 0; iter < 12; iter += 1) {
    const mid = (tIn + tOut) / 2
    if (pointInsideBox(evalCubic(c0, c1, c2, c3, mid), box, padX, padY)) {
      tIn = mid
    } else {
      tOut = mid
    }
  }
  return tOut
}

function findCurveEntryParam(
  c0: Pt,
  c1: Pt,
  c2: Pt,
  c3: Pt,
  box: FloatingNodeBox,
  padX: number,
  padY: number
): number {
  let tIn = 1
  let tOut = 0
  let foundOutside = false
  for (let i = 19; i >= 0; i -= 1) {
    const t = i / 20
    if (!pointInsideBox(evalCubic(c0, c1, c2, c3, t), box, padX, padY)) {
      tOut = t
      tIn = (i + 1) / 20
      foundOutside = true
      break
    }
  }
  if (!foundOutside) return 0
  for (let iter = 0; iter < 12; iter += 1) {
    const mid = (tOut + tIn) / 2
    if (pointInsideBox(evalCubic(c0, c1, c2, c3, mid), box, padX, padY)) {
      tIn = mid
    } else {
      tOut = mid
    }
  }
  return tOut
}

function buildClippedCubicResult(
  cubic: [Pt, Pt, Pt, Pt],
  srcBox: FloatingNodeBox,
  tgtBox: FloatingNodeBox,
  curveMode: ConceptMapCurveMode,
  chordMid: Pt
): ConceptMapEdgePathResult | null {
  const srcPadX = srcBox.isLinkingPhrase ? PHRASE_PAD_X : 0
  const srcPadY = srcBox.isLinkingPhrase ? PHRASE_PAD_Y : 0
  const tgtPadX = tgtBox.isLinkingPhrase ? PHRASE_PAD_X : 0
  const tgtPadY = tgtBox.isLinkingPhrase ? PHRASE_PAD_Y : 0

  const tStart = findCurveExitParam(
    cubic[0],
    cubic[1],
    cubic[2],
    cubic[3],
    srcBox,
    srcPadX,
    srcPadY
  )
  const tEnd = findCurveEntryParam(cubic[0], cubic[1], cubic[2], cubic[3], tgtBox, tgtPadX, tgtPadY)
  if (tStart >= tEnd - 0.02) {
    return null
  }

  const [p0, p1, p2, p3] = extractCubicSubcurve(
    cubic[0],
    cubic[1],
    cubic[2],
    cubic[3],
    tStart,
    tEnd
  )
  const mid = evalCubic(p0, p1, p2, p3, 0.5)
  const edgePath = `M${round1(p0.x)},${round1(p0.y)} C${round1(p1.x)},${round1(p1.y)} ${round1(p2.x)},${round1(p2.y)} ${round1(p3.x)},${round1(p3.y)}`
  return {
    edgePath,
    midX: round1(mid.x),
    midY: round1(mid.y),
    isCurved: true,
    curveMode,
    chordMidX: round1(chordMid.x),
    chordMidY: round1(chordMid.y),
  }
}

function segmentsProperlyIntersectPts(a1: Pt, a2: Pt, b1: Pt, b2: Pt): boolean {
  const cross = (o: Pt, p: Pt, q: Pt): number =>
    (p.x - o.x) * (q.y - o.y) - (p.y - o.y) * (q.x - o.x)
  const d1 = cross(b1, b2, a1)
  const d2 = cross(b1, b2, a2)
  const d3 = cross(a1, a2, b1)
  const d4 = cross(a1, a2, b2)
  return (
    ((d1 > 1e-6 && d2 < -1e-6) || (d1 < -1e-6 && d2 > 1e-6)) &&
    ((d3 > 1e-6 && d4 < -1e-6) || (d3 < -1e-6 && d4 > 1e-6))
  )
}

/**
 * Resolve a 1:1 bipartite proposition `(A -> lp -> B)` touching `edge`, if it qualifies
 * for automatic smooth Bézier curving:
 * - explicit cross-link (`lp.isCrossLink === true`),
 * - bidirectional pair (`A -> lp1 -> B` and `B -> lp2 -> A`),
 * - upward or same-level proposition (`A.cy >= B.cy - 36`),
 * - cross-branch proposition between non-root concepts, or
 * - wide diagonal proposition whose chord crosses another non-incident proposition.
 */
function resolveAutoCurvedBipartiteProposition(
  edge: FloatingEdgeLink,
  srcBox: FloatingNodeBox,
  tgtBox: FloatingNodeBox,
  boxLookup: (nodeId: string) => FloatingNodeBox | null,
  allEdges: readonly FloatingEdgeLink[] | undefined
): {
  mode: 'cross_link' | 'bidirectional'
  leg: 'incoming' | 'outgoing'
  conceptA: FloatingNodeBox
  phraseBox: FloatingNodeBox
  conceptB: FloatingNodeBox
} | null {
  if (!allEdges || allEdges.length < 2) return null
  if (srcBox.isLinkingPhrase === tgtBox.isLinkingPhrase) return null

  const phraseBox = srcBox.isLinkingPhrase ? srcBox : tgtBox
  const leg: 'incoming' | 'outgoing' = tgtBox.isLinkingPhrase ? 'incoming' : 'outgoing'

  const incomingToPhrase = allEdges.filter((l) => l.target === phraseBox.id)
  const outgoingFromPhrase = allEdges.filter((l) => l.source === phraseBox.id)
  if (incomingToPhrase.length !== 1 || outgoingFromPhrase.length !== 1) {
    return null
  }

  const conceptAId = incomingToPhrase[0].source
  const conceptBId = outgoingFromPhrase[0].target
  if (conceptAId === conceptBId) return null

  const conceptA = boxLookup(conceptAId)
  const conceptB = boxLookup(conceptBId)
  if (!conceptA || !conceptB || conceptA.isLinkingPhrase || conceptB.isLinkingPhrase) {
    return null
  }

  // Check whether there is a reverse bipartite proposition `B -> lp2 -> A`.
  let isBidirectional = false
  for (const otherOut of allEdges) {
    if (otherOut.source !== conceptBId || otherOut.target === phraseBox.id) continue
    const otherPhrase = boxLookup(otherOut.target)
    if (!otherPhrase?.isLinkingPhrase) continue
    if (allEdges.some((l) => l.source === otherPhrase.id && l.target === conceptAId)) {
      isBidirectional = true
      break
    }
  }

  if (isBidirectional) {
    return {
      mode: 'bidirectional',
      leg,
      conceptA,
      phraseBox,
      conceptB,
    }
  }

  const pA = boxCenter(conceptA)
  const pB = boxCenter(conceptB)
  const isUpwardOrSameLevel = pA.y >= pB.y - 36
  const isCrossBranch = Boolean(
    conceptA.branchGroup &&
    conceptB.branchGroup &&
    conceptA.branchGroup !== conceptB.branchGroup &&
    !conceptA.isRoot &&
    !conceptB.isRoot
  )

  let isWideCrossingDiagonal = false
  if (
    !phraseBox.isCrossLink &&
    !isUpwardOrSameLevel &&
    !isCrossBranch &&
    Math.abs(pB.x - pA.x) >= 60
  ) {
    const chordLen = Math.hypot(pB.x - pA.x, pB.y - pA.y)
    const checkedPhrases = new Set<string>([phraseBox.id])
    for (const candidateEdge of allEdges) {
      const otherPhraseId = candidateEdge.source
      if (checkedPhrases.has(otherPhraseId)) continue
      const otherPhrase = boxLookup(otherPhraseId)
      if (!otherPhrase?.isLinkingPhrase) continue
      checkedPhrases.add(otherPhraseId)
      const otherIn = allEdges.filter((l) => l.target === otherPhraseId)
      const otherOut = allEdges.filter((l) => l.source === otherPhraseId)
      if (otherIn.length !== 1 || otherOut.length !== 1) continue
      const oAId = otherIn[0].source
      const oBId = otherOut[0].target
      if (
        oAId === conceptAId ||
        oAId === conceptBId ||
        oBId === conceptAId ||
        oBId === conceptBId
      ) {
        continue
      }
      const oA = boxLookup(oAId)
      const oB = boxLookup(oBId)
      if (!oA || !oB || oA.isLinkingPhrase || oB.isLinkingPhrase) continue
      const opA = boxCenter(oA)
      const opB = boxCenter(oB)
      const otherChordLen = Math.hypot(opB.x - opA.x, opB.y - opA.y)
      if (chordLen >= otherChordLen * 0.95 && segmentsProperlyIntersectPts(pA, pB, opA, opB)) {
        isWideCrossingDiagonal = true
        break
      }
    }
  }

  if (!phraseBox.isCrossLink && !isUpwardOrSameLevel && !isCrossBranch && !isWideCrossingDiagonal) {
    return null
  }

  return {
    mode: 'cross_link',
    leg,
    conceptA,
    phraseBox,
    conceptB,
  }
}

/**
 * Hybrid CmapTools-style path solver for Novak concept maps (Scheme B):
 * 1. Manual curve (`edge.curveOffset`): cubic Bézier controlled by user drag handle.
 * 2. Bidirectional direct edge (`A <-> B` without phrase): twin opposing smooth arcs.
 * 3. Cross-link or bidirectional bipartite proposition (`A -> lp -> B`): unified C1-smooth
 *    quadratic-to-cubic arch passing seamlessly through `lp` with zero elbow.
 * 4. Standard hierarchical propositions: crisp collinear floating straight segments.
 */
export function computeConceptMapEdgePath(
  edge: FloatingEdgeLink,
  boxLookup: (nodeId: string) => FloatingNodeBox | null,
  allEdges?: readonly FloatingEdgeLink[]
): ConceptMapEdgePathResult | null {
  const srcBox = boxLookup(edge.source)
  const tgtBox = boxLookup(edge.target)
  if (!srcBox || !tgtBox) return null

  const srcCenter = boxCenter(srcBox)
  const tgtCenter = boxCenter(tgtBox)
  const chordMid: Pt = {
    x: (srcCenter.x + tgtCenter.x) / 2,
    y: (srcCenter.y + tgtCenter.y) / 2,
  }

  // 1. Manual curve offset (highest priority — works on any concept-map edge).
  const offset = edge.curveOffset
  if (
    offset &&
    Number.isFinite(offset.x) &&
    Number.isFinite(offset.y) &&
    Math.hypot(offset.x, offset.y) >= MANUAL_CURVE_MIN_OFFSET_PX
  ) {
    const q1: Pt = {
      x: chordMid.x + offset.x * 2,
      y: chordMid.y + offset.y * 2,
    }
    const cubic = quadraticToCubic(srcCenter, q1, tgtCenter)
    const curved = buildClippedCubicResult(cubic, srcBox, tgtBox, 'manual', chordMid)
    if (curved) return curved
  }

  // 2. Bidirectional direct edge (`A -> B` and `B -> A` without linking phrase).
  if (
    !srcBox.isLinkingPhrase &&
    !tgtBox.isLinkingPhrase &&
    allEdges?.some((l) => l.id !== edge.id && l.source === edge.target && l.target === edge.source)
  ) {
    const dx = tgtCenter.x - srcCenter.x
    const dy = tgtCenter.y - srcCenter.y
    const len = Math.hypot(dx, dy)
    if (len > 1) {
      const nx = -dy / len
      const ny = dx / len
      const bow = Math.min(34, Math.max(18, len * 0.14))
      const q1: Pt = {
        x: chordMid.x + nx * bow * 2,
        y: chordMid.y + ny * bow * 2,
      }
      const cubic = quadraticToCubic(srcCenter, q1, tgtCenter)
      const curved = buildClippedCubicResult(cubic, srcBox, tgtBox, 'bidirectional', chordMid)
      if (curved) return curved
    }
  }

  // 3. Cross-link or bidirectional bipartite proposition (`A -> lp -> B`):
  //    single C1-smooth quadratic arch Q(t) with Q(u) = phraseCenter so both legs share
  //    the exact same tangent across `lp` (zero elbow, zero double-S bend).
  const autoProp = resolveAutoCurvedBipartiteProposition(edge, srcBox, tgtBox, boxLookup, allEdges)
  if (autoProp) {
    const pA = boxCenter(autoProp.conceptA)
    const pB = boxCenter(autoProp.conceptB)
    const pM = boxCenter(autoProp.phraseBox)
    const vx = pB.x - pA.x
    const vy = pB.y - pA.y
    const chordLen = Math.hypot(vx, vy)
    if (chordLen > 1) {
      const perpDist = Math.abs((pM.x - pA.x) * vy - (pM.y - pA.y) * vx) / chordLen
      if (perpDist >= CROSS_LINK_MIN_PERP_OFFSET_PX) {
        const projT = ((pM.x - pA.x) * vx + (pM.y - pA.y) * vy) / (chordLen * chordLen)
        const u = Math.max(0.25, Math.min(0.75, projT))
        const denom = 2 * u * (1 - u)
        // Exact unique quadratic control point P1 such that Q(u) === pM, guaranteeing
        // exact C1 collinear tangency between incoming (pA -> pM) and outgoing (pM -> pB) legs.
        const p1: Pt = {
          x: (pM.x - (1 - u) * (1 - u) * pA.x - u * u * pB.x) / denom,
          y: (pM.y - (1 - u) * (1 - u) * pA.y - u * u * pB.y) / denom,
        }

        const legQuadratic: [Pt, Pt, Pt] =
          autoProp.leg === 'incoming' ? [pA, lerpPt(pA, p1, u), pM] : [pM, lerpPt(p1, pB, u), pB]
        const cubic = quadraticToCubic(legQuadratic[0], legQuadratic[1], legQuadratic[2])
        const curved = buildClippedCubicResult(cubic, srcBox, tgtBox, autoProp.mode, chordMid)
        if (curved) return curved
      }
    }
  }

  // 4. Default: collinear floating straight segment (unchanged for hierarchical propositions).
  const seg = computeConceptMapFloatingSegment(edge, boxLookup, allEdges)
  if (!seg) return null
  return {
    edgePath: `M${seg.startX},${seg.startY} L${seg.endX},${seg.endY}`,
    midX: round1((seg.startX + seg.endX) / 2),
    midY: round1((seg.startY + seg.endY) / 2),
    isCurved: false,
    curveMode: 'straight',
    chordMidX: round1(chordMid.x),
    chordMidY: round1(chordMid.y),
  }
}
