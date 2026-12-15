<script setup lang="ts">
/**
 * Lightweight homework chrome on the MindGraph canvas.
 * Desktop keeps a full strip; mobile uses a compact single row.
 */
import { computed, inject, ref } from 'vue'
import { useRouter } from 'vue-router'

import { ArrowLeft, FileText, Send } from '@lucide/vue'

import LearningSpaceRequirementsModal from '@/components/learningSpace/LearningSpaceRequirementsModal.vue'
import { swissGlassConfirm, useLanguage, useNotifications } from '@/composables'
import {
  assignmentAllowsResubmit,
  studentCanSubmitAssignment,
} from '@/composables/learningSpace/lsHelpers'
import {
  homeworkCanvasFlushKey,
  useLearningAssignmentCanvasStore,
} from '@/stores/learningAssignmentCanvas'
import '@/styles/learning-space.css'
import { submitStudentAssignment } from '@/utils/learningSpaceApi'

const props = withDefaults(
  defineProps<{
    compact?: boolean
  }>(),
  { compact: false }
)

const { t } = useLanguage()
const notify = useNotifications()
const router = useRouter()
const lsCanvas = useLearningAssignmentCanvasStore()
const flushCanvas = inject(homeworkCanvasFlushKey, null)

const showRequirements = ref(false)
const submitting = ref(false)

const title = computed(() => lsCanvas.assignment?.title || t('learningSpace.title'))
const submitted = computed(() => lsCanvas.assignment?.submission?.status === 'submitted')
const canResubmit = computed(() => assignmentAllowsResubmit(lsCanvas.assignment))
const canSubmit = computed(() => studentCanSubmitAssignment(lsCanvas.assignment))
const submitDisabled = computed(
  () => submitting.value || !canSubmit.value || (submitted.value && !canResubmit.value)
)
const submitLabel = computed(() => {
  if (submitted.value && canResubmit.value) return t('learningSpace.resubmit')
  if (submitted.value) return t('learningSpace.statusSubmitted')
  if (canSubmit.value) return t('learningSpace.submit')
  return t('learningSpace.homeworkClosed')
})

async function onSubmit(): Promise<void> {
  const id = lsCanvas.assignmentId
  if (id == null || submitDisabled.value) return
  const resubmitting = submitted.value && canResubmit.value
  try {
    await swissGlassConfirm(
      resubmitting ? t('learningSpace.resubmitConfirm') : t('learningSpace.submitConfirm'),
      resubmitting ? t('learningSpace.resubmit') : t('learningSpace.submit'),
      {
        confirmButtonText: resubmitting ? t('learningSpace.resubmit') : t('learningSpace.submit'),
        cancelButtonText: t('common.cancel'),
        type: 'warning',
      }
    )
  } catch {
    return
  }
  submitting.value = true
  try {
    if (flushCanvas) await flushCanvas()
    await submitStudentAssignment(id)
    notify.successKey(
      resubmitting ? 'learningSpace.resubmitSuccess' : 'learningSpace.submitSuccess'
    )
    await leaveHomework()
  } catch {
    notify.errorKey('learningSpace.submitFailed')
  } finally {
    submitting.value = false
  }
}

function leaveHomework(): Promise<void> {
  const path = lsCanvas.returnPath
  return router.push(path).then(() => {
    if (router.currentRoute.value.path !== path) return
    lsCanvas.clear()
  })
}

function onBack(): void {
  void leaveHomework()
}
</script>

