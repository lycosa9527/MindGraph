<script setup lang="ts">
/**
 * Names of students who saved, sitting on the 16:9 slide.
 * Students get 点击编辑 on the example diagram, which opens the full canvas. The teacher opens a name to see that canvas.
 */
import { computed, onUnmounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'

import { Star, X } from '@lucide/vue'

import TrainingCanvasPreview from '@/components/training/TrainingCanvasPreview.vue'
import { useLanguage } from '@/composables'
import { useNotifications } from '@/composables/core/useNotifications'
import { trainingCanvasLocation } from '@/composables/training/applyTrainingSnapshot'
import { beginInteractEdit } from '@/composables/training/trainingInteractCanvas'
import {
  openInteractRehearsal,
  rehearsalStarOn,
  rehearsalStepKey,
  rehearsalStudents,
  toggleRehearsalStar,
} from '@/composables/training/trainingInteractRehearsal'
import { boxStyle, diagramBox, layoutShowsDiagram } from '@/config/trainingSlideLayouts'
import { useAuthStore } from '@/stores/auth'
import { useTrainingStore } from '@/stores/training'
import type { TrainingCourseStep } from '@/types/training'
import {
  type InteractDiagramRow,
  listInteractDiagrams,
  readInteractDiagram,
} from '@/utils/trainingInteractDiagramApi'

const props = defineProps<{
  step: TrainingCourseStep
  role: 'author' | 'student' | 'teacher'
}>()

const { t } = useLanguage()
const notify = useNotifications()
const auth = useAuthStore()
const training = useTrainingStore()
const route = useRoute()
const router = useRouter()
const rows = ref<InteractDiagramRow[]>([])
const reviewStep = ref<TrainingCourseStep | null>(null)
const reviewName = ref('')
const reviewIndex = ref(-1)
const stepKey = computed(() => rehearsalStepKey(props.step))
let timer = 0
let reviewTicket = 0

interface ReviewEntry {
  key: string
  name: string
  spec: Record<string, unknown> | null
  userId?: number
}

const diagramType = computed(() => props.step.interact_diagram || '')
const trying = computed(() => props.role === 'author')
const showEdit = computed(() => props.role === 'student' || trying.value)
const liveRole = computed(() => props.role === 'student' || props.role === 'teacher')

interface ListedName {
  key: string
  name: string
  spec: Record<string, unknown> | null
}

function copySpec(
  spec: Record<string, unknown> | null | undefined
): Record<string, unknown> | null {
  if (!spec || typeof spec !== 'object') return null
  return JSON.parse(JSON.stringify(spec)) as Record<string, unknown>
}

const listed = computed<ListedName[]>(() => {
  if (!trying.value) return []
  const students = rehearsalStudents(rehearsalStepKey(props.step))
  return [
    {
      key: 'default',
      name: t('training.builder.interactDefault'),
      spec: copySpec(props.step.diagram_spec),
    },
    ...students.map((row) => ({
      key: `student-${row.id}`,
      name: t('training.builder.interactStudent', { n: row.id }),
      spec: row.spec,
    })),
  ]
})
const diagramDockStyle = computed(() =>
  layoutShowsDiagram(props.step.layout) ? boxStyle(diagramBox(props.step)) : null
)

function stopPoll(): void {
  if (!timer) return
  window.clearInterval(timer)
  timer = 0
}

async function refresh(): Promise<void> {
  const orgId = training.snapshot.org_id
  if (!liveRole.value || orgId == null || !diagramType.value) return
  try {
    rows.value = await listInteractDiagrams(orgId)
  } catch {
    rows.value = []
  }
}

watch(
  () =>
    `${props.role}:${diagramType.value}:${training.snapshot.org_id ?? ''}:${training.snapshot.step_index ?? ''}:${props.step.position}`,
  () => {
    stopPoll()
    rows.value = []
    reviewStep.value = null
    reviewIndex.value = -1
    if (!liveRole.value || !diagramType.value) return
    void refresh()
    timer = window.setInterval(() => {
      void refresh()
    }, 3000)
  },
  { immediate: true }
)

onUnmounted(stopPoll)

async function edit(): Promise<void> {
  if (trying.value) {
    if (!openInteractRehearsal(props.step)) notify.warningKey('training.builder.interactTryBlocked')
    return
  }
  const target = trainingCanvasLocation(route.path, diagramType.value)
  if (!target) return
  const orgId = training.snapshot.org_id
  const mine = Number(auth.user?.id)
  let spec: Record<string, unknown> | null = null
  if (orgId != null && mine > 0) {
    try {
      const saved = await readInteractDiagram(orgId, mine)
      spec = saved.spec
    } catch {
      spec = null
    }
  }
  beginInteractEdit(route.fullPath, spec, training.snapshot.step_index ?? props.step.position)
  await router.push(target)
}

function reviewEntries(): ReviewEntry[] {
  if (trying.value) {
    return listed.value.map((row) => ({ key: row.key, name: row.name, spec: row.spec }))
  }
  return rows.value.map((row) => ({
    key: `user-${row.user_id}`,
    name: row.name,
    spec: null,
    userId: row.user_id,
  }))
}

function canvasStep(spec: Record<string, unknown> | null, key: string): TrainingCourseStep {
  return {
    id: `review-${key}`,
    position: props.step.position,
    type: 'canvas',
    page_key: 'canvas',
    diagram_type: diagramType.value,
    diagram_spec: spec,
  }
}

const canReviewPrev = computed(() => reviewIndex.value > 0)
const canReviewNext = computed(() => {
  const count = trying.value ? listed.value.length : rows.value.length
  return reviewIndex.value >= 0 && reviewIndex.value < count - 1
})
const reviewStarred = computed(() => {
  const row = reviewEntries()[reviewIndex.value]
  return Boolean(row && rehearsalStarOn(stepKey.value, row.key))
})
const reviewKey = computed(() => reviewEntries()[reviewIndex.value]?.key || '')

async function showAt(index: number): Promise<void> {
  const list = reviewEntries()
  const row = list[index]
  if (!row) return
  const ticket = (reviewTicket += 1)
  if (row.userId == null) {
    reviewIndex.value = index
    reviewName.value = row.name
    reviewStep.value = canvasStep(row.spec, row.key)
    return
  }
  const orgId = training.snapshot.org_id
  if (props.role !== 'teacher' || orgId == null) return
  try {
    const saved = await readInteractDiagram(orgId, row.userId)
    if (ticket !== reviewTicket) return
    reviewIndex.value = index
    reviewName.value = saved.name || row.name
    reviewStep.value = canvasStep(saved.spec, row.key)
  } catch {
    if (ticket !== reviewTicket) return
    notify.errorKey('training.builder.interactDiagramFailed')
  }
}

function openRow(row: InteractDiagramRow): void {
  const index = reviewEntries().findIndex((entry) => entry.userId === row.user_id)
  if (index >= 0) void showAt(index)
}

function openListed(row: ListedName): void {
  const index = reviewEntries().findIndex((entry) => entry.key === row.key)
  if (index >= 0) void showAt(index)
}

function stepReview(delta: number): void {
  void showAt(reviewIndex.value + delta)
}

function marked(rowKey: string): boolean {
  return rehearsalStarOn(stepKey.value, rowKey)
}

function toggleStar(): void {
  const row = reviewEntries()[reviewIndex.value]
  if (!row) return
  toggleRehearsalStar(stepKey.value, row.key)
}

function closeReview(): void {
  reviewTicket += 1
  reviewStep.value = null
  reviewIndex.value = -1
}
</script>

<template>
  <aside
    v-if="diagramType"
    class="name-box"
    :aria-label="t('training.builder.interactDiagramBox')"
  >
    <p class="name-box__title">
      <I18nText k="training.builder.interactDiagramBox" />
    </p>
    <ul v-if="trying">
      <li
        v-for="row in listed"
        :key="row.key"
      >
        <button
          type="button"
          class="name-box__person"
          @click="openListed(row)"
        >
          <Star
            v-if="marked(row.key)"
            class="name-box__mark"
            :size="13"
            fill="currentColor"
            aria-hidden="true"
          />
          <span>{{ row.name }}</span>
        </button>
      </li>
    </ul>
    <p
      v-else-if="rows.length === 0"
      class="name-box__empty"
    >
      <I18nText k="training.builder.interactDiagramEmpty" />
    </p>
    <ul v-else>
      <li
        v-for="row in rows"
        :key="row.user_id"
      >
        <button
          v-if="role === 'teacher'"
          type="button"
          class="name-box__person"
          @click="openRow(row)"
        >
          <Star
            v-if="marked(`user-${row.user_id}`)"
            class="name-box__mark"
            :size="13"
            fill="currentColor"
            aria-hidden="true"
          />
          <span>{{ row.name }}</span>
        </button>
        <span v-else>{{ row.name }}</span>
      </li>
    </ul>
    <button
      v-if="showEdit && !diagramDockStyle"
      type="button"
      class="name-box__edit"
      @click="edit"
    >
      <I18nText k="training.builder.interactDiagramEdit" />
    </button>
  </aside>
  <div
    v-if="showEdit && diagramType && diagramDockStyle"
    class="name-box__dock"
    :style="diagramDockStyle"
  >
    <button
      type="button"
      class="name-box__edit"
      @click="edit"
    >
      <I18nText k="training.builder.interactDiagramEdit" />
    </button>
  </div>
  <div
    v-if="reviewStep"
    class="name-box__review"
    role="dialog"
    :aria-label="reviewName"
  >
    <div class="name-box__sheet">
      <header>
        <h2>{{ reviewName }}</h2>
        <button
          type="button"
          :aria-label="t('training.builder.interactDiagramBack')"
          @click="closeReview"
        >
          <X
            :size="16"
            aria-hidden="true"
          />
        </button>
      </header>
      <div class="name-box__frame">
        <TrainingCanvasPreview
          :key="reviewKey"
          :diagram-type="reviewStep.diagram_type"
          :step="reviewStep"
          :interactive="false"
          :publish-bridge="false"
        />
      </div>
      <footer class="name-box__nav">
        <button
          type="button"
          :disabled="!canReviewPrev"
          @click="stepReview(-1)"
        >
          <I18nText k="training.builder.interactReviewPrev" />
        </button>
        <button
          type="button"
          :disabled="!canReviewNext"
          @click="stepReview(1)"
        >
          <I18nText k="training.builder.interactReviewNext" />
        </button>
        <button
          type="button"
          @click="closeReview"
        >
          <I18nText k="training.builder.interactReviewExit" />
        </button>
        <button
          type="button"
          :class="{ 'is-on': reviewStarred }"
          :aria-pressed="reviewStarred"
          :aria-label="t('training.builder.interactReviewStar')"
          @click="toggleStar"
        >
          <Star
            :size="15"
            :fill="reviewStarred ? 'currentColor' : 'none'"
            aria-hidden="true"
          />
        </button>
      </footer>
    </div>
  </div>
</template>

<style scoped>
.name-box {
  position: absolute;
  right: 2.5%;
  bottom: 6%;
  z-index: 8;
  display: flex;
  flex-direction: column;
  width: 22%;
  min-width: 7.5rem;
  max-height: 42%;
  padding: 0.45rem 0.5rem 0.5rem;
  border: 1px solid #d6d3d1;
  border-radius: 10px;
  background: rgb(255 255 255 / 0.96);
  box-shadow: 0 6px 16px rgb(28 25 23 / 0.12);
  color: #1c1917;
  pointer-events: auto;
}
.name-box__title {
  margin: 0;
  font-size: 12px;
  font-weight: 650;
  line-height: 1.3;
}
.name-box__empty {
  margin: 0.35rem 0 0;
  font-size: 12px;
  line-height: 1.35;
  color: #57534e;
}
.name-box ul {
  margin: 0.3rem 0 0;
  padding: 0;
  overflow: auto;
  list-style: none;
}
.name-box li span,
.name-box li button {
  display: block;
  width: 100%;
  padding: 0.2rem 0.15rem;
  border: 0;
  background: transparent;
  color: #1c1917;
  font-size: 13px;
  line-height: 1.3;
  text-align: left;
}
.name-box li button {
  border-radius: 6px;
  cursor: pointer;
}
.name-box li button.name-box__person {
  display: flex;
  align-items: center;
  gap: 0.3rem;
}
.name-box__mark {
  flex-shrink: 0;
  color: #ca8a04;
}
.name-box li button:hover {
  background: #f5f5f4;
}
.name-box__dock {
  position: absolute;
  z-index: 9;
  display: flex;
  align-items: flex-end;
  justify-content: center;
  padding: 0 0.5rem 0.55rem;
  pointer-events: none;
}
.name-box__edit {
  margin-top: 0.4rem;
  min-height: 28px;
  padding: 0 0.75rem;
  border: 1px solid #1c1917;
  border-radius: 9999px;
  background: #1c1917;
  color: #fafaf9;
  font-size: 0.8125rem;
  font-weight: 500;
  cursor: pointer;
  pointer-events: auto;
}
.name-box__review {
  position: fixed;
  z-index: 80;
  inset: 0;
  display: grid;
  place-items: center;
  background: rgb(12 10 9 / 0.72);
}
.name-box__sheet {
  width: min(64rem, calc(100vw - 2rem));
}
.name-box__review header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 0.75rem;
  margin-bottom: 0.4rem;
  color: #fafaf9;
}
.name-box__review h2 {
  margin: 0;
  font-size: 1rem;
}
.name-box__review header button {
  display: inline-flex;
  border: 0;
  background: transparent;
  color: #fafaf9;
  cursor: pointer;
}
.name-box__frame {
  width: 100%;
  aspect-ratio: 16 / 9;
  overflow: hidden;
  border-radius: 12px;
  background: #fff;
}
.name-box__nav {
  display: flex;
  justify-content: center;
  gap: 0.5rem;
  margin-top: 0.7rem;
}
.name-box__nav button {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  min-height: 32px;
  min-width: 2.4rem;
  padding: 0 0.9rem;
  border: 1px solid rgb(255 255 255 / 0.4);
  border-radius: 9999px;
  background: rgb(255 255 255 / 0.12);
  color: #fafaf9;
  font-size: 13px;
  font-weight: 550;
  cursor: pointer;
}
.name-box__nav button:hover:not(:disabled) {
  background: rgb(255 255 255 / 0.22);
}
.name-box__nav button:disabled {
  opacity: 0.38;
  cursor: default;
}
.name-box__nav button.is-on {
  color: #facc15;
  border-color: #facc15;
}
</style>
