<script setup lang="ts">
/**
 * A MindMate reply that is a numbered question list, with one replace button per question.
 */
import { computed, onMounted } from 'vue'

import I18nText from '@/components/common/I18nText.vue'
import { useLanguage } from '@/composables'
import {
  ensureMarkdownRenderer,
  markdownRendererReady,
  renderRichMarkdownHtml,
} from '@/composables/core/lazyMarkdown'
import { stripTeachingDesignFlags } from '@/utils/mindmateTeachingDesignFlag'
import { replaceOneSeminarQuestionPrompt, splitSeminarQuestions } from '@/utils/seminarQuestionSwap'
import { stripMindmateThinkingBlocks } from '@/utils/stripMindmateThinking'

const props = defineProps<{
  text: string
  disabled?: boolean
}>()

const emit = defineEmits<{
  (e: 'replace', prompt: string): void
}>()

const { t } = useLanguage()

onMounted(() => {
  void ensureMarkdownRenderer()
})

const cleanedText = computed(() =>
  stripTeachingDesignFlags(stripMindmateThinkingBlocks(props.text || ''))
)

const blocks = computed(() => splitSeminarQuestions(cleanedText.value))

function htmlFor(text: string): string {
  void markdownRendererReady.value
  return renderRichMarkdownHtml(text)
}

function replaceBlock(number: number): void {
  if (props.disabled) {
    return
  }
  emit('replace', replaceOneSeminarQuestionPrompt(cleanedText.value, number))
}
</script>

<template>
  <div class="mm-question-list">
    <section
      v-for="(block, index) in blocks"
      :key="`${block.number ?? 'pre'}-${index}`"
      class="mm-question-list__item"
    >
      <!-- eslint-disable vue/no-v-html -- same sanitized renderer as the seminar bubble -->
      <div
        class="mm-question-list__body"
        v-html="htmlFor(block.text)"
      />
      <!-- eslint-enable vue/no-v-html -->
      <button
        v-if="block.number != null"
        type="button"
        class="mm-question-list__swap"
        :disabled="disabled"
        :aria-label="t('mindmate.questions.replaceOne')"
        @click="replaceBlock(block.number)"
      >
        <I18nText k="mindmate.questions.replaceOne" />
      </button>
    </section>
  </div>
</template>

<style scoped>
.mm-question-list {
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.mm-question-list__item {
  display: flex;
  align-items: flex-start;
  gap: 8px;
}

.mm-question-list__body {
  flex: 1 1 auto;
  min-width: 0;
}

.mm-question-list__body :deep(p) {
  margin: 0 0 0.45em;
}

.mm-question-list__swap {
  flex: 0 0 auto;
  margin-top: 2px;
  border: 1px solid #e6e6ec;
  border-radius: 999px;
  padding: 2px 8px;
  background: #fff;
  color: #5046e5;
  font: inherit;
  font-size: 12px;
  font-weight: 600;
  line-height: 1.4;
  cursor: pointer;
}

.mm-question-list__swap:disabled {
  opacity: 0.45;
  cursor: default;
}
</style>
