import { diagramRendersInLayoutCanvas } from '@/config/trainingDiagramFrame'
import { pruneNodeAnims } from '@/config/trainingElementAnims'
import { tableSize } from '@/config/trainingInsert'
import type { TrainingPageKey } from '@/config/trainingPages'
import { TRAINING_ROLE_WIDTH_DEFAULT, isTrainingRoleId } from '@/config/trainingRoles'
import { regionToBox, slideLayoutDef } from '@/config/trainingSlideLayouts'
import {
  TRAINING_TEXT_HEIGHT_DEFAULT,
  TRAINING_TEXT_SIZE_DEFAULT,
  TRAINING_TEXT_WIDTH_DEFAULT,
} from '@/config/trainingTextBubbles'
import { isTrainingModalForPage, trainingFocusOptions } from '@/config/trainingUiTargets'
import type { TrainingCourseStep, TrainingStepOverlay } from '@/types/training'

export function blankPageStep(position: number): TrainingCourseStep {
  return {
    position,
    type: 'page',
    page_key: null,
    pull_users: true,
    diagram_type: null,
    topic_options: [],
    overlays: [],
    notes: '',
  }
}

/** Leave an app page for an empty slide. A diagram slide is already blank. */
export function applyBlankSlide(step: TrainingCourseStep): void {
  step.page_key = null
  if (step.type === 'canvas') step.type = 'page'
  step.diagram_type = null
  pruneNodeAnims(step, [])
  pruneTrainingFocus(step)
}

export function blankSlideStep(position: number): TrainingCourseStep {
  return {
    position,
    type: 'slide',
    page_key: null,
    pull_users: true,
    diagram_type: null,
    topic_options: [],
    overlays: [],
    notes: '',
  }
}

export function uploadedSlideSteps(
  at: number,
  uploaded: ReadonlyArray<{ id: string; url: string }>
): TrainingCourseStep[] {
  return uploaded.map((item, index) => {
    const step = blankSlideStep(at + index)
    step.asset_id = item.id
    step.asset_url = item.url
    return step
  })
}

export function insertStepsAt(
  steps: TrainingCourseStep[],
  index: number,
  incoming: TrainingCourseStep[]
): number {
  if (!incoming.length) return index
  const at = Math.max(0, Math.min(index, steps.length))
  steps.splice(at, 0, ...incoming)
  reindexTrainingSteps(steps)
  return at
}

const stepUids = new WeakMap<TrainingCourseStep, number>()
let nextUid = 1

/** Stable identity for a slide object, including slides the server has not saved yet. */
export function trainingStepUid(step: TrainingCourseStep): number {
  let uid = stepUids.get(step)
  if (!uid) {
    uid = nextUid
    nextUid += 1
    stepUids.set(step, uid)
  }
  return uid
}

/** Gives a restored slide object the identity of the slide it replaces. */
export function adoptTrainingStepUid(step: TrainingCourseStep, uid: number): void {
  stepUids.set(step, uid)
}

/** A fresh copy of a slide. The server gives it its own id on the next save. */
export function cloneTrainingStep(step: TrainingCourseStep): TrainingCourseStep {
  const copy = JSON.parse(JSON.stringify(step)) as TrainingCourseStep
  copy.id = undefined
  return copy
}

/** Where a slide at `index` lands after the slide at `from` moves to `to`. */
export function movedIndex(index: number, from: number, to: number): number {
  if (index === from) return to
  if (from < index && to >= index) return index - 1
  if (from > index && to <= index) return index + 1
  return index
}

export function moveStepTo(steps: TrainingCourseStep[], from: number, to: number): boolean {
  if (from === to || from < 0 || to < 0 || from >= steps.length || to >= steps.length) return false
  const [row] = steps.splice(from, 1)
  steps.splice(to, 0, row)
  reindexTrainingSteps(steps)
  return true
}

export function reindexTrainingSteps(steps: TrainingCourseStep[]): void {
  for (let position = 0; position < steps.length; position += 1) {
    steps[position].position = position
  }
}

export function pruneTrainingFocus(step: TrainingCourseStep): void {
  if (step.modal_key && !isTrainingModalForPage(step.page_key, step.modal_key)) {
    step.modal_key = null
  }
  const options = trainingFocusOptions(step.page_key, step.modal_key)
  if (step.focus_key && !options.some((item) => item.key === step.focus_key)) {
    step.focus_key = null
  }
}

