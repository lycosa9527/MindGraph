/**
 * Bind Kubai hover motion to existing sidebar nav icons.
 * Artwork, fill, and colour stay on the current SVGs; only transform
 * motion runs, and only while the pointer is over the nav row.
 */
import { type Ref, onBeforeUnmount, watch } from 'vue'

import { type KubaiController, type KubaiIconData, animate, bindTrigger } from 'kubai-icons/runtime'

const SVG_NS = 'http://www.w3.org/2000/svg'

type NavMotionName = 'mindgraph' | 'mindmate' | 'learning-space' | 'library' | 'nav'

/**
 * Kubai accepts `on: 'all'` or a layer list. A bare layer name such as
 * `'book'` is not valid: the runtime calls `.map` on every other `on` value.
 */
type NavMotionOn = 'all' | string[] | string[][]

interface NavMotionFx {
  t: 'bounce' | 'keys'
  on: NavMotionOn
  o: [number, number]
  amp?: number
  by?: boolean
  stagger?: number
  s?: number[]
  ms?: number
}

interface NavMotionLine {
  w: Record<string, unknown>
  fx: NavMotionFx | NavMotionFx[]
}

const MOTION: Record<NavMotionName, NavMotionLine> = {
  mindgraph: {
    w: {},
    fx: { t: 'bounce', on: 'all', o: [12, 22], amp: 1.2 },
  },
  mindmate: {
    w: {},
    fx: {
      t: 'keys',
      on: [['back'], ['front']],
      by: true,
      stagger: 140,
      s: [1.08, 1],
      ms: 220,
      o: [12, 12],
    },
  },
  'learning-space': {
    w: {},
    fx: [
      { t: 'bounce', on: ['book'], o: [12, 22], amp: 0.55 },
      { t: 'keys', on: ['sparkle'], o: [19, 4], s: [0.78, 1.12] },
    ],
  },
  library: {
    w: {},
    fx: { t: 'bounce', on: 'all', o: [16, 27], amp: 0.7 },
  },
  nav: {
    w: {},
    fx: { t: 'bounce', on: 'all', o: [12, 22], amp: 1.15 },
  },
}

interface BoundMotion {
  unbind: () => void
  controller: KubaiController
}

function motionName(svg: SVGSVGElement): NavMotionName {
  const named = svg.getAttribute('data-nav-motion')
  if (
    named === 'mindgraph' ||
    named === 'mindmate' ||
    named === 'learning-space' ||
    named === 'library'
  ) {
    return named
  }
  return 'nav'
}

function wrapLooseArtwork(svg: SVGSVGElement): void {
  if (svg.querySelector('[data-l]')) {
    return
  }
  const group = document.createElementNS(SVG_NS, 'g')
  group.setAttribute('data-l', 'all')
  const moving: ChildNode[] = []
  svg.childNodes.forEach((node) => {
    if (node instanceof Element && node.tagName.toLowerCase() === 'defs') {
      return
    }
    moving.push(node)
  })
  moving.forEach((node) => {
    group.appendChild(node)
  })
  svg.appendChild(group)
}

function lineIcon(name: NavMotionName): KubaiIconData {
  return {
    name,
    markup: '',
    style: 'line',
    tap: false,
    line: MOTION[name],
  }
}

function bindIcon(item: Element, svg: SVGSVGElement): BoundMotion {
  wrapLooseArtwork(svg)
  svg.setAttribute('data-variant', 'fill')
  const icon = lineIcon(motionName(svg))
  const controller = animate(svg, icon, { variant: 'fill' })
  const unbind = bindTrigger(item, controller, icon)
  return { unbind, controller }
}

function collectNavIcons(root: HTMLElement): Array<{ item: Element; svg: SVGSVGElement }> {
  const found: Array<{ item: Element; svg: SVGSVGElement }> = []
  root.querySelectorAll('.nav-item').forEach((item) => {
    const svg = item.querySelector(':scope > svg.nav-icon')
    if (svg instanceof SVGSVGElement) {
      found.push({ item, svg })
    }
  })
  return found
}

export function useSidebarNavIconMotion(root: Ref<HTMLElement | null>): void {
  const bound = new Map<SVGSVGElement, BoundMotion>()
  let observer: MutationObserver | null = null
  let frame = 0

  const clear = (): void => {
    bound.forEach((entry) => {
      entry.unbind()
      entry.controller.destroy()
    })
    bound.clear()
  }

  const sync = (): void => {
    const el = root.value
    if (!el) {
      clear()
      return
    }
    const live = new Set<SVGSVGElement>()
    collectNavIcons(el).forEach(({ item, svg }) => {
      live.add(svg)
      if (bound.has(svg)) {
        return
      }
      bound.set(svg, bindIcon(item, svg))
    })
    bound.forEach((entry, svg) => {
      if (live.has(svg)) {
        return
      }
      entry.unbind()
      entry.controller.destroy()
      bound.delete(svg)
    })
  }

  const schedule = (): void => {
    if (frame) {
      return
    }
    frame = requestAnimationFrame(() => {
      frame = 0
      sync()
    })
  }

  const attach = (el: HTMLElement | null): void => {
    observer?.disconnect()
    observer = null
    if (!el) {
      clear()
      return
    }
    observer = new MutationObserver(schedule)
    observer.observe(el, { childList: true, subtree: true })
    sync()
  }

  watch(
    root,
    (el) => {
      attach(el)
    },
    { immediate: true }
  )

  onBeforeUnmount(() => {
    observer?.disconnect()
    if (frame) {
      cancelAnimationFrame(frame)
    }
    clear()
  })
}
