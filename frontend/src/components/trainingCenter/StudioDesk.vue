<script setup lang="ts">
import { computed, ref, watch } from 'vue'

import { ArrowRight, BookOpen, ChevronRight, Film, ListChecks } from '@lucide/vue'

import I18nText from '@/components/common/I18nText.vue'
import StudioFilters from '@/components/trainingCenter/StudioFilters.vue'
import { useLanguage } from '@/composables/core/useLanguage'
import type { StudioView } from '@/router/trainingCenter'
import {
  type QueueFilter,
  type StudioTask,
  includedLessons,
  queueFilters,
  taskGroup,
  taskLabel,
} from '@/utils/studioDesk'
import type { CenterCourse } from '@/utils/trainingCenterApi'
import { videoTime } from '@/utils/trainingCenterProgress'

const props = defineProps<{
  courses: CenterCourse[]
  videoCount?: number
  tasks: StudioTask[]
  view: StudioView
  filter?: QueueFilter
  queueReady: boolean
  queueError: boolean
}>()
const emit = defineEmits<{
  open: [course: string, media?: boolean, job?: string]
  courses: []
  library: []
  filter: [filter: QueueFilter]
}>()
const { t } = useLanguage()
const visibility = [
  { value: 'all', labelKey: 'trainingCenter.desk.all' },
  { value: 'draft', labelKey: 'trainingCenter.draftMark' },
  { value: 'published', labelKey: 'trainingCenter.published' },
]
const search = ref('')
const status = ref('all')
const courseFilter = ref('')
const failedImages = ref(new Set<string>())
const chosen = computed(() => props.filter ?? 'all')
const byId = computed(() => new Map(props.courses.map((course) => [course.id, course])))
watch(byId, (courses) => {
  if (!courses.has(courseFilter.value)) courseFilter.value = ''
})
function clearQueue() {
  courseFilter.value = ''
  if (chosen.value !== 'all') emit('filter', 'all')
}
const needle = computed(() => search.value.trim().toLocaleLowerCase())
const matches = (value: string) => value.toLocaleLowerCase().includes(needle.value)
const courseRows = computed(() => {
  const pending = new Map<string, number>()
  for (const task of props.tasks) {
    if (task.state !== 'released') pending.set(task.courseId, (pending.get(task.courseId) ?? 0) + 1)
  }
  return props.courses
    .filter((course) => status.value === 'all' || course.status === status.value)
    .filter((course) => matches(course.title) || matches(course.summary))
    .map((course) => {
      const lessons = includedLessons(course)
      return {
        course,
        count: lessons.length,
        runtime: lessons.reduce((sum, lesson) => sum + lesson.duration_ms, 0),
        pending: pending.get(course.id) ?? 0,
      }
    })
})
const queue = computed(() =>
  props.tasks
    .filter((task) => {
      if (props.view === 'home') return task.state !== 'released'
      if (chosen.value !== 'all' && taskGroup(task) !== chosen.value) return false
      if (courseFilter.value && task.courseId !== courseFilter.value) return false
      return matches(task.title) || matches(byId.value.get(task.courseId)?.title ?? '')
    })
    .sort((a, b) => queueFilters.indexOf(taskGroup(a)) - queueFilters.indexOf(taskGroup(b)))
)
const shown = computed(() => (props.view === 'home' ? queue.value.slice(0, 6) : queue.value))
const drafts = computed(() =>
  courseRows.value.filter((row) => row.course.status === 'draft').slice(0, 4)
)
</script>

