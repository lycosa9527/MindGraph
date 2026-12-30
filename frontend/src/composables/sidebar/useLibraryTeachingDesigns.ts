/**
 * Load archived teaching-design files for My library.
 */
import { onMounted, onUnmounted, ref } from 'vue'

import { useAuthStore } from '@/stores'
import {
  type LibraryTeachingDesign,
  MINDMATE_LIBRARY_TEACHING_DESIGNS_CHANGED_EVENT,
  listLibraryTeachingDesigns,
} from '@/utils/libraryTeachingDesigns'

export function useLibraryTeachingDesigns() {
  const authStore = useAuthStore()
  const designs = ref<LibraryTeachingDesign[]>([])
  const designsLoading = ref(false)
  const designsLoadFailed = ref(false)

  function designOfId(id: string): LibraryTeachingDesign | undefined {
    return designs.value.find((row) => row.id === id)
  }

  function removeDesign(designId: string): void {
    designs.value = designs.value.filter((row) => row.id !== designId)
  }

  function upsertDesign(row: LibraryTeachingDesign): void {
    const index = designs.value.findIndex((item) => item.id === row.id)
    if (index < 0) {
      designs.value = [row, ...designs.value]
      return
    }
    const next = [...designs.value]
    next[index] = row
    designs.value = next
  }

  async function loadDesigns(): Promise<void> {
    if (!authStore.isAuthenticated) {
      designs.value = []
      designsLoadFailed.value = false
      designsLoading.value = false
      return
    }
    const keepVisible = designs.value.length > 0
    if (!keepVisible) {
      designsLoading.value = true
    }
    designsLoadFailed.value = false
    try {
      designs.value = await listLibraryTeachingDesigns()
    } catch {
      if (!keepVisible) {
        designs.value = []
      }
      designsLoadFailed.value = true
    } finally {
      designsLoading.value = false
    }
  }

  function onDesignsChanged(): void {
    void loadDesigns()
  }

  onMounted(() => {
    window.addEventListener(MINDMATE_LIBRARY_TEACHING_DESIGNS_CHANGED_EVENT, onDesignsChanged)
  })

  onUnmounted(() => {
    window.removeEventListener(MINDMATE_LIBRARY_TEACHING_DESIGNS_CHANGED_EVENT, onDesignsChanged)
  })

  return {
    designs,
    designsLoading,
    designsLoadFailed,
    designOfId,
    removeDesign,
    upsertDesign,
    loadDesigns,
  }
}
