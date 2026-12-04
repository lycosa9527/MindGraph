/**
 * Plays a slide's glasses reveal on the open canvas. Motion uses each shape's
 * current window box, so a fitted diagram stays where it was drawn.
 * The topic expands first, then each surrounding node swooshes in clockwise.
 * A double bubble names itself, enlarges the two topics, then the shared nodes, then the differences.
 * A tree map either brings each category in with its members, or names the categories and then fills each group.
 */
import { builderDiagramSession } from '@/composables/training/builderDiagramBridge'
import {
  type ClockPoint,
  type ShownLink,
  type WindowPoint,
  clockwiseFromTop,
  doubleBubbleRevealOrder,
  doubleBubbleWindowOrder,
  linesBetweenShown,
} from '@/composables/training/glassesPlay'
import { revealBeats } from '@/config/diagramRevealBeats'
import { i18n } from '@/i18n'
import { useDiagramStore } from '@/stores/diagram'
import type { Connection, DiagramNode } from '@/types'
import { readDoubleBubbleIndex, readDoubleBubbleRole } from '@/utils/doubleBubbleMapIdentity'

const SWOOSH_MS = 520
const TOPIC_SCALE = '1.3'
const BUBBLE_SCALE = '1.12'

function roleOf(node: DiagramNode): string {
  const data = node.data
  if (!data || typeof data !== 'object') return ''
  const role = (data as { doubleBubbleRole?: unknown }).doubleBubbleRole
  return typeof role === 'string' ? role : ''
}

function nodeElement(root: HTMLElement, id: string): HTMLElement | null {
  const node = root.querySelector(`.vue-flow__node[data-id="${CSS.escape(id)}"]`)
  return node instanceof HTMLElement ? node : null
}

function centerOf(node: HTMLElement): ClockPoint {
  const rect = node.getBoundingClientRect()
  return { id: '', x: rect.left + rect.width / 2, y: rect.top + rect.height / 2 }
}

/** The drawn shape. The vue-flow node itself keeps the layout translate. */
function faceOf(node: HTMLElement): HTMLElement {
  const face = node.firstElementChild
  return face instanceof HTMLElement ? face : node
}

/** Screen pixels per local pixel, from the shape as it sits in the window. */
function windowScale(element: HTMLElement): number {
  const rect = element.getBoundingClientRect()
  const local = element.offsetWidth
  if (local < 1 || rect.width < 1) return 1
  return rect.width / local
}

function windowPoint(element: HTMLElement): WindowPoint | null {
  const id = element.dataset.id || ''
  if (!id) return null
  const point = centerOf(faceOf(element))
  return { id, x: point.x, y: point.y }
}

function diagramWindow(elements: readonly HTMLElement[]): {
  left: number
  top: number
  width: number
  height: number
} | null {
  let left = Number.POSITIVE_INFINITY
  let top = Number.POSITIVE_INFINITY
  let right = Number.NEGATIVE_INFINITY
  let bottom = Number.NEGATIVE_INFINITY
  for (const element of elements) {
    const rect = faceOf(element).getBoundingClientRect()
    if (rect.width < 1 && rect.height < 1) continue
    left = Math.min(left, rect.left)
    top = Math.min(top, rect.top)
    right = Math.max(right, rect.right)
    bottom = Math.max(bottom, rect.bottom)
  }
  if (!Number.isFinite(left) || right - left < 1 || bottom - top < 1) return null
  return { left, top, width: right - left, height: bottom - top }
}

function wait(ms: number): Promise<void> {
  return new Promise((resolve) => {
    window.setTimeout(resolve, ms)
  })
}

type DrawnSession = {
  nodes: DiagramNode[]
  links: ShownLink[]
}

function linksOf(connections: Connection[] | undefined): ShownLink[] {
  if (!Array.isArray(connections)) return []
  return connections.flatMap((link) => {
    if (!link?.id || !link.source || !link.target) return []
    return [{ id: link.id, source: link.source, target: link.target }]
  })
}

function sessionDrawn(
  session: { data?: { nodes?: DiagramNode[]; connections?: Connection[] } | null } | null,
  root: HTMLElement
): DrawnSession | null {
  const nodes = session?.data?.nodes
  if (!Array.isArray(nodes)) return null
  if (!nodes.some((node) => node.id && nodeElement(root, node.id))) return null
  return { nodes, links: linksOf(session?.data?.connections) }
}

