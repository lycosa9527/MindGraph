import { type InsertShapeForm, insertShapeForm, insertShapeLabelKey } from '@/config/trainingInsert'
import type {
  TrainingAnimEffect,
  TrainingAnimStart,
  TrainingCourseStep,
  TrainingOverlayAnim,
  TrainingStepOverlay,
  TrainingTopicOption,
} from '@/types/training'

export const TRAINING_ANIM_EFFECTS = [
  'none',
  'appear',
  'fade',
  'fly',
  'wipe',
  'blinds',
  'zoom',
  'float',
  'box',
  'pulse',
  'spin',
  'teeter',
  'fadeOut',
  'flyOut',
  'zoomOut',
] as const satisfies readonly TrainingAnimEffect[]

const EXIT_EFFECTS: ReadonlySet<TrainingAnimEffect> = new Set(['fadeOut', 'flyOut', 'zoomOut'])

/** True when the element ends hidden, so it must stay hidden once the slide settles. */
export function isExitAnimEffect(effect: TrainingAnimEffect): boolean {
  return EXIT_EFFECTS.has(effect)
}

/** Entrances only: diagram nodes cannot take emphasis or exit effects. */
export const TRAINING_NODE_ANIM_EFFECTS: readonly TrainingAnimEffect[] = [
  'none',
  'appear',
  'fade',
  'fly',
  'wipe',
  'blinds',
  'zoom',
  'float',
  'box',
]

export const TRAINING_ANIM_STARTS: readonly TrainingAnimStart[] = ['click', 'with', 'after']

const START_LABEL: Record<TrainingAnimStart, string> = {
  click: 'training.builder.animStartClick',
  with: 'training.builder.animStartWith',
  after: 'training.builder.animStartAfter',
}

const EFFECT_LABEL: Record<TrainingAnimEffect, string> = {
  none: 'training.builder.animNone',
  appear: 'training.builder.animAppear',
  fade: 'training.builder.animFade',
  fly: 'training.builder.animFly',
  wipe: 'training.builder.animWipe',
  blinds: 'training.builder.animBlinds',
  zoom: 'training.builder.animZoom',
  float: 'training.builder.animFloat',
  box: 'training.builder.animBox',
  pulse: 'training.builder.animPulse',
  spin: 'training.builder.animSpin',
  teeter: 'training.builder.animTeeter',
  fadeOut: 'training.builder.animFadeOut',
  flyOut: 'training.builder.animFlyOut',
  zoomOut: 'training.builder.animZoomOut',
  ring: 'training.builder.animRing',
}

const COMMENT_STROKE = '#f59e0b'
const NODE_KEY_PREFIX = 'node:'
const TOPIC_KEY_PREFIX = 'topic:'
/** The whole drawn diagram, chosen by clicking its background. */
export const WHOLE_DIAGRAM_ANIM_ID = 'diagram:whole'
/** The slide voiceover, shown in the animation column once it is synced. */
export const VOICE_ANIM_ID = 'voice:line'

export type TrainingAnimAdvance = 'auto' | 'click'

/** After this slide's own triggers finish: click waits to leave; anything else moves on. */
export function animAdvance(step: TrainingCourseStep | null | undefined): TrainingAnimAdvance {
  return step?.anim_advance === 'click' ? 'click' : 'auto'
}

/**
 * Drag practice and a student diagram play their own animations.
 * The slide moves on when that activity finishes, without a click for each one.
 */
export function interactionAutoplays(step: TrainingCourseStep | null | undefined): boolean {
  if (!step || animAdvance(step) !== 'auto') return false
  if ((step.interact_diagram || '').trim()) return true
  const interact = step.interact
  if (!interact || interact.mode !== 'drag' || interact.sequence_saved !== true) return false
  return interact.blanks.some((row) => Boolean(row.node_id))
}
export const TRAINING_ANIM_DURATION_DEFAULT = 500

/** Small mark drawn beside an animation row so the object kind is recognizable. */
export type AnimRowGlyph =
  | 'diagram'
  | 'node'
  | 'button'
  | 'card'
  | 'text'
  | 'date'
  | 'time'
  | 'slide'
  | 'comment'
  | 'table'
  | 'image'
  | 'emoji'
  | 'arrow'
  | 'role'
  | 'spotlight'
  | 'topics'
  | 'voice'
  | `shape:${InsertShapeForm}`

