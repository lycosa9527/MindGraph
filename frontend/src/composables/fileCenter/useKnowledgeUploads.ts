import { type Ref, computed } from 'vue'

import { notify } from '@/composables/core/notifications'
import type { useFileCenterMutations } from '@/composables/fileCenter/useFileCenter'
import { bilingualNotifyWithSuffix, joinNotifyMessages } from '@/i18n/bilingualNotifyMessage'
import type { KnowledgeDocument } from '@/stores/knowledgeSpace'
import { MAX_FILES_PER_PACKAGE, MAX_KNOWLEDGE_FILE_BYTES } from '@/utils/knowledgePackageLimit'

const ALLOWED_EXTENSIONS = ['pdf', 'docx', 'txt', 'md', 'jpg', 'jpeg', 'png']

function rejectFile(file: File): boolean {
  if (file.size > MAX_KNOWLEDGE_FILE_BYTES) {
    notify.errorKey('settings.knowledge.fileTooLarge')
    return true
  }
  const extension = file.name.slice(file.name.lastIndexOf('.') + 1).toLowerCase()
  if (!file.name.includes('.') || !ALLOWED_EXTENSIONS.includes(extension)) {
    notify.errorKey('settings.knowledge.unsupportedType')
    return true
  }
  return false
}

export function useKnowledgeUploads(
  openedId: Ref<number | null>,
  documents: Ref<KnowledgeDocument[]>,
  {
    uploadFile,
    startProcessing,
  }: Pick<ReturnType<typeof useFileCenterMutations>, 'uploadFile' | 'startProcessing'>
) {
  const busy = computed(() => uploadFile.isPending.value || startProcessing.isPending.value)
  const uploadDisabled = computed(
    () => busy.value || documents.value.length >= MAX_FILES_PER_PACKAGE
  )

  async function storeFiles(files: File[]): Promise<void> {
    const packageId = openedId.value
    if (packageId === null || busy.value) return
    const room = MAX_FILES_PER_PACKAGE - documents.value.length
    let stored = 0
    for (const file of files) {
      if (stored >= room) {
        notify.errorKey('settings.knowledge.folderFull')
        break
      }
      if (rejectFile(file)) continue
      try {
        await uploadFile.mutateAsync({ packageId, file })
        stored += 1
      } catch {
        // The mutation reports the individual error. Other files can still be stored.
        continue
      }
    }
    if (stored === 0) return

    let queued: number
    try {
      const result = await startProcessing.mutateAsync(packageId)
      queued = result.processed_count
    } catch {
      // startProcessing reports the request error.
      return
    }
    // The count is folder-wide; another request may already have claimed our files.
    const summary = joinNotifyMessages([
      bilingualNotifyWithSuffix('fileCenter.statusPending', `: ${stored}/${files.length}`),
      bilingualNotifyWithSuffix('settings.knowledge.process.queued', `: ${queued}`),
    ])
    if (stored < files.length || queued < stored) notify.warning(summary)
    else notify.success(summary)
  }

  function onPick(event: Event): void {
    const input = event.target as HTMLInputElement
    const files = Array.from(input.files ?? [])
    input.value = ''
    void storeFiles(files)
  }

  return { uploadDisabled, storeFiles, onPick }
}