function drawnSession(root: HTMLElement): DrawnSession {
  const bound = sessionDrawn(builderDiagramSession.value, root)
  if (bound) return bound
  return sessionDrawn(useDiagramStore(), root) ?? { nodes: [], links: [] }
}

/** Lines of the diagram drawn inside root, from whichever session painted it. */
export function drawnDiagramLinks(root: HTMLElement): ShownLink[] {
  return drawnSession(root).links
}

async function whenDiagramReady(root: HTMLElement): Promise<DrawnSession> {
  for (let attempt = 0; attempt < 15; attempt += 1) {
    const drawn = drawnSession(root)
    if (drawn.nodes.some((node) => node.id && nodeElement(root, node.id))) return drawn
    await wait(200)
  }
  return drawnSession(root)
}

function clearMotion(node: HTMLElement): void {
  for (const element of new Set([node, faceOf(node)])) {
    element.style.removeProperty('transition')
    element.style.removeProperty('opacity')
    element.style.removeProperty('translate')
    element.style.removeProperty('scale')
    element.style.removeProperty('transform-origin')
    element.style.removeProperty('outline')
    element.style.removeProperty('outline-offset')
  }
}

const LINE_STYLE_ID = 'glasses-reveal-lines-style'

function ensureLineStyle(): void {
  if (document.getElementById(LINE_STYLE_ID)) return
  const style = document.createElement('style')
  style.id = LINE_STYLE_ID
  style.textContent = [
    '.vue-flow.glasses-reveal-lines .vue-flow__edge:not([data-glasses-line="in"]){opacity:0 !important}',
    '.vue-flow.glasses-reveal-lines .vue-flow__edge[data-glasses-line="in"]{opacity:1 !important}',
    '.vue-flow.glasses-reveal-lines .vue-flow__edge:not([data-glasses-line="in"]) .vue-flow__edge-path{stroke-dasharray:1 !important;stroke-dashoffset:1 !important}',
    `.vue-flow.glasses-reveal-lines .vue-flow__edge[data-glasses-line="in"] .vue-flow__edge-path{stroke-dasharray:1 !important;stroke-dashoffset:0 !important;transition:stroke-dashoffset ${SWOOSH_MS}ms ease !important}`,
  ].join('')
  document.head.appendChild(style)
}

function flowSurface(root: HTMLElement): HTMLElement {
  if (root.classList.contains('vue-flow')) return root
  const nested = root.querySelector('.vue-flow')
  return nested instanceof HTMLElement ? nested : root
}

function stampLines(surface: HTMLElement, visible: ReadonlySet<string>): void {
  surface.querySelectorAll('.vue-flow__edge').forEach((edge) => {
    const id = edge.getAttribute('data-id') || ''
    if (visible.has(id)) edge.setAttribute('data-glasses-line', 'in')
    else edge.removeAttribute('data-glasses-line')
    const path = edge.querySelector('.vue-flow__edge-path')
    if (path instanceof Element && path.getAttribute('pathLength') !== '1') {
      path.setAttribute('pathLength', '1')
    }
  })
}

function releaseLines(surface: HTMLElement): void {
  surface.classList.remove('glasses-reveal-lines')
  surface.querySelectorAll('.vue-flow__edge').forEach((edge) => {
    edge.removeAttribute('data-glasses-line')
    const path = edge.querySelector('.vue-flow__edge-path')
    if (path instanceof Element) path.removeAttribute('pathLength')
  })
}

function prepareExpand(node: HTMLElement): void {
  const face = faceOf(node)
  face.style.setProperty('transform-origin', 'center', 'important')
  face.style.setProperty('transition', 'none', 'important')
  face.style.setProperty('opacity', '0', 'important')
  face.style.setProperty('scale', '0.2', 'important')
}

function expandNode(node: HTMLElement): void {
  const face = faceOf(node)
  const ease = `opacity ${SWOOSH_MS}ms ease, scale ${SWOOSH_MS}ms cubic-bezier(0.16, 1, 0.3, 1)`
  face.style.setProperty('transform-origin', 'center', 'important')
  face.style.setProperty('transition', ease, 'important')
  face.style.setProperty('opacity', '1', 'important')
  face.style.setProperty('scale', '1', 'important')
}

