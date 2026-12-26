<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { onBeforeRouteLeave } from 'vue-router'

import { useEventListener } from '@vueuse/core'

import { CheckCircle2, CircleAlert, RefreshCw, Shuffle, SlidersHorizontal } from '@lucide/vue'

import QuestionBank from '@/components/certification/QuestionBank.vue'
import '@/components/certification/assessment.css'
import '@/components/certification/management.css'
import I18nText from '@/components/common/I18nText.vue'
import { useLanguage } from '@/composables/core/useLanguage'
import {
  type CertLibrary,
  type CertOverlap,
  fetchCertLibrary,
  fetchCertOverlap,
  saveCertBlueprint,
} from '@/utils/certificationApi'

const { t } = useLanguage()
const library = ref<CertLibrary | null>(null)
const loading = ref(true)
const failed = ref(false)
const saving = ref(false)
const editing = ref(false)
const bankBusy = ref(false)
const busy = computed(() => saving.value || bankBusy.value)
const overlap = ref<CertOverlap | null>(null)
const errorKey = ref('')
const saved = ref(false)
const fields = [
  { name: 'pass_percent', key: 'certification.passMark', max: 100 },
  { name: 'minutes', key: 'trainingCenter.durationMinutes', max: 120 },
] as const

function values(exam: CertLibrary['exam']) {
  return {
    pass_percent: exam.pass_percent,
    minutes: exam.time_limit_seconds / 60,
  }
}
const draft = ref<ReturnType<typeof values>>()
const dirty = computed(() => {
  if (!library.value || !draft.value) return false
  const original = values(library.value.exam)
  return fields.some(({ name }) => original[name] !== draft.value?.[name])
})

onBeforeRouteLeave(() => {
  if (busy.value) return false
  return (!dirty.value && !editing.value) || window.confirm(t('certification.discard'))
})
useEventListener(window, 'beforeunload', (event) => {
  if (dirty.value || editing.value || busy.value) event.preventDefault()
})

function resetFeedback(): void {
  overlap.value = null
  errorKey.value = ''
  saved.value = false
}

function resetDraft(): void {
  if (library.value) draft.value = values(library.value.exam)
  resetFeedback()
}

async function load(): Promise<void> {
  loading.value = true
  failed.value = false
  resetFeedback()
  try {
    const data = await fetchCertLibrary()
    // Refreshing the bank must not discard an unsaved blueprint.
    if (!dirty.value) draft.value = values(data.exam)
    library.value = data
  } catch {
    failed.value = true
  } finally {
    loading.value = false
  }
}

async function run(action: 'save' | 'sample'): Promise<void> {
  if (!library.value || !draft.value || busy.value || failed.value || loading.value) return
  if (action === 'sample' ? dirty.value : !dirty.value) return
  saving.value = true
  resetFeedback()
  try {
    if (action === 'sample') {
      overlap.value = await fetchCertOverlap()
    } else {
      const { minutes, ...rules } = draft.value
      const update = { ...rules, time_limit_seconds: Math.round(minutes * 60) }
      await saveCertBlueprint(update)
      Object.assign(library.value.exam, update)
      resetDraft()
      await load()
      saved.value = true
    }
  } catch (error) {
    const code = error instanceof Error ? error.message : ''
    if (action === 'sample' && (code === 'lesson_bank_unavailable' || code === 'pool_too_small'))
      library.value.exam.ready = false
    else errorKey.value = 'certification.actionFailed'
  } finally {
    saving.value = false
  }
}

onMounted(load)
</script>

