/**
 * Pictures placed on a slide: a box sized in page percent that shows the uploaded image,
 * optionally trimmed on each side (crop).
 */
import {
  TRAINING_TEXT_HEIGHT_MAX,
  TRAINING_TEXT_HEIGHT_MIN,
  TRAINING_TEXT_WIDTH_MAX,
  TRAINING_TEXT_WIDTH_MIN,
  type TextBoxEdge,
  clampTextHeight,
  clampTextWidth,
  keepTextBubbleOnPage,
  textBubbleHeight,
  textBubbleWidth,
} from '@/config/trainingTextBubbles'
import type { TrainingImageCrop, TrainingStepOverlay } from '@/types/training'

/** The slide page is 16:9, so one percent of height is 9/16 of one percent of width. */
const PAGE_RATIO = 16 / 9
const IMAGE_WIDTH_DEFAULT = 36
const CROP_KEEP_MIN = 0.1

export function imageCrop(overlay: TrainingStepOverlay): TrainingImageCrop {
  const raw = overlay.crop
  const side = (value: unknown): number =>
    typeof value === 'number' && Number.isFinite(value) ? Math.min(0.9, Math.max(0, value)) : 0
  return { l: side(raw?.l), t: side(raw?.t), r: side(raw?.r), b: side(raw?.b) }
}

export function imageIsCropped(overlay: TrainingStepOverlay): boolean {
  const crop = imageCrop(overlay)
  return crop.l + crop.t + crop.r + crop.b > 0
}

/** Places the full picture inside its cropped box. */
export function imageInnerStyle(overlay: TrainingStepOverlay): Record<string, string> {
  const { l, t, r, b } = imageCrop(overlay)
  const spanX = Math.max(CROP_KEEP_MIN, 1 - l - r)
  const spanY = Math.max(CROP_KEEP_MIN, 1 - t - b)
  return {
    width: `${100 / spanX}%`,
    height: `${100 / spanY}%`,
    left: `${(-l * 100) / spanX}%`,
    top: `${(-t * 100) / spanY}%`,
  }
}

/** Width and height in page percent for a picture of the given pixel size. */
export function imageMarkSize(
  naturalWidth: number,
  naturalHeight: number
): { w: number; h: number } {
  const aspect = naturalWidth > 0 && naturalHeight > 0 ? naturalWidth / naturalHeight : 4 / 3
  let w = IMAGE_WIDTH_DEFAULT
  let h = (w * PAGE_RATIO) / aspect
  if (h > 56) {
    h = 56
    w = (h * aspect) / PAGE_RATIO
  }
  return { w: clampTextWidth(w), h: clampTextHeight(h) }
}

/** Pixel size of a picture file; zero when the browser cannot read it. */
export async function readPictureSize(file: Blob): Promise<{ width: number; height: number }> {
  try {
    const bitmap = await createImageBitmap(file)
    const size = { width: bitmap.width, height: bitmap.height }
    bitmap.close()
    return size
  } catch {
    return { width: 0, height: 0 }
  }
}

/** Width / height in page percent, used to keep a picture's proportions while resizing. */
export function boxRatio(overlay: TrainingStepOverlay): number {
  return textBubbleWidth(overlay) / textBubbleHeight(overlay)
}

/**
 * Trims the picture from one handle: the shown part keeps its scale, the box shrinks or
 * grows with the trimmed side and never reaches past the picture's own edge.
 */
export function cropImageFrom(
  overlay: TrainingStepOverlay,
  edge: TextBoxEdge,
  pointerX: number,
  pointerY: number
): void {
  const crop = imageCrop(overlay)
  const width = textBubbleWidth(overlay)
  const height = textBubbleHeight(overlay)
  const left = (overlay.x ?? 50) - width / 2
  const top = (overlay.y ?? 50) - height / 2
  const fullW = width / Math.max(CROP_KEEP_MIN, 1 - crop.l - crop.r)
  const fullH = height / Math.max(CROP_KEEP_MIN, 1 - crop.t - crop.b)
  let { l, t, r, b } = crop
  if (edge.includes('w')) l = clampSide((pointerX - (left - crop.l * fullW)) / fullW, r)
  if (edge.includes('e')) r = clampSide((left - crop.l * fullW + fullW - pointerX) / fullW, l)
  if (edge.includes('n')) t = clampSide((pointerY - (top - crop.t * fullH)) / fullH, b)
  if (edge.includes('s')) b = clampSide((top - crop.t * fullH + fullH - pointerY) / fullH, t)
  const nextW = fullW * (1 - l - r)
  const nextH = fullH * (1 - t - b)
  const nextLeft = left - crop.l * fullW + l * fullW
  const nextTop = top - crop.t * fullH + t * fullH
  if (nextW < TRAINING_TEXT_WIDTH_MIN || nextW > TRAINING_TEXT_WIDTH_MAX) return
  if (nextH < TRAINING_TEXT_HEIGHT_MIN || nextH > TRAINING_TEXT_HEIGHT_MAX) return
  overlay.crop = { l, t, r, b }
  overlay.w = nextW
  overlay.h = nextH
  overlay.x = nextLeft + nextW / 2
  overlay.y = nextTop + nextH / 2
  keepTextBubbleOnPage(overlay)
}

function clampSide(value: number, other: number): number {
  if (!Number.isFinite(value)) return 0
  return Math.round(Math.min(1 - CROP_KEEP_MIN - other, Math.max(0, value)) * 1000) / 1000
}

/** Removes the crop and shows the whole picture at the current width. */
export function resetImageCrop(overlay: TrainingStepOverlay): void {
  const crop = imageCrop(overlay)
  const fullW = textBubbleWidth(overlay) / Math.max(CROP_KEEP_MIN, 1 - crop.l - crop.r)
  const fullH = textBubbleHeight(overlay) / Math.max(CROP_KEEP_MIN, 1 - crop.t - crop.b)
  overlay.crop = null
  overlay.w = clampTextWidth(fullW)
  overlay.h = clampTextHeight(fullH)
  keepTextBubbleOnPage(overlay)
}
