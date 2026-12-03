/**
 * Plays per-node entrances on a drawn diagram. The canvas positions each node with
 * `transform`, so motion uses the standalone translate / scale / opacity / clip-path
 * properties. A line fades in once the later of its two animated ends has landed.
 */
import { drawnDiagramLinks } from '@/composables/training/glassesSlideReveal'
import { type TrainingElementMotion, nodeIdOfAnimKey } from '@/config/trainingElementAnims'

const ANIM_ID = 'mg-node-anim'
const EDGE_FADE_MS = 280
const READY_POLL_MS = 100
const READY_LIMIT_MS = 1600
const EASE_OUT = 'cubic-bezier(0.16, 1, 0.3, 1)'

function nodeElement(root: HTMLElement, id: string): HTMLElement | null {
  const node = root.querySelector(`.vue-flow__node[data-id="${CSS.escape(id)}"]`)
  return node instanceof HTMLElement ? node : null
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

function wait(ms: number): Promise<void> {
  return new Promise((resolve) => {
    window.setTimeout(resolve, ms)
  })
}

export function cancelNodeMotions(root: HTMLElement | null): void {
  if (!root) return
  root.querySelectorAll('.vue-flow__node, .vue-flow__edge').forEach((element) => {
    for (const animation of element.getAnimations()) {
      if (animation.id === ANIM_ID) animation.cancel()
    }
  })
}

/** Starts the node entrances. `live` turns false when a newer run replaces this one. */
export async function playNodeMotions(
  root: HTMLElement | null,
  motions: Record<string, TrainingElementMotion>,
  live: () => boolean = () => true
): Promise<void> {
  const nodes = nodeMotions(motions)
  if (!root || !nodes.size) return
  if (window.matchMedia('(prefers-reduced-motion: reduce)').matches) return
  const started = performance.now()
  const ids = [...nodes.keys()]
  while (!ids.some((id) => nodeElement(root, id))) {
    if (performance.now() - started > READY_LIMIT_MS || !live()) return
    await wait(READY_POLL_MS)
  }
  if (!live()) return
  cancelNodeMotions(root)
  const late = performance.now() - started
  for (const [id, motion] of nodes) {
    const element = nodeElement(root, id)
    if (!element) continue
    const { frames, easing } = nodeKeyframes(motion)
    element.animate(frames, {
      id: ANIM_ID,
      delay: Math.max(0, motion.delay - late),
      duration: motion.duration,
      easing,
      fill: 'backwards',
    })
  }
  for (const link of drawnDiagramLinks(root)) {
    const ends = [nodes.get(link.source), nodes.get(link.target)].filter(
      (motion): motion is TrainingElementMotion => Boolean(motion)
    )
    if (!ends.length) continue
    const edge = edgeElement(root, link.id)
    if (!edge) continue
    const landed = Math.max(...ends.map((motion) => motion.delay + motion.duration * 0.6))
    edge.animate([{ opacity: 0 }, { opacity: 1 }], {
      id: ANIM_ID,
      delay: Math.max(0, landed - late),
      duration: EDGE_FADE_MS,
      easing: 'ease',
      fill: 'backwards',
    })
  }
}
