<script setup lang="ts">
import { computed, onUnmounted, ref, useTemplateRef } from 'vue'

import { GraduationCap, Sparkles } from '@lucide/vue'

import I18nText from '@/components/common/I18nText.vue'
import SwissGlassDialog from '@/components/common/SwissGlassDialog.vue'
import { useLanguage, useNotifications } from '@/composables'
import { swissGlassConfirm } from '@/composables/common/useSwissGlassConfirm'
import { useAuthStore } from '@/stores/auth'
import { apiRequest } from '@/utils/apiClient'
import { deleteTrainingCourse } from '@/utils/trainingApi'

const title = defineModel<string>('title', { default: '' })
const description = defineModel<string>('description', { default: '' })
const menuLabel = defineModel<string>('menuLabel', { default: '' })
const open = defineModel<boolean>('open', { default: false })

const props = defineProps<{
  busy?: boolean
  readonly?: boolean
  system?: boolean
  courseId: string
}>()

const emit = defineEmits<{
  cover: [file: File]
  save: []
  deleted: []
}>()

const { t } = useLanguage()
const notify = useNotifications()
const authStore = useAuthStore()
const generating = ref(false)
const coverButtonKey = computed(() =>
  generating.value ? 'training.builder.coverGenerating' : 'training.builder.coverAi'
)
const coverButtonTitle = computed(() =>
  title.value.trim() ? t('training.builder.coverGenerate') : t('training.builder.coverNeedTitle')
)
const fileRef = useTemplateRef<HTMLInputElement>('coverFile')
let coverAbort: AbortController | null = null

function onCover(event: Event): void {
  const input = event.target
  if (!(input instanceof HTMLInputElement)) return
  const file = input.files?.[0]
  if (file) emit('cover', file)
  input.value = ''
}

function openFile(): void {
  fileRef.value?.click()
}

async function generateCover(): Promise<void> {
  const name = title.value.trim()
  if (!name || !props.courseId || generating.value || props.busy || props.readonly) return
  coverAbort?.abort()
  const controller = new AbortController()
  coverAbort = controller
  generating.value = true
  try {
    const response = await apiRequest('/api/training/cover', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        course_id: props.courseId,
        title: name,
        description: description.value.trim(),
      }),
      signal: controller.signal,
    })
    if (!response.ok) throw new Error('cover')
    notify.successKey('training.builder.coverUploaded')
  } catch (error) {
    if (error instanceof Error && error.name === 'AbortError') return
    notify.errorKey('training.builder.coverGenerateFailed')
  } finally {
    if (coverAbort === controller) coverAbort = null
    generating.value = false
  }
}

onUnmounted(() => coverAbort?.abort())

async function removeCourse(): Promise<void> {
  if (!props.courseId || props.busy || generating.value) return
  if (props.system) {
    notify.errorKey('training.course.systemLocked')
    return
  }
  const name = title.value.trim() || t('training.courses')
  try {
    await swissGlassConfirm(
      t('training.course.deleteConfirm', { title: name }),
      t('training.course.deleteTitle'),
      {
        confirmButtonText: t('common.delete'),
        cancelButtonText: t('common.cancel'),
        type: 'warning',
      }
    )
  } catch {
    return
  }
  try {
    await deleteTrainingCourse(props.courseId)
    notify.successKey('training.course.deleted')
    emit('deleted')
  } catch {
    notify.errorKey('training.course.deleteFailed')
  }
}
</script>

<template>
  <SwissGlassDialog
    v-model="open"
    :ribbon="t('swissGlass.hero.trainingInfo.ribbon')"
    ribbon-key="swissGlass.hero.trainingInfo.ribbon"
    :title="t('swissGlass.hero.trainingInfo.title')"
    title-key="swissGlass.hero.trainingInfo.title"
    :line1="t('swissGlass.hero.trainingInfo.line1')"
    line1-key="swissGlass.hero.trainingInfo.line1"
    :icon="GraduationCap"
    width="min(28rem, 92vw)"
    dialog-class="builder-info-dialog"
  >
    <div class="builder-info">
      <label class="builder-info__field">
        <span class="builder-info__kicker"><I18nText k="training.builder.title" /></span>
        <input
          v-model="title"
          class="builder-info__input"
          type="text"
          :disabled="readonly || !authStore.isSuperAdmin"
        />
      </label>
      <label class="builder-info__field">
        <span class="builder-info__kicker"><I18nText k="training.builder.desc" /></span>
        <textarea
          v-model="description"
          class="builder-info__area"
          rows="3"
          :disabled="readonly"
        />
      </label>
      <label class="builder-info__field">
        <span class="builder-info__kicker"><I18nText k="training.builder.menuLabel" /></span>
        <input
          v-model="menuLabel"
          class="builder-info__input"
          type="text"
          maxlength="40"
          :disabled="readonly"
          :placeholder="t('training.builder.menuLabelPlaceholder')"
        />
        <span class="builder-info__hint"><I18nText k="training.builder.menuLabelHint" /></span>
      </label>
      <div
        v-if="!readonly"
        class="builder-info__field"
      >
        <span class="builder-info__kicker"><I18nText k="training.builder.cover" /></span>
        <div class="builder-info__cover">
          <button
            type="button"
            class="builder-info__btn"
            :disabled="busy || generating"
            @click="openFile"
          >
            <I18nText k="training.builder.upload" />
          </button>
          <button
            type="button"
            class="builder-info__btn"
            :disabled="busy || generating || !courseId || !title.trim()"
            :title="coverButtonTitle"
            :aria-busy="generating"
            @click="generateCover"
          >
            <span
              v-if="generating"
              class="builder-info__spin"
              aria-hidden="true"
            />
            <Sparkles
              v-else
              :size="14"
              aria-hidden="true"
            />
            <I18nText :k="coverButtonKey" />
          </button>
          <input
            ref="coverFile"
            class="builder-info__file"
            type="file"
            accept="image/png,image/jpeg,image/webp"
            :aria-label="t('training.builder.cover')"
            @change="onCover"
          />
        </div>
      </div>
    </div>
    <template
      v-if="!readonly"
      #footer
    >
      <div class="swiss-glass-footer builder-info__footer">
        <button
          v-if="authStore.isSuperAdmin"
          type="button"
          class="builder-info__btn builder-info__btn--danger"
          :disabled="busy || generating"
          @click="removeCourse"
        >
          <I18nText k="sidebar.actions.delete" />
        </button>
        <button
          type="button"
          class="builder-info__btn builder-info__btn--primary"
          :disabled="busy || generating"
          @click="emit('save')"
        >
          <I18nText k="training.builder.save" />
        </button>
      </div>
    </template>
  </SwissGlassDialog>
