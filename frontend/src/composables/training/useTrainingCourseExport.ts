/**
 * Exports a course as PDF or PowerPoint: each slide is shown on the builder stage,
 * captured at full HD without editing chrome, then written page by page.
 * SCORM is built on the server from the published copy.
 */
import { nextTick, ref } from 'vue'

import { isBoundToStep } from '@/composables/training/builderDiagramBridge'
import { isTrainingMediaStep } from '@/composables/training/trainingBuilderHibernate'
import { builderExporting } from '@/composables/training/trainingBuilderPanels'
import { raceCapture } from '@/composables/training/trainingStageThumb'
import { useTrainingBuilderStore } from '@/stores/trainingBuilder'
import type { TrainingCourseStep } from '@/types/training'
import { downloadTrainingScorm } from '@/utils/trainingApi'

export type CourseExportFormat = 'pdf' | 'pptx' | 'scorm'

export interface CourseExportOptions {
  format: CourseExportFormat
  includeHidden: boolean
  includeNotes: boolean
}

interface SlideShot {
  step: TrainingCourseStep
  url: string
}

const STAGE_SELECTOR = '.builder-stage'
const EXPORT_WIDTH = 1920
const SETTLE_MS = 900
const BIND_TIMEOUT_MS = 6000
const CAPTURE_TIMEOUT_MS = 20000

function sleep(ms: number): Promise<void> {
  return new Promise((resolve) => {
    window.setTimeout(resolve, ms)
  })
}

async function waitForSlide(step: TrainingCourseStep): Promise<void> {
  await nextTick()
  if (!isTrainingMediaStep(step)) {
    const until = Date.now() + BIND_TIMEOUT_MS
    while (!isBoundToStep(step) && Date.now() < until) await sleep(120)
  }
  await sleep(SETTLE_MS)
}

/** Clicking empty space is how the stage drops its object selection. */
function clearStageSelection(): void {
  document.body.dispatchEvent(new PointerEvent('pointerdown', { bubbles: true }))
}

async function captureStage(): Promise<string | null> {
  const host = document.querySelector(STAGE_SELECTOR)
  if (!(host instanceof HTMLElement) || host.clientWidth < 8) return null
  const { toJpeg } = await import('html-to-image')
  return raceCapture(
    toJpeg(host, {
      backgroundColor: '#ffffff',
      pixelRatio: EXPORT_WIDTH / host.clientWidth,
      quality: 0.92,
      cacheBust: true,
    }),
    CAPTURE_TIMEOUT_MS
  )
}

export function courseExportFileName(title: string, format: CourseExportFormat): string {
  const base = title.replace(/[\\/:*?"<>|]+/g, ' ').trim() || 'course'
  return `${base}.${format === 'scorm' ? 'zip' : format}`
}

async function writePdf(shots: SlideShot[], fileName: string): Promise<void> {
  const { jsPDF } = await import('jspdf')
  const doc = new jsPDF({ orientation: 'landscape', unit: 'pt', format: [960, 540] })
  shots.forEach((shot, index) => {
    if (index > 0) doc.addPage([960, 540], 'landscape')
    doc.addImage(shot.url, 'JPEG', 0, 0, 960, 540)
  })
  doc.save(fileName)
}

async function writePptx(shots: SlideShot[], fileName: string, notes: boolean): Promise<void> {
  const { default: PptxGenJS } = await import('pptxgenjs')
  const deck = new PptxGenJS()
  deck.layout = 'LAYOUT_16x9'
  for (const shot of shots) {
    const slide = deck.addSlide()
    slide.addImage({ data: shot.url, x: 0, y: 0, w: 10, h: 5.625 })
    const text = shot.step.notes?.trim()
    if (notes && text) slide.addNotes(text)
  }
  await deck.writeFile({ fileName })
}

export function useTrainingCourseExport(select: (index: number) => Promise<void>) {
  const builder = useTrainingBuilderStore()
  const progress = ref<{ done: number; total: number } | null>(null)

  async function shootSlides(indices: number[]): Promise<SlideShot[]> {
    const shots: SlideShot[] = []
    for (const index of indices) {
      const step = builder.steps[index]
      if (!step) continue
      await select(index)
      builder.wake()
      clearStageSelection()
      await waitForSlide(step)
      const url = await captureStage()
      if (!url) throw new Error(`Slide ${index + 1} could not be captured`)
      shots.push({ step, url })
      if (progress.value) progress.value = { ...progress.value, done: progress.value.done + 1 }
    }
    return shots
  }

  async function exportCourse(options: CourseExportOptions): Promise<boolean> {
    if (progress.value) return false
    if (options.format === 'scorm') {
      if (!builder.courseId) return false
      progress.value = { done: 0, total: 1 }
      try {
        await downloadTrainingScorm(builder.courseId, courseExportFileName(builder.title, 'scorm'))
        if (progress.value) progress.value = { done: 1, total: 1 }
        return true
      } finally {
        progress.value = null
      }
    }
    const indices = builder.steps
      .map((step, index) => ({ step, index }))
      .filter((row) => options.includeHidden || !row.step.hidden)
      .map((row) => row.index)
    if (!indices.length) return false
    const original = builder.selected
    progress.value = { done: 0, total: indices.length }
    builderExporting.value = true
    try {
      const shots = await shootSlides(indices)
      const fileName = courseExportFileName(builder.title, options.format)
      if (options.format === 'pdf') await writePdf(shots, fileName)
      else await writePptx(shots, fileName, options.includeNotes)
      return true
    } finally {
      builderExporting.value = false
      progress.value = null
      await select(original)
    }
  }

  return { progress, exportCourse }
}
