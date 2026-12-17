<script setup lang="ts">
import {
  computed,
  defineAsyncComponent,
  nextTick,
  onBeforeUnmount,
  onMounted,
  ref,
  shallowRef,
  useId,
} from 'vue'

import { Captions, ClipboardCheck, MessagesSquare, Network, Undo2 } from '@lucide/vue'

import I18nText from '@/components/common/I18nText.vue'
import { useLanguage } from '@/composables/core/useLanguage'
import type { CenterLesson } from '@/utils/trainingCenterApi'
import { videoComplete, videoTime } from '@/utils/trainingCenterProgress'
import { type LessonStudy, fetchLessonStudy } from '@/utils/trainingCenterStudy'

import CourseCaptions from './CourseCaptions.vue'
import CourseCompanion from './CourseCompanion.vue'

const CourseStudyMap = defineAsyncComponent(() => import('./CourseStudyMap.vue'))
const LessonQuiz = defineAsyncComponent(() => import('./LessonQuiz.vue'))
const props = defineProps<{
  lesson: CenterLesson
  currentMs: number
  furthestMs: number
  ranges?: [number, number][]
  activeId?: number
  jump: (id: string, revision: string) => Promise<boolean>
}>()
const emit = defineEmits<{
  seek: [ms: number]
  study: [data?: LessonStudy]
  answered: [count: number]
  completed: [correct: number]
}>()
const { t } = useLanguage()
const id = useId()
const studyTabs = [
  { key: 'chat', icon: MessagesSquare },
  { key: 'transcript', icon: Captions },
  { key: 'map', icon: Network },
] as const
const tabs = computed(() =>
  props.lesson.quiz_required ? [...studyTabs, { key: 'quiz', icon: ClipboardCheck }] : studyTabs
)
const selected = ref(0)
const mountMap = ref(false)
const mountQuiz = ref(false)
const loading = ref(true)
const study = shallowRef<LessonStudy>()
const jumping = ref(false)
const jumpFailed = ref(false)
const gap = computed(() => {
  if (!props.ranges || videoComplete(props.lesson)) return null
  const first = props.ranges[0]
  const ms = first?.[0] === 0 ? first[1] : 0
  return props.currentMs > ms || props.ranges.some(([start]) => start > ms) ? ms : null
})
let controller: AbortController | undefined

async function load() {
  controller?.abort()
  controller = new AbortController()
  const { signal } = controller
  loading.value = true
  jumpFailed.value = false
  try {
    const data = await fetchLessonStudy(props.lesson.id, signal)
    if (!signal.aborted) study.value = data
  } catch {
    // A map refresh must not unmount the ongoing conversation or transcript.
    if (!signal.aborted && study.value) jumpFailed.value = true
  } finally {
    if (!signal.aborted) {
      emit('study', study.value)
      loading.value = false
    }
  }
}

async function navigate(nodeId: string) {
  if (jumping.value || loading.value || !study.value) return
  jumping.value = true
  try {
    jumpFailed.value = !(await props.jump(nodeId, study.value.revision))
  } catch {
    jumpFailed.value = true
  } finally {
    jumping.value = false
  }
}

function open(index: number) {
  selected.value = index
  if (tabs.value[index].key === 'map') mountMap.value = true
  if (tabs.value[index].key === 'quiz') mountQuiz.value = true
}

async function showQuiz() {
  const index = tabs.value.findIndex((tab) => tab.key === 'quiz')
  if (index < 0) return
  open(index)
  await nextTick()
  const tab = document.getElementById(`${id}-tab-${index}`)
  tab?.focus({ preventScroll: true })
  tab?.scrollIntoView?.({ block: 'start' })
}

function onKey(event: KeyboardEvent) {
  const count = tabs.value.length
  const targets: Record<string, number> = {
    ArrowRight: (selected.value + 1) % count,
    ArrowLeft: (selected.value + count - 1) % count,
    Home: 0,
    End: count - 1,
  }
  if (!Number.isInteger(targets[event.key])) return
  event.preventDefault()
  open(targets[event.key])
  document.getElementById(`${id}-tab-${selected.value}`)?.focus()
}

defineExpose({ showQuiz })
onMounted(load)
onBeforeUnmount(() => controller?.abort())
</script>

