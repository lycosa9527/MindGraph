<script setup lang="ts">
import { computed, ref, watch } from 'vue'

import { LockKeyhole } from '@lucide/vue'

import I18nText from '@/components/common/I18nText.vue'
import { useLanguage } from '@/composables/core/useLanguage'
import type { CenterLesson } from '@/utils/trainingCenterApi'
import { lessonPercent, quizPending, videoTime } from '@/utils/trainingCenterProgress'
import { seekWithinWatched } from '@/utils/trainingCenterSeek'

const props = defineProps<{
  lessons: CenterLesson[]
  highlight?: string
  classroom?: boolean
  chapterId?: string
  furthestMs?: number
  ranges?: [number, number][]
}>()
const emit = defineEmits<{ open: [id: string]; seek: [ms: number] }>()
const { t } = useLanguage()
const released = computed(() => props.lessons.filter((item) => item.status === 'published'))
const done = computed(() => released.value.filter((item) => item.complete).length)
const percentages = computed(() => props.lessons.map(lessonPercent))
const lectureTimes = computed(() => {
  const times = new Map<string, number>()
  for (const item of props.lessons) {
    const title = item.lecture_title
    if (title) times.set(title, (times.get(title) ?? 0) + item.duration_ms)
  }
  return times
})
const list = ref<HTMLOListElement>()

function locked(ms: number): boolean {
  return seekWithinWatched(ms, props.furthestMs ?? 0, props.ranges) == null
}

function status(item: CenterLesson): string {
  if (item.status === 'planned') return 'trainingCenter.planned'
  if (!item.has_video) return 'trainingCenter.noVideo'
  if (item.complete) return 'trainingCenter.complete'
  if (quizPending(item)) return 'trainingCenter.quiz.pending'
  if (props.classroom && item.id === props.highlight) return 'trainingCenter.current'
  return item.credited_ms ? 'trainingCenter.inProgress' : 'trainingCenter.notStarted'
}

watch(
  [
    list,
    () => props.highlight,
    () => props.lessons.findIndex((item) => item.id === props.highlight),
  ],
  ([box]) => {
    if (!props.classroom || !box) return
    const current = box.querySelector<HTMLElement>('[aria-current="step"]')
    if (current) box.scrollTop = Math.max(0, current.offsetTop - 56)
  },
  { flush: 'post' }
)
</script>

<template>
  <section
    class="course-panel syllabus"
    :class="{ compact: classroom }"
  >
    <header>
      <h2><I18nText k="trainingCenter.outlineTab" /></h2>
      <span
        v-if="released.length"
        class="count"
      >
        <I18nText
          k="trainingCenter.progress"
          :params="{ done, total: released.length }"
        />
      </span>
    </header>
    <p v-if="!lessons.length"><I18nText k="trainingCenter.lessonsEmpty" /></p>
    <ol
      v-else
      ref="list"
    >
      <li
        v-for="(item, index) in lessons"
        :key="item.id"
      >
        <h3 v-if="item.lecture_title && item.lecture_title !== lessons[index - 1]?.lecture_title">
          <span>{{ item.lecture_title }}</span>
          <span class="duration">{{ videoTime(lectureTimes.get(item.lecture_title) ?? 0) }}</span>
        </h3>
        <button
          type="button"
          class="lesson"
          :class="{
            active: item.id === highlight,
            finished: item.complete,
            planned: item.status === 'planned',
          }"
          :disabled="!item.has_video"
          :title="item.status === 'planned' ? t('trainingCenter.noVideo') : undefined"
          :aria-current="classroom && item.id === highlight ? 'step' : undefined"
          @click="emit('open', item.id)"
        >
          <span
            class="marker"
            role="img"
            :aria-label="`${t('trainingCenter.lessonNumber', { n: index + 1 })} · ${percentages[index]}%`"
            :title="item.has_video ? `${percentages[index]}%` : undefined"
          >
            <svg
              viewBox="0 0 36 36"
              aria-hidden="true"
            >
              <circle
                cx="18"
                cy="18"
                r="16.5"
              />
              <circle
                class="credit"
                cx="18"
                cy="18"
                r="16.5"
                pathLength="100"
                stroke-dasharray="100 100"
                :stroke-dashoffset="100 - percentages[index]"
              />
            </svg>
            {{ String(index + 1).padStart(2, '0') }}
          </span>
          <span class="title">
            {{ item.title }}
            <I18nText
              v-if="item.status === 'draft'"
              class="draft"
              k="trainingCenter.draftMark"
              dense
            />
          </span>
          <span class="state">
            <LockKeyhole
              v-if="item.status === 'planned'"
              :size="14"
              aria-hidden="true"
            />
            <I18nText
              :k="status(item)"
              dense
            />
          </span>
          <span
            v-if="item.duration_ms > 0"
            class="duration"
            >{{ videoTime(item.duration_ms) }}</span
          >
        </button>
        <ul v-if="classroom && item.id === highlight && item.chapters.length">
          <li
            v-for="chapter in item.chapters"
            :key="chapter.id"
          >
            <button
              type="button"
              class="chapter"
              :disabled="locked(chapter.start_ms)"
              :aria-current="chapter.id === chapterId ? 'location' : undefined"
              @click="emit('seek', chapter.start_ms)"
            >
              <span>{{ chapter.title }}</span>
              <LockKeyhole
                v-if="locked(chapter.start_ms)"
                :size="13"
              />
              <span class="duration">{{ videoTime(chapter.start_ms) }}</span>
            </button>
          </li>
        </ul>
      </li>
    </ol>
  </section>
