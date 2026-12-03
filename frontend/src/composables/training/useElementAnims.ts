import { type MaybeRefOrGetter, nextTick, onUnmounted, shallowRef, toValue, watch } from 'vue'

import '@/components/training/trainingElementAnim.css'
import {
  elementAnimShift,
  elementMotionMap,
  elementMotionSpan,
} from '@/config/trainingElementAnims'
import type { TrainingElementMotion } from '@/config/trainingElementAnims'
import type { TrainingCourseStep } from '@/types/training'

import { cancelNodeMotions, playNodeMotions } from './trainingNodeAnims'

function nextFrame(): Promise<void> {
  return new Promise((resolve) => {
    window.requestAnimationFrame(() => resolve())
  })
}

function readLayout(el: HTMLElement | null): { width: number; height: number } | null {
  if (!el || !el.isConnected) return null
  const width = el.offsetWidth
  const height = el.offsetHeight
  if (width < 2 || height < 2) return null
  return { width, height }
}

/**
 * Plays a slide's animations when it opens. In a slideshow (`clicks`), "on click" groups
 * wait for `advance()` and the slide keeps its end state, so exited objects stay gone.
 */
export function useElementAnims(
  stepKey: MaybeRefOrGetter<string | number>,
  step: MaybeRefOrGetter<TrainingCourseStep | null | undefined>,
  enabled: MaybeRefOrGetter<boolean>,
  previewTick: MaybeRefOrGetter<number> = 0,
  stage: MaybeRefOrGetter<HTMLElement | null> = null,
  clicks: MaybeRefOrGetter<boolean> = false
) {
  const motions = shallowRef<Record<string, TrainingElementMotion>>({})
  let build = 0
  let timer = 0
  let generation = 0
  let sawStep = false
  let layoutTimer = 0
  let layoutObserver: ResizeObserver | null = null
  let waiters: Array<(size: { width: number; height: number } | null) => void> = []

  function stopLayoutWait(size: { width: number; height: number } | null): void {
    window.clearTimeout(layoutTimer)
    layoutObserver?.disconnect()
    layoutObserver = null
    const pending = waiters
    waiters = []
    for (const resolve of pending) resolve(size)
  }

  function waitForLayout(el: HTMLElement): Promise<{ width: number; height: number } | null> {
    const ready = readLayout(el)
    if (ready) return Promise.resolve(ready)
    return new Promise((resolve) => {
      waiters.push(resolve)
      if (layoutObserver) return
      layoutObserver = new ResizeObserver(() => {
        const size = readLayout(el)
        if (size) stopLayoutWait(size)
      })
      layoutObserver.observe(el)
      layoutTimer = window.setTimeout(() => stopLayoutWait(readLayout(el)), 480)
    })
  }

  async function laidOutSize(
    el: HTMLElement | null
  ): Promise<{ width: number; height: number } | null> {
    await nextTick()
    await nextFrame()
    const ready = readLayout(el)
    if (ready || !el) return ready
    return waitForLayout(el)
  }

  async function play(): Promise<void> {
    const ticket = (generation += 1)
    window.clearTimeout(timer)
    stopLayoutWait(null)
    motions.value = {}
    const root = toValue(stage)
    cancelNodeMotions(root)
    const size = await laidOutSize(root)
    if (ticket !== generation) return
    const shift = elementAnimShift(
      size?.width ?? window.innerWidth,
      size?.height ?? window.innerHeight
    )
    const current = toValue(step)
    const held = toValue(clicks)
    const map = current ? elementMotionMap(current, { clicks: held }) : {}
    const stamped: Record<string, TrainingElementMotion> = {}
    for (const id of Object.keys(map)) {
      const motion = map[id]
      if (!motion) continue
      stamped[id] = { ...motion, dx: shift.dx, dy: shift.dy, waiting: Boolean(motion.click) }
    }
    build = 0
    motions.value = stamped
    void playNodeMotions(root, stamped, () => ticket === generation)
    if (held) return
    const span = elementMotionSpan(stamped)
    if (!span) return
    timer = window.setTimeout(() => {
      if (ticket !== generation) return
      motions.value = {}
    }, span + 40)
  }

  /** Starts the next click group; false when none is left on this slide. */
  function advance(): boolean {
    const current = motions.value
    const pending = Object.values(current)
      .map((motion) => motion.click ?? 0)
      .filter((click) => click > build)
    if (!pending.length) return false
    build = Math.min(...pending)
    const next: Record<string, TrainingElementMotion> = {}
    for (const [id, motion] of Object.entries(current)) {
      next[id] = { ...motion, waiting: (motion.click ?? 0) > build }
    }
    motions.value = next
    return true
  }

  watch(
    () => String(toValue(stepKey)),
    () => {
      if (!sawStep) {
        sawStep = true
        return
      }
      if (!toValue(enabled)) return
      void play()
    },
    { immediate: true }
  )

  watch(
    () => toValue(previewTick),
    (value, previous) => {
      if (previous == null || value === previous) return
      void play()
    }
  )

  onUnmounted(() => {
    generation += 1
    stopLayoutWait(null)
    window.clearTimeout(timer)
  })

  return { motions, advance }
}
