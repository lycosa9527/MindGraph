/**
 * Keep MindMate conversation routing in the store while the sidebar is mounted.
 * Recent history and My library list chats before the MindMate panel exists.
 */
import { watch } from 'vue'

import { useConversations, usePinnedConversations } from '@/composables/queries'
import { useMindMateStore } from '@/stores/mindmate'

export function useSyncMindmateConversations(): void {
  const mindMateStore = useMindMateStore()
  const { data: conversationsData } = useConversations()
  const { data: pinnedData } = usePinnedConversations()

  watch(
    [conversationsData, pinnedData],
    ([convs, pinned]) => {
      if (convs && pinned !== undefined) {
        mindMateStore.syncConversationsFromQuery(convs, pinned)
      }
    },
    { immediate: true }
  )
}
