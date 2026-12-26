/**
 * Library membership for MindMate chats the user chose to keep.
 */
import { computed } from 'vue'

import { useLibraryConversations } from '@/composables/queries/useLibraryConversationQueries'
import { conversationInMyLibrary } from '@/utils/libraryMembership'

export function useLibraryConversationMembership() {
  const { data: membership } = useLibraryConversations()
  const libraryIds = computed(() => membership.value?.ids ?? new Set<string>())

  function conversationKeptInLibrary(conversationId: string): boolean {
    return conversationInMyLibrary(conversationId, libraryIds.value)
  }

  return {
    libraryIds,
    conversationKeptInLibrary,
  }
}