/** Opens this diagram on the slide canvas. A type change drops the previous picture. */
export function placeTrainingDiagram(step: TrainingCourseStep, diagramType: string): void {
  const type = diagramType === 'mind_map' ? 'mindmap' : diagramType
  if (step.diagram_type !== type) {
    step.diagram_spec = null
    pruneNodeAnims(step, [])
  }
  applyPageKey(step, 'canvas')
  step.diagram_type = type
  if (!diagramRendersInLayoutCanvas(type)) return
  const region = slideLayoutDef(step.layout)?.region
  step.diagram_box = region ? regionToBox(region) : null
}

export function applyPageKey(step: TrainingCourseStep, key: TrainingPageKey): void {
  step.page_key = key
  if (key === 'canvas') {
    step.type = 'canvas'
    step.diagram_type = step.diagram_type || 'double_bubble_map'
  } else if (step.type === 'canvas') {
    step.type = 'page'
    step.diagram_type = null
    pruneNodeAnims(step, [])
  }
  pruneTrainingFocus(step)
}

export function applyModalKey(step: TrainingCourseStep, key: string | null): void {
  step.modal_key = key || null
  pruneTrainingFocus(step)
}

export function addOverlay(
  step: TrainingCourseStep,
  kind: TrainingStepOverlay['kind'],
  extra: Partial<TrainingStepOverlay> = {}
): void {
  const overlays = step.overlays || []
  if (kind === 'topics') {
    placeTopicsOverlay(step, extra)
    return
  }
  if (kind === 'arrow') {
    overlays.push({
      ...extra,
      kind: 'arrow',
      x: extra.x ?? 20,
      y: extra.y ?? 24,
      x2: extra.x2 ?? 72,
      y2: extra.y2 ?? 68,
      color: extra.color || 'red',
      line: extra.line || 'solid',
    })
  } else if (kind === 'emoji') {
    overlays.push({
      kind: 'emoji',
      x: 50,
      y: 48,
      glyph: extra.glyph || '⭐',
      ...extra,
    })
  } else if (kind === 'spotlight') {
    overlays.push({
      ...extra,
      kind: 'spotlight',
      x: extra.x ?? 50,
      y: extra.y ?? 50,
      r: extra.r ?? 1,
      shape: extra.shape ?? 'circle',
    })
  } else if (kind === 'shape') {
    overlays.push({
      ...extra,
      kind: 'shape',
      form: extra.form && extra.form !== 'box' ? extra.form : 'rect',
      x: extra.x ?? 50,
      y: extra.y ?? 46,
      w: extra.w ?? 22,
      h: extra.h ?? 16,
      ink: extra.ink || '#ffffff',
      stroke: extra.stroke || '#1c1917',
    })
  } else if (kind === 'table') {
    const sized = extra.text ? null : tableSize(3, 3)
    overlays.push({
      ...extra,
      kind: 'table',
      x: extra.x ?? 50,
      y: extra.y ?? 48,
      w: extra.w ?? sized?.w ?? 38,
      h: extra.h ?? sized?.h ?? 24,
      text: extra.text || sized?.text || '[]',
    })
  } else if (kind === 'image') {
    overlays.push({
      ...extra,
      kind: 'image',
      x: extra.x ?? 50,
      y: extra.y ?? 50,
      w: extra.w ?? 36,
      h: extra.h ?? 36,
    })
  } else if (kind === 'role') {
    const roleId = extra.role || extra.glyph || ''
    const custom = Boolean(extra.asset_id)
    overlays.push({
      ...extra,
      kind: 'role',
      x: extra.x ?? 82,
      y: extra.y ?? 74,
      w: extra.w ?? TRAINING_ROLE_WIDTH_DEFAULT,
      role: custom ? extra.role || '' : isTrainingRoleId(roleId) ? roleId : '01-look-here',
    })
  } else {
    overlays.push({
      ...extra,
      kind: 'text',
      x: extra.x ?? 50,
      y: extra.y ?? 42,
      w: extra.w ?? TRAINING_TEXT_WIDTH_DEFAULT,
      h: extra.h ?? TRAINING_TEXT_HEIGHT_DEFAULT,
      size: extra.size ?? TRAINING_TEXT_SIZE_DEFAULT,
      text: extra.text || '',
    })
  }
  const placed = overlays[overlays.length - 1]
  if (placed) placed.id = placed.id || newOverlayId()
  step.overlays = overlays
}

export function removeCourseOverlay(
  step: TrainingCourseStep,
  overlay: TrainingStepOverlay
): boolean {
  const overlays = step.overlays
  if (!overlays) return false
  const index = overlays.indexOf(overlay)
  if (index < 0) return false
  overlays.splice(index, 1)
  return true
}

