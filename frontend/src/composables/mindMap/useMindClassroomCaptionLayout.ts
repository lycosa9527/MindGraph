/**
 * Canvas-tour caption card layout. Lectures start in the 1–2 line short view.
 */
import { computed, ref } from 'vue'

type VisibleCaptionLayout = 'short' | 'full'
type CaptionLayout = VisibleCaptionLayout | 'hidden'

export function useMindClassroomCaptionLayout() {
  const layout = ref<CaptionLayout>('short')
  const lastVisible = ref<VisibleCaptionLayout>('short')

  const isShort = computed(() => layout.value === 'short')
  const isHidden = computed(() => layout.value === 'hidden')

  function showVisible(next: VisibleCaptionLayout): void {
    lastVisible.value = next
    layout.value = next
  }

  function toggleShort(): void {
    if (layout.value === 'short') {
      showVisible('full')
      return
    }
    showVisible('short')
  }

  function toggleMinimize(): void {
    const current = layout.value
    if (current === 'hidden') {
      layout.value = lastVisible.value
      return
    }
    lastVisible.value = current
    layout.value = 'hidden'
  }

  return {
    isShort,
    isHidden,
    toggleShort,
    toggleMinimize,
  }
}
