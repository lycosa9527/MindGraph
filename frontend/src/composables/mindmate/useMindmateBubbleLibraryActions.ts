/**
 * Save selected private-chat turns, or delete selected question-reply pairs.
 */
import { ref } from 'vue'

import { ElMessageBox } from 'element-plus'

import { useLanguage, useNotifications } from '@/composables'
import { useAuthStore } from '@/stores/auth'
import type { MindMateMessage } from '@/stores/mindmateActiveThread'
import { saveMindmateClipToLibrary } from '@/utils/saveMindmateClipToLibrary'

export function useMindmateBubbleLibraryActions(options: {
  deleteAssistantTurns: (messageIds: readonly string[]) => void
}) {
  const { t } = useLanguage()
  const notify = useNotifications()
  const authStore = useAuthStore()
  const savingToLibraryId = ref<string | null>(null)

  async function saveSelectedClip(input: {
    title: string
    messages: readonly MindMateMessage[]
    selectedIds: readonly string[]
  }): Promise<boolean> {
    if (!authStore.isAuthenticated) {
      notify.warningKey('mindmate.saveToLibraryNeedsLogin')
      return false
    }
    if (savingToLibraryId.value) {
      return false
    }
    if (input.selectedIds.length === 0) {
      notify.warningKey('mindmate.saveToLibraryNeedSelect')
      return false
    }
    savingToLibraryId.value = input.selectedIds[0] ?? 'clip'
    try {
      const saved = await saveMindmateClipToLibrary(input)
      if (saved) {
        notify.successKey('mindmate.saveToLibraryOk')
        return true
      }
      notify.errorKey('mindmate.saveToLibraryFailed')
      return false
    } catch {
      notify.errorKey('mindmate.saveToLibraryFailed')
      return false
    } finally {
      savingToLibraryId.value = null
    }
  }

  async function deleteSelectedTurns(messageIds: readonly string[]): Promise<boolean> {
    if (messageIds.length === 0) {
      notify.warningKey('mindmate.deleteSelect.needSelect')
      return false
    }
    try {
      await ElMessageBox.confirm(t('mindmate.deleteMessageConfirm'), t('common.delete'), {
        type: 'warning',
        confirmButtonText: t('common.delete'),
        cancelButtonText: t('common.cancel'),
      })
    } catch {
      return false
    }
    options.deleteAssistantTurns(messageIds)
    notify.successKey('mindmate.deleteMessageOk')
    return true
  }

  return {
    savingToLibraryId,
    saveSelectedClip,
    deleteSelectedTurns,
  }
}