</template>

<style scoped>
.syllabus {
  container-type: inline-size;
}
header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  flex-wrap: wrap;
  padding: 18px 20px;
  border-bottom: 1px solid var(--line);
}
h2 {
  font-size: 17px;
  margin: 0;
}
h3 {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  padding: 12px 14px;
  margin: 6px 0 2px;
  background: #f0f4fa;
  border-radius: 9px;
  font-size: 14px;
  line-height: 1.5;
}
h3 .duration {
  flex-shrink: 0;
  font-weight: 500;
}
.count {
  font-size: 13px;
  color: var(--muted);
}
p {
  margin: 20px;
  color: var(--muted);
}
ol,
ul {
  margin: 0;
  padding: 8px;
  list-style: none;
}
ol {
  position: relative;
}
.compact ol {
  max-height: 64dvh;
  overflow-y: auto;
  overscroll-behavior: contain;
}
button {
  width: 100%;
  font: inherit;
  color: inherit;
  border: 0;
  background: none;
  text-align: start;
  border-radius: 11px;
  overflow-wrap: anywhere;
}
button:disabled {
  cursor: not-allowed;
  color: var(--muted);
}
button:enabled:hover {
  background-color: #f0f5fb;
}
.lesson {
  display: grid;
  grid-template-columns: auto minmax(0, 1fr) fit-content(28%) auto;
  gap: 14px;
  align-items: center;
  padding: 16px 14px;
}
.marker {
  position: relative;
  display: grid;
  place-items: center;
  width: 36px;
  height: 36px;
  background: #f8fafc;
  color: var(--muted);
  border-radius: 50%;
  font-size: 12px;
  font-weight: 650;
  font-variant-numeric: tabular-nums;
  direction: ltr;
}
.marker svg {
  position: absolute;
  inset: 0;
  width: 100%;
  height: 100%;
  fill: none;
  stroke: #dce4ed;
  stroke-width: 2.5;
  transform: rotate(-90deg);
}
.credit {
  stroke: #16a36a;
}
@media (prefers-reduced-motion: no-preference) {
  .credit {
    transition: stroke-dashoffset 400ms ease;
  }
}
.title {
  font-weight: 600;
}
.draft {
  font-size: 12px;
  color: var(--muted);
  margin-inline-start: 6px;
}
.duration,
.state {
  font-size: 12px;
  color: var(--muted);
}
.state {
  display: flex;
  align-items: center;
  gap: 5px;
}
.duration {
  font-variant-numeric: tabular-nums;
  white-space: nowrap;
  direction: ltr;
}
.lesson.active {
  background: #ebf2ff;
  color: var(--accent);
}
.active .marker {
  color: var(--accent);
  background: white;
}
.active .state {
  color: var(--accent);
}
.finished .marker {
  background: #d9f7ec;
  color: #087851;
}
.finished .state {
  color: #087851;
}
ul {
  margin-inline-start: 26px;
  padding: 4px 0 8px;
  padding-inline-start: 12px;
  border-inline-start: 1px solid var(--line);
}
.chapter {
  display: flex;
  align-items: center;
  gap: 6px;
  padding: 10px;
  font-size: 13px;
}
.chapter span:first-child {
  margin-inline-end: auto;
}
.chapter[aria-current] {
  color: var(--accent);
  font-weight: 600;
}
@container (max-width: 480px) {
  .lesson {
    grid-template-columns: auto minmax(0, 1fr) auto;
    gap: 3px 10px;
    padding: 12px 10px;
  }
  .marker {
    grid-row: 1 / 3;
  }
  .state {
    grid-row: 2;
    grid-column: 2;
  }
  .duration {
    grid-column: 3;
    grid-row: 1 / 3;
  }
}
</style>