/** Drop or clear the on-slide 主题 card so the saved choices can be picked. */
export function syncTopicsCard(step: TrainingCourseStep): void {
  const hasChoices = (step.topic_options || []).some((row) => (row.label || '').trim())
  const overlays = step.overlays || []
  const hasCard = overlays.some((row) => row.kind === 'topics')
  if (!hasChoices) {
    if (hasCard) step.overlays = overlays.filter((row) => row.kind !== 'topics')
    return
  }
  if (hasCard) return
  addOverlay(step, 'topics', { x: 16, y: 14 })
}

function placeTopicsOverlay(step: TrainingCourseStep, extra: Partial<TrainingStepOverlay>): void {
  const overlays = step.overlays || []
  const keep = overlays.find((row) => row.kind === 'topics')
  step.overlays = overlays.filter((row) => row.kind !== 'topics')
  step.overlays.push({
    ...keep,
    ...extra,
    kind: 'topics',
    id: extra.id || keep?.id || newOverlayId(),
    x: extra.x ?? keep?.x ?? 50,
    y: extra.y ?? keep?.y ?? 50,
  })
}

function newOverlayId(): string {
  return `m${Math.random().toString(36).slice(2, 10)}`
}

export function ensureOverlayId(overlay: TrainingStepOverlay): string {
  if (!overlay.id) overlay.id = newOverlayId()
  return overlay.id
}

export function selectedIndexAfterRemove(
  selected: number,
  removed: number,
  lengthAfter: number
): number {
  if (lengthAfter <= 0) return 0
  if (selected > removed) return selected - 1
  if (selected >= lengthAfter) return lengthAfter - 1
  return selected
}

export function stepSpotlight(step: TrainingCourseStep): TrainingStepOverlay | undefined {
  return (step.overlays || []).find((overlay) => overlay.kind === 'spotlight')
}

export function trainingCourseWriteBody(
  title: string,
  description: string,
  steps: TrainingCourseStep[]
): {
  title: string
  description: string
  steps: TrainingCourseStep[]
} {
  return {
    title,
    description,
    steps: steps.map((step, index) => {
      const next = { ...step, position: index }
      const overlays = next.overlays || []
      let lastTopics = -1
      for (let i = 0; i < overlays.length; i += 1) {
        if (overlays[i].kind === 'topics') lastTopics = i
      }
      if (lastTopics >= 0) {
        next.overlays = overlays.filter(
          (row, rowIndex) => row.kind !== 'topics' || rowIndex === lastTopics
        )
      }
      delete next.asset_url
      delete next.thumb_url
      delete next.voice_url
      delete next.glasses_voice_url
      delete next.music_url
      next.full_canvas = Boolean(step.full_canvas)
      next.overlays = (next.overlays || []).map((row) => {
        const copy = { ...row }
        delete copy.src
        return copy
      })
      return next
    }),
  }
}

export function trainingCourseFingerprint(
  title: string,
  description: string,
  steps: TrainingCourseStep[]
): string {
  const body = trainingCourseWriteBody(title, description, steps)
  return JSON.stringify({
    title: body.title,
    description: body.description,
    steps: body.steps.map((step) => ({
      ...step,
      id: undefined,
    })),
  })
}

function copySavedStepMeta(to: TrainingCourseStep, from: TrainingCourseStep): void {
  if (from.id) to.id = from.id
  if (from.thumb_id) to.thumb_id = from.thumb_id
  if (from.thumb_url && !to.thumb_url) to.thumb_url = from.thumb_url
  if (from.asset_id) to.asset_id = from.asset_id
  if (from.asset_url && !to.asset_url) to.asset_url = from.asset_url
  if (from.voice_asset_id) to.voice_asset_id = from.voice_asset_id
  if (from.voice_url) to.voice_url = from.voice_url
  if (from.glasses_voice_asset_id) to.glasses_voice_asset_id = from.glasses_voice_asset_id
  if (from.glasses_voice_url) to.glasses_voice_url = from.glasses_voice_url
  if (from.music_asset_id) to.music_asset_id = from.music_asset_id
  if (from.music_url) to.music_url = from.music_url
}

export function mergeSavedStepMeta(
  local: TrainingCourseStep[],
  saved: TrainingCourseStep[] | undefined
): void {
  if (!saved?.length) return
  const leftover = saved.filter((row) => row.id)
  const claimed = new Set<string>()
  for (const to of local) {
    if (!to.id) continue
    const from = leftover.find((row) => row.id === to.id)
    if (!from?.id) continue
    claimed.add(from.id)
    copySavedStepMeta(to, from)
  }
  if (local.length !== saved.length) return
  for (const to of local) {
    if (to.id) continue
    const from = leftover.find(
      (row) => row.id && !claimed.has(row.id) && row.position === to.position
    )
    if (!from || !from.id) continue
    claimed.add(from.id)
    copySavedStepMeta(to, from)
  }
}
