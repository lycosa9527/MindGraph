/**
 * App-lifetime teaching-instruction Word export and library archive.
 * Fetch and download stay alive after leaving the MindMate page.
 */
import { ref } from 'vue'

import { defineStore } from 'pinia'

import { notify } from '@/composables/core/notifications'
import { i18n } from '@/i18n'
import { useAuthStore } from '@/stores/auth'
import type { MindMateMessage } from '@/stores/mindmateActiveThread'
import {
  downloadTeachingDesignDocx,
  teachingDesignExportFailI18nKey,
} from '@/utils/exportTeachingDesignDocx'
import {
  archiveLibraryTeachingDesign,
  notifyMindmateLibraryTeachingDesignsChanged,
} from '@/utils/libraryTeachingDesigns'
import {
  TEACHING_INSTRUCTION_KIND,
  isTeachingDesignAssistantMessage,
  isTeachingInstructionReply,
} from '@/utils/mindmateTeachingDesignFlag'

const STARTED_TOAST_MS = 6000
const RESULT_TOAST_MS = 6000

function translate(key: string): string {
  return i18n.global.t(key) as string
}

function replyKindOf(message: MindMateMessage): string | undefined {
  return (
    message.replyKind ||
    (isTeachingInstructionReply(message.content) ? TEACHING_INSTRUCTION_KIND : undefined)
  )
}

export const useTeachingDesignExportStore = defineStore('teachingDesignExport', () => {
  const exportingMessageId = ref<string | null>(null)
  const archivingMessageId = ref<string | null>(null)

  async function archiveAssistantMessage(
    message: MindMateMessage,
    userPrompt?: string,
    conversationId?: string | null
  ): Promise<boolean> {
    const authStore = useAuthStore()
    if (!authStore.isAuthenticated) {
      notify.error(translate('mindmate.openCanvasLoginRequired'))
      return false
    }
    if (!isTeachingDesignAssistantMessage(message)) {
      notify.error(translate('mindmate.exportWordTemplateFailNotFlagged'), RESULT_TOAST_MS)
      return false
    }
    if (archivingMessageId.value) {
      return false
    }
    archivingMessageId.value = message.id
    try {
      const saved = await archiveLibraryTeachingDesign({
        assistantMarkdown: message.content,
        replyKind: replyKindOf(message),
        userPrompt,
        conversationId,
        messageId: message.difyMessageId || message.id,
      })
      if (!saved) {
        notify.error(translate('mindmate.saveToLibraryFailed'), RESULT_TOAST_MS)
        return false
      }
      notifyMindmateLibraryTeachingDesignsChanged()
      notify.success(translate('mindmate.saveToLibraryOk'), RESULT_TOAST_MS)
      return true
    } catch {
      notify.error(translate('mindmate.saveToLibraryFailed'), RESULT_TOAST_MS)
      return false
    } finally {
      archivingMessageId.value = null
    }
  }

  async function exportAssistantMessage(
    message: MindMateMessage,
    userPrompt?: string,
    conversationId?: string | null
  ): Promise<void> {
    const authStore = useAuthStore()
    if (!authStore.isAuthenticated) {
      notify.error(translate('mindmate.openCanvasLoginRequired'))
      return
    }
    if (!isTeachingDesignAssistantMessage(message)) {
      notify.error(translate('mindmate.exportWordTemplateFailNotFlagged'), RESULT_TOAST_MS)
      return
    }
    if (exportingMessageId.value) {
      return
    }
    exportingMessageId.value = message.id
    notify.info(translate('mindmate.exportWordTemplateStarted'), STARTED_TOAST_MS)
    try {
      await downloadTeachingDesignDocx({
        assistantMarkdown: message.content,
        replyKind: message.replyKind,
        userPrompt,
      })
      notify.success(translate('mindmate.exportWordTemplateOk'), RESULT_TOAST_MS)
      try {
        const saved = await archiveLibraryTeachingDesign({
          assistantMarkdown: message.content,
          replyKind: replyKindOf(message),
          userPrompt,
          conversationId,
          messageId: message.difyMessageId || message.id,
        })
        if (saved) {
          notifyMindmateLibraryTeachingDesignsChanged()
        }
      } catch {
        return
      }
    } catch (error) {
      notify.error(translate(teachingDesignExportFailI18nKey(error)), RESULT_TOAST_MS)
    } finally {
      exportingMessageId.value = null
    }
  }

  return {
    exportingMessageId,
    archivingMessageId,
    exportAssistantMessage,
    archiveAssistantMessage,
  }
})
