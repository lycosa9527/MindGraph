/**
 * Autosave keeps the course a draft. Publish freezes it as the copy classes play.
 */
import { type ComputedRef, computed, ref } from 'vue'

import { useLanguage, useNotifications } from '@/composables'
import { useTrainingBuilderStore } from '@/stores/trainingBuilder'
import type { TrainingCourse } from '@/types/training'
import { TrainingApiError, publishTrainingCourse } from '@/utils/trainingApi'

export type TrainingBuilderPublishState = 'draft' | 'changed' | 'published' | 'publishing'

type PublishMeta = Pick<TrainingCourse, 'published_at' | 'unpublished_changes'>

export function useTrainingBuilderPublish(options: {
  flush: () => Promise<void>
  isDirty: ComputedRef<boolean>
}): {
  publishState: ComputedRef<TrainingBuilderPublishState>
  rememberPublish: (course: PublishMeta) => void
  publish: () => Promise<void>
} {
  const { t } = useLanguage()
  const notify = useNotifications()
  const builder = useTrainingBuilderStore()
  const publishedAt = ref<string | null>(null)
  const serverChanged = ref(true)
  const publishing = ref(false)

  const publishState = computed((): TrainingBuilderPublishState => {
    if (publishing.value) return 'publishing'
    if (!publishedAt.value) return 'draft'
    if (serverChanged.value || options.isDirty.value) return 'changed'
    return 'published'
  })

  function rememberPublish(course: PublishMeta): void {
    publishedAt.value = course.published_at ?? null
    serverChanged.value = course.unpublished_changes !== false
  }

  async function publish(): Promise<void> {
    const courseId = builder.courseId
    if (!courseId || publishing.value || !builder.steps.length) return
    publishing.value = true
    try {
      await options.flush()
      const saved = await publishTrainingCourse(courseId)
      if (builder.courseId !== courseId) return
      rememberPublish(saved)
      notify.successKey('training.builder.publishDone')
    } catch (error) {
      if (error instanceof TrainingApiError && error.code === 'draft_conflict') {
        notify.errorKey('training.builder.saveConflict')
        return
      }
      const detail = error instanceof Error ? error.message : ''
      notify.error(detail && detail !== 'publish' ? detail : t('training.builder.publishFailed'))
    } finally {
      publishing.value = false
    }
  }

  return { publishState, rememberPublish, publish }
}