<template>
  <div class="min-h-0 flex-1">
    <div
      class="course-space"
      data-theme="Udacity"
      tabindex="0"
    >
      <div class="course-shell assessment manage-assessment">
        <h1><I18nText k="certification.manageTitle" /></h1>
        <p
          v-if="loading"
          role="status"
        >
          <I18nText k="certification.loading" />
        </p>
        <div
          v-if="failed"
          role="alert"
          class="course-panel notice"
        >
          <I18nText k="certification.loadFailed" />
          <button
            type="button"
            class="course-action"
            @click="load"
          >
            <RefreshCw :size="16" /><I18nText k="trainingCenter.retry" />
          </button>
        </div>
        <fieldset
          v-if="library"
          class="workspace"
          :disabled="loading || busy || failed"
          :aria-busy="loading || busy"
        >
          <form
            v-if="draft"
            class="course-panel blueprint"
            @submit.prevent="run('save')"
            @input="resetFeedback"
          >
            <h2><SlidersHorizontal :size="19" /><I18nText k="certification.blueprint" /></h2>
            <div class="summary">
              <h3>{{ library.exam.title }}</h3>
              <div class="readiness">
                <CheckCircle2
                  v-if="library.exam.ready"
                  :size="17"
                />
                <CircleAlert
                  v-else
                  :size="17"
                />
                <I18nText
                  :k="
                    library.exam.ready
                      ? 'certification.ready'
                      : 'certification.lessonBankUnavailable'
                  "
                />
              </div>
            </div>
            <div class="pair">
              <label
                v-for="field in fields"
                :key="field.name"
              >
                <span>
                  <I18nText :k="field.key" />
                  <template v-if="field.name === 'pass_percent'"> (%)</template>
                </span>
                <input
                  v-model.number="draft[field.name]"
                  :name="field.name"
                  type="number"
                  required
                  min="1"
                  :max="field.max"
                  :step="field.name === 'minutes' ? 'any' : 1"
                />
              </label>
            </div>
            <p class="capacity">
              <I18nText k="trainingCenter.desk.examSource" />
              <I18nText
                v-if="library.exam.ready"
                k="certification.lessonDraw"
                :params="{
                  lessons: library.exam.lesson_count,
                  pool: library.exam.pool_size,
                  n: library.exam.question_count,
                }"
              />
            </p>
            <p
              v-if="errorKey"
              role="alert"
            >
              <I18nText :k="errorKey" />
            </p>
            <p
              v-else-if="saved"
              role="status"
            >
              <I18nText k="certification.saved" />
            </p>
            <div class="controls">
              <button
                type="submit"
                class="course-action"
                :disabled="!dirty"
              >
                <I18nText k="certification.saveBlueprint" />
              </button>
              <button
                v-if="dirty"
                type="button"
                class="outline-action"
                @click="resetDraft"
              >
                <I18nText k="trainingCenter.discardVideos" />
              </button>
              <button
                v-else-if="library.exam.ready"
                type="button"
                class="outline-action"
                @click="run('sample')"
              >
                <Shuffle :size="16" /><I18nText k="certification.overlap" />
              </button>
              <button
                v-else
                type="button"
                class="outline-action"
                @click="load"
              >
                <RefreshCw :size="16" /><I18nText k="trainingCenter.retry" />
              </button>
            </div>
            <p
              v-if="overlap"
              role="status"
            >
              <I18nText
                k="certification.overlapResult"
                :params="{ n: overlap.max_shared, size: overlap.paper_size }"
              />
            </p>
          </form>
          <QuestionBank
            :questions="library.questions"
            @busy="bankBusy = $event"
            @editing="editing = $event"
            @saved="load"
          />
        </fieldset>
      </div>
    </div>
  </div>
</template>

<style scoped>
.workspace {
  border: 0;
  margin: 0;
  padding: 0;
  min-width: 0;
  display: grid;
  grid-template-columns: minmax(340px, 38%) minmax(0, 1fr);
  gap: 20px;
  align-items: start;
}
.blueprint {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  gap: 18px;
}
.summary {
  padding: 20px;
  border-radius: 14px;
  background:
    radial-gradient(circle at 10% 0%, #2e68df, transparent 86%),
    linear-gradient(125deg, #103794, #152354);
  color: white;
}
.summary h3 {
  font-size: 20px;
  line-height: 1.35;
}
.readiness {
  margin-top: 12px;
  display: flex;
  align-items: center;
  gap: 8px;
  color: #daf6ff;
}
.capacity {
  border-block: 1px solid var(--line);
  padding-block: 14px;
  font-size: 13px;
}
@container (max-width: 890px) {
  .workspace {
    grid-template-columns: minmax(0, 1fr);
  }
}
</style>
