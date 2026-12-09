/**
 * Try-out of interactive mode inside the course builder.
 * The slide stays put. A student window edits a copy and hands it back as 学生 1, 学生 2, …
 */
import { reactive, ref } from 'vue'
import type { LocationQuery } from 'vue-router'

import { trainingCanvasLocation } from '@/composables/training/applyTrainingSnapshot'
import {
  beginInteractEdit,
  finishInteractEdit,
} from '@/composables/training/trainingInteractCanvas'
import type { TrainingCourseStep } from '@/types/training'

const HANDOFF_KEY = 'mg-interact-try-handoff'
const ROSTER_KEY = 'mg-interact-rehearsal-roster'
export const INTERACT_TRY_MESSAGE = 'mg-interact-try'

/** The open window is a builder try-out, not a live class hand-in. */
export const interactRehearsal = ref(false)

export interface RehearsalStudent {
  id: number
  spec: Record<string, unknown>
}

interface RehearsalRoster {
  buckets: Record<string, RehearsalStudent[]>
  stars: Record<string, boolean>
}

function emptyRoster(): RehearsalRoster {
  return { buckets: {}, stars: {} }
}

function readRoster(): RehearsalRoster {
  if (typeof sessionStorage === 'undefined') return emptyRoster()
  try {
    const raw = sessionStorage.getItem(ROSTER_KEY)
    if (!raw) return emptyRoster()
    const parsed = JSON.parse(raw) as { buckets?: unknown; stars?: unknown }
    const roster = emptyRoster()
    if (parsed.buckets && typeof parsed.buckets === 'object') {
      for (const [key, list] of Object.entries(parsed.buckets as Record<string, unknown>)) {
        if (!Array.isArray(list)) continue
        const rows: RehearsalStudent[] = []
        for (const item of list) {
          if (!item || typeof item !== 'object') continue
          const row = item as { id?: unknown; spec?: unknown }
          if (typeof row.id !== 'number' || !row.spec || typeof row.spec !== 'object') continue
          rows.push({ id: row.id, spec: row.spec as Record<string, unknown> })
        }
        if (rows.length) roster.buckets[key] = rows
      }
    }
    if (parsed.stars && typeof parsed.stars === 'object') {
      for (const [key, value] of Object.entries(parsed.stars as Record<string, unknown>)) {
        if (value === true) roster.stars[key] = true
      }
    }
    return roster
  } catch {
    return emptyRoster()
  }
}

const loaded = readRoster()
const buckets = reactive(loaded.buckets)
const stars = reactive(loaded.stars)
let armed = false
let returnStepKey = ''
let listening = false

function remember(): void {
  if (typeof sessionStorage === 'undefined') return
  try {
    sessionStorage.setItem(ROSTER_KEY, JSON.stringify({ buckets, stars }))
  } catch {
    // This tab can keep the list in memory when storage is full.
  }
}

function starKey(stepKey: string, rowKey: string): string {
  return `${stepKey}\u0000${rowKey}`
}

export function rehearsalStarOn(stepKey: string, rowKey: string): boolean {
  return stars[starKey(stepKey, rowKey)] === true
}

export function toggleRehearsalStar(stepKey: string, rowKey: string): void {
  const key = starKey(stepKey, rowKey)
  if (stars[key]) delete stars[key]
  else stars[key] = true
  remember()
}

export function rehearsalStepKey(step: Pick<TrainingCourseStep, 'id' | 'position'>): string {
  return step.id || `pos:${step.position}`
}

export function rehearsalStudents(stepKey: string): RehearsalStudent[] {
  return buckets[stepKey] || []
}

function cloneSpec(spec: Record<string, unknown>): Record<string, unknown> {
  return JSON.parse(JSON.stringify(spec)) as Record<string, unknown>
}

export function addRehearsalStudent(
  stepKey: string,
  spec: Record<string, unknown>
): RehearsalStudent {
  const list = buckets[stepKey] ? [...buckets[stepKey]] : []
  const row: RehearsalStudent = { id: list.length + 1, spec: cloneSpec(spec) }
  buckets[stepKey] = [...list, row]
  remember()
  return row
}

