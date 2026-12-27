<script setup lang="ts">
/**
 * NovakConceptMapGenerateModal — Clean focus-question modal for generating
 * Novak hierarchical bipartite concept maps via POST /api/generate_graph/stream.
 */
import { computed, nextTick, ref, watch } from 'vue'

import { ElDialog } from 'element-plus'

import { Loader2, Sparkles, X } from '@lucide/vue'

import { useLanguage } from '@/composables/core/useLanguage'
import { useNovakConceptMapGenerate } from '@/composables/novakConceptMap/useNovakConceptMapGenerate'
import { useUIStore } from '@/stores/ui'

const { t } = useLanguage()
const uiStore = useUIStore()
const {
  isOpen,
  focusQuestionInput,
  isGenerating,
  stageMessage,
  stageIndex,
  stageTotal,
  progressPercent,
  errorMessage,
  closeModal,
  cancelGeneration,
  submitGeneration,
} = useNovakConceptMapGenerate()

const textareaRef = ref<HTMLTextAreaElement | null>(null)

const isChineseUi = computed(() => String(uiStore.language || 'zh').startsWith('zh'))

const quickExamples = computed(() =>
  isChineseUi.value
    ? [
        '为什么地球上会有四季变化？',
        '光合作用如何将光能转化为化学能？',
        '细胞呼吸与光合作用有什么联系？',
        'Transformer 架构是如何工作的？',
      ]
    : [
        'What is a concept map?',
        'Why do we have seasons on Earth?',
        'How does photosynthesis convert light energy into chemical energy?',
        'How does the Transformer architecture work?',
      ]
)

watch(isOpen, async (open) => {
  if (!open) return
  await nextTick()
  textareaRef.value?.focus()
})

function handleSelectExample(example: string): void {
  if (isGenerating.value) return
  focusQuestionInput.value = example
  errorMessage.value = ''
  textareaRef.value?.focus()
}

function handleKeydown(event: KeyboardEvent): void {
  if (event.key === 'Enter' && !event.shiftKey) {
    event.preventDefault()
    void submitGeneration()
  }
}

function handleClose(): void {
  if (isGenerating.value) {
    cancelGeneration()
  }
  closeModal()
}
</script>

<template>
  <ElDialog
    v-model="isOpen"
    :close-on-click-modal="!isGenerating"
    :close-on-press-escape="!isGenerating"
    :show-close="false"
    width="560px"
    class="novak-generate-dialog"
    align-center
    append-to-body
  >
    <div class="novak-modal">
      <div class="novak-modal__header">
        <div class="novak-modal__title-wrap">
          <span class="novak-modal__badge">
            <Sparkles
              class="h-3.5 w-3.5"
              aria-hidden="true"
            />
            <I18nText k="swissGlass.hero.focusQuestion.ribbon" />
          </span>
          <h3 class="novak-modal__title">
            <I18nText k="swissGlass.hero.focusQuestion.title" />
          </h3>
          <p class="novak-modal__subtitle">
            <I18nText k="swissGlass.hero.focusQuestion.line1" />
          </p>
        </div>
        <button
          type="button"
          class="novak-modal__close"
          :aria-label="t('common.cancel')"
          @click="handleClose"
        >
          <X class="h-4 w-4" />
        </button>
      </div>

      <div class="novak-modal__body">
        <textarea
          ref="textareaRef"
          v-model="focusQuestionInput"
          class="novak-modal__input"
          rows="3"
          :disabled="isGenerating"
          :placeholder="t('focusQuestion.placeholder')"
          @keydown="handleKeydown"
        />

        <p class="novak-modal__help">
          <I18nText k="focusQuestion.help" />
        </p>

        <div
          v-if="!isGenerating"
          class="novak-modal__examples"
        >
          <button
            v-for="example in quickExamples"
            :key="example"
            type="button"
            class="novak-modal__chip"
            @click="handleSelectExample(example)"
          >
            {{ example }}
          </button>
        </div>

        <div
          v-if="isGenerating"
          class="novak-modal__progress"
          role="status"
          aria-live="polite"
        >
          <div class="novak-modal__progress-head">
            <span class="novak-modal__progress-text">
              <Loader2
                class="h-4 w-4 animate-spin shrink-0"
                aria-hidden="true"
              />
              <template v-if="stageMessage">{{ stageMessage }}</template><I18nText
                v-else
                k="landing.international.phaseGenerating"
              />
            </span>
            <span class="novak-modal__progress-step"> {{ stageIndex }} / {{ stageTotal }} </span>
          </div>
          <div class="novak-modal__progress-track">
            <div
              class="novak-modal__progress-bar"
              :style="{ width: `${progressPercent}%` }"
            />
          </div>
        </div>

        <p
          v-if="errorMessage"
          class="novak-modal__error"
          role="alert"
        >
          {{ errorMessage }}
        </p>
      </div>

      <div class="novak-modal__footer">
        <button
          v-if="isGenerating"
          type="button"
          class="novak-modal__btn novak-modal__btn--secondary"
          @click="cancelGeneration"
        >
          <I18nText k="aiModel.cancelGeneration" />
        </button>
        <button
          v-else
          type="button"
          class="novak-modal__btn novak-modal__btn--secondary"
          @click="closeModal"
        >
          <I18nText k="common.cancel" />
        </button>
        <button
          type="button"
          class="novak-modal__btn novak-modal__btn--primary"
          :disabled="isGenerating || focusQuestionInput.trim().length < 2"
          @click="void submitGeneration()"
        >
          <Loader2
            v-if="isGenerating"
            class="h-4 w-4 animate-spin"
            aria-hidden="true"
          />
          <Sparkles
            v-else
            class="h-4 w-4"
            aria-hidden="true"
          />
          <I18nText
            v-if="isGenerating"
            k="canvas.toolbar.aiGenerating"
          /><I18nText
            v-else
            k="canvas.toolbar.aiGenerate"
          />
        </button>
      </div>
    </div>
  </ElDialog>