<template>
  <section
    v-if="view === 'home'"
    class="metrics"
    :aria-label="t('trainingCenter.desk.home')"
  >
    <button
      type="button"
      data-metric="library"
      @click="emit('library')"
    >
      <span><I18nText k="trainingCenter.library.title" /></span>
      <strong>{{ videoCount }}</strong>
      <ArrowRight :size="16" />
    </button>
    <button
      v-for="key in queueFilters.slice(1, 4)"
      :key="key"
      type="button"
      :data-metric="key"
      @click="emit('filter', key)"
    >
      <span><I18nText :k="`trainingCenter.desk.${key}`" /></span>
      <strong>{{
        queueReady && !queueError ? tasks.filter((task) => taskGroup(task) === key).length : '—'
      }}</strong>
      <ArrowRight :size="16" />
    </button>
  </section>
  <section
    v-if="view === 'courses'"
    class="catalog"
  >
    <StudioFilters
      v-model="search"
      search-key="trainingCenter.desk.search"
      :active="status !== 'all'"
      :matches="courseRows.length"
      :total="courses.length"
      @clear="status = 'all'"
    >
      <select
        v-model="status"
        class="course-input"
        :aria-label="t('trainingCenter.desk.visibility')"
      >
        <option
          v-for="option in visibility"
          :key="option.value"
          :value="option.value"
          :label="t(option.labelKey)"
        />
      </select>
    </StudioFilters>
    <div
      v-if="courseRows.length"
      class="cards"
    >
      <button
        v-for="row in courseRows"
        :key="row.course.id"
        type="button"
        class="course-panel card"
        @click="emit('open', row.course.id)"
      >
        <span class="art">
          <img
            v-if="row.course.cover_url && !failedImages.has(row.course.cover_url)"
            :src="row.course.cover_url"
            loading="lazy"
            alt=""
            @error="failedImages.add(row.course.cover_url)"
          />
          <BookOpen
            v-else
            :size="38"
            :stroke-width="1.5"
          />
        </span>
        <span class="card-body">
          <span class="facts">
            <span :class="{ live: row.course.status === 'published' }">
              <I18nText
                :k="
                  row.course.status === 'published'
                    ? 'trainingCenter.published'
                    : 'trainingCenter.draftMark'
                "
              />
            </span>
            <span v-if="row.pending"
              ><I18nText
                k="trainingCenter.desk.pending"
                :params="{ n: row.pending }"
            /></span>
          </span>
          <strong>{{ row.course.title }}</strong>
          <span class="facts">
            <I18nText
              k="trainingCenter.lessonCount"
              :params="{ n: row.count }"
            />
            <span
              v-if="row.runtime"
              dir="ltr"
              >{{ videoTime(row.runtime) }}</span
            >
            <ChevronRight :size="17" />
          </span>
        </span>
      </button>
    </div>
    <p
      v-else
      role="status"
      class="course-panel course-notice"
    >
      <I18nText
        :k="courses.length ? 'trainingCenter.desk.noMatches' : 'trainingCenter.desk.start'"
      />
    </p>
  </section>
  <section
    v-else
    class="queue"
    :class="{ 'course-panel': view === 'home' }"
  >
    <div
      v-if="view === 'home'"
      class="heading"
    >
      <h2><I18nText k="trainingCenter.desk.queue" /></h2>
      <button
        type="button"
        class="link"
        @click="emit('filter', 'all')"
      >
        <I18nText k="trainingCenter.library.jobs" /><ArrowRight :size="16" />
      </button>
    </div>
    <StudioFilters
      v-else-if="tasks.length"
      v-model="search"
      search-key="trainingCenter.desk.findMedia"
      :active="!!courseFilter || chosen !== 'all'"
      :matches="queue.length"
      :total="tasks.length"
      @clear="clearQueue"
    >
      <select
        v-model="courseFilter"
        class="course-input"
        :aria-label="t('trainingCenter.pickCourse')"
      >
        <option
          value=""
          :label="t('trainingCenter.desk.allCourses')"
        />
        <option
          v-for="course in courses"
          :key="course.id"
          :value="course.id"
        >
          {{ course.title }}
        </option>
      </select>
      <select
        class="course-input"
        :value="chosen"
        :aria-label="t('trainingCenter.desk.queue')"
        @change="emit('filter', ($event.target as HTMLSelectElement).value as QueueFilter)"
      >
        <option
          v-for="key in queueFilters"
          :key="key"
          :value="key"
          :label="t(`trainingCenter.desk.${key}`)"
        />
      </select>
    </StudioFilters>
    <button
      v-for="task in shown"
      :key="task.key"
      type="button"
      class="task"
      :disabled="!byId.has(task.courseId)"
      @click="emit('open', task.courseId, true, task.jobId)"
    >
      <span class="thumb"
        ><img
          v-if="task.thumbnail && !failedImages.has(task.thumbnail)"
          :src="task.thumbnail"
          alt=""
          loading="lazy"
          @error="failedImages.add(task.thumbnail)" /><Film
          v-else
          :size="18"
      /></span>
      <span class="description"
        ><strong>{{ task.title }}</strong
        ><span>{{ byId.get(task.courseId)?.title ?? t('trainingCenter.desk.reload') }}</span></span
      >
      <span :data-state="taskGroup(task)">
        <I18nText :k="taskLabel(task.state, byId.get(task.courseId)?.status === 'published')" />
        <span v-if="task.percent != null">{{ task.percent }}%</span>
      </span>
      <ChevronRight :size="17" />
    </button>
    <div
      v-if="!shown.length && !queueError"
      role="status"
      class="course-notice"
    >
      <ListChecks
        v-if="view === 'media' && queueReady"
        :size="32"
        :stroke-width="1.6"
        aria-hidden="true"
      />
      <I18nText
        :k="
          !queueReady
            ? 'certification.loading'
            : !courses.length
              ? 'trainingCenter.desk.start'
              : view === 'home'
                ? 'trainingCenter.desk.clear'
                : tasks.length
                  ? 'trainingCenter.desk.noMatches'
                  : 'trainingCenter.library.noJobs'
        "
      />
      <button
        v-if="view === 'media' && queueReady && !tasks.length && courses.length"
        type="button"
        class="link"
        @click="emit('library')"
      >
        <I18nText k="trainingCenter.library.title" /><ArrowRight
          :size="16"
          aria-hidden="true"
        />
      </button>
    </div>
  </section>
  <section
    v-if="view === 'home' && courses.length"
    class="course-panel queue"
  >
    <div class="heading">
      <h2>
        <I18nText :k="drafts.length ? 'trainingCenter.draftMark' : 'trainingCenter.desk.courses'" />
      </h2>
      <button
        type="button"
        class="link"
        @click="emit('courses')"
      >
        <I18nText k="trainingCenter.desk.allCourses" /><ArrowRight :size="16" />
      </button>
    </div>
    <button
      v-for="row in drafts.length ? drafts : courseRows.slice(0, 4)"
      :key="row.course.id"
      type="button"
      class="course-row"
      @click="emit('open', row.course.id)"
    >
      <BookOpen :size="18" />
      <strong class="description">{{ row.course.title }}</strong>
      <I18nText
        k="trainingCenter.lessonCount"
        :params="{ n: row.count }"
      />
      <ChevronRight :size="17" />
    </button>
  </section>
