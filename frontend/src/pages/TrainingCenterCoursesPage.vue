<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'

import I18nText from '@/components/common/I18nText.vue'
import CourseLanding from '@/components/trainingCenter/CourseLanding.vue'
import {
  type CenterActivity,
  type CenterProgram,
  fetchTrainingHistory,
  fetchTrainingProgram,
} from '@/utils/trainingCenterApi'
import { lessonLocation } from '@/utils/trainingCenterNavigation'
import { learnerCourses, selectCourse } from '@/utils/trainingCenterProgress'

const router = useRouter()
const route = useRoute()
const program = ref<CenterProgram | null>(null)
const history = ref<CenterActivity[] | null>(null)
const loading = ref(true)
const historyLoading = ref(false)

const visible = computed(() =>
  program.value ? learnerCourses(program.value, route.query.course) : []
)
const selected = computed(() => selectCourse(visible.value, route.query.course))

async function loadHistory(): Promise<void> {
  historyLoading.value = true
  try {
    history.value = (await fetchTrainingHistory()).items
  } catch {
    history.value = null
  } finally {
    historyLoading.value = false
  }
}

async function load(): Promise<void> {
  loading.value = true
  try {
    program.value = await fetchTrainingProgram()
    if (visible.value.length) void loadHistory()
  } catch {
    program.value = null
  } finally {
    loading.value = false
  }
}

function choose(course: string): void {
  void router.replace({ query: { ...route.query, course } })
}

async function openLesson(lessonId: string): Promise<void> {
  const course = visible.value.find((item) => item.lessons.some((lesson) => lesson.id === lessonId))
  if (!course) return
  if (route.query.course !== course.id) {
    await router.replace({ query: { ...route.query, course: course.id } })
  }
  await router.push(lessonLocation(lessonId, course.id))
}

onMounted(() => {
  void load()
})
</script>

<template>
  <div class="min-h-0 flex-1">
    <div
      class="course-space"
      data-theme="Udacity"
      tabindex="0"
    >
      <div class="course-shell">
        <p
          v-if="loading"
          role="status"
        >
          <I18nText k="certification.loading" />
        </p>
        <div
          v-else-if="!program"
          role="alert"
        >
          <p><I18nText k="trainingCenter.loadFailed" /></p>
          <button
            type="button"
            class="course-action"
            @click="load"
          >
            <I18nText k="trainingCenter.retry" />
          </button>
        </div>
        <p v-else-if="!selected">
          <I18nText k="trainingCenter.coursesEmpty" />
        </p>
        <CourseLanding
          v-else
          :courses="visible"
          :selected="selected"
          :history="history"
          :history-loading="historyLoading"
          @choose="choose"
          @open="openLesson"
          @retry-history="loadHistory"
        />
      </div>
    </div>
  </div>
</template>

<style src="@/components/trainingCenter/courseSpace.css"></style>