export interface TrainingAnimRosterRow {
  id: string
  labelKey: string
  detail: string
  glyph: AnimRowGlyph
  anim: TrainingOverlayAnim | null
}

export interface TrainingAnimNode {
  id: string
  text: string
  /** Replaces the generic "node" label. Gallery cards use their diagram name. */
  labelKey?: string
  /** Gallery cards are cards; every other diagram target is a node. */
  glyph?: 'card' | 'node'
}

export interface TrainingElementMotion {
  effect: Exclude<TrainingAnimEffect, 'none'>
  /** ms after its click group starts (after the slide opens for group 0). */
  delay: number
  duration: number
  dx?: number
  dy?: number
  /** Click group, from 1; absent plays when the slide opens. */
  click?: number
  /** Held until its click arrives. */
  waiting?: boolean
}

export type AnimEntry = { id: string; anim: TrainingOverlayAnim }

const ELEMENT_ANIM_SHIFT_X = 0.06
const ELEMENT_ANIM_SHIFT_Y = 0.05

/** Animation key for a diagram node. Overlay ids never carry this prefix. */
export function nodeAnimKey(nodeId: string): string {
  return `${NODE_KEY_PREFIX}${nodeId}`
}

export function nodeIdOfAnimKey(key: string): string | null {
  return key.startsWith(NODE_KEY_PREFIX) ? key.slice(NODE_KEY_PREFIX.length) || null : null
}

/** Animation key for one topic set on the topic card. */
export function topicAnimKey(optionId: string): string {
  return `${TOPIC_KEY_PREFIX}${optionId}`
}

export function topicIdOfAnimKey(key: string): string | null {
  return key.startsWith(TOPIC_KEY_PREFIX) ? key.slice(TOPIC_KEY_PREFIX.length) || null : null
}

export function isChromeAnimId(id: string): boolean {
  return id.startsWith('chrome:')
}

/** Drag practice committed on a slide. Students finish it before the next slide. */
export const DRAG_PRACTICE_ANIM_ID = 'interact:drag'

export function isInteractAnimId(id: string): boolean {
  return id.startsWith('interact:')
}

function keptAnimNode(node: string): boolean {
  return isChromeAnimId(node) || isInteractAnimId(node)
}

export function elementAnimShift(width: number, height: number): { dx: number; dy: number } {
  const safeWidth = Number.isFinite(width) && width > 0 ? width : 0
  const safeHeight = Number.isFinite(height) && height > 0 ? height : 0
  return { dx: safeWidth * ELEMENT_ANIM_SHIFT_X, dy: safeHeight * ELEMENT_ANIM_SHIFT_Y }
}

export function elementAnimStyle(motion: TrainingElementMotion): Record<string, string> {
  const style: Record<string, string> = {
    animationDelay: `${motion.delay}ms`,
    animationDuration: `${motion.duration}ms`,
  }
  if (motion.dx) style['--elem-anim-dx'] = `${motion.dx}px`
  if (motion.dy) style['--elem-anim-dy'] = `${motion.dy}px`
  return style
}

export function animEffectLabelKey(effect: TrainingAnimEffect): string {
  return EFFECT_LABEL[effect]
}

export function animStartLabelKey(start: TrainingAnimStart): string {
  return START_LABEL[start]
}

export function animStart(anim: TrainingOverlayAnim | null | undefined): TrainingAnimStart {
  return anim?.start === 'click' || anim?.start === 'with' ? anim.start : 'after'
}

function asEntrance(value: string): Exclude<TrainingAnimEffect, 'none'> | null {
  if (value === 'none') return null
  if (value === 'ring') return 'ring'
  for (const effect of TRAINING_ANIM_EFFECTS) {
    if (effect === value && effect !== 'none') return effect
  }
  return null
}

