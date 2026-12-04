/**
 * Slide layouts (版式) for diagram slides. A layout reserves part of the 16:9 page for
 * the diagram and places title / caption text boxes around it, like a PowerPoint layout.
 */
import type {
  TrainingBox,
  TrainingCourseStep,
  TrainingSlideLayout,
  TrainingSlideSlot,
} from '@/types/training'

export interface TrainingLayoutRegion {
  top: number
  right: number
  bottom: number
  left: number
}

export interface SlotDef {
  slot: TrainingSlideSlot
  x: number
  y: number
  w: number
  h: number
  size: number
  bold?: boolean
  align: 'left' | 'center'
}

interface LayoutDef {
  id: TrainingSlideLayout
  labelKey: string
  /** Absent on a title slide: the page is only the text slots. */
  region: TrainingLayoutRegion | null
  slots: SlotDef[]
}

const TITLE: SlotDef = {
  slot: 'title',
  x: 50,
  y: 9,
  w: 72,
  h: 12,
  size: 32,
  bold: true,
  align: 'center',
}

export const TRAINING_SLIDE_LAYOUTS: readonly LayoutDef[] = [
  {
    id: 'title-slide',
    labelKey: 'training.builder.layoutTitleSlide',
    region: null,
    slots: [
      { slot: 'title', x: 50, y: 38, w: 70, h: 14, size: 40, bold: true, align: 'center' },
      { slot: 'subtitle', x: 50, y: 54, w: 56, h: 10, size: 20, align: 'center' },
    ],
  },
  {
    id: 'diagram',
    labelKey: 'training.builder.layoutDiagram',
    region: { top: 0, right: 0, bottom: 0, left: 0 },
    slots: [],
  },
  {
    id: 'title',
    labelKey: 'training.builder.layoutTitle',
    region: { top: 18, right: 4, bottom: 4, left: 4 },
    slots: [TITLE],
  },
  {
    id: 'title-sub',
    labelKey: 'training.builder.layoutTitleSub',
    region: { top: 25, right: 4, bottom: 4, left: 4 },
    slots: [
      { ...TITLE, y: 8 },
      { slot: 'subtitle', x: 50, y: 18, w: 60, h: 8, size: 18, align: 'center' },
    ],
  },
  {
    id: 'side',
    labelKey: 'training.builder.layoutSide',
    region: { top: 18, right: 36, bottom: 4, left: 4 },
    slots: [TITLE, { slot: 'body', x: 81, y: 57, w: 32, h: 56, size: 16, align: 'left' }],
  },
  {
    id: 'caption',
    labelKey: 'training.builder.layoutCaption',
    region: { top: 18, right: 4, bottom: 16, left: 4 },
    slots: [TITLE, { slot: 'caption', x: 50, y: 92, w: 72, h: 10, size: 16, align: 'center' }],
  },
]

export const TRAINING_FULL_BOX: TrainingBox = { x: 50, y: 50, w: 100, h: 100 }
export const TRAINING_DIAGRAM_BOX_MIN = 12

export const TRAINING_SLOT_PLACEHOLDER: Record<TrainingSlideSlot, string> = {
  title: 'training.builder.slotTitle',
  subtitle: 'training.builder.slotSubtitle',
  body: 'training.builder.slotBody',
  caption: 'training.builder.slotCaption',
}

export function slideLayoutDef(id: string | null | undefined): LayoutDef | null {
  return TRAINING_SLIDE_LAYOUTS.find((row) => row.id === id) || null
}

/** A stored empty layout is the full-page diagram. A title slide has no diagram. */
export function layoutShowsDiagram(layout: string | null | undefined): boolean {
  if (!layout) return true
  return Boolean(slideLayoutDef(layout)?.region)
}

export function regionToBox(region: TrainingLayoutRegion): TrainingBox {
  const w = 100 - region.left - region.right
  const h = 100 - region.top - region.bottom
  return { x: region.left + w / 2, y: region.top + h / 2, w, h }
}

function round(value: number): number {
  return Math.round(value * 10) / 10
}

/** Keeps a box at least the minimum size and wholly on the page. */
export function clampDiagramBox(box: TrainingBox): TrainingBox {
  const w = Math.min(100, Math.max(TRAINING_DIAGRAM_BOX_MIN, Number(box.w) || 100))
  const h = Math.min(100, Math.max(TRAINING_DIAGRAM_BOX_MIN, Number(box.h) || 100))
  const x = Math.min(100 - w / 2, Math.max(w / 2, Number(box.x) || 50))
  const y = Math.min(100 - h / 2, Math.max(h / 2, Number(box.y) || 50))
  return { x: round(x), y: round(y), w: round(w), h: round(h) }
}

/** Where the diagram sits on the page. */
export function diagramBox(step: TrainingCourseStep | null | undefined): TrainingBox {
  return step?.diagram_box ? clampDiagramBox(step.diagram_box) : TRAINING_FULL_BOX
}

export function boxStyle(box: TrainingBox): Record<string, string> {
  return {
    left: `${box.x - box.w / 2}%`,
    top: `${box.y - box.h / 2}%`,
    width: `${box.w}%`,
    height: `${box.h}%`,
  }
}

export function slideRegionStyle(region: TrainingLayoutRegion): Record<string, string> {
  return {
    top: `${region.top}%`,
    right: `${region.right}%`,
    bottom: `${region.bottom}%`,
    left: `${region.left}%`,
  }
}
