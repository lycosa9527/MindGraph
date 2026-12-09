import { type MaybeRefOrGetter, computed, onUnmounted, shallowRef, toValue, watch } from 'vue'

import '@/components/training/trainingSlideTransition.css'
import { normalizeTrainingTransition } from '@/config/trainingTransitions'
import type { TrainingSlideTransition } from '@/types/training'

export function useSlideEntrance(
  stepKey: MaybeRefOrGetter<string | number>,
  transition: MaybeRefOrGetter<TrainingSlideTransition | null | undefined>,
  previewTick: MaybeRefOrGetter<number> = 0,
  active: MaybeRefOrGetter<boolean> = true
) {
  const motion = shallowRef<TrainingSlideTransition | null>(null)
  let timer = 0

  function play(raw: TrainingSlideTransition | null | undefined): void {
    const next = normalizeTrainingTransition(raw)
    window.clearTimeout(timer)
    motion.value = next
    if (!next) return
    timer = window.setTimeout(() => {
      motion.value = null
    }, next.duration)
  }

  watch(
    () => (toValue(active) ? `1:${String(toValue(stepKey))}` : '0'),
    (token, previous) => {
      if (!toValue(active)) {
        window.clearTimeout(timer)
        motion.value = null
        return
      }
      if (previous == null || token !== previous) play(toValue(transition))
    },
    { immediate: true }
  )

  watch(
    () => toValue(previewTick),
    (value, previous) => {
      if (previous == null || value === previous) return
      play(toValue(transition))
    }
  )

  onUnmounted(() => {
    window.clearTimeout(timer)
  })

  const entranceClass = computed((): Record<string, boolean> => {
    const current = motion.value
    if (!current) return {}
    return {
      'slide-enter': true,
      [`slide-enter--${current.effect}`]: true,
      [`slide-enter--${current.direction}`]: true,
    }
  })

  const entranceStyle = computed((): Record<string, string> => {
    const current = motion.value
    if (!current) return {}
    return { '--slide-enter-ms': `${current.duration}ms` }
  })

  return { entranceClass, entranceStyle }
}
