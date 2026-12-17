/**
 * Course gallery cards: a short press adds the card to the animation pane.
 * Holding the card opens the diagram. The click that follows is swallowed
 * even after the gallery has left the screen.
 */
import { shallowRef } from 'vue'

import { pickGalleryCard } from '@/composables/training/galleryCardPick'

const HOLD_MS = 480

let armed = false
let guardOn = false

function onDocumentClick(event: MouseEvent): void {
  if (!armed) return
  armed = false
  event.preventDefault()
  event.stopPropagation()
}

function onDocumentPointerUp(): void {
  if (!armed) return
  window.setTimeout(() => {
    armed = false
  }, 0)
}

function ensureGuard(): void {
  if (guardOn || typeof document === 'undefined') return
  guardOn = true
  document.addEventListener('click', onDocumentClick, true)
  document.addEventListener('pointerup', onDocumentPointerUp, true)
  document.addEventListener('pointercancel', onDocumentPointerUp, true)
}

export function useGalleryCardPress(options: {
  active: () => boolean
  openDiagram: (type: string) => void
}) {
  const holdingType = shallowRef('')
  let pointerId = -1
  let pending = ''
  let timer = 0
  let opened = false

  function clearTimer(): void {
    if (!timer) return
    window.clearTimeout(timer)
    timer = 0
  }

  function onPointerDown(type: string, event: PointerEvent): void {
    if (!options.active() || event.button !== 0) return
    ensureGuard()
    clearTimer()
    opened = false
    armed = true
    pointerId = event.pointerId
    pending = type
    holdingType.value = type
    timer = window.setTimeout(() => {
      timer = 0
      const held = pending
      pending = ''
      holdingType.value = ''
      opened = true
      if (held) options.openDiagram(held)
    }, HOLD_MS)
  }

  function onPointerUp(event: PointerEvent): void {
    if (event.pointerId !== pointerId) return
    clearTimer()
    const type = pending
    pending = ''
    holdingType.value = ''
    pointerId = -1
    if (opened) {
      opened = false
      return
    }
    if (!type) return
    pickGalleryCard(type)
  }

  function onPointerLeave(event: PointerEvent): void {
    if (event.pointerId !== pointerId || opened) return
    clearTimer()
    pending = ''
    holdingType.value = ''
    pointerId = -1
    armed = false
  }

  /** True when this click belongs to a press the course slide already handled. */
  function swallowClick(event: MouseEvent): boolean {
    if (!armed) return false
    armed = false
    event.preventDefault()
    event.stopPropagation()
    return true
  }

  return { holdingType, onPointerDown, onPointerUp, onPointerLeave, swallowClick }
}
