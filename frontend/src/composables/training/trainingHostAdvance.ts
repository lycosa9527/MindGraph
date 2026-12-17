/**
 * The instructor's computer moves on when a drag exercise is filled,
 * or every other person in the class has saved the student diagram.
 * The remote's next button stays for every other slide.
 */
import { onUnmounted, ref, watch } from 'vue'

import { animAdvance } from '@/config/trainingElementAnims'
import type { TrainingCourseStep } from '@/types/training'
import { listInteractDiagrams } from '@/utils/trainingInteractDiagramApi'

import { dragExerciseComplete } from './trainingDragKnock'

const POLL_MS = 3000

function savedDrag(step: TrainingCourseStep): boolean {
  const interact = step.interact
  return Boolean(
    interact?.mode === 'drag' &&
    interact.sequence_saved === true &&
    interact.blanks.some((row) => row.node_id)
  )
}

/** '' while the class is still working. 'drag' or 'diagram' when that activity is done. */
export function hostActivityReady(
  step: TrainingCourseStep | null | undefined,
  diagrams: readonly { user_id: number }[],
  studentIds: readonly number[]
): 'drag' | 'diagram' | '' {
  if (!step || animAdvance(step) !== 'auto') return ''
  if (savedDrag(step)) return dragExerciseComplete(step) ? 'drag' : ''
  if (!(step.interact_diagram || '').trim() || studentIds.length === 0) return ''
  const saved = new Set(diagrams.map((row) => row.user_id))
  return studentIds.every((id) => saved.has(id)) ? 'diagram' : ''
}

export function watchHostActivityAdvance(options: {
  active: () => boolean
  step: () => TrainingCourseStep | null | undefined
  orgId: () => number | null
  studentIds: () => number[]
  loadRoster: () => void
  advance: () => void
}): void {
  const diagrams = ref<{ user_id: number }[]>([])
  let timer = 0
  let ticket = 0

  function stopPoll(): void {
    if (!timer) return
    window.clearInterval(timer)
    timer = 0
  }

  async function pull(current: number): Promise<void> {
    const orgId = options.orgId()
    if (orgId == null) return
    try {
      const rows = await listInteractDiagrams(orgId)
      if (current !== ticket) return
      diagrams.value = rows.map((row) => ({ user_id: row.user_id }))
    } catch {
      // The next poll tries again. A failed read must not skip the slide.
    }
  }

  watch(
    () => {
      if (!options.active()) return ''
      const current = options.step()
      if (!current || !(current.interact_diagram || '').trim()) return ''
      return `${current.id || ''}:${current.position}`
    },
    (key) => {
      ticket += 1
      stopPoll()
      diagrams.value = []
      if (!key) return
      options.loadRoster()
      const current = ticket
      void pull(current)
      timer = window.setInterval(() => {
        void pull(current)
      }, POLL_MS)
    },
    { immediate: true }
  )

  watch(
    () => {
      if (!options.active()) return ''
      const current = options.step()
      const ready = hostActivityReady(current, diagrams.value, options.studentIds())
      if (!ready || !current) return ''
      return `${current.id || ''}:${current.position}:${ready}`
    },
    (ready, previous) => {
      if (ready && ready !== previous) options.advance()
    }
  )

  onUnmounted(() => {
    ticket += 1
    stopPoll()
  })
}
