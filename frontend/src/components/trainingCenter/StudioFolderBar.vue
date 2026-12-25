<script setup lang="ts">
import { computed, ref } from 'vue'
import { useRouter } from 'vue-router'

import { ChevronRight, FolderOpen, ImagePlus, ListVideo, Upload } from '@lucide/vue'

import I18nText from '@/components/common/I18nText.vue'
import type { CourseStudioState } from '@/components/trainingCenter/useCourseStudio'
import { useLanguage } from '@/composables/core/useLanguage'
import { studioTasks } from '@/utils/studioDesk'
import type { CenterCourse } from '@/utils/trainingCenterApi'
import { supportsStudio } from '@/utils/trainingCenterStudio'

const props = defineProps<{ course?: CenterCourse; studio: CourseStudioState }>()
const emit = defineEmits<{ back: [] }>()
const router = useRouter()
const { t } = useLanguage()
const input = ref<HTMLInputElement>()
const invalid = ref(0)
const canUpload = computed(() => props.course && supportsStudio(props.course))
const pending = computed(
  () =>
    studioTasks(props.studio).filter(
      (task) => task.courseId === props.course?.id && task.state !== 'released'
    ).length
)

function workspace(tab: 'media' | 'details') {
  if (props.course) void router.push({ query: { view: 'courses', course: props.course.id, tab } })
}
function upload() {
  if (
    !props.course ||
    !canUpload.value ||
    !props.studio.loaded ||
    props.studio.error ||
    !input.value?.files
  )
    return
  invalid.value = props.studio.enqueue(props.course, Array.from(input.value.files))
  input.value.value = ''
}
</script>

<template>
  <div class="folder-bar">
    <div class="path">
      <button
        type="button"
        class="back"
        :aria-label="t('trainingCenter.library.back')"
        @click="emit('back')"
      >
        <FolderOpen
          :size="17"
          aria-hidden="true"
        /><I18nText k="trainingCenter.library.title" />
      </button>
      <ChevronRight
        :size="15"
        aria-hidden="true"
      />
      <h2 aria-current="page">
        <template v-if="course">{{ course.title }}</template>
        <I18nText
          v-else
          k="trainingCenter.library.allVideos"
        />
      </h2>
    </div>
    <div
      v-if="course"
      class="buttons"
    >
      <button
        class="secondary cover-action"
        type="button"
        @click="workspace('details')"
      >
        <ImagePlus
          :size="16"
          aria-hidden="true"
        /><I18nText k="trainingCenter.library.cover" />
      </button>
      <template v-if="canUpload">
        <button
          class="secondary"
          type="button"
          @click="workspace('media')"
        >
          <ListVideo
            :size="16"
            aria-hidden="true"
          /><I18nText
            v-if="pending"
            k="trainingCenter.desk.pending"
            :params="{ n: pending }"
          />
          <I18nText
            v-else
            k="trainingCenter.studio.title"
          />
        </button>
        <input
          ref="input"
          type="file"
          accept="video/mp4,.mp4"
          multiple
          hidden
          @change="upload"
        />
        <button
          type="button"
          class="course-action"
          :disabled="!studio.loaded || !!studio.error"
          @click="input?.click()"
        >
          <Upload
            :size="16"
            aria-hidden="true"
          /><I18nText k="trainingCenter.studio.batch" />
        </button>
      </template>
    </div>
    <p
      v-if="canUpload && studio.error"
      role="alert"
    >
      <I18nText :k="studio.error" />
    </p>
    <p
      v-if="invalid"
      role="alert"
    >
      <I18nText
        k="trainingCenter.studio.skipped"
        :params="{ n: invalid }"
      />
    </p>
  </div>
</template>

<style scoped>
.folder-bar,
.buttons,
.path,
.back {
  display: flex;
  align-items: center;
  gap: 10px;
}
.folder-bar,
.buttons {
  flex-wrap: wrap;
}
.folder-bar {
  margin: 16px var(--media-inset) 0;
}
.path {
  flex: 1 1 310px;
  min-width: 0;
  color: var(--muted);
}
.back {
  min-height: 42px;
  gap: 6px;
  font-weight: 600;
  color: var(--accent);
  flex: none;
  background: transparent;
  border: none;
  padding: 0;
}
.back:hover {
  text-decoration: underline;
}
h2 {
  font-size: 17px;
  color: #152440;
  margin: 0;
  overflow-wrap: anywhere;
}
p {
  color: #a33121;
  margin: 0;
  flex-basis: 100%;
}
@container (max-width:560px) {
  .buttons button {
    flex: 1 1 auto;
  }
}
</style>
