/**
 * First conversations page for 我的成果库, so the All tab does not wait for the full crawl.
 */
import { type Ref, ref } from 'vue'

import { type DifyConversation, fetchConversationsPage } from '@/composables/queries/useDifyQueries'
import { LIBRARY_VISIBLE_BATCH } from '@/composables/sidebar/libraryVisibleWindow'
import { useAuthStore } from '@/stores'

const preview = ref<DifyConversation[] | undefined>()
let previewPromise: Promise<void> | null = null
let previewGeneration = 0
let previewUserId = ''
let previewPromiseUserId = ''

function currentUserId(authStore: ReturnType<typeof useAuthStore>): string {
  const id = authStore.user?.id
  return id == null ? '' : String(id)
}

export function useLibraryConversationPreview(): {
  preview: Ref<DifyConversation[] | undefined>
  ensurePreview: () => Promise<void>
  clearPreview: () => void
} {
  const authStore = useAuthStore()

  async function ensurePreview(): Promise<void> {
    const userId = currentUserId(authStore)
    if (!authStore.isAuthenticated || !userId) {
      clearPreview()
      return
    }
    if (preview.value && previewUserId === userId) {
      return
    }
    if (
      (previewUserId && previewUserId !== userId) ||
      (previewPromiseUserId && previewPromiseUserId !== userId)
    ) {
      clearPreview()
    }
    if (!previewPromise) {
      const generation = previewGeneration
      previewPromiseUserId = userId
      previewPromise = fetchConversationsPage(LIBRARY_VISIBLE_BATCH)
        .then((page) => {
          if (generation !== previewGeneration || currentUserId(authStore) !== userId) {
            return
          }
          preview.value = page.conversations
          previewUserId = userId
        })
        .catch(() => {
          if (generation !== previewGeneration) {
            return
          }
          preview.value = undefined
          previewUserId = ''
        })
        .finally(() => {
          if (generation === previewGeneration) {
            previewPromise = null
            previewPromiseUserId = ''
          }
        })
    }
    await previewPromise
  }

  function clearPreview(): void {
    previewGeneration += 1
    preview.value = undefined
    previewUserId = ''
    previewPromiseUserId = ''
    previewPromise = null
  }

  return {
    preview,
    ensurePreview,
    clearPreview,
  }
}
