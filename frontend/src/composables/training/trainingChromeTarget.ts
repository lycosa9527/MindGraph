/**
 * A tab, toolbar button, or status-bar control the course can animate.
 * The id is recomputed from the control, so playback finds the same one.
 */
import { nodeAnimKey } from '@/config/trainingElementAnims'

const CONTROL_SELECTOR = 'button, [role="tab"], [role="button"], .mm-btn'
const LANDMARK_SELECTOR = [
  '.mm-ribbon-tabs',
  '.mm-toolbar',
  '.mm-status',
  '.canvas-toolbar',
  '.zoom-controls',
  '.canvas-top-bar',
  '.live-shell__side',
].join(', ')

export interface TrainingAnimHit {
  id: string
  label: string
  kind: 'node' | 'chrome'
}

function clip(value: string): string {
  return value.replace(/\s+/g, ' ').trim().slice(0, 24)
}

function slug(value: string): string {
  return clip(value)
    .toLowerCase()
    .replace(/[^a-z0-9\u4e00-\u9fff]+/gi, '-')
    .replace(/^-|-$/g, '')
}

function landmarkOf(control: HTMLElement): HTMLElement | null {
  const found = control.closest(LANDMARK_SELECTOR)
  return found instanceof HTMLElement ? found : null
}

function landmarkName(landmark: HTMLElement): string {
  if (landmark.classList.contains('mm-ribbon-tabs')) return 'tabs'
  if (landmark.classList.contains('mm-toolbar')) return 'toolbar'
  if (landmark.classList.contains('mm-status')) return 'status'
  if (landmark.classList.contains('canvas-toolbar')) return 'tools'
  if (landmark.classList.contains('zoom-controls')) return 'zoom'
  if (landmark.classList.contains('live-shell__side')) return 'sidebar'
  return 'top'
}

function controlLabel(control: HTMLElement): string {
  const titled = control.getAttribute('title') || control.getAttribute('aria-label') || ''
  return clip(control.innerText || titled)
}

function peersOf(landmark: HTMLElement): HTMLElement[] {
  return [...landmark.querySelectorAll(CONTROL_SELECTOR)].filter(
    (el): el is HTMLElement => el instanceof HTMLElement && landmarkOf(el) === landmark
  )
}

/** Stable id for a toolbar control. Test ids win; otherwise the landmark and its label. */
export function chromeControlId(control: HTMLElement): string | null {
  const explicit = (control.dataset.trainingChrome || control.dataset.testid || '').trim()
  if (explicit) return `chrome:${explicit}`
  const landmark = landmarkOf(control)
  if (!landmark) return null
  const name = landmarkName(landmark)
  const label = slug(controlLabel(control))
  const peers = peersOf(landmark)
  if (label) {
    const same = peers.filter((el) => slug(controlLabel(el)) === label)
    if (same.length === 1) return `chrome:${name}:${label}`
    const index = same.indexOf(control)
    if (index >= 0) return `chrome:${name}:${label}:${index}`
  }
  const index = peers.indexOf(control)
  return index < 0 ? null : `chrome:${name}:${index}`
}

export function chromeElement(root: HTMLElement, id: string): HTMLElement | null {
  if (!id.startsWith('chrome:')) return null
  const key = id.slice('chrome:'.length)
  const byTest = root.querySelector(`[data-testid="${CSS.escape(key)}"]`)
  if (byTest instanceof HTMLElement) return byTest
  const byAttr = root.querySelector(`[data-training-chrome="${CSS.escape(key)}"]`)
  if (byAttr instanceof HTMLElement) return byAttr
  const controls = root.querySelectorAll(CONTROL_SELECTOR)
  for (const control of controls) {
    if (control instanceof HTMLElement && chromeControlId(control) === id) return control
  }
  return null
}

/** The node or control under a right-click inside the slide. */
export function resolveTrainingAnimTarget(
  start: Element,
  root: HTMLElement
): TrainingAnimHit | null {
  if (!root.contains(start)) return null
  const node = start.closest('.vue-flow__node[data-id]')
  if (node instanceof HTMLElement) {
    const id = node.dataset.id || ''
    if (!id) return null
    return { id: nodeAnimKey(id), label: clip(node.textContent || id), kind: 'node' }
  }
  const control = start.closest(CONTROL_SELECTOR)
  if (!(control instanceof HTMLElement) || !root.contains(control)) return null
  if (control.closest('.anim-target-menu')) return null
  const id = chromeControlId(control)
  if (!id) return null
  return { id, label: controlLabel(control) || id.slice('chrome:'.length), kind: 'chrome' }
}
