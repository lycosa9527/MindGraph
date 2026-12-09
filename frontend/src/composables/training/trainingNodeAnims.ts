/**
 * Plays per-node entrances on a drawn diagram. The canvas positions each node with
 * `transform`, so motion uses the standalone translate / scale / opacity / clip-path
 * properties. A line fades in once the later of its two animated ends has landed.
 */
import { drawnDiagramLinks } from '@/composables/training/glassesSlideReveal'
import { chromeElement } from '@/composables/training/trainingChromeTarget'
import { type TrainingElementMotion, nodeIdOfAnimKey } from '@/config/trainingElementAnims'
import { galleryCardType } from '@/config/trainingGalleryCards'

const ANIM_ID = 'mg-node-anim'
const EDGE_FADE_MS = 280
const READY_POLL_MS = 100
const READY_LIMIT_MS = 1600
const EASE_OUT = 'cubic-bezier(0.16, 1, 0.3, 1)'
const ringTimers = new Set<number>()
let ringGeneration = 0

function nodeElement(root: HTMLElement, id: string): HTMLElement | null {
  const card = galleryCardType(id)
  if (card) {
    const found = root.querySelector(`[data-training-target="diagram-${CSS.escape(card)}"]`)
    return found instanceof HTMLElement ? found : null
  }
  const node = root.querySelector(`.vue-flow__node[data-id="${CSS.escape(id)}"]`)
  return node instanceof HTMLElement ? node : null
}

/**
 * Gallery cards are already on screen. Pulse grows, shrinks, then grows again.
 * Ring is painted in CSS after the same pulse. Other effects are short entrances.
 */
function cardKeyframes(effect: string): { frames: Keyframe[]; easing: string } | null {
  switch (effect) {
    case 'pulse':
      return {
        frames: [
          { scale: '1', offset: 0 },
          { scale: '1.2', offset: 0.35 },
          { scale: '0.92', offset: 0.64 },
          { scale: '1.12', offset: 1 },
        ],
        easing: 'ease-in-out',
      }
    case 'zoom':
      return { frames: [{ scale: '1' }, { scale: '1.16' }], easing: EASE_OUT }
    case 'fade':
      return { frames: [{ opacity: 0 }, { opacity: 1 }], easing: 'ease' }
    case 'fly':
      return {
        frames: [
          { opacity: 0, translate: '-28px 0px' },
          { opacity: 1, translate: '0px 0px' },
        ],
        easing: EASE_OUT,
      }
    case 'float':
      return {
        frames: [
          { opacity: 0, translate: '0px 24px' },
          { opacity: 1, translate: '0px 0px' },
        ],
        easing: EASE_OUT,
      }
    case 'teeter':
      return {
        frames: [
          { rotate: '0deg', offset: 0 },
          { rotate: '-5deg', offset: 0.2 },
          { rotate: '4deg', offset: 0.45 },
          { rotate: '-3deg', offset: 0.7 },
          { rotate: '0deg', offset: 1 },
        ],
        easing: 'ease-in-out',
      }
    case 'box':
      return {
        frames: [{ boxShadow: '0 0 0 0 rgba(202, 138, 4, 0)' }, { boxShadow: '0 0 0 3px #ca8a04' }],
        easing: 'ease',
      }
    default:
      return null
  }
}

function clearGalleryRings(root: HTMLElement): void {
  ringGeneration += 1
  for (const timer of ringTimers) window.clearTimeout(timer)
  ringTimers.clear()
  root.querySelectorAll('.is-gallery-ring').forEach((element) => {
    if (!(element instanceof HTMLElement)) return
    element.classList.remove('is-gallery-ring')
    element.style.removeProperty('--gallery-pop-ms')
  })
}

function playGalleryRing(
  element: HTMLElement,
  motion: TrainingElementMotion,
  late: number,
  live: () => boolean
): void {
  const generation = ringGeneration
  const timer = window.setTimeout(
    () => {
      ringTimers.delete(timer)
      if (!live() || generation !== ringGeneration) return
      element.style.setProperty('--gallery-pop-ms', `${motion.duration}ms`)
      element.classList.add('is-gallery-ring')
    },
    Math.max(0, motion.delay - late)
  )
  ringTimers.add(timer)
}

function edgeElement(root: HTMLElement, id: string): Element | null {
  return root.querySelector(`.vue-flow__edge[data-id="${CSS.escape(id)}"]`)
}

function nodeKeyframes(motion: TrainingElementMotion): { frames: Keyframe[]; easing: string } {
  const dx = motion.dx ?? 48
  const dy = motion.dy ?? 32
  switch (motion.effect) {
    case 'appear':
      return {
        frames: [{ opacity: 0 }, { opacity: 0, offset: 0.7 }, { opacity: 1 }],
        easing: 'linear',
      }
    case 'fly':
      return {
        frames: [
          { opacity: 0, translate: `${-dx}px 0px` },
          { opacity: 1, translate: '0px 0px' },
        ],
        easing: EASE_OUT,
      }
    case 'float':
      return {
        frames: [
          { opacity: 0, translate: `0px ${dy}px` },
          { opacity: 1, translate: '0px 0px' },
        ],
        easing: EASE_OUT,
      }
    case 'zoom':
    case 'box':
      return {
        frames: [
          { opacity: 0, scale: '0.35' },
          { opacity: 1, scale: '1' },
        ],
        easing: EASE_OUT,
      }
    case 'wipe':
      return {
        frames: [{ clipPath: 'inset(0 100% 0 0)' }, { clipPath: 'inset(0)' }],
        easing: 'ease-out',
      }
    case 'blinds':
      return {
        frames: [{ clipPath: 'inset(0 0 100% 0)' }, { clipPath: 'inset(0)' }],
        easing: 'ease-out',
      }
    default:
      return { frames: [{ opacity: 0 }, { opacity: 1 }], easing: 'ease' }
  }
}

