/**
 * Conversation excerpts shown on the My library chats tab.
 */
import { computed, onMounted, onUnmounted, ref } from 'vue'

import { ElMessageBox } from 'element-plus'

import { useLanguage, useNotifications } from '@/composables'
import { promptLibraryName } from '@/composables/sidebar/promptLibraryName'
import { useAuthStore } from '@/stores'
import {
  type LibraryConversationClip,
  type LibraryConversationClipDetail,
  MINDMATE_LIBRARY_CLIPS_CHANGED_EVENT,
  deleteLibraryConversationClip,
  fetchLibraryConversationClip,
  listLibraryConversationClips,
  notifyMindmateLibraryClipsChanged,
  renameLibraryConversationClip,
} from '@/utils/libraryConversationClips'

export function useMyLibraryConversationClips() {
  const { t } = useLanguage()
  const notify = useNotifications()
  const authStore = useAuthStore()
  const clips = ref<LibraryConversationClip[]>([])
  const clipsLoading = ref(false)
  const clipsLoadFailed = ref(false)
  const clipViewer = ref<LibraryConversationClipDetail | null>(null)
  const openingClipId = ref('')

  async function loadClips(): Promise<void> {
    if (!authStore.isAuthenticated) {
      clips.value = []
      clipsLoadFailed.value = false
      return
    }
    clipsLoading.value = clips.value.length === 0
    clipsLoadFailed.value = false
    try {
      clips.value = await listLibraryConversationClips()
    } catch {
      clips.value = []
      clipsLoadFailed.value = true
    } finally {
      clipsLoading.value = false
    }
  }

  async function openClip(clip: LibraryConversationClip): Promise<void> {
    if (openingClipId.value) {
      return
    }
    openingClipId.value = clip.id
    try {
      const detail = await fetchLibraryConversationClip(clip.id)
      if (!detail) {
        notify.errorKey('sidebar.resource.conversationClipOpenFailed')
        return
      }
      clipViewer.value = detail
    } catch {
      notify.errorKey('sidebar.resource.conversationClipOpenFailed')
    } finally {
      openingClipId.value = ''
    }
  }

  function closeClipViewer(): void {
    clipViewer.value = null
  }

  async function renameClip(clip: LibraryConversationClip): Promise<void> {
    const currentName = clip.title.trim()
    const name = await promptLibraryName(
      t,
      t('sidebar.chatHistory.renameTitle'),
      t('sidebar.chatHistory.renamePrompt'),
      currentName
    )
    if (!name || name === currentName) {
      return
    }
    const ok = await renameLibraryConversationClip(clip.id, name)
    if (!ok) {
      notify.errorKey('sidebar.chatHistory.renameFailed')
      return
    }
    clips.value = clips.value.map((row) => (row.id === clip.id ? { ...row, title: name } : row))
    notifyMindmateLibraryClipsChanged()
  }

  async function deleteClip(clip: LibraryConversationClip): Promise<void> {
    try {
      await ElMessageBox.confirm(
        t('sidebar.resource.conversationClipDeleteConfirm'),
        t('sidebar.actions.delete'),
        {
          confirmButtonText: t('common.delete'),
          cancelButtonText: t('common.cancel'),
          type: 'warning',
        }
      )
    } catch {
      return
    }
    const ok = await deleteLibraryConversationClip(clip.id)
    if (!ok) {
      notify.errorKey('sidebar.resource.conversationClipDeleteFailed')
      return
    }
    clips.value = clips.value.filter((row) => row.id !== clip.id)
    notifyMindmateLibraryClipsChanged()
    notify.successKey('sidebar.resource.conversationClipDeleted')
  }

  function onClipCommand(clip: LibraryConversationClip, command: string): void {
    if (command === 'rename') {
      void renameClip(clip)
      return
    }
    if (command === 'delete') {
      void deleteClip(clip)
    }
  }

  function clipTitle(clip: LibraryConversationClip): string {
    return clip.title.trim() || t('sidebar.history.untitled')
  }

  const clipCards = computed(() => clips.value)

  onMounted(() => {
    void loadClips()
    window.addEventListener(MINDMATE_LIBRARY_CLIPS_CHANGED_EVENT, loadClips)
  })

  onUnmounted(() => {
    window.removeEventListener(MINDMATE_LIBRARY_CLIPS_CHANGED_EVENT, loadClips)
  })

  return {
    clips: clipCards,
    clipsLoading,
    clipsLoadFailed,
    clipViewer,
    clipTitle,
    openClip,
    closeClipViewer,
    onClipCommand,
    loadClips,
  }
}
