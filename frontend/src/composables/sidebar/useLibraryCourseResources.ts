/**
 * Load AI course resources for My library when the feature flag is on.
 */
import { computed, ref } from 'vue'

import { useAuthStore } from '@/stores'
import { useFeatureFlagsStore } from '@/stores/featureFlags'
import {
  type LibraryCourseResource,
  listLibraryCourseResources,
} from '@/utils/libraryCourseResources'

export function useLibraryCourseResources() {
  const authStore = useAuthStore()
  const featureFlagsStore = useFeatureFlagsStore()
  const courses = ref<LibraryCourseResource[]>([])
  const coursesLoading = ref(false)
  const coursesLoadFailed = ref(false)
  const courseFeatureOn = computed(() => featureFlagsStore.getFeatureAiCourseResource())

  function courseOfId(id: string): LibraryCourseResource | undefined {
    return courses.value.find((row) => row.id === id)
  }

  function removeCourse(resourceId: string): void {
    courses.value = courses.value.filter((row) => row.id !== resourceId)
  }

  function upsertCourse(row: LibraryCourseResource): void {
    const index = courses.value.findIndex((item) => item.id === row.id)
    if (index < 0) {
      courses.value = [row, ...courses.value]
      return
    }
    const next = [...courses.value]
    next[index] = row
    courses.value = next
  }

  async function loadCourses(): Promise<void> {
    if (!authStore.isAuthenticated || !courseFeatureOn.value) {
      courses.value = []
      coursesLoadFailed.value = false
      coursesLoading.value = false
      return
    }
    const keepVisible = courses.value.length > 0
    if (!keepVisible) {
      coursesLoading.value = true
    }
    coursesLoadFailed.value = false
    try {
      courses.value = await listLibraryCourseResources()
    } catch {
      if (!keepVisible) {
        courses.value = []
      }
      coursesLoadFailed.value = true
    } finally {
      coursesLoading.value = false
    }
  }

  return {
    courses,
    coursesLoading,
    coursesLoadFailed,
    courseFeatureOn,
    courseOfId,
    removeCourse,
    upsertCourse,
    loadCourses,
  }
}
