<script setup lang="ts">
/**
 * In-page reader for an archived teaching-design Word file.
 * The stored docx is turned back into Markdown and rendered.
 */
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'

import I18nText from '@/components/common/I18nText.vue'
import {
  ensureMarkdownRenderer,
  markdownRendererReady,
  renderRichMarkdownHtml,
} from '@/composables/core/lazyMarkdown'
import { teachingDesignMarkdownFromDocx } from '@/utils/teachingDesignDocxMarkdown'

const props = defineProps<{
  title: string
  blob: Blob
  exporting?: boolean
}>()

const emit = defineEmits<{
  close: []
  failed: []
  exportWord: []
}>()

const loading = ref(true)
const markdown = ref('')
let abort: AbortController | null = null

const renderedHtml = computed(() => {
  void markdownRendererReady.value
  return markdown.value ? renderRichMarkdownHtml(markdown.value) : ''
})

async function loadFile(): Promise<void> {
  loading.value = true
  abort = new AbortController()
  try {
    const bytes = new Uint8Array(await props.blob.arrayBuffer())
    if (abort.signal.aborted) {
      return
    }
    const next = teachingDesignMarkdownFromDocx(bytes)
    if (!next) {
      emit('failed')
      return
    }
    markdown.value = next
  } catch {
    if (!abort.signal.aborted) {
      emit('failed')
    }
  } finally {
    loading.value = false
  }
}

onMounted(() => {
  void ensureMarkdownRenderer()
  void loadFile()
})

onBeforeUnmount(() => {
  abort?.abort()
})
</script>

<template>
  <Teleport to="body">
    <div
      class="design-viewer"
      role="dialog"
      aria-modal="true"
      :aria-label="title"
    >
      <header class="design-viewer-head">
        <h2 class="design-viewer-title">{{ title }}</h2>
        <div class="design-viewer-actions">
          <button
            type="button"
            class="design-viewer-export"
            :disabled="exporting"
            @click="emit('exportWord')"
          >
            <I18nText k="mindmate.exportWordTemplate" />
          </button>
          <button
            type="button"
            class="design-viewer-close"
            @click="emit('close')"
          >
            <I18nText k="common.close" />
          </button>
        </div>
      </header>
      <p
        v-if="loading"
        class="design-viewer-status"
      >
        <I18nText k="common.loading" />
      </p>
      <!-- eslint-disable vue/no-v-html -- DOMPurify in renderRichMarkdownHtml pipeline -->
      <div
        v-else
        class="design-viewer-body markdown-content"
        v-html="renderedHtml"
      />
      <!-- eslint-enable vue/no-v-html -->
    </div>
  </Teleport>
</template>

<style scoped>
.design-viewer {
  position: fixed;
  inset: 0;
  z-index: 40;
  display: flex;
  flex-direction: column;
  background: #fff;
}

.design-viewer-head {
  display: flex;
  align-items: center;
  gap: 12px;
  flex-shrink: 0;
  padding: 12px 16px;
  border-bottom: 1px solid #eef0f3;
}

.design-viewer-title {
  flex: 1 1 auto;
  min-width: 0;
  margin: 0;
  overflow: hidden;
  color: #111827;
  font-size: 16px;
  font-weight: 600;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.design-viewer-actions {
  display: inline-flex;
  align-items: center;
  gap: 16px;
  flex-shrink: 0;
}

.design-viewer-export,
.design-viewer-close {
  border: 0;
  background: transparent;
  color: #2563eb;
  font-size: 14px;
  cursor: pointer;
}

.design-viewer-export:disabled {
  opacity: 0.5;
  cursor: default;
}

.design-viewer-status {
  margin: 16px;
  color: #6b7280;
  font-size: 13px;
}

.design-viewer-body {
  flex: 1 1 auto;
  min-height: 0;
  overflow: auto;
  max-width: 860px;
  width: 100%;
  margin: 0 auto;
  padding: 24px 20px 48px;
  color: #111827;
  font-size: 16px;
  line-height: 1.7;
}

.design-viewer-body :deep(h1),
.design-viewer-body :deep(h2),
.design-viewer-body :deep(h3),
.design-viewer-body :deep(h4) {
  margin: 1.1em 0 0.45em;
  font-weight: 700;
  line-height: 1.35;
}

.design-viewer-body :deep(h1) {
  font-size: 1.45em;
}

.design-viewer-body :deep(h2) {
  font-size: 1.25em;
}

.design-viewer-body :deep(p) {
  margin: 0 0 0.75em;
}

.design-viewer-body :deep(ul),
.design-viewer-body :deep(ol) {
  margin: 0 0 0.85em;
  padding-left: 1.35em;
}

.design-viewer-body :deep(table) {
  border-collapse: collapse;
  width: 100%;
  margin: 0 0 1em;
}

.design-viewer-body :deep(th),
.design-viewer-body :deep(td) {
  border: 1px solid #e5e7eb;
  padding: 8px 10px;
  text-align: left;
}
</style>