function firstQuery(value: LocationQuery[string]): string {
  if (typeof value === 'string') return value
  if (Array.isArray(value) && typeof value[0] === 'string') return value[0]
  return ''
}

/** Opens the student canvas in another window. Null when the browser blocks it. */
export function openInteractRehearsal(step: TrainingCourseStep): Window | null {
  const type = step.interact_diagram || step.diagram_type || ''
  const target = trainingCanvasLocation('/canvas', type)
  if (!target) return null
  const spec =
    step.diagram_spec && typeof step.diagram_spec === 'object' ? cloneSpec(step.diagram_spec) : null
  const nonce = Date.now().toString(36)
  const url = `/canvas?type=${encodeURIComponent(target.query.type)}&interactTry=1&tryNonce=${nonce}`
  try {
    localStorage.setItem(HANDOFF_KEY, JSON.stringify({ spec, stepKey: rehearsalStepKey(step) }))
  } catch {
    return null
  }
  const popup = window.open(url, 'mg-interact-try', 'popup=yes,width=1200,height=800')
  if (!popup) {
    localStorage.removeItem(HANDOFF_KEY)
    return null
  }
  return popup
}

export function isInteractTryQuery(query: LocationQuery): boolean {
  return firstQuery(query.interactTry) === '1'
}

/** Called once on the student window before the blank canvas paints. */
export function armInteractRehearsal(query: LocationQuery): void {
  if (armed || !isInteractTryQuery(query)) return
  armed = true
  let spec: Record<string, unknown> | null = null
  const raw = localStorage.getItem(HANDOFF_KEY)
  localStorage.removeItem(HANDOFF_KEY)
  sessionStorage.removeItem('mg-interact-try')
  if (raw) {
    try {
      const parsed = JSON.parse(raw) as { spec?: unknown; stepKey?: unknown }
      if (parsed.spec && typeof parsed.spec === 'object') {
        spec = parsed.spec as Record<string, unknown>
      }
      if (typeof parsed.stepKey === 'string') returnStepKey = parsed.stepKey
    } catch {
      spec = null
    }
  }
  interactRehearsal.value = true
  beginInteractEdit(window.location.href, spec, null)
}

export function isInteractTryMessage(data: unknown): data is {
  source: typeof INTERACT_TRY_MESSAGE
  spec: Record<string, unknown>
  stepKey: string
} {
  if (!data || typeof data !== 'object') return false
  const row = data as { source?: unknown; spec?: unknown; stepKey?: unknown }
  return (
    row.source === INTERACT_TRY_MESSAGE &&
    Boolean(row.spec) &&
    typeof row.spec === 'object' &&
    typeof row.stepKey === 'string' &&
    row.stepKey.length > 0
  )
}

function deliverTry(spec: Record<string, unknown>): void {
  if (!returnStepKey) return
  const payload = { source: INTERACT_TRY_MESSAGE, spec: cloneSpec(spec), stepKey: returnStepKey }
  let sent = false
  if (typeof BroadcastChannel !== 'undefined') {
    const channel = new BroadcastChannel(INTERACT_TRY_MESSAGE)
    channel.postMessage(payload)
    channel.close()
    sent = true
  }
  const opener = window.opener as Window | null
  if (!sent && opener && !opener.closed) {
    opener.postMessage(payload, window.location.origin)
  }
}

/** Keeps a handed-in diagram on the slide that opened the try-out. */
export function listenForInteractTries(): void {
  if (listening || typeof window === 'undefined') return
  listening = true
  const take = (data: unknown): void => {
    if (!isInteractTryMessage(data)) return
    addRehearsalStudent(data.stepKey, data.spec)
  }
  window.addEventListener('message', (event: MessageEvent) => {
    if (event.origin !== window.location.origin) return
    take(event.data)
  })
  if (typeof BroadcastChannel === 'undefined') return
  const channel = new BroadcastChannel(INTERACT_TRY_MESSAGE)
  channel.onmessage = (event: MessageEvent) => {
    take(event.data)
  }
}

/** Hands the edited copy back to the course builder and closes this window. */
export function submitInteractRehearsal(spec: Record<string, unknown>): void {
  deliverTry(spec)
  finishInteractEdit()
  interactRehearsal.value = false
  window.close()
}
