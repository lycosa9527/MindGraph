/**
 * On a course gallery slide, a short click picks a card for the animation pane.
 * galleryCardPickSeq bumps on every pick so the same card can be chosen again.
 */
import { shallowRef } from 'vue'

export const galleryAnimPicking = shallowRef(false)
export const galleryAnimSelected = shallowRef('')
export const galleryCardPick = shallowRef('')
export const galleryCardPickSeq = shallowRef(0)

export function pickGalleryCard(type: string): void {
  galleryCardPick.value = type
  galleryCardPickSeq.value += 1
}
