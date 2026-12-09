import { nextTick } from 'vue'

import type { TrainingCourseStep } from '@/types/training'
import { waitForNextPaint } from '@/utils/diagramHtmlToImage'

const STAGE_SELECTOR = '.builder-stage'
const PIXEL_RATIO = 0.55
export const CAPTURE_TIMEOUT_MS = 6000

export function raceCapture<T>(work: Promise<T>, ms: number): Promise<T | null> {
  return new Promise((resolve) => {
    const timer = setTimeout(() => resolve(null), ms)
    work.then(
      (value) => {
        clearTimeout(timer)
        resolve(value)
      },
      () => {
        clearTimeout(timer)
        resolve(null)
      }
    )
  })
}

export function trainingStepPageKey(step: TrainingCourseStep | null | undefined): string {
  if (!step) return ''
  return [
    step.type,
    step.page_key || '',
    step.diagram_type || '',
    step.mindmap_canvas_mode || '',
    step.modal_key || '',
    step.focus_key || '',
    step.asset_url || '',
  ].join('|')
}

export function trainingStepThumbKey(step: TrainingCourseStep | null | undefined): string {
  if (!step) return ''
  return [
    step.id || `pos-${step.position}`,
    trainingStepPageKey(step),
    step.vod_width || '',
    step.vod_height || '',
    step.background?.color || '',
    step.background?.image_url || '',
    step.full_canvas ? 'full' : '',
    JSON.stringify(step.diagram_box || null),
    JSON.stringify(step.diagram_spec || null),
    JSON.stringify(step.overlays || []),
  ].join('|')
}

export function trainingStageHost(): HTMLElement | null {
  const host = document.querySelector(STAGE_SELECTOR)
  return host instanceof HTMLElement ? host : null
}

/** A canvas slide is ready once its nodes are on screen. Other slides are ready immediately. */
export function trainingStageReady(host: HTMLElement): boolean {
  if (!host.querySelector('.canvas-preview')) return true
  return host.querySelectorAll('.vue-flow__node').length > 0
}

function keepCaptureNode(node: Node): boolean {
  if (!(node instanceof Element)) return true
  if (node.classList.contains('slide-preview__index')) return false
  if (node.classList.contains('step-marks')) return false
  const tag = node.tagName
  return tag !== 'VIDEO' && tag !== 'IFRAME'
}

export async function captureTrainingStage(): Promise<string | null> {
  const host = trainingStageHost()
  if (!host || host.clientWidth < 8 || host.clientHeight < 8 || !trainingStageReady(host)) {
    return null
  }
  return raceCapture(
    (async () => {
      await nextTick()
      await waitForNextPaint()
      const { toPng } = await import('html-to-image')
      return toPng(host, {
        backgroundColor: '#ffffff',
        pixelRatio: PIXEL_RATIO,
        cacheBust: false,
        skipFonts: true,
        style: { transform: 'none' },
        filter: keepCaptureNode,
      })
    })(),
    CAPTURE_TIMEOUT_MS
  )
}
