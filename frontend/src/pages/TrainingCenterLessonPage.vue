<script setup lang="ts">
import { computed } from 'vue'
import { useRoute, useRouter } from 'vue-router'

import I18nText from '@/components/common/I18nText.vue'
import CoursePlayer from '@/components/trainingCenter/CoursePlayer.vue'

const route = useRoute()
const router = useRouter()

const lessonId = computed(() => {
  const raw = route.params.lessonId
  return typeof raw === 'string' ? raw : ''
})

function back(): void {
  void router.push('/certification/courses')
}
</script>

<template>
  <div class="center-page">
    <button
      type="button"
      @click="back"
    >
      <I18nText k="trainingCenter.back" />
    </button>
    <CoursePlayer
      v-if="lessonId"
      :key="lessonId"
      :lesson-id="lessonId"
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

.center-page button {
  margin-bottom: 16px;
}
</style>