</template>

<style scoped>
.novak-modal {
  display: flex;
  flex-direction: column;
  gap: 16px;
}

.novak-modal__header {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 12px;
}

.novak-modal__title-wrap {
  display: flex;
  flex-direction: column;
  gap: 4px;
}

.novak-modal__badge {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  width: fit-content;
  padding: 2px 10px;
  border-radius: 999px;
  background: rgba(59, 91, 219, 0.08);
  color: #3b5bdb;
  font-size: 12px;
  font-weight: 600;
}

.novak-modal__title {
  margin: 2px 0 0;
  font-size: 18px;
  font-weight: 700;
  color: #0f172a;
}

.novak-modal__subtitle {
  margin: 0;
  font-size: 13px;
  color: #475569;
}

.novak-modal__close {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 30px;
  height: 30px;
  border: none;
  border-radius: 8px;
  background: transparent;
  color: #64748b;
  cursor: pointer;
}

.novak-modal__close:hover {
  background: #f1f5f9;
  color: #0f172a;
}

.novak-modal__body {
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.novak-modal__input {
  width: 100%;
  box-sizing: border-box;
  padding: 12px 14px;
  border: 1.5px solid #cbd5e1;
  border-radius: 10px;
  font-size: 14px;
  line-height: 1.5;
  color: #0f172a;
  background: #fff;
  resize: vertical;
  transition:
    border-color 0.15s ease,
    box-shadow 0.15s ease;
}

.novak-modal__input:focus {
  outline: none;
  border-color: #4a72d4;
  box-shadow: 0 0 0 3px rgba(74, 114, 212, 0.14);
}

.novak-modal__input:disabled {
  background: #f8fafc;
  color: #64748b;
}

.novak-modal__help {
  margin: 0;
  font-size: 12px;
  line-height: 1.55;
  color: #64748b;
}

.novak-modal__examples {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
}

.novak-modal__chip {
  padding: 5px 10px;
  border: 1px solid #dbe4f0;
  border-radius: 999px;
  background: #f8fafc;
  color: #1e293b;
  font-size: 12px;
  cursor: pointer;
  transition:
    background 0.15s ease,
    border-color 0.15s ease;
}

.novak-modal__chip:hover {
  background: #e9eefa;
  border-color: #4a72d4;
  color: #2a3d66;
}

.novak-modal__progress {
  display: flex;
  flex-direction: column;
  gap: 8px;
  padding: 12px 14px;
  border-radius: 10px;
  border: 1px solid #dbeafe;
  background: #f8fafc;
}

.novak-modal__progress-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  font-size: 13px;
  color: #3b5bdb;
  font-weight: 500;
}

.novak-modal__progress-text {
  display: inline-flex;
  align-items: center;
  gap: 8px;
}

.novak-modal__progress-step {
  font-size: 12px;
  color: #475569;
  font-variant-numeric: tabular-nums;
}

.novak-modal__progress-track {
  height: 6px;
  width: 100%;
  border-radius: 999px;
  background: #e2e8f0;
  overflow: hidden;
}

.novak-modal__progress-bar {
  height: 100%;
  border-radius: 999px;
  background: linear-gradient(90deg, #3b5bdb 0%, #4a72d4 100%);
  transition: width 0.3s ease;
}

.novak-modal__error {
  margin: 0;
  padding: 8px 12px;
  border-radius: 8px;
  background: #fef2f2;
  color: #b91c1c;
  font-size: 13px;
}

.novak-modal__footer {
  display: flex;
  align-items: center;
  justify-content: flex-end;
  gap: 10px;
  padding-top: 4px;
}

.novak-modal__btn {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 6px;
  padding: 8px 16px;
  border-radius: 8px;
  font-size: 13px;
  font-weight: 600;
  cursor: pointer;
  border: 1px solid transparent;
  transition:
    background 0.15s ease,
    opacity 0.15s ease;
}

.novak-modal__btn--secondary {
  background: #f1f5f9;
  color: #334155;
  border-color: #e2e8f0;
}

.novak-modal__btn--secondary:hover {
  background: #e2e8f0;
}

.novak-modal__btn--primary {
  background: linear-gradient(180deg, #4a72d4 0%, #3b5bdb 100%);
  color: #fff;
}

.novak-modal__btn--primary:hover:not(:disabled) {
  background: linear-gradient(180deg, #3b5bdb 0%, #2f4cc0 100%);
}

.novak-modal__btn--primary:disabled {
  opacity: 0.45;
  cursor: not-allowed;
}
</style>
