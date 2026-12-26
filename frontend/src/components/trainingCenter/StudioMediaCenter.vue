<script setup lang="ts">
import { ref, useId, watch } from 'vue'

import { GalleryHorizontalEnd, ListChecks } from '@lucide/vue'

import I18nText from '@/components/common/I18nText.vue'
import StudioDesk from '@/components/trainingCenter/StudioDesk.vue'
import StudioMediaLibrary from '@/components/trainingCenter/StudioMediaLibrary.vue'
import type { CourseStudioState } from '@/components/trainingCenter/useCourseStudio'
import { useLanguage } from '@/composables/core/useLanguage'
import {
  type LibraryVideo,
  type QueueFilter,
  type StudioTask,
  queueFilter,
} from '@/utils/studioDesk'
import type { CenterCourse } from '@/utils/trainingCenterApi'

const props = defineProps<{
  library: boolean
  courses: CenterCourse[]
  videos: LibraryVideo[]
  studio: CourseStudioState
  tasks: StudioTask[]
  filter?: string
  queueReady: boolean
  queueError: string
}>()
const emit = defineEmits<{
  library: []
  filter: [filter: QueueFilter]
  open: [course: string, media?: boolean, job?: string]
  preview: [row: LibraryVideo]
  markers: [row: LibraryVideo]
}>()
const { t } = useLanguage()
const id = useId()
const tabs = [
  { key: 'library', icon: GalleryHorizontalEnd },
  { key: 'jobs', icon: ListChecks },
] as const
const lastFilter = ref<QueueFilter>('all')
watch(
  () => [props.library, props.filter] as const,
  ([library, filter]) => {
    if (!library) lastFilter.value = queueFilter(filter)
  },
  { immediate: true }
)

function select(index: number) {
  if ((index === 0) === props.library) return
  if (index === 0) emit('library')
  else emit('filter', lastFilter.value)
}

function navigate(event: KeyboardEvent, index: number) {
  if (event.altKey || event.ctrlKey || event.metaKey) return
  const targets: Record<string, number> = {
    Home: 0,
    End: 1,
    ArrowLeft: 1 - index,
    ArrowRight: 1 - index,
  }
  const next = targets[event.key]
  if (!Number.isInteger(next)) return
  event.preventDefault()
  document.getElementById(`${id}-${tabs[next].key}`)?.focus()
  select(next)
}
</script>

<template>
  <section class="course-panel media-center">
    <div
      class="media-tabs"
      role="tablist"
      :aria-label="t('trainingCenter.desk.media')"
    >
      <button
        v-for="(tab, index) in tabs"
        :id="`${id}-${tab.key}`"
        :key="tab.key"
        type="button"
        role="tab"
        :data-section="tab.key"
        :aria-selected="library === (index === 0)"
        :aria-controls="`${id}-${tab.key}-panel`"
        :tabindex="library === (index === 0) ? 0 : -1"
        @click="select(index)"
        @keydown="navigate($event, index)"
      >
        <component
          :is="tab.icon"
          :size="18"
          aria-hidden="true"
        />
        <I18nText
          :k="`trainingCenter.library.${tab.key === 'library' ? 'title' : 'jobs'}`"
          dense
          align="center"
        />
        <span class="count">{{
          index === 0 ? videos.length : queueReady && !queueError ? tasks.length : '—'
        }}</span>
      </button>
    </div>
    <div
      :id="`${id}-library-panel`"
      role="tabpanel"
      :aria-labelledby="`${id}-library`"
      :hidden="!library"
    >
      <KeepAlive>
        <StudioMediaLibrary
          v-if="library"
          :videos="videos"
          :catalog="courses"
          :studio="studio"
          @preview="emit('preview', $event)"
          @markers="emit('markers', $event)"
        />
      </KeepAlive>
    </div>
    <div
      :id="`${id}-jobs-panel`"
      role="tabpanel"
      :aria-labelledby="`${id}-jobs`"
      :hidden="library"
    >
      <p
        v-if="queueError"
        class="problem"
        role="alert"
      >
        <I18nText :k="queueError" />
      </p>
      <KeepAlive>
        <StudioDesk
          v-if="!library"
          view="media"
          :courses="courses"
          :tasks="tasks"
          :filter="lastFilter"
          :queue-ready="queueReady"
          :queue-error="!!queueError"
          @filter="emit('filter', $event)"
          @library="emit('library')"
          @open="(course, media, job) => emit('open', course, media, job)"
        />
      </KeepAlive>
    </div>
  </section>
</template>

<style scoped>
.media-center {
  --media-inset: clamp(14px, 2.3cqi, 24px);
  padding-top: var(--media-inset);
}
.media-tabs {
  display: inline-grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  max-width: calc(100% - 2 * var(--media-inset));
  margin-inline: var(--media-inset);
  box-sizing: border-box;
  padding: 4px;
  gap: 4px;
  border: 1px solid #e1e8f3;
  border-radius: 13px;
  background: #eef3fa;
}
[role='tab'] {
  display: flex;
  align-items: center;
  justify-content: center;
  min-width: 0;
  min-height: 42px;
  gap: 9px;
  padding: 8px 18px;
  border: none;
  background: transparent;
  border-radius: 9px;
  font-weight: 600;
  color: #465b78;
  transition:
    background-color 0.15s,
    box-shadow 0.15s,
    color 0.15s;
}
[role='tab']:hover {
  color: var(--accent);
  background: #ffffff80;
}
[role='tab'][aria-selected='true'] {
  background: white;
  color: var(--accent);
  box-shadow:
    0 1px 3px #11295220,
    0 0 0 1px #18396f0a;
}
.count {
  flex: none;
  min-width: 22px;
  padding: 0 7px;
  border-radius: 12px;
  line-height: 21px;
  font-size: 12px;
  font-variant-numeric: tabular-nums;
  background: #dfe7f2;
}
[aria-selected='true'] .count {
  background: var(--accent);
  color: white;
}
.problem {
  margin: 14px var(--media-inset) 0;
  color: #a33121;
}
@container (max-width: 560px) {
  .media-tabs {
    display: grid;
  }
  [role='tab'] {
    gap: 6px;
    padding-inline: 6px;
  }
}
@container (max-width: 390px) {
  [role='tab'] svg {
    display: none;
  }
}
@media (prefers-reduced-motion: reduce) {
  [role='tab'] {
    transition: none;
  }
}
</style>