</template>

<style scoped>
.metrics,
.cards {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 16px;
}
.metrics {
  grid-template-columns: repeat(4, minmax(0, 1fr));
}
.metrics button,
.card,
.task,
.course-row {
  color: inherit;
  font: inherit;
  text-align: start;
  min-width: 0;
  overflow-wrap: anywhere;
}
.metrics button {
  display: grid;
  grid-template-columns: 1fr auto;
  align-items: center;
  gap: 6px;
  padding: 20px;
  background: white;
  border: 1px solid var(--line);
  border-radius: 14px;
  color: var(--muted);
}
.metrics button span {
  grid-column: 1/-1;
}
.metrics strong {
  font-size: 28px;
  color: #152440;
  line-height: 1.2;
}
.metrics button:hover,
.card:hover {
  border-color: var(--accent);
}
.link,
.heading,
.facts,
.task,
.course-row {
  display: flex;
  align-items: center;
  gap: 12px;
}
.heading {
  flex-wrap: wrap;
  justify-content: space-between;
  padding: 16px 20px;
}
.heading h2 {
  margin: 0;
  font-size: 17px;
}
.link {
  color: var(--accent);
  min-height: 40px;
  font-weight: 600;
}
.link:hover {
  text-decoration: underline;
}
.catalog :deep(.filters) {
  padding-top: 0;
}
.card {
  display: flex;
  flex-direction: column;
  padding: 0;
  overflow: hidden;
}
.art,
.thumb {
  background: #e7eefb;
  color: #5876b1;
  display: grid;
  place-items: center;
  aspect-ratio: 16/9;
  width: 100%;
}
img {
  width: 100%;
  height: 100%;
  object-fit: cover;
  min-height: 0;
}
.card-body {
  display: flex;
  flex-direction: column;
  flex: 1;
  gap: 12px;
  width: 100%;
  padding: 18px;
  box-sizing: border-box;
}
.card-body strong {
  font-size: 17px;
}
.facts {
  color: var(--muted);
  flex-wrap: wrap;
  margin-top: auto;
}
.facts:first-child {
  justify-content: space-between;
  margin: 0;
}
.facts svg {
  margin-inline-start: auto;
  color: var(--accent);
}
.live {
  color: #087851;
}
.task,
.course-row {
  width: 100%;
  padding: 16px var(--media-inset, 20px);
  border-top: 1px solid var(--line);
  background: none;
}
.task:enabled:hover,
.course-row:hover {
  background: #f4f7fb;
}
.thumb {
  width: 96px;
  flex: none;
  border-radius: 6px;
  overflow: hidden;
}
.description {
  display: grid;
  min-width: 0;
  gap: 3px;
  flex: 1;
}
.description span,
[data-state] {
  color: var(--muted);
}
[data-state] {
  max-width: 32%;
  display: inline-flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 4px;
  font-size: 13px;
  font-weight: 600;
  font-variant-numeric: tabular-nums;
  border-radius: 8px;
  background: #eff3f8;
  padding: 5px 10px;
}
[data-state='attention'] {
  color: #a33121;
  background: #fff1ed;
}
[data-state='review'] {
  color: var(--accent);
  background: #edf3ff;
}
[data-state='released'] {
  color: #087555;
  background: #e9f7f1;
}
@container (max-width:850px) {
  .metrics,
  .cards {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
}
@container (max-width:570px) {
  .metrics {
    gap: 6px;
  }
  .metrics button {
    padding: 12px;
    display: flex;
    align-items: start;
    flex-direction: column;
    justify-content: space-between;
  }
  .metrics svg {
    display: none;
  }
  .cards {
    grid-template-columns: 1fr;
  }
  .task {
    padding: 14px;
    gap: 8px;
  }
  .thumb {
    display: none;
  }
}
</style>