<template>
  <div
    v-if="lsCanvas.isActive"
    class="ls-canvas-strip"
    :class="{ 'ls-canvas-strip--compact': props.compact }"
  >
    <button
      type="button"
      class="ls-canvas-strip__back"
      :aria-label="t('learningSpace.backToLearningSpace')"
      @click="onBack"
    >
      <ArrowLeft :size="props.compact ? 18 : 14" />
      <span
        v-if="!props.compact"
        class="ls-canvas-strip__back-text"
      >
        <I18nText k="learningSpace.backToLearningSpace" />
      </span>
    </button>
    <div class="ls-canvas-strip__title">{{ title }}</div>
    <div class="ls-canvas-strip__actions">
      <button
        type="button"
        class="ls-btn ls-btn--ghost ls-btn--sm ls-canvas-strip__req"
        :aria-label="t('learningSpace.viewRequirements')"
        @click="showRequirements = true"
      >
        <FileText
          v-if="!props.compact"
          :size="14"
        />
        <span v-if="!props.compact">
          <I18nText k="learningSpace.viewRequirements" />
        </span>
        <span
          v-else
          class="ls-canvas-strip__req-short"
        >
          <I18nText k="learningSpace.requirementsShort" />
        </span>
      </button>
      <button
        type="button"
        class="ls-btn ls-btn--primary ls-btn--sm ls-canvas-strip__submit"
        :disabled="submitDisabled"
        @click="onSubmit"
      >
        <Send
          v-if="!props.compact"
          :size="14"
        />
        {{ submitLabel }}
      </button>
    </div>
    <LearningSpaceRequirementsModal
      v-model="showRequirements"
      :assignment="lsCanvas.assignment"
      :class-name="t('learningSpace.class')"
      audience="student"
    />
  </div>
</template>

<style scoped>
.ls-canvas-strip {
  display: flex;
  align-items: center;
  gap: 0.75rem;
  width: 100%;
  padding: 0.35rem 0.9rem 0.4rem;
  border-top: 1px solid #e8eaef;
  background: #fafbfc;
}

.ls-canvas-strip__back {
  display: inline-flex;
  align-items: center;
  gap: 0.25rem;
  flex-shrink: 0;
  border: none;
  background: transparent;
  color: #5b5ce2;
  font-size: 0.78rem;
  font-weight: 650;
  cursor: pointer;
  padding: 0.15rem 0;
}

.ls-canvas-strip__title {
  min-width: 0;
  flex: 1;
  font-size: 0.82rem;
  font-weight: 650;
  color: #374151;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.ls-canvas-strip__actions {
  display: flex;
  flex-shrink: 0;
  align-items: center;
  gap: 0.4rem;
}

.ls-canvas-strip__actions .ls-btn {
  display: inline-flex;
  align-items: center;
  gap: 0.3rem;
}

.ls-canvas-strip--compact {
  height: 44px;
  gap: 0.35rem;
  padding: 0 0.5rem 0 0.25rem;
  border-top: none;
  border-bottom: 1px solid #eef0f4;
  background: #fff;
}

.ls-canvas-strip--compact .ls-canvas-strip__back {
  width: 32px;
  height: 32px;
  justify-content: center;
  border-radius: 8px;
  color: #4b5563;
  padding: 0;
}

.ls-canvas-strip--compact .ls-canvas-strip__title {
  font-size: 0.8125rem;
  color: #1f2937;
}

.ls-canvas-strip--compact .ls-canvas-strip__actions {
  gap: 0.25rem;
}

.ls-canvas-strip--compact .ls-canvas-strip__req {
  height: 28px;
  min-height: 28px;
  padding: 0 0.5rem;
  border: none;
  background: transparent;
  color: #5b5ce2;
  font-size: 0.75rem;
  font-weight: 650;
  box-shadow: none;
}

.ls-canvas-strip--compact .ls-canvas-strip__req-short {
  line-height: 1;
}

.ls-canvas-strip--compact .ls-canvas-strip__submit {
  height: 28px;
  min-height: 28px;
  padding: 0 0.65rem;
  border-radius: 999px;
  font-size: 0.75rem;
  font-weight: 650;
  box-shadow: none;
}

.ls-canvas-strip--compact .ls-canvas-strip__submit:disabled {
  background: #f3f4f6;
  color: #9ca3af;
  opacity: 1;
}
</style>