function nodeMotions(
  motions: Record<string, TrainingElementMotion>
): Map<string, TrainingElementMotion> {
  const nodes = new Map<string, TrainingElementMotion>()
  for (const [key, motion] of Object.entries(motions)) {
    const nodeId = nodeIdOfAnimKey(key)
    if (nodeId) nodes.set(nodeId, motion)
  }
  return nodes
}

function chromeMotions(
  motions: Record<string, TrainingElementMotion>
): Map<string, TrainingElementMotion> {
  const controls = new Map<string, TrainingElementMotion>()
  for (const [key, motion] of Object.entries(motions)) {
    if (key.startsWith('chrome:')) controls.set(key, motion)
  }
  return controls
}

function wait(ms: number): Promise<void> {
  return new Promise((resolve) => {
    window.setTimeout(resolve, ms)
  })
}

function cancelOwn(element: Element): void {
  for (const animation of element.getAnimations()) {
    if (animation.id === ANIM_ID) animation.cancel()
  }
}

/** Parks an entrance on its first frame until its click releases it. */
function holdHidden(element: Element, frame: Keyframe): void {
  cancelOwn(element)
  element.animate([frame, frame], { id: ANIM_ID, duration: 1, fill: 'both' }).pause()
}

export function cancelNodeMotions(root: HTMLElement | null): void {
  if (!root) return
  clearGalleryRings(root)
  root
    .querySelectorAll(
      '.vue-flow__node, .vue-flow__edge, [data-training-target^="diagram-"], button, [role="tab"], .mm-btn'
    )
    .forEach(cancelOwn)
}

/**
 * Starts the node entrances. Entrances still waiting for a click stay hidden.
 * `live` turns false when a newer run replaces this one.
 */
export async function playNodeMotions(
  root: HTMLElement | null,
  motions: Record<string, TrainingElementMotion>,
  live: () => boolean = () => true,
  keep = false
): Promise<void> {
  const nodes = nodeMotions(motions)
  const controls = chromeMotions(motions)
  if (!root || (nodes.size === 0 && controls.size === 0)) return
  if (window.matchMedia('(prefers-reduced-motion: reduce)').matches) return
  const started = performance.now()
  const ids = [...nodes.keys()]
  while (nodes.size > 0 && !ids.some((id) => nodeElement(root, id))) {
    if (performance.now() - started > READY_LIMIT_MS || !live()) break
    await wait(READY_POLL_MS)
  }
  if (!live()) return
  if (!keep) cancelNodeMotions(root)
  const late = performance.now() - started
  for (const [id, motion] of controls) {
    const element = chromeElement(root, id)
    if (!element || motion.waiting) continue
    const card = cardKeyframes(motion.effect) ?? cardKeyframes('zoom')
    if (!card) continue
    element.animate(card.frames, {
      id: ANIM_ID,
      delay: Math.max(0, motion.delay - late),
      duration: motion.duration,
      easing: card.easing,
      fill: 'both',
    })
  }
  for (const [id, motion] of nodes) {
    const element = nodeElement(root, id)
    if (!element) continue
    const card = cardKeyframes(galleryCardType(id) ? motion.effect : '')
    if (motion.waiting) {
      if (!card && !galleryCardType(id)) holdHidden(element, nodeKeyframes(motion).frames[0] ?? {})
      continue
    }
    if (galleryCardType(id) && motion.effect === 'ring') {
      playGalleryRing(element, motion, late, live)
      continue
    }
    const { frames, easing } = card ?? nodeKeyframes(motion)
    cancelOwn(element)
    element.animate(frames, {
      id: ANIM_ID,
      delay: Math.max(0, motion.delay - late),
      duration: motion.duration,
      easing,
      fill: card ? 'both' : 'backwards',
    })
  }
  for (const link of drawnDiagramLinks(root)) {
    const ends = [nodes.get(link.source), nodes.get(link.target)].filter(
      (motion): motion is TrainingElementMotion => Boolean(motion)
    )
    if (!ends.length) continue
    const edge = edgeElement(root, link.id)
    if (!edge) continue
    if (ends.some((motion) => motion.waiting)) {
      holdHidden(edge, { opacity: 0 })
      continue
    }
    const landed = Math.max(...ends.map((motion) => motion.delay + motion.duration * 0.6))
    cancelOwn(edge)
    edge.animate([{ opacity: 0 }, { opacity: 1 }], {
      id: ANIM_ID,
      delay: Math.max(0, landed - late),
      duration: EDGE_FADE_MS,
      easing: 'ease',
      fill: 'backwards',
    })
  }
}