function readAnim(
  raw: Partial<TrainingOverlayAnim> | null | undefined
): TrainingOverlayAnim | null {
  if (!raw) return null
  const effect = asEntrance(String(raw.effect || ''))
  if (!effect) return null
  const duration = raw.duration
  const order = raw.order
  const anim: TrainingOverlayAnim = {
    effect,
    duration:
      typeof duration === 'number' && Number.isFinite(duration)
        ? Math.min(2000, Math.max(200, Math.round(duration)))
        : TRAINING_ANIM_DURATION_DEFAULT,
    order: typeof order === 'number' && Number.isFinite(order) ? Math.round(order) : 0,
  }
  const at = wholeNumber(raw.at)
  const cue = wholeNumber(raw.cue)
  if (at !== null && cue !== null) {
    anim.at = at
    anim.cue = cue
  }
  if (raw.start === 'click' || raw.start === 'with') anim.start = raw.start
  return anim
}

function wholeNumber(value: unknown): number | null {
  return typeof value === 'number' && Number.isFinite(value) && value >= 0
    ? Math.round(value)
    : null
}

export function readOverlayAnim(overlay: TrainingStepOverlay): TrainingOverlayAnim | null {
  return readAnim(overlay.anim)
}

/** Every animated object and node on the slide, in play order. */
export function animEntries(step: TrainingCourseStep): AnimEntry[] {
  const entries: AnimEntry[] = []
  for (const overlay of step.overlays || []) {
    if (overlay.kind === 'topics') continue
    const anim = readOverlayAnim(overlay)
    if (overlay.id && anim) entries.push({ id: overlay.id, anim })
  }
  for (const option of step.topic_options || []) {
    const anim = readAnim(option.anim)
    if (option.id && anim) entries.push({ id: topicAnimKey(option.id), anim })
  }
  for (const row of step.node_anims || []) {
    const anim = readAnim(row)
    if (!row.node || !anim) continue
    const id = keptAnimNode(row.node) ? row.node : nodeAnimKey(row.node)
    entries.push({ id, anim })
  }
  return entries.sort((left, right) => left.anim.order - right.anim.order)
}

export function readStepAnim(step: TrainingCourseStep, id: string): TrainingOverlayAnim | null {
  if (keptAnimNode(id)) return readAnim((step.node_anims || []).find((row) => row.node === id))
  const nodeId = nodeIdOfAnimKey(id)
  if (nodeId) return readAnim((step.node_anims || []).find((row) => row.node === nodeId))
  const topicId = topicIdOfAnimKey(id)
  if (topicId) {
    const option = (step.topic_options || []).find((row) => row.id === topicId)
    return option ? readAnim(option.anim) : null
  }
  const overlay = (step.overlays || []).find((row) => row.id === id)
  return overlay ? readOverlayAnim(overlay) : null
}

export function writeStepAnim(
  step: TrainingCourseStep,
  id: string,
  anim: TrainingOverlayAnim | null,
  label?: string
): boolean {
  if (keptAnimNode(id)) {
    const previous = (step.node_anims || []).find((row) => row.node === id)
    const rest = (step.node_anims || []).filter((row) => row.node !== id)
    const kept = label || previous?.label || ''
    step.node_anims = anim
      ? [...rest, { ...anim, node: id, ...(kept ? { label: clip(kept) } : {}) }]
      : rest
    return true
  }
  const nodeId = nodeIdOfAnimKey(id)
  if (nodeId) {
    const rest = (step.node_anims || []).filter((row) => row.node !== nodeId)
    step.node_anims = anim ? [...rest, { ...anim, node: nodeId }] : rest
    return true
  }
  const topicId = topicIdOfAnimKey(id)
  if (topicId) {
    const option = (step.topic_options || []).find((row) => row.id === topicId)
    if (!option) return false
    option.anim = anim
    return true
  }
  const overlay = (step.overlays || []).find((row) => row.id === id)
  if (!overlay) return false
  overlay.anim = anim
  return true
}

/** Puts the drag exercise on the animation list once, at the end of the current order. */
export function ensureDragPracticeAnim(step: TrainingCourseStep): void {
  if (readStepAnim(step, DRAG_PRACTICE_ANIM_ID)) return
  writeStepAnim(step, DRAG_PRACTICE_ANIM_ID, {
    effect: 'appear',
    duration: TRAINING_ANIM_DURATION_DEFAULT,
    order: nextAnimOrder(step),
  })
}

export function nextAnimOrder(step: TrainingCourseStep): number {
  let max = 0
  for (const entry of animEntries(step)) {
    if (entry.anim.order > max) max = entry.anim.order
  }
  return max + 1
}

