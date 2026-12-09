<script setup lang="ts">
/**
 * 背景: page colour or picture for a diagram slide, with "apply to all slides".
 */
import { computed, ref } from 'vue'

import { ElButton, ElPopover } from 'element-plus'

import { Check, ImagePlus, PaintBucket, Trash2 } from '@lucide/vue'

import { useLanguage, useNotifications } from '@/composables'
import { courseAssetUrl } from '@/composables/training/coursePackCache'
import { uploadTrainingFile } from '@/composables/training/uploadTrainingFile'
import {
  TRAINING_BACKGROUND_SWATCHES,
  copySlideBackground,
  nextSlideBackground,
  readSlideBackground,
} from '@/config/trainingSlideBackground'
import { useTrainingBuilderStore } from '@/stores/trainingBuilder'
import type { TrainingCourseStep, TrainingSlideBackground } from '@/types/training'
import { assignTrainingStepField } from '@/utils/trainingStepPatch'

const props = defineProps<{
  step: TrainingCourseStep
}>()

const emit = defineEmits<{
  applied: []
}>()

const { t } = useLanguage()
const notify = useNotifications()
const builder = useTrainingBuilderStore()
const open = ref(false)
const uploading = ref(false)
const fileInput = ref<HTMLInputElement | null>(null)

const current = computed(() => readSlideBackground(props.step))
const color = computed(() => current.value?.color || '#ffffff')
const pictureUrl = computed(() => courseAssetUrl(current.value?.image_url))
const previewStyle = computed(() => ({
  backgroundColor: color.value,
  ...(pictureUrl.value
    ? {
        backgroundImage: `url("${pictureUrl.value.replace(/"/g, '%22')}")`,
        backgroundSize: 'cover',
        backgroundPosition: 'center',
      }
    : {}),
}))

function write(next: TrainingSlideBackground | null): void {
  assignTrainingStepField(props.step, 'background', next)
  emit('applied')
}

function pickColor(value: string): void {
  write(nextSlideBackground(current.value, { color: value }))
}

function onCustomColor(event: Event): void {
  const input = event.target
  if (input instanceof HTMLInputElement) pickColor(input.value)
}

function choosePicture(): void {
  fileInput.value?.click()
}

async function onPicture(event: Event): Promise<void> {
  const input = event.target
  if (!(input instanceof HTMLInputElement)) return
  const file = input.files?.[0]
  input.value = ''
  if (!file || !builder.courseId) return
  uploading.value = true
  try {
    const asset = await uploadTrainingFile(builder.courseId, 'slide', file)
    write(nextSlideBackground(current.value, { asset_id: asset.id, image_url: asset.url }))
  } catch {
    notify.errorKey('training.builder.uploadFailed')
  } finally {
    uploading.value = false
  }
}

function removePicture(): void {
  write(nextSlideBackground(current.value, { clearImage: true }))
}

function reset(): void {
  write(null)
}

function applyToAll(): void {
  const value = current.value
  for (const step of builder.steps) {
    assignTrainingStepField(step, 'background', copySlideBackground(value))
  }
  notify.successKey('training.builder.backgroundAppliedAll')
  emit('applied')
}
</script>