function prepareSwoosh(node: HTMLElement, toward: ClockPoint): void {
  const face = faceOf(node)
  const here = centerOf(face)
  const fitted = windowScale(face)
  const dx = ((toward.x - here.x) * 0.55) / fitted
  const dy = ((toward.y - here.y) * 0.55) / fitted
  face.style.setProperty('transform-origin', 'center', 'important')
  face.style.setProperty('transition', 'none', 'important')
  face.style.setProperty('opacity', '0', 'important')
  face.style.setProperty('translate', `${dx}px ${dy}px`, 'important')
  face.style.setProperty('scale', '0.15', 'important')
}

function releaseSwoosh(node: HTMLElement): void {
  const face = faceOf(node)
  const ease = `opacity ${SWOOSH_MS}ms ease, translate ${SWOOSH_MS}ms cubic-bezier(0.16, 1, 0.3, 1), scale ${SWOOSH_MS}ms cubic-bezier(0.16, 1, 0.3, 1)`
  face.style.setProperty('transition', ease, 'important')
  face.style.setProperty('opacity', '1', 'important')
  face.style.setProperty('translate', '0px 0px', 'important')
  face.style.setProperty('scale', '1', 'important')
}

function drawReadyLines(links: ShownLink[], shown: ReadonlySet<string>, drawn: Set<string>): void {
  for (const id of linesBetweenShown(links, shown)) drawn.add(id)
}

async function playClockwise(
  root: HTMLElement,
  nodes: DiagramNode[],
  links: ShownLink[],
  pace: number
): Promise<void> {
  const topics = nodes.filter((node) => node.type === 'topic')
  const bubbles = nodes.filter((node) => node.type === 'bubble')
  const topicEls = topics
    .map((node) => nodeElement(root, node.id))
    .filter((node): node is HTMLElement => node instanceof HTMLElement)
  const bubbleEls = bubbles
    .map((node) => nodeElement(root, node.id))
    .filter((node): node is HTMLElement => node instanceof HTMLElement)
  if (!bubbleEls.length) return
  const origin = topicEls.length
    ? {
        id: 'topic',
        x: topicEls.reduce((sum, node) => sum + centerOf(faceOf(node)).x, 0) / topicEls.length,
        y: topicEls.reduce((sum, node) => sum + centerOf(faceOf(node)).y, 0) / topicEls.length,
      }
    : { id: 'topic', x: 0, y: 0 }
  const points = bubbleEls.map((node) => ({
    ...centerOf(faceOf(node)),
    id: node.dataset.id || '',
  }))
  const order = clockwiseFromTop(points, origin)
  const shown = new Set(topics.map((node) => node.id))
  const drawn = new Set<string>()
  const surface = flowSurface(root)
  ensureLineStyle()
  surface.classList.add('glasses-reveal-lines')
  let frame = window.requestAnimationFrame(function tick() {
    stampLines(surface, drawn)
    frame = window.requestAnimationFrame(tick)
  })
  try {
    for (const node of topicEls) prepareExpand(node)
    for (const node of bubbleEls) prepareSwoosh(node, origin)
    await wait(40)
    for (const node of topicEls) expandNode(node)
    if (topicEls.length) await wait(SWOOSH_MS)
    drawReadyLines(links, shown, drawn)
    for (const id of order) {
      const node = bubbleEls.find((item) => item.dataset.id === id)
      if (!node) continue
      shown.add(id)
      releaseSwoosh(node)
      drawReadyLines(links, shown, drawn)
      await wait(pace)
    }
    await wait(SWOOSH_MS)
    for (const node of [...topicEls, ...bubbleEls]) clearMotion(node)
  } finally {
    window.cancelAnimationFrame(frame)
    releaseLines(surface)
  }
}

function pinMotion(node: HTMLElement, opacity: string, scale: string, transition: string): void {
  const face = faceOf(node)
  face.style.setProperty('transform-origin', 'center', 'important')
  face.style.setProperty('transition', transition, 'important')
  face.style.setProperty('opacity', opacity, 'important')
  face.style.setProperty('scale', scale, 'important')
}

