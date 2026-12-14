<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'

import I18nText from '@/components/common/I18nText.vue'
import TrainingCenterAuthor from '@/components/trainingCenter/TrainingCenterAuthor.vue'
import { useNotifications } from '@/composables/core/useNotifications'
import { type CenterProgram, fetchTrainingProgram } from '@/utils/trainingCenterApi'

const router = useRouter()
const notify = useNotifications()
const program = ref<CenterProgram | null>(null)
const loading = ref(true)

const visible = computed(() => program.value?.courses ?? [])

async function load(): Promise<void> {
  loading.value = true
  try {
    program.value = await fetchTrainingProgram()
  } catch {
    notify.errorKey('trainingCenter.loadFailed')
  } finally {
    loading.value = false
  }
}

function openLesson(lessonId: string): void {
  void router.push(`/certification/courses/${lessonId}`)
}

onMounted(() => {
  void load()
})
</script>

<template>
  <div class="center-page">
    <h1><I18nText k="trainingCenter.coursesTitle" /></h1>
    <p><I18nText k="trainingCenter.coursesIntro" /></p>
    <p v-if="loading"><I18nText k="certification.loading" /></p>
    <p v-else-if="visible.length === 0"><I18nText k="trainingCenter.coursesEmpty" /></p>
    <section
      v-for="course in visible"
      :key="course.id"
    >
      <h2>{{ course.title }}</h2>
      <p v-if="course.summary">{{ course.summary }}</p>
      <ul>
        <li
          v-for="lesson in course.lessons"
          :key="lesson.id"
        >
          <button
            type="button"
            @click="openLesson(lesson.id)"
          >
            {{ lesson.title }}
          </button>
          <span v-if="lesson.complete"><I18nText k="trainingCenter.complete" /></span>
          <span v-else>
            <I18nText
              k="trainingCenter.progress"
              :params="{
                done: Math.round(lesson.credited_ms / 60000),
                total: Math.round(lesson.required_ms / 60000),
              }"
            />
          </span>
        </li>
      </ul>
    </section>
    <TrainingCenterAuthor
      v-if="program?.author"
      :program="program"
      @saved="load"
    />
  </div>
</template>

<style scoped>
.center-page {
  height: 100%;
  overflow: auto;
  padding: 24px;
  background: #fafaf9;
}

.center-page h1 {
  margin: 0 0 8px;
  font-size: 22px;
}

.center-page h2 {
  margin: 24px 0 8px;
  font-size: 16px;
}

.center-page p {
  margin: 0 0 12px;
  max-width: 40rem;
}

.center-page ul {
  list-style: none;
  margin: 0;
  padding: 0;
  display: flex;
  flex-direction: column;
  gap: 8px;
  max-width: 40rem;
}

.center-page li {
  display: flex;
  gap: 12px;
  align-items: center;
}
</style>