<template>
  <ElPopover
    v-model:visible="open"
    trigger="click"
    placement="bottom-start"
    :width="264"
    popper-class="training-stone-popper training-stone-popper--roomy"
  >
    <template #reference>
      <ElButton
        size="small"
        class="admin-swiss-btn"
        :aria-label="t('training.builder.background')"
        :aria-expanded="open"
      >
        <PaintBucket
          :size="15"
          aria-hidden="true"
        />
        <I18nText k="training.builder.background" />
      </ElButton>
    </template>
    <div class="slide-bg">
      <span
        class="slide-bg__preview"
        :style="previewStyle"
        aria-hidden="true"
      />
      <p class="slide-bg__label">
        <I18nText k="training.builder.backgroundColor" />
      </p>
      <div
        class="slide-bg__swatches"
        role="listbox"
        :aria-label="t('training.builder.backgroundColor')"
      >
        <button
          v-for="swatch in TRAINING_BACKGROUND_SWATCHES"
          :key="swatch"
          type="button"
          role="option"
          class="slide-bg__swatch"
          :class="{ 'is-active': swatch === color }"
          :style="{ backgroundColor: swatch }"
          :aria-selected="swatch === color"
          :aria-label="swatch"
          @click="pickColor(swatch)"
        >
          <Check
            v-if="swatch === color"
            :size="12"
            aria-hidden="true"
          />
        </button>
        <label
          class="slide-bg__swatch slide-bg__swatch--custom"
          :title="t('training.builder.backgroundCustom')"
        >
          <input
            type="color"
            :value="color"
            :aria-label="t('training.builder.backgroundCustom')"
            @change="onCustomColor"
          />
        </label>
      </div>
      <p class="slide-bg__label">
        <I18nText k="training.builder.backgroundPicture" />
      </p>
      <div class="slide-bg__row">
        <button
          type="button"
          class="slide-bg__action"
          :disabled="uploading"
          @click="choosePicture"
        >
          <ImagePlus
            :size="14"
            aria-hidden="true"
          />
          <I18nText
            :k="
              current?.image_url
                ? 'training.builder.backgroundPictureChange'
                : 'training.builder.backgroundPictureAdd'
            "
          />
        </button>
        <button
          v-if="current?.image_url"
          type="button"
          class="slide-bg__action"
          @click="removePicture"
        >
          <Trash2
            :size="14"
            aria-hidden="true"
          />
          <I18nText k="training.builder.backgroundPictureRemove" />
        </button>
      </div>
      <input
        ref="fileInput"
        class="slide-bg__file"
        type="file"
        accept="image/png,image/jpeg,image/webp"
        @change="onPicture"
      />
      <div class="slide-bg__footer">
        <button
          type="button"
          class="slide-bg__link"
          @click="reset"
        >
          <I18nText k="training.builder.backgroundReset" />
        </button>
        <button
          type="button"
          class="slide-bg__link slide-bg__link--strong"
          @click="applyToAll"
        >
          <I18nText k="training.builder.backgroundApplyAll" />
        </button>
      </div>
    </div>
  </ElPopover>
</template>

<style scoped src="@/styles/admin-swiss-controls.css"></style>
<style scoped>
.slide-bg {
  display: flex;
  flex-direction: column;
  gap: 0.45rem;
}
.slide-bg__preview {
  display: block;
  aspect-ratio: 16 / 9;
  border: 1px solid #e7e5e4;
  border-radius: 6px;
}
.slide-bg__label {
  margin: 0.2rem 0 0;
  color: #78716c;
  font-size: 0.72rem;
}
.slide-bg__swatches {
  display: grid;
  grid-template-columns: repeat(7, 1fr);
  gap: 0.3rem;
}
.slide-bg__swatch {
  display: grid;
  aspect-ratio: 1;
  place-items: center;
  border: 1px solid #d6d3d1;
  border-radius: 6px;
  color: #78716c;
  cursor: pointer;
}
.slide-bg__swatch.is-active {
  border-color: #1c1917;
  box-shadow: 0 0 0 1px #1c1917;
}
.slide-bg__swatch--custom {
  position: relative;
  overflow: hidden;
  background: conic-gradient(#f87171, #fbbf24, #4ade80, #38bdf8, #a78bfa, #f472b6, #f87171);
}
.slide-bg__swatch--custom input {
  position: absolute;
  inset: 0;
  opacity: 0;
  cursor: pointer;
}
.slide-bg__row {
  display: flex;
  flex-wrap: wrap;
  gap: 0.35rem;
}
.slide-bg__action {
  display: inline-flex;
  align-items: center;
  gap: 0.3rem;
  border: 1px solid #e7e5e4;
  border-radius: 6px;
  background: #fff;
  padding: 0.3rem 0.55rem;
  color: #44403c;
  font-size: 0.75rem;
  cursor: pointer;
}
.slide-bg__action:hover:not(:disabled) {
  background: #f5f5f4;
  color: #1c1917;
}
.slide-bg__file {
  display: none;
}
.slide-bg__footer {
  display: flex;
  justify-content: space-between;
  margin-top: 0.25rem;
  border-top: 1px solid #f5f5f4;
  padding-top: 0.45rem;
}
.slide-bg__link {
  border: 0;
  background: transparent;
  padding: 0;
  color: #78716c;
  font-size: 0.75rem;
  cursor: pointer;
}
.slide-bg__link:hover {
  color: #1c1917;
}
.slide-bg__link--strong {
  color: #1c1917;
  font-weight: 650;
}
</style>