function hideForStage(node: HTMLElement): void {
  pinMotion(node, '0', '0.82', 'none')
}

function enlarge(node: HTMLElement, scale: string): void {
  const ease = `opacity ${SWOOSH_MS}ms ease, scale ${SWOOSH_MS}ms cubic-bezier(0.16, 1, 0.3, 1)`
  pinMotion(node, '1', scale, ease)
}

function mountMapTitle(): HTMLElement {
  document.querySelector('[data-glasses-map-title]')?.remove()
  const title = document.createElement('div')
  title.textContent = String(i18n.global.t('sidebar.diagramType.double_bubble_map'))
  title.setAttribute('data-glasses-map-title', 'double-bubble')
  title.style.position = 'fixed'
  title.style.zIndex = '91'
  title.style.transform = 'translate(-50%, -50%) scale(0.9)'
  title.style.pointerEvents = 'none'
  title.style.color = '#14532d'
  title.style.fontSize = '40px'
  title.style.fontWeight = '600'
  title.style.letterSpacing = '0.2em'
  title.style.opacity = '0'
  title.style.textShadow = '0 0 18px rgba(61, 220, 132, 0.9)'
  title.style.transition = 'opacity 420ms ease, transform 420ms cubic-bezier(0.16, 1, 0.3, 1)'
  document.body.appendChild(title)
  return title
}

function placeTitle(
  title: HTMLElement,
  bounds: { left: number; top: number; width: number; height: number }
): void {
  title.style.left = `${bounds.left + bounds.width / 2}px`
  title.style.top = `${bounds.top + bounds.height / 2}px`
}

async function revealBatch(
  ids: readonly string[],
  root: HTMLElement,
  links: ShownLink[],
  shown: Set<string>,
  drawn: Set<string>
): Promise<void> {
  let arrived = false
  for (const id of ids) {
    const element = nodeElement(root, id)
    if (!element) continue
    shown.add(id)
    enlarge(element, '1')
    arrived = true
  }
  if (arrived) drawReadyLines(links, shown, drawn)
}

async function playBeats(
  root: HTMLElement,
  links: ShownLink[],
  pace: number,
  beats: readonly (readonly string[])[]
): Promise<void> {
  const ids = beats.flat()
  const elements = ids
    .map((id) => nodeElement(root, id))
    .filter((node): node is HTMLElement => node instanceof HTMLElement)
  if (!elements.length) return
  const shown = new Set<string>()
  const drawn = new Set<string>()
  const surface = flowSurface(root)
  ensureLineStyle()
  surface.classList.add('glasses-reveal-lines')
  let frame = window.requestAnimationFrame(function tick() {
    stampLines(surface, drawn)
    frame = window.requestAnimationFrame(tick)
  })
  try {
    for (const node of elements) hideForStage(node)
    await wait(40)
    for (const beat of beats) {
      if (!beat.length) continue
      await revealBatch(beat, root, links, shown, drawn)
      await wait(pace)
    }
    await wait(SWOOSH_MS)
  } finally {
    window.cancelAnimationFrame(frame)
    releaseLines(surface)
    for (const node of elements) clearMotion(node)
  }
}

async function revealIds(
  ids: string[],
  nodes: DiagramNode[],
  root: HTMLElement,
  links: ShownLink[],
  shown: Set<string>,
  drawn: Set<string> | null,
  scale: string,
  stagger: number
): Promise<void> {
  for (const id of ids) {
    const source = nodes.find((node) => node.id === id)
    const element = source ? nodeElement(root, source.id) : null
    if (!element) continue
    shown.add(id)
    enlarge(element, scale)
    if (drawn) drawReadyLines(links, shown, drawn)
    await wait(stagger)
  }
}

