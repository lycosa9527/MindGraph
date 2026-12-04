import { ensureOverlayId } from '@/composables/training/trainingBuilderSteps'
import { type SlotDef, regionToBox, slideLayoutDef } from '@/config/trainingSlideLayouts'
import type {
  TrainingCourseStep,
  TrainingSlideLayout,
  TrainingSlideSlot,
  TrainingStepOverlay,
} from '@/types/training'

function placeSlot(overlay: TrainingStepOverlay, slot: SlotDef): TrainingStepOverlay {
  return {
    ...overlay,
    kind: 'text',
    form: 'box',
    slot: slot.slot,
    x: slot.x,
    y: slot.y,
    w: slot.w,
    h: slot.h,
    size: overlay.size ?? slot.size,
    bold: overlay.bold ?? slot.bold,
    align: overlay.align ?? slot.align,
  }
}

function unslotted(overlay: TrainingStepOverlay): TrainingStepOverlay {
  const { slot: _slot, ...rest } = overlay
  return rest
}

/**
 * Switches the slide to a layout. The diagram box moves into the layout's content area
 * (the diagram re-fits itself), and slot boxes the new layout keeps move into place with
 * their text. An empty slot box the layout drops is removed; a filled one stays as a
 * plain text box so nothing the teacher wrote is lost.
 */
export function applySlideLayout(step: TrainingCourseStep, id: TrainingSlideLayout): void {
  const def = slideLayoutDef(id)
  if (!def) return
  const wanted = new Map(def.slots.map((slot) => [slot.slot, slot]))
  const kept: TrainingStepOverlay[] = []
  const placed = new Set<TrainingSlideSlot>()
  for (const overlay of step.overlays || []) {
    const target = overlay.slot ? wanted.get(overlay.slot) : undefined
    if (!overlay.slot) {
      kept.push(overlay)
    } else if (target && !placed.has(target.slot)) {
      placed.add(target.slot)
      kept.push(placeSlot(overlay, target))
    } else if ((overlay.text || '').trim()) {
      kept.push(unslotted(overlay))
    }
  }
  for (const slot of def.slots) {
    if (placed.has(slot.slot)) continue
    const fresh = placeSlot({ kind: 'text', text: '' }, slot)
    ensureOverlayId(fresh)
    kept.push(fresh)
  }
  step.overlays = kept
  step.layout = id === 'diagram' ? null : id
  step.diagram_box = def.region && id !== 'diagram' ? regionToBox(def.region) : null
}
