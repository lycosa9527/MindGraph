import { type MaybeRefOrGetter, nextTick, onUnmounted, shallowRef, toValue, watch } from 'vue'

import '@/components/training/trainingElementAnim.css'
import {
  elementAnimShift,
  elementMotionMap,
  elementMotionSpan,
  interactionAutoplays,
  isExitAnimEffect,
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
 * Plays a slide's animations while `enabled`. An animation set to click waits for
 * `advance()`. The slide is settled once every click has been played out.
 */
export function useElementAnims(
  stepKey: MaybeRefOrGetter<string | number>,
  step: MaybeRefOrGetter<TrainingCourseStep | null | undefined>,
  enabled: MaybeRefOrGetter<boolean>,
  previewTick: MaybeRefOrGetter<number> = 0,
  stage: MaybeRefOrGetter<HTMLElement | null> = null
) {
  const motions = shallowRef<Record<string, TrainingElementMotion>>({})
  const settled = shallowRef(false)
  /** Click group played last; 0 is the slide as it opens. */
  const built = shallowRef(0)
  let build = 0
  let timer = 0
  let generation = 0
  let layoutTimer = 0
  let layoutObserver: ResizeObserver | null = null
  let waiters: Array<(size: { width: number; height: number } | null) => void> = []
  let playedRoot: HTMLElement | null = null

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

  /** Clears the slide's motions and returns them, shifted for the stage size. */
  async function restart(
    ticket: number
  ): Promise<{ root: HTMLElement | null; map: Record<string, TrainingElementMotion> } | null> {
    window.clearTimeout(timer)
    stopLayoutWait(null)
    settled.value = false
    motions.value = {}
    const root = toValue(stage)
    cancelNodeMotions(root)
    const size = await laidOutSize(root)
    if (ticket !== generation) return null
    const shift = elementAnimShift(
      size?.width ?? window.innerWidth,
      size?.height ?? window.innerHeight
    )
    const current = toValue(step)
    const clicks = Boolean(current && toValue(enabled) && !interactionAutoplays(current))
    const raw = current ? elementMotionMap(current, { clicks }) : {}
    const map: Record<string, TrainingElementMotion> = {}
    for (const [id, motion] of Object.entries(raw)) {
      if (motion) map[id] = { ...motion, dx: shift.dx, dy: shift.dy }
    }
    playedRoot = root
    return { root, map }
  }

  async function play(): Promise<void> {
    const ticket = (generation += 1)
    const ready = await restart(ticket)
    if (!ready) return
    const stamped: Record<string, TrainingElementMotion> = {}
    for (const [id, motion] of Object.entries(ready.map)) {
      stamped[id] = { ...motion, waiting: Boolean(motion.click) }
    }
    build = 0
    built.value = 0
    motions.value = stamped
    void playNodeMotions(ready.root, stamped, () => ticket === generation)
    finishWhenQuiet(ticket, stamped, 0)
  }

  /**
   * Shows the slide with every click group up to `target` already played, without motion.
   * Later groups wait for their click again. Exits that already ran stay gone.
   */
  async function showBuilt(target: number): Promise<void> {
    const ticket = (generation += 1)
    const ready = await restart(ticket)
    if (!ready) return
    const groups = Object.values(ready.map).map((motion) => motion.click ?? 0)
    const reached = Math.min(Math.max(0, target), Math.max(0, ...groups))
    const held: Record<string, TrainingElementMotion> = {}
    for (const [id, motion] of Object.entries(ready.map)) {
      if ((motion.click ?? 0) > reached) held[id] = { ...motion, waiting: true }
      else if (isExitAnimEffect(motion.effect)) held[id] = { ...motion, delay: 0, duration: 0 }
    }
    build = reached
    built.value = reached
    motions.value = held
    void playNodeMotions(ready.root, held, () => ticket === generation)
    finishWhenQuiet(ticket, held, -1)
  }

  /** Takes back the last click group; false when the slide is as it opened. */
  function retreat(): boolean {
    if (build <= 0) return false
    const current = toValue(step)
    const groups = current
      ? Object.values(elementMotionMap(current, { clicks: true })).map(
          (motion) => motion?.click ?? 0
        )
      : []
    const earlier = groups.filter((click) => click < build)
    void showBuilt(earlier.length ? Math.max(...earlier) : 0)
    return true
  }

  /** Settled once no click is still waiting and the group just started has finished. */
  function finishWhenQuiet(
    ticket: number,
    map: Record<string, TrainingElementMotion>,
    group: number
  ): void {
    window.clearTimeout(timer)
    if (Object.values(map).some((motion) => motion.waiting)) {
      settled.value = false
      return
    }
    const playing: Record<string, TrainingElementMotion> = {}
    for (const [id, motion] of Object.entries(map)) {
      if ((motion.click ?? 0) === group) playing[id] = motion
    }
    const span = elementMotionSpan(playing)
    if (!span) {
      settled.value = true
      return
    }
    settled.value = false
    timer = window.setTimeout(() => {
      if (ticket !== generation) return
      motions.value = toValue(enabled) ? exitsOnly(motions.value) : {}
      settled.value = true
    }, span + 40)
  }

  /** Elements that played an exit keep its end state; everything else drops its motion. */
  function exitsOnly(
    map: Record<string, TrainingElementMotion>
  ): Record<string, TrainingElementMotion> {
    const kept: Record<string, TrainingElementMotion> = {}
    for (const [id, motion] of Object.entries(map)) {
      if (isExitAnimEffect(motion.effect)) kept[id] = motion
    }
    return kept
  }

  /** Starts the next click group; false when none is left on this slide. */
  function advance(): boolean {
    const current = motions.value
    const pending = Object.values(current)
      .map((motion) => motion.click ?? 0)
      .filter((click) => click > build)
    if (!pending.length) return false
    build = Math.min(...pending)
    built.value = build
    const next: Record<string, TrainingElementMotion> = {}
    for (const [id, motion] of Object.entries(current)) {
      next[id] = { ...motion, waiting: (motion.click ?? 0) > build }
    }
    motions.value = next
    const released: Record<string, TrainingElementMotion> = {}
    for (const [id, motion] of Object.entries(next)) {
      if ((motion.click ?? 0) === build) released[id] = motion
    }
    const ticket = generation
    void playNodeMotions(playedRoot, released, () => ticket === generation, true)
    finishWhenQuiet(ticket, next, build)
    return true
  }

  watch(
    () => (toValue(enabled) ? `1:${String(toValue(stepKey))}` : '0'),
    (token, previous) => {
      if (!toValue(enabled)) {
        generation += 1
        window.clearTimeout(timer)
        motions.value = {}
        settled.value = false
        cancelNodeMotions(toValue(stage))
        return
      }
      if (previous == null || token !== previous) void play()
    },
    { immediate: true }
  )

  watch(
    () => toValue(previewTick),
    (value, previous) => {
      if (previous == null || value === previous) return
      const waiting = Object.values(motions.value).some((motion) => motion.waiting)
      if (waiting && advance()) return
      void play()
    }
  )

  onUnmounted(() => {
    generation += 1
    stopLayoutWait(null)
    window.clearTimeout(timer)
  })

  return { motions, advance, settled, built, retreat, showBuilt }
}