async function playDoubleBubble(
  root: HTMLElement,
  nodes: DiagramNode[],
  links: ShownLink[],
  pace: number
): Promise<void> {
  const topics = nodes.filter((node) => node.type === 'topic')
  const topicEls = topics
    .map((node) => nodeElement(root, node.id))
    .filter((node): node is HTMLElement => node instanceof HTMLElement)
  const staged = nodes.flatMap((node) => {
    const role = readDoubleBubbleRole(node)
    if (!role) return []
    return [{ id: node.id, role, index: readDoubleBubbleIndex(node) }]
  })
  const roleEls = staged
    .map((node) => nodeElement(root, node.id))
    .filter((node): node is HTMLElement => node instanceof HTMLElement)
  const topicPoints = topicEls.flatMap((element) => {
    const point = windowPoint(element)
    return point ? [point] : []
  })
  const bubblePoints = roleEls.flatMap((element) => {
    const point = windowPoint(element)
    return point ? [point] : []
  })
  const order =
    doubleBubbleWindowOrder(topicPoints, bubblePoints) ?? doubleBubbleRevealOrder(staged)
  if (!topicEls.length && !roleEls.length) return
  const shown = new Set<string>()
  const drawn = new Set<string>()
  const surface = flowSurface(root)
  const title = mountMapTitle()
  const cast = [...topicEls, ...roleEls]
  ensureLineStyle()
  surface.classList.add('glasses-reveal-lines')
  let frame = window.requestAnimationFrame(function tick() {
    const bounds = diagramWindow(cast)
    if (bounds) placeTitle(title, bounds)
    stampLines(surface, drawn)
    frame = window.requestAnimationFrame(tick)
  })
  const stagger = Math.min(220, Math.max(120, pace))
  try {
    for (const node of cast) hideForStage(node)
    await wait(40)
    title.style.opacity = '1'
    title.style.transform = 'translate(-50%, -50%) scale(1)'
    await wait(980)
    title.style.opacity = '0'
    title.style.transform = 'translate(-50%, -50%) scale(1.04)'
    await wait(280)
    for (const node of topicEls) enlarge(node, TOPIC_SCALE)
    for (const node of topics) shown.add(node.id)
    drawReadyLines(links, shown, drawn)
    await wait(SWOOSH_MS + 240)
    await revealIds(order.similarities, nodes, root, links, shown, drawn, BUBBLE_SCALE, stagger)
    await wait(180)
    await revealIds(order.differences, nodes, root, links, shown, drawn, BUBBLE_SCALE, stagger)
    await wait(SWOOSH_MS)
    for (const node of cast) enlarge(node, '1')
    await wait(SWOOSH_MS)
  } finally {
    window.cancelAnimationFrame(frame)
    title.remove()
    releaseLines(surface)
    for (const node of cast) clearMotion(node)
  }
}

async function playHighlight(root: HTMLElement, nodes: DiagramNode[], pace: number): Promise<void> {
  const chosen = nodes.filter((node) => roleOf(node) === 'similarity')
  const bubbles = chosen.length ? chosen : nodes.filter((node) => node.type === 'bubble')
  const elements = bubbles
    .map((node) => nodeElement(root, node.id))
    .filter((node): node is HTMLElement => node instanceof HTMLElement)
  for (const node of elements) {
    const face = faceOf(node)
    face.style.setProperty('transform-origin', 'center', 'important')
    face.style.setProperty('transition', 'scale 280ms ease, outline-color 280ms ease', 'important')
    face.style.setProperty('outline', '3px solid #16a34a', 'important')
    face.style.setProperty('outline-offset', '6px', 'important')
    face.style.setProperty('scale', '1.08', 'important')
  }
  await wait(Math.round(pace * 1.2))
  for (const node of elements) faceOf(node).style.setProperty('scale', '1', 'important')
  await wait(pace * 3)
  for (const node of elements) clearMotion(node)
}

export async function playGlassesReveal(
  root: HTMLElement,
  reveal: string,
  pace = 280
): Promise<void> {
  if (window.matchMedia('(prefers-reduced-motion: reduce)').matches) return
  const drawn = await whenDiagramReady(root)
  const gap = Math.min(800, Math.max(160, pace))
  const beats = revealBeats(reveal, drawn.nodes, drawn.links)
  if (beats) {
    await playBeats(root, drawn.links, gap, beats)
    return
  }
  if (reveal !== 'clockwise' && reveal !== 'highlight' && reveal !== 'stages') return
  if (reveal === 'stages') {
    await playDoubleBubble(root, drawn.nodes, drawn.links, gap)
    return
  }
  if (reveal === 'clockwise') {
    await playClockwise(root, drawn.nodes, drawn.links, gap)
    return
  }
  await playHighlight(root, drawn.nodes, gap)
}
