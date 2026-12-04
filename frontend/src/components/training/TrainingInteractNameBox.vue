<script setup lang="ts">
/**
 * Names of students who saved, sitting on the 16:9 slide.
 * Students get 点击编辑 on the example diagram, which opens the full canvas. The teacher opens a name to see that canvas.
 */
import { computed, onUnmounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'

import { X } from '@lucide/vue'

import TrainingCanvasPreview from '@/components/training/TrainingCanvasPreview.vue'
import { useLanguage } from '@/composables'
import { useNotifications } from '@/composables/core/useNotifications'
import { trainingCanvasLocation } from '@/composables/training/applyTrainingSnapshot'
import { beginInteractEdit } from '@/composables/training/trainingInteractCanvas'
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
let timer = 0

const diagramType = computed(() => props.step.interact_diagram || '')
const liveRole = computed(() => props.role === 'student' || props.role === 'teacher')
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

async function openRow(row: InteractDiagramRow): Promise<void> {
  const orgId = training.snapshot.org_id
  if (props.role !== 'teacher' || orgId == null) return
  try {
    const saved = await readInteractDiagram(orgId, row.user_id)
    reviewName.value = saved.name || row.name
    reviewStep.value = {
      position: props.step.position,
      type: 'canvas',
      page_key: 'canvas',
      diagram_type: diagramType.value,
      diagram_spec: saved.spec,
    }
  } catch {
    notify.errorKey('training.builder.interactDiagramFailed')
  }
}

function closeReview(): void {
  reviewStep.value = null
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
    <p
      v-if="role === 'author'"
      class="name-box__empty"
    >
      <I18nText k="training.builder.interactDiagramWaiting" />
    </p>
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
          @click="openRow(row)"
        >
          {{ row.name }}
        </button>
        <span v-else>{{ row.name }}</span>
      </li>
    </ul>
    <button
      v-if="role === 'student' && !diagramDockStyle"
      type="button"
      class="name-box__edit"
      @click="edit"
    >
      <I18nText k="training.builder.interactDiagramEdit" />
    </button>
  </aside>
  <div
    v-if="role === 'student' && diagramType && diagramDockStyle"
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
          :diagram-type="reviewStep.diagram_type"
          :step="reviewStep"
          :interactive="false"
          :publish-bridge="false"
        />
      </div>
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
</style>
