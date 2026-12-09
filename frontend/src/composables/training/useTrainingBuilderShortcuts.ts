/**
 * Course-wide keys, PowerPoint style: Ctrl+S saves, F5 plays from the first shown slide,
 * Shift+F5 plays from the current slide. F5 never reloads the editor.
 */
import { onBeforeUnmount, onMounted } from 'vue'

import { playJumpIndex } from '@/composables/training/trainingPlayCursor'
import { useTrainingBuilderStore } from '@/stores/trainingBuilder'

export function useTrainingBuilderShortcuts(options: {
  save: () => Promise<void>
  selectStep: (index: number) => Promise<void>
}): void {
  const builder = useTrainingBuilderStore()

  async function playFrom(index: number): Promise<void> {
    if (!builder.steps.length) return
    await options.selectStep(index)
    builder.setPreviewing(true)
  }

  function onKeydown(event: KeyboardEvent): void {
    if (event.defaultPrevented || event.altKey) return
    const mod = event.ctrlKey || event.metaKey
    if (mod && !event.shiftKey && event.key.toLowerCase() === 's') {
      event.preventDefault()
      if (!event.repeat && !builder.busy) void options.save()
      return
    }
    if (event.key !== 'F5' || mod) return
    event.preventDefault()
    if (event.repeat || builder.previewing) return
    void playFrom(
      event.shiftKey ? builder.selected : Math.max(0, playJumpIndex(builder.steps, 'first'))
    )
  }

  onMounted(() => window.addEventListener('keydown', onKeydown))
  onBeforeUnmount(() => window.removeEventListener('keydown', onKeydown))
}