</template>

<style scoped>
.builder-info {
  display: flex;
  flex-direction: column;
  gap: 0.75rem;
}
.builder-info__field {
  display: flex;
  flex-direction: column;
  gap: 0.3rem;
}
.builder-info__kicker {
  color: #57534e;
  font-size: 12px;
  font-weight: 600;
}
.builder-info__input,
.builder-info__area {
  width: 100%;
  border: 1px solid #d6d3d1;
  border-radius: 8px;
  background: #fff;
  padding: 0.45rem 0.65rem;
  color: #1c1917;
  font: inherit;
  font-size: 13px;
  outline: none;
}
.builder-info__area {
  resize: vertical;
  min-height: 4.5rem;
}
.builder-info__input:focus,
.builder-info__area:focus {
  border-color: #78716c;
}
.builder-info__input:disabled,
.builder-info__area:disabled {
  background: #fafaf9;
  color: #a8a29e;
}
.builder-info__hint {
  color: #a8a29e;
  font-size: 0.7rem;
  line-height: 1.35;
}
.builder-info__cover {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 0.4rem;
}
.builder-info__file {
  position: absolute;
  width: 1px;
  height: 1px;
  overflow: hidden;
  clip: rect(0 0 0 0);
}
.builder-info__btn {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 0.35rem;
  min-height: 32px;
  padding: 0 0.9rem;
  border: 1px solid #d6d3d1;
  border-radius: 9999px;
  background: #e7e5e4;
  color: #1c1917;
  font-size: 0.8125rem;
  font-weight: 500;
  cursor: pointer;
}
.builder-info__btn:hover:not(:disabled) {
  border-color: #a8a29e;
  background: #d6d3d1;
}
.builder-info__btn:disabled {
  opacity: 0.45;
  cursor: not-allowed;
}
.builder-info__btn--primary {
  min-width: 5.5rem;
  border-color: #1c1917;
  background: #1c1917;
  color: #fafaf9;
}
.builder-info__btn--primary:hover:not(:disabled) {
  border-color: #292524;
  background: #292524;
}
.builder-info__footer {
  display: flex;
  justify-content: flex-end;
  gap: 0.5rem;
}
.builder-info__footer .builder-info__btn--danger {
  margin-right: auto;
}
.builder-info__btn--danger {
  border-color: #fecaca;
  background: #fef2f2;
  color: #b91c1c;
}
.builder-info__btn--danger:hover:not(:disabled) {
  border-color: #fca5a5;
  background: #fee2e2;
}
.builder-info__spin {
  width: 0.8rem;
  height: 0.8rem;
  border: 2px solid #d6d3d1;
  border-top-color: #1c1917;
  border-radius: 999px;
  animation: builder-info-spin 0.7s linear infinite;
}
@keyframes builder-info-spin {
  to {
    transform: rotate(360deg);
  }
}
.dark .builder-info__kicker {
  color: #d6d3d1;
}
.dark .builder-info__input,
.dark .builder-info__area {
  border-color: #44403c;
  background: #1c1917;
  color: #fafaf9;
}
.dark .builder-info__btn {
  border-color: #57534e;
  background: #292524;
  color: #fafaf9;
}
.dark .builder-info__btn--primary {
  border-color: #fafaf9;
  background: #fafaf9;
  color: #1c1917;
}
.dark .builder-info__btn--danger {
  border-color: #7f1d1d;
  background: #450a0a;
  color: #fecaca;
}
</style>
