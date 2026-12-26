<script setup lang="ts">
/**
 * Manual confirm for 图片/手绘图.
 * The vision result stays here until the user checks the type and the text.
 */
import { computed } from 'vue'

import { Upload } from '@lucide/vue'

import I18nText from '@/components/common/I18nText.vue'
import SwissGlassDialog from '@/components/common/SwissGlassDialog.vue'
import { useLanguage } from '@/composables/core/useLanguage'
import {
  type HanddrawnManualDraft,
  VISION_IMPORT_TYPES,
  isVisionImportType,
  manualFormKind,
  retargetDraft,
} from '@/utils/handdrawnImportManual'

const draft = defineModel<HanddrawnManualDraft | null>('draft', { required: true })

const emit = defineEmits<{
  confirm: []
  cancel: []
}>()

const { t } = useLanguage()

const visible = computed({
  get: () => draft.value !== null,
  set: (open: boolean) => {
    if (!open) emit('cancel')
  },
})

const kind = computed(() => (draft.value ? manualFormKind(draft.value.diagramType) : 'list'))

const topicLabelKey = computed(() => {
  const type = draft.value?.diagramType
  if (type === 'brace_map') return 'canvas.toolbar.importHanddrawnFieldWhole'
  if (type === 'multi_flow_map') return 'canvas.toolbar.importHanddrawnFieldEvent'
  if (type === 'flow_map') return 'canvas.toolbar.importHanddrawnFieldTitle'
  return 'canvas.toolbar.importHanddrawnFieldTopic'
})

const itemsLabelKey = computed(() => {
  const type = draft.value?.diagramType
  if (type === 'bubble_map') return 'canvas.toolbar.importHanddrawnFieldAttributes'
  if (type === 'circle_map') return 'canvas.toolbar.importHanddrawnFieldContext'
  if (type === 'concept_map') return 'canvas.toolbar.importHanddrawnFieldConcepts'
  if (type === 'multi_flow_map') return 'canvas.toolbar.importHanddrawnFieldCauses'
  return 'canvas.toolbar.importHanddrawnFieldItems'
})

function onTypeChange(event: Event): void {
  const next = (event.target as HTMLSelectElement).value
  if (!draft.value || !isVisionImportType(next) || draft.value.diagramType === next) return
  draft.value = retargetDraft(draft.value, next)
}

function addStep(): void {
  draft.value?.steps.push({ text: '', substeps: '' })
}

function removeStep(index: number): void {
  if (!draft.value) return
  draft.value.steps.splice(index, 1)
  if (draft.value.steps.length === 0) {
    draft.value.steps.push({ text: '', substeps: '' })
  }
}
</script>