/** Drops entrances for nodes the diagram no longer has. */
export function pruneNodeAnims(step: TrainingCourseStep, nodeIds: readonly string[]): boolean {
  const rows = step.node_anims
  if (!rows?.length) return false
  const keep = new Set(nodeIds)
  const next = rows.filter((row) => keptAnimNode(row.node) || keep.has(row.node))
  if (next.length === rows.length) return false
  step.node_anims = next
  return true
}

export function overlayAnimCaption(overlay: TrainingStepOverlay): {
  labelKey: string
  detail: string
  glyph: AnimRowGlyph
} {
  if (overlay.kind === 'text') {
    if (overlay.field === 'date')
      return { labelKey: 'training.builder.insertDate', detail: '', glyph: 'date' }
    if (overlay.field === 'time')
      return { labelKey: 'training.builder.insertTime', detail: '', glyph: 'time' }
    if (overlay.field === 'slide') {
      return { labelKey: 'training.builder.insertSlideNumber', detail: '', glyph: 'slide' }
    }
    if (overlay.form === 'box' && overlay.stroke === COMMENT_STROKE) {
      return {
        labelKey: 'training.builder.insertComment',
        detail: clip(overlay.text),
        glyph: 'comment',
      }
    }
    return { labelKey: 'training.builder.insertTextBox', detail: clip(overlay.text), glyph: 'text' }
  }
  if (overlay.kind === 'shape') {
    const form = insertShapeForm(overlay.form)
    return {
      labelKey: insertShapeLabelKey(form),
      detail: clip(overlay.text),
      glyph: `shape:${form}`,
    }
  }
  if (overlay.kind === 'table')
    return { labelKey: 'training.builder.insertTable', detail: '', glyph: 'table' }
  if (overlay.kind === 'image')
    return { labelKey: 'training.builder.insertPicture', detail: '', glyph: 'image' }
  if (overlay.kind === 'emoji') {
    return {
      labelKey: 'training.builder.insertSymbol',
      detail: overlay.glyph || '',
      glyph: 'emoji',
    }
  }
  if (overlay.kind === 'arrow')
    return { labelKey: 'training.builder.overlayArrow', detail: '', glyph: 'arrow' }
  if (overlay.kind === 'role')
    return { labelKey: 'training.builder.mascot', detail: '', glyph: 'role' }
  if (overlay.kind === 'spotlight') {
    return { labelKey: 'training.builder.toolSpotlight', detail: '', glyph: 'spotlight' }
  }
  if (overlay.kind === 'topics') {
    return { labelKey: 'training.builder.topicLabel', detail: '', glyph: 'topics' }
  }
  return { labelKey: 'training.builder.animTopics', detail: '', glyph: 'topics' }
}

/**
 * Rows the animation column shows. Saved animations stay. Everything else stays
 * out until that object is the one the user clicked.
 */
export function animColumnRows<Row extends { id: string; anim: TrainingOverlayAnim | null }>(
  rows: readonly Row[],
  selectedId: string | null | undefined
): Row[] {
  return rows.filter((row) => row.anim || (selectedId != null && row.id === selectedId))
}

/** Animated rows first in play order, then the rest: slide objects, then diagram nodes. */
export function animRoster(
  step: TrainingCourseStep,
  nodes: readonly TrainingAnimNode[] = []
): TrainingAnimRosterRow[] {
  const rows: TrainingAnimRosterRow[] = []
  for (const overlay of step.overlays || []) {
    if (overlay.kind === 'topics') continue
    const caption = overlayAnimCaption(overlay)
    rows.push({
      id: overlay.id || '',
      labelKey: caption.labelKey,
      detail: caption.detail,
      glyph: caption.glyph,
      anim: readOverlayAnim(overlay),
    })
  }
  for (const option of step.topic_options || []) {
    if (!option.id) continue
    rows.push({
      id: topicAnimKey(option.id),
      labelKey: 'training.builder.topicLabel',
      detail: topicAnimDetail(option),
      glyph: 'topics',
      anim: readAnim(option.anim),
    })
  }
  for (const row of step.node_anims || []) {
    if (isChromeAnimId(row.node)) {
      rows.push({
        id: row.node,
        labelKey: 'training.builder.animChrome',
        detail: clip(row.label || row.node.slice('chrome:'.length)),
        glyph: 'button',
        anim: readAnim(row),
      })
      continue
    }
    if (!isInteractAnimId(row.node)) continue
    rows.push({
      id: row.node,
      labelKey: 'canvas.dragPractice.title',
      detail: '',
      glyph: 'node',
      anim: readAnim(row),
    })
  }
  for (const node of nodes) {
    const id = nodeAnimKey(node.id)
    rows.push({
      id,
      labelKey: node.labelKey || 'training.builder.animNode',
      detail: node.labelKey ? '' : clip(node.text),
      glyph: node.glyph || 'node',
      anim: readStepAnim(step, id),
    })
  }
  return rows
    .map((row, index) => ({ row, index }))
    .sort((left, right) => {
      const a = left.row.anim
      const b = right.row.anim
      if (a && b) return a.order - b.order || left.index - right.index
      if (a) return -1
      if (b) return 1
      return left.index - right.index
    })
    .map(({ row }) => row)
}

