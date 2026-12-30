/**
 * Open, rename, download, and delete clips, sheets, teaching designs, and course resources.
 */
import { type Ref, ref } from 'vue'

import { ElMessageBox } from 'element-plus'

import { useLanguage, useNotifications } from '@/composables'
import { promptLibraryName } from '@/composables/sidebar/promptLibraryName'
import {
  type LibraryConversationClip,
  type LibraryConversationClipDetail,
  deleteLibraryConversationClip,
  fetchLibraryConversationClip,
  notifyMindmateLibraryClipsChanged,
} from '@/utils/libraryConversationClips'
import {
  type LibraryCourseResource,
  deleteLibraryCourseResource,
  renameLibraryCourseResource,
} from '@/utils/libraryCourseResources'
import {
  type LibraryLearningSheet,
  deleteLibraryLearningSheet,
  downloadLibraryLearningSheet,
  fetchLibraryLearningSheetBlob,
} from '@/utils/libraryLearningSheets'
import {
  type LibraryTeachingDesign,
  deleteLibraryTeachingDesign,
  downloadLibraryTeachingDesign,
  fetchLibraryTeachingDesignBlob,
  renameLibraryTeachingDesign,
} from '@/utils/libraryTeachingDesigns'

export function useMyResourceLibraryAssetActions(options: {
  sheets: Ref<LibraryLearningSheet[]>
  clips: Ref<LibraryConversationClip[]>
  onCourseSaved: (row: LibraryCourseResource) => void
  onCourseDeleted: (resourceId: string) => void
  onDesignSaved: (row: LibraryTeachingDesign) => void
  onDesignDeleted: (designId: string) => void
}) {
  const { t } = useLanguage()
  const notify = useNotifications()

  const viewerTitle = ref('')
  const viewerFormat = ref<'pdf' | 'docx'>('pdf')
  const viewerBlob = ref<Blob | null>(null)
  const viewerDesign = ref<LibraryTeachingDesign | null>(null)
  const exportingDesign = ref(false)
  const clipViewer = ref<LibraryConversationClipDetail | null>(null)
  const openingSheetId = ref('')
  const replaceCourseId = ref('')
  const replaceCourseFolderId = ref('')
  const shareCourse = ref<LibraryCourseResource | null>(null)
  const shareOpen = ref(false)

  function closeViewer(): void {
    viewerTitle.value = ''
    viewerBlob.value = null
    viewerDesign.value = null
    clipViewer.value = null
  }

  function onViewerFailed(): void {
    const failedDesign = Boolean(viewerDesign.value)
    closeViewer()
    notify.errorKey(
      failedDesign
        ? 'sidebar.resource.teachingDesignOpenFailed'
        : 'sidebar.resource.learningSheetOpenFailed'
    )
  }

  async function openClip(clip: LibraryConversationClip): Promise<void> {
    if (openingSheetId.value) {
      return
    }
    openingSheetId.value = clip.id
    try {
      const detail = await fetchLibraryConversationClip(clip.id)
      if (!detail) {
        notify.errorKey('sidebar.resource.conversationClipOpenFailed')
        return
      }
      closeViewer()
      clipViewer.value = detail
    } catch {
      notify.errorKey('sidebar.resource.conversationClipOpenFailed')
    } finally {
      openingSheetId.value = ''
    }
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
    options.clips.value = options.clips.value.filter((item) => item.id !== clip.id)
    notifyMindmateLibraryClipsChanged()
    notify.successKey('sidebar.resource.conversationClipDeleted')
  }

  async function openSheet(sheet: LibraryLearningSheet): Promise<void> {
    if (openingSheetId.value) {
      return
    }
    openingSheetId.value = sheet.id
    try {
      const blob = await fetchLibraryLearningSheetBlob(sheet.id)
      if (!blob) {
        notify.errorKey('sidebar.resource.learningSheetOpenFailed')
        return
      }
      closeViewer()
      viewerTitle.value = sheet.title
      viewerFormat.value = sheet.file_format
      viewerBlob.value = blob
      viewerDesign.value = null
    } catch {
      notify.errorKey('sidebar.resource.learningSheetOpenFailed')
    } finally {
      openingSheetId.value = ''
    }
  }

  async function downloadSheet(sheet: LibraryLearningSheet): Promise<void> {
    const result = await downloadLibraryLearningSheet(sheet)
    if (result === 'failed') {
      notify.errorKey('sidebar.resource.learningSheetDownloadFailed')
    }
  }

  async function openDesign(design: LibraryTeachingDesign): Promise<void> {
    if (openingSheetId.value) {
      return
    }
    openingSheetId.value = design.id
    try {
      const blob = await fetchLibraryTeachingDesignBlob(design.id)
      if (!blob) {
        notify.errorKey('sidebar.resource.teachingDesignOpenFailed')
        return
      }
      closeViewer()
      viewerTitle.value = design.title
      viewerFormat.value = 'docx'
      viewerBlob.value = blob
      viewerDesign.value = design
    } catch {
      notify.errorKey('sidebar.resource.teachingDesignOpenFailed')
    } finally {
      openingSheetId.value = ''
    }
  }

  async function downloadDesign(design: LibraryTeachingDesign): Promise<void> {
    if (exportingDesign.value) {
      return
    }
    exportingDesign.value = true
    try {
      const result = await downloadLibraryTeachingDesign(design)
      if (result === 'failed') {
        notify.errorKey('sidebar.resource.teachingDesignDownloadFailed')
      }
    } finally {
      exportingDesign.value = false
    }
  }

  function exportOpenDesign(): void {
    if (viewerDesign.value) {
      void downloadDesign(viewerDesign.value)
    }
  }

  async function renameDesign(design: LibraryTeachingDesign): Promise<void> {
    const currentName = design.title.trim()
    const name = await promptLibraryName(
      t,
      t('sidebar.resource.teachingDesignRenameTitle'),
      t('sidebar.resource.teachingDesignRenamePrompt'),
      currentName
    )
    if (!name || name === currentName) {
      return
    }
    const ok = await renameLibraryTeachingDesign(design.id, name)
    if (!ok) {
      notify.errorKey('sidebar.resource.teachingDesignRenameFailed')
      return
    }
    options.onDesignSaved({ ...design, title: name, updated_at: new Date().toISOString() })
  }

  async function deleteDesign(design: LibraryTeachingDesign): Promise<void> {
    try {
      await ElMessageBox.confirm(
        t('sidebar.resource.teachingDesignDeleteConfirm'),
        t('sidebar.resource.teachingDesignDeleteTitle'),
        {
          confirmButtonText: t('common.ok'),
          cancelButtonText: t('common.cancel'),
          type: 'warning',
        }
      )
    } catch {
      return
    }
    const ok = await deleteLibraryTeachingDesign(design.id)
    if (!ok) {
      notify.errorKey('sidebar.resource.teachingDesignDeleteFailed')
      return
    }
    options.onDesignDeleted(design.id)
    notify.successKey('sidebar.resource.teachingDesignDeleted')
  }

  async function deleteSheet(sheet: LibraryLearningSheet): Promise<void> {
    try {
      await ElMessageBox.confirm(
        t('sidebar.resource.learningSheetDeleteConfirm'),
        t('sidebar.resource.learningSheetDeleteTitle'),
        {
          confirmButtonText: t('common.ok'),
          cancelButtonText: t('common.cancel'),
          type: 'warning',
        }
      )
    } catch {
      return
    }
    const ok = await deleteLibraryLearningSheet(sheet.id)
    if (!ok) {
      notify.errorKey('sidebar.resource.learningSheetDeleteFailed')
      return
    }
    options.sheets.value = options.sheets.value.filter((item) => item.id !== sheet.id)
    notify.successKey('sidebar.resource.learningSheetDeleted')
  }

  function openCourseShare(course: LibraryCourseResource): void {
    shareCourse.value = course
    shareOpen.value = true
  }

  async function renameCourse(course: LibraryCourseResource): Promise<void> {
    const title = await promptLibraryName(
      t,
      t('sidebar.resource.courseResourceRenameTitle'),
      t('sidebar.resource.courseResourceRenamePrompt'),
      course.title
    )
    if (!title) {
      return
    }
    const saved = await renameLibraryCourseResource(course.id, title)
    if (!saved) {
      notify.errorKey('sidebar.resource.courseResourceRenameFailed')
      return
    }
    options.onCourseSaved(saved)
  }

  async function deleteCourse(course: LibraryCourseResource): Promise<void> {
    try {
      await ElMessageBox.confirm(
        t('sidebar.resource.courseResourceDeleteConfirm'),
        t('sidebar.resource.courseResourceDeleteTitle'),
        {
          confirmButtonText: t('common.ok'),
          cancelButtonText: t('common.cancel'),
          type: 'warning',
        }
      )
    } catch {
      return
    }
    const ok = await deleteLibraryCourseResource(course.id)
    if (!ok) {
      notify.errorKey('sidebar.resource.courseResourceDeleteFailed')
      return
    }
    options.onCourseDeleted(course.id)
    notify.successKey('sidebar.resource.courseResourceDeleted')
  }

  return {
    viewerTitle,
    viewerFormat,
    viewerBlob,
    viewerDesign,
    exportingDesign,
    exportOpenDesign,
    clipViewer,
    closeViewer,
    onViewerFailed,
    replaceCourseId,
    replaceCourseFolderId,
    shareCourse,
    shareOpen,
    openClip,
    deleteClip,
    openSheet,
    downloadSheet,
    deleteSheet,
    openDesign,
    downloadDesign,
    renameDesign,
    deleteDesign,
    openCourseShare,
    renameCourse,
    deleteCourse,
  }
}