<template>
  <div class="course-panel study">
    <div
      class="tabs"
      role="tablist"
      :aria-label="t('trainingCenter.study.tools')"
      @keydown="onKey"
    >
      <button
        v-for="(tab, i) in tabs"
        :id="`${id}-tab-${i}`"
        :key="tab.key"
        type="button"
        role="tab"
        :aria-controls="`${id}-panel-${i}`"
        :aria-selected="selected === i"
        :tabindex="selected === i ? 0 : -1"
        @click="open(i)"
      >
        <component
          :is="tab.icon"
          :size="18"
        />
        <I18nText :k="`trainingCenter.study.${tab.key}`" />
      </button>
    </div>
    <button
      v-if="gap != null"
      class="gap"
      type="button"
      @click="emit('seek', gap)"
    >
      <Undo2 :size="15" /><I18nText k="trainingCenter.study.gap" /> · {{ videoTime(gap) }}
    </button>
    <section
      v-for="(tab, i) in tabs"
      v-show="selected === i"
      :id="`${id}-panel-${i}`"
      :key="tab.key"
      role="tabpanel"
      :aria-labelledby="`${id}-tab-${i}`"
    >
      <template v-if="tab.key === 'quiz'">
        <LessonQuiz
          v-if="mountQuiz"
          :lesson="lesson"
          :active="selected === i"
          @answered="emit('answered', $event)"
          @completed="emit('completed', $event)"
        />
      </template>
      <template v-else-if="study">
        <CourseCompanion
          v-if="tab.key === 'chat'"
          :lesson-id="lesson.id"
          :current-ms="currentMs"
        />
        <CourseCaptions
          v-else-if="tab.key === 'transcript'"
          :cues="study.cues"
          :active-id="activeId"
          :visible="selected === i"
          :ranges="ranges"
          :furthest-ms="furthestMs"
          @seek="emit('seek', $event)"
        />
        <template v-else-if="mountMap">
          <div
            v-if="jumpFailed"
            role="alert"
            class="notice"
          >
            <I18nText k="trainingCenter.study.jumpFailed" />
            <button
              type="button"
              @click="load"
            >
              <I18nText k="trainingCenter.retry" />
            </button>
          </div>
          <CourseStudyMap
            v-if="study.map"
            :map="study.map"
            :quiz-required="lesson.quiz_required"
            :current-ms="currentMs"
            :busy="jumping || loading"
            @jump="navigate"
          />
          <div
            v-else
            class="notice"
          >
            <I18nText k="trainingCenter.study.noMap" />
          </div>
        </template>
      </template>
      <div
        v-else-if="selected === i"
        class="notice"
        role="status"
      >
        <template v-if="loading"><I18nText k="certification.loading" /></template>
        <template v-else>
          <I18nText k="trainingCenter.study.unavailable" />
          <button
            type="button"
            @click="load"
          >
            <I18nText k="trainingCenter.retry" />
          </button>
        </template>
      </div>
    </section>
  </div>
</template>

<style scoped>
.study {
  overflow: hidden;
  margin-top: 16px;
  container-type: inline-size;
}
.tabs,
.tabs button,
.gap,
.notice {
  display: flex;
  align-items: center;
  gap: 8px;
}
.tabs {
  border-bottom: 1px solid var(--line);
  padding: 0 14px;
}
button {
  padding: 0;
  font: inherit;
  border: 0;
  background: none;
  color: var(--accent);
  font-weight: 600;
}
.tabs button {
  justify-content: center;
  min-width: 0;
  overflow-wrap: anywhere;
  scroll-margin-top: 12px;
  padding: 16px 12px;
  color: var(--muted);
  position: relative;
}
.tabs button:hover,
.tabs button[aria-selected='true'] {
  color: var(--accent);
}
.tabs button[aria-selected='true']::after {
  content: '';
  position: absolute;
  inset: auto 8px -1px;
  height: 3px;
  border-radius: 3px;
  background: currentColor;
}
.gap {
  padding: 10px 16px;
  width: 100%;
  font-size: 13px;
  background: #eff5ff;
}
.notice {
  justify-content: center;
  padding: 24px;
  color: var(--muted);
}
@container (max-width: 560px) {
  .tabs {
    padding: 0;
    gap: 0;
  }
  .tabs button {
    flex: 1;
    padding: 12px 4px;
    flex-direction: column;
    font-size: 13px;
    gap: 4px;
  }
}
</style>
