import { onMounted, onUnmounted } from 'vue'

import { isTrainingFocusKey } from '@/config/trainingUiTargets'
import { useTrainingBuilderStore } from '@/stores/trainingBuilder'

export function useTrainingAuthoringBind(): void {
  const builder = useTrainingBuilderStore()

  function onClick(event: MouseEvent): void {
    const step = builder.current
    if (!step || builder.previewing) return
    const raw = event.target
    if (!(raw instanceof Element)) return
    const el = raw.closest('[data-training-target]')
    if (!(el instanceof HTMLElement)) return
    if (el.closest('[data-training-preview]')) return
    const key = el.getAttribute('data-training-target')
    if (!isTrainingFocusKey(key) || !key) return
    // A gallery card opens its diagram on a hold. A click only picks an animation.
    if (key.startsWith('diagram-')) {
      event.preventDefault()
      event.stopPropagation()
      return
    }
    step.focus_key = key
  }

  onMounted(() => {
    document.addEventListener('click', onClick, true)
  })
  onUnmounted(() => {
    document.removeEventListener('click', onClick, true)
  })
}
