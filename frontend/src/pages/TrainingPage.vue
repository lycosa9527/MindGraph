<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'

import TrainingCourseGrid from '@/components/training/TrainingCourseGrid.vue'
import TrainingLandingHeader from '@/components/training/TrainingLandingHeader.vue'
import TrainingLandingPreview from '@/components/training/TrainingLandingPreview.vue'
import { useNotifications } from '@/composables'
import { isTrainingRoomArmed } from '@/composables/training/applyTrainingSnapshot'
import {
  requestTrainingEnd,
  requestTrainingPause,
  requestTrainingPlay,
  requestTrainingResume,
  requestTrainingSearchOrgs,
  requestTrainingSelectOrg,
  requestTrainingStart,
  requestTrainingTakeover,
} from '@/composables/training/trainingCommands'
import { mergeSavedCourseCard } from '@/composables/training/trainingCourseTitle'
import { useTrainingHeartbeat } from '@/composables/training/useTrainingHeartbeat'
import { useAuthStore } from '@/stores/auth'
import { useTrainingStore } from '@/stores/training'
import type { TrainingCourse } from '@/types/training'
import { TrainingApiError, fetchTrainingCourse } from '@/utils/trainingApi'

const notify = useNotifications()
const authStore = useAuthStore()
const training = useTrainingStore()
const preview = ref<TrainingCourse | null>(null)
const previewIndex = ref(0)
const catalogLoading = ref(true)

const myUserId = computed(() => Number(authStore.user?.id))
const isForeignSession = computed(
  () =>
    training.isActive &&
    training.snapshot.instructor_id != null &&
    training.snapshot.instructor_id !== myUserId.value
)
const canControl = computed(() => training.isActive && !isForeignSession.value)
const canStart = computed(() =>
  Boolean(training.ready && training.selectedOrgId != null && !training.isActive)
)
const roomArmed = computed(() => canControl.value && isTrainingRoomArmed(training.snapshot))

useTrainingHeartbeat(() => Boolean(canControl.value && authStore.isPlatformLevel))

/** The card can be older than a publish from another tab, so the server decides. */
async function loadPublished(course: TrainingCourse): Promise<TrainingCourse | null> {
  try {
    const full = await fetchTrainingCourse(course.id, 'published')
    training.courses = training.courses.map((row) =>
      row.id === course.id ? { ...row, published_at: full.published_at } : row
    )
    return full
  } catch (error) {
    if (error instanceof TrainingApiError && error.code === 'unpublished') {
      notify.warningKey('training.courseNotPublished')
    } else {
      notify.errorKey('training.builder.previewLoadFailed')
    }
    return null
  }
}

async function applyCourse(course: TrainingCourse): Promise<void> {
  const previewing = training.selectedOrgId == null
  if (!previewing && course.published_at) {
    requestTrainingPlay(course.id)
    return
  }
  const full = await loadPublished(course)
  if (!full) return
  if (!previewing) {
    requestTrainingPlay(course.id)
    return
  }
  if (!full.steps?.length) {
    notify.warningKey('training.builder.previewEmpty')
    return
  }
  preview.value = full
  previewIndex.value = 0
}

function onSelectOrg(orgId: number | null): void {
  preview.value = null
  requestTrainingSelectOrg(orgId)
}

function onCourseRenamed(saved: TrainingCourse): void {
  training.courses = training.courses.map((row) =>
    row.id === saved.id ? mergeSavedCourseCard(row, saved) : row
  )
  if (preview.value?.id === saved.id) {
    preview.value = mergeSavedCourseCard(preview.value, saved)
  }
}

function onCourseDeleted(courseId: string): void {
  training.courses = training.courses.filter((row) => row.id !== courseId)
  if (preview.value?.id === courseId) preview.value = null
}

onMounted(() => {
  void Promise.all([training.loadOrgs(), training.loadCourses()]).finally(() => {
    catalogLoading.value = false
  })
})
</script>

<template>
  <div class="training-page">
    <TrainingLandingHeader
      :orgs="training.orgs"
      :selected-org-id="training.selectedOrgId"
      :ready="training.ready"
      :busy="training.busy"
      :can-control="canControl"
      :is-live="training.isLive"
      :is-paused="training.isPaused"
      :is-foreign="isForeignSession"
      @search="requestTrainingSearchOrgs"
      @select-org="onSelectOrg"
      @start="requestTrainingStart"
      @pause="requestTrainingPause"
      @resume="requestTrainingResume"
      @end="requestTrainingEnd"
      @takeover="requestTrainingTakeover"
    />
    <div class="training-page__body">
      <p
        v-if="canStart"
        class="training-page__hint"
      >
        <I18nText k="training.confirmStart" />
      </p>
      <p
        v-else-if="roomArmed"
        class="training-page__hint"
      >
        <I18nText k="training.moduleReady" />
      </p>
      <p
        v-else-if="training.selectedOrgId == null"
        class="training-page__hint"
      >
        <I18nText k="training.builder.previewHint" />
      </p>
      <p
        v-if="catalogLoading"
        class="training-page__hint"
      >
        <I18nText k="training.catalogLoading" />
      </p>
      <TrainingCourseGrid
        :courses="training.courses"
        :active-course-id="training.snapshot.course_id ?? null"
        @select="applyCourse"
        @renamed="onCourseRenamed"
        @deleted="onCourseDeleted"
      />
    </div>
    <TrainingLandingPreview
      v-if="preview"
      :course="preview"
      :index="previewIndex"
      @close="preview = null"
      @index="previewIndex = $event"
    />
  </div>
</template>

<style scoped>
.training-page {
  display: flex;
  flex: 1;
  min-height: 0;
  flex-direction: column;
  overflow: hidden;
  background: #fafaf9;
}
.training-page__body {
  flex: 1;
  overflow: auto;
  padding: 1.25rem 1.5rem 2rem;
}
.training-page__hint {
  max-width: 56rem;
  margin: 0 auto 1.25rem;
  color: #78716c;
  font-size: 0.85rem;
}
</style>