<template>
  <SwissGlassDialog
    v-model="visible"
    :ribbon="t('canvas.toolbar.import')"
    ribbon-key="canvas.toolbar.import"
    :title="t('canvas.toolbar.importHanddrawnManualTitle')"
    title-key="canvas.toolbar.importHanddrawnManualTitle"
    :line1="t('canvas.toolbar.importHanddrawnManualHint')"
    line1-key="canvas.toolbar.importHanddrawnManualHint"
    :icon="Upload"
    width="min(560px, 92vw)"
    above-canvas-chrome
  >
    <div
      v-if="draft"
      class="handdrawn-manual__scroll"
    >
      <label class="swiss-glass-field">
        <span class="swiss-glass-field__kicker">
          <I18nText k="canvas.toolbar.importHanddrawnManualType" />
        </span>
        <select
          class="swiss-glass-field__input"
          :value="draft.diagramType"
          @change="onTypeChange"
        >
          <option
            v-for="diagramType in VISION_IMPORT_TYPES"
            :key="diagramType"
            :value="diagramType"
          >
            <I18nText :k="`sidebar.diagramType.${diagramType}`" />
          </option>
        </select>
      </label>

      <label
        v-if="kind !== 'bridge'"
        class="swiss-glass-field"
      >
        <span class="swiss-glass-field__kicker"><I18nText :k="topicLabelKey" /></span>
        <input
          v-model="draft.topic"
          type="text"
          class="swiss-glass-field__input"
        />
      </label>

      <label
        v-if="kind === 'list' || kind === 'concept' || kind === 'multi'"
        class="swiss-glass-field"
      >
        <span class="swiss-glass-field__kicker"><I18nText :k="itemsLabelKey" /></span>
        <textarea
          v-model="draft.items"
          class="swiss-glass-field__input"
          :rows="kind === 'multi' ? 4 : 8"
        />
      </label>

      <template v-if="kind === 'double'">
        <label class="swiss-glass-field">
          <span class="swiss-glass-field__kicker">
            <I18nText k="canvas.toolbar.importHanddrawnFieldRight" />
          </span>
          <input
            v-model="draft.right"
            type="text"
            class="swiss-glass-field__input"
          />
        </label>
        <label class="swiss-glass-field">
          <span class="swiss-glass-field__kicker">
            <I18nText k="canvas.toolbar.importHanddrawnFieldSimilarities" />
          </span>
          <textarea
            v-model="draft.similarities"
            class="swiss-glass-field__input"
            rows="4"
          />
        </label>
        <label class="swiss-glass-field">
          <span class="swiss-glass-field__kicker">
            <I18nText k="canvas.toolbar.importHanddrawnFieldLeftDiff" />
          </span>
          <textarea
            v-model="draft.leftDifferences"
            class="swiss-glass-field__input"
            rows="4"
          />
        </label>
        <label class="swiss-glass-field">
          <span class="swiss-glass-field__kicker">
            <I18nText k="canvas.toolbar.importHanddrawnFieldRightDiff" />
          </span>
          <textarea
            v-model="draft.rightDifferences"
            class="swiss-glass-field__input"
            rows="4"
          />
        </label>
      </template>

      <template v-if="kind === 'multi'">
        <label class="swiss-glass-field">
          <span class="swiss-glass-field__kicker">
            <I18nText k="canvas.toolbar.importHanddrawnFieldEffects" />
          </span>
          <textarea
            v-model="draft.effects"
            class="swiss-glass-field__input"
            rows="4"
          />
        </label>
      </template>

      <template v-if="kind === 'outline'">
        <label class="swiss-glass-field">
          <span class="swiss-glass-field__kicker">
            <I18nText k="canvas.toolbar.importHanddrawnFieldOutline" />
          </span>
          <textarea
            v-model="draft.outline"
            class="swiss-glass-field__input"
            rows="12"
          />
        </label>
        <p class="handdrawn-manual__note">
          <I18nText k="canvas.toolbar.importHanddrawnOutlineHint" />
        </p>
      </template>

      <template v-if="kind === 'flow'">
        <div
          v-for="(step, index) in draft.steps"
          :key="index"
          class="handdrawn-manual__step"
        >
          <label class="swiss-glass-field">
            <span class="swiss-glass-field__kicker">
              <I18nText k="canvas.toolbar.importHanddrawnFieldStep" />
              {{ index + 1 }}
            </span>
            <input
              v-model="step.text"
              type="text"
              class="swiss-glass-field__input"
            />
          </label>
          <label class="swiss-glass-field">
            <span class="swiss-glass-field__kicker">
              <I18nText k="canvas.toolbar.importHanddrawnFieldSubsteps" />
            </span>
            <textarea
              v-model="step.substeps"
              class="swiss-glass-field__input"
              rows="3"
            />
          </label>
          <button
            type="button"
            class="mind-map-side-rail-btn mind-map-side-rail-btn--ghost"
            @click="removeStep(index)"
          >
            <I18nText k="canvas.toolbar.importHanddrawnRemoveStep" />
          </button>
        </div>
        <button
          type="button"
          class="mind-map-side-rail-btn mind-map-side-rail-btn--secondary"
          @click="addStep"
        >
          <I18nText k="canvas.toolbar.importHanddrawnAddStep" />
        </button>
      </template>

      <template v-if="kind === 'bridge'">
        <label class="swiss-glass-field">
          <span class="swiss-glass-field__kicker">
            <I18nText k="canvas.toolbar.importHanddrawnFieldRelating" />
          </span>
          <input
            v-model="draft.relating"
            type="text"
            class="swiss-glass-field__input"
          />
        </label>
        <label class="swiss-glass-field">
          <span class="swiss-glass-field__kicker">
            <I18nText k="canvas.toolbar.importHanddrawnFieldPairs" />
          </span>
          <textarea
            v-model="draft.pairs"
            class="swiss-glass-field__input"
            rows="8"
          />
        </label>
        <p class="handdrawn-manual__note">
          <I18nText k="canvas.toolbar.importHanddrawnPairsHint" />
        </p>
      </template>

      <template v-if="kind === 'concept'">
        <label class="swiss-glass-field">
          <span class="swiss-glass-field__kicker">
            <I18nText k="canvas.toolbar.importHanddrawnFieldRelationships" />
          </span>
          <textarea
            v-model="draft.relationships"
            class="swiss-glass-field__input"
            rows="6"
          />
        </label>
        <p class="handdrawn-manual__note">
          <I18nText k="canvas.toolbar.importHanddrawnRelationshipsHint" />
        </p>
      </template>
    </div>
    <template #footer>
      <div class="swiss-glass-footer">
        <button
          type="button"
          class="mind-map-side-rail-btn mind-map-side-rail-btn--secondary min-w-22"
          @click="emit('cancel')"
        >
          <I18nText k="common.cancel" />
        </button>
        <button
          type="button"
          class="mind-map-side-rail-btn mind-map-side-rail-btn--primary min-w-22"
          @click="emit('confirm')"
        >
          <I18nText k="canvas.toolbar.importHanddrawnManualImport" />
        </button>
      </div>
    </template>
  </SwissGlassDialog>
</template>

<style scoped>
.handdrawn-manual__scroll {
  display: flex;
  flex-direction: column;
  gap: 0.7rem;
  max-height: min(52vh, 520px);
  overflow: auto;
}

.handdrawn-manual__note {
  margin: 0;
  color: var(--ai-muted, #6b7280);
  font-size: 12px;
  line-height: 1.5;
}

.handdrawn-manual__step {
  display: flex;
  flex-direction: column;
  gap: 0.55rem;
  padding-bottom: 0.55rem;
  border-bottom: 1px solid rgb(231 229 228);
}

textarea.swiss-glass-field__input {
  resize: vertical;
}
</style>
