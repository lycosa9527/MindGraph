<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'

import CoursePlayer from '@/components/trainingCenter/CoursePlayer.vue'
import { type CenterCourse, fetchTrainingProgram } from '@/utils/trainingCenterApi'
import type { LessonUpdate } from '@/utils/trainingCenterProgress'

const route = useRoute()
const router = useRouter()
const course = ref<CenterCourse>()
const restores = ref(0)
let pendingUpdate: LessonUpdate | undefined

const lessonId = computed(() => {
  const raw = route.params.lessonId
  return typeof raw === 'string' ? raw : ''
})

watch(
  [lessonId, restores],
  async ([id, restore], [, previousRestore], onCleanup) => {
    if (restore === previousRestore && course.value?.lessons.some((lesson) => lesson.id === id))
      return
    course.value = undefined
    pendingUpdate = undefined
    if (!id) return
    let stale = false
    onCleanup(() => {
      stale = true
    })
    try {
      const program = await fetchTrainingProgram()
      if (stale) return
      course.value = program.courses.find((item) => item.lessons.some((lesson) => lesson.id === id))
      const lesson = course.value?.lessons.find((item) => item.id === id)
      if (lesson && pendingUpdate) Object.assign(lesson, pendingUpdate)
      pendingUpdate = undefined
    } catch {
      // The lesson detail can still play without the wider syllabus.
    }
  },
  { immediate: true }
)

function updateProgress(id: string, result: LessonUpdate): void {
  if (id !== lessonId.value) return
  const lesson = course.value?.lessons.find((item) => item.id === id)
  if (lesson) Object.assign(lesson, result)
  else pendingUpdate = { ...pendingUpdate, ...result }
}

function back(): void {
  void router.push({ path: '/certification/courses', query: { course: course.value?.id } })
}
</script>

<template>
  <div class="min-h-0 flex-1">
    <div
      :key="lessonId"
      class="course-space"
      tabindex="0"
    >
      <div class="course-shell classroom-shell">
        <CoursePlayer
          v-if="lessonId"
          :key="lessonId"
          :lesson-id="lessonId"
          :siblings="course?.lessons"
          @progress="updateProgress"
          @restore="restores++"
          @back="back"
        />
      </div>
    </div>
  </div>
</template>

<style src="@/components/trainingCenter/courseSpace.css"></style>
<style scoped>
.course-space .classroom-shell {
  max-width: 1480px;
}
</style>
