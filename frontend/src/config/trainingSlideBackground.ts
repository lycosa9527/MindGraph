/**
 * Slide page background (设置背景格式): a solid colour and/or a picture that covers the page.
 */
import { courseAssetUrl } from '@/composables/training/coursePackCache'
import type { TrainingCourseStep, TrainingSlideBackground } from '@/types/training'

export const TRAINING_BACKGROUND_SWATCHES = [
  '#ffffff',
  '#fafaf9',
  '#f5f5f4',
  '#e7e5e4',
  '#fef3c7',
  '#fce7f3',
  '#e0f2fe',
  '#dcfce7',
  '#ede9fe',
  '#fee2e2',
  '#1c1917',
  '#0f172a',
] as const

const HEX = /^#[0-9a-f]{6}$/i

export function readSlideBackground(
  step: TrainingCourseStep | null | undefined
): TrainingSlideBackground | null {
  const raw = step?.background
  if (!raw) return null
  const color = raw.color && HEX.test(raw.color) ? raw.color.toLowerCase() : undefined
  const image = raw.image_url || undefined
  if (!color && !image) return null
  return {
    ...(color ? { color } : {}),
    ...(raw.asset_id && image ? { asset_id: raw.asset_id, image_url: image } : {}),
  }
}

export function slideBackgroundStyle(
  step: TrainingCourseStep | null | undefined
): Record<string, string> | undefined {
  const bg = readSlideBackground(step)
  if (!bg) return undefined
  const style: Record<string, string> = {}
  if (bg.color) style.backgroundColor = bg.color
  const image = bg.image_url ? courseAssetUrl(bg.image_url) : ''
  if (image) {
    style.backgroundImage = `url("${image.replace(/"/g, '%22')}")`
    style.backgroundSize = 'cover'
    style.backgroundPosition = 'center'
    style.backgroundRepeat = 'no-repeat'
  }
  return style
}

/** Next background after a change; white with no picture clears it. */
export function nextSlideBackground(
  current: TrainingSlideBackground | null,
  patch: Partial<TrainingSlideBackground> & { clearImage?: boolean }
): TrainingSlideBackground | null {
  const color = patch.color !== undefined ? patch.color : current?.color
  const keepImage = !patch.clearImage
  const assetId = patch.asset_id ?? (keepImage ? current?.asset_id : undefined)
  const imageUrl = patch.image_url ?? (keepImage ? current?.image_url : undefined)
  const next: TrainingSlideBackground = {}
  if (color && HEX.test(color) && color.toLowerCase() !== '#ffffff')
    next.color = color.toLowerCase()
  if (assetId && imageUrl) {
    next.asset_id = assetId
    next.image_url = imageUrl
  }
  return next.color || next.asset_id ? next : null
}

export function copySlideBackground(
  value: TrainingSlideBackground | null
): TrainingSlideBackground | null {
  return value ? { ...value } : null
}