function renumber(step: TrainingCourseStep, entries: AnimEntry[]): void {
  for (let order = 0; order < entries.length; order += 1) {
    const entry = entries[order]
    if (entry) writeStepAnim(step, entry.id, { ...entry.anim, order })
  }
}

export function shiftAnimOrder(step: TrainingCourseStep, id: string, delta: number): void {
  const entries = animEntries(step)
  const index = entries.findIndex((entry) => entry.id === id)
  const target = index + delta
  if (index < 0 || target < 0 || target >= entries.length) return
  const [moved] = entries.splice(index, 1)
  if (!moved) return
  entries.splice(target, 0, moved)
  renumber(step, entries)
}

export function moveAnimOrder(step: TrainingCourseStep, id: string, toIndex: number): void {
  const entries = animEntries(step)
  const from = entries.findIndex((entry) => entry.id === id)
  if (from < 0 || !Number.isFinite(toIndex)) return
  const moved = entries[from]
  if (!moved) return
  entries.splice(from, 1)
  let index = Math.round(toIndex)
  if (from < index) index -= 1
  index = Math.min(entries.length, Math.max(0, index))
  if (index === from) return
  entries.splice(index, 0, moved)
  renumber(step, entries)
}

/**
 * When each animation starts. "On click" waits for the next click. "With previous" starts
 * alongside the one before it. Anything else plays on its own when the slide opens, after
 * the one before it. With `clicks`, a click group waits; without, those groups play through.
 * A voice cue (`at`) times the opening group.
 */
export function elementMotionMap(
  step: TrainingCourseStep,
  options: { clicks?: boolean } = {}
): Record<string, TrainingElementMotion> {
  const grouped = Boolean(options.clicks)
  const map: Record<string, TrainingElementMotion> = {}
  let base = 0
  let cursor = 0
  let lastStart = 0
  let click = 0
  for (const entry of animEntries(step)) {
    const start = animStart(entry.anim)
    if (start === 'click') {
      base += cursor
      click += 1
      cursor = 0
      lastStart = 0
    }
    let delay = start === 'with' ? lastStart : cursor
    if (click === 0 && typeof entry.anim.at === 'number') delay = entry.anim.at
    const end = delay + entry.anim.duration
    cursor = start === 'with' ? Math.max(cursor, end) : end
    lastStart = delay
    const motion: TrainingElementMotion = {
      effect: entry.anim.effect,
      delay: grouped ? delay : base + delay,
      duration: entry.anim.duration,
    }
    if (grouped && click > 0) motion.click = click
    map[entry.id] = motion
  }
  return map
}

export function elementMotionSpan(map: Record<string, TrainingElementMotion>): number {
  let end = 0
  for (const motion of Object.values(map)) {
    end = Math.max(end, motion.delay + motion.duration)
  }
  return end
}

function topicAnimDetail(option: TrainingTopicOption): string {
  const label = (option.label || '').trim()
  if (label) return clip(label)
  const left = (option.item_a || '').trim()
  const right = (option.item_b || '').trim()
  if (left && right) return clip(`${left} vs ${right}`)
  return clip(option.prompt || left || right)
}

function clip(value: string | null | undefined): string {
  return (value || '').replace(/\s+/g, ' ').trim().slice(0, 16)
}
