<script setup lang="ts">
import { useRenderedMarkdown } from '@/composables/core/useRenderedMarkdown'

const props = defineProps<{ text: string }>()
const { html } = useRenderedMarkdown(() => props.text, { stripThinkBlocks: true })
</script>

<template>
  <!-- eslint-disable vue/no-v-html -- DOMPurify in renderRichMarkdownHtml pipeline -->
  <div
    class="answer"
    v-html="html"
  />
  <!-- eslint-enable vue/no-v-html -->
</template>

<style scoped>
.answer {
  margin-bottom: 16px;
  overflow-wrap: anywhere;
}
.answer :deep(p) {
  margin: 0 0 0.6em;
}
.answer :deep(p:last-child) {
  margin-bottom: 0;
}
.answer :deep(ul),
.answer :deep(ol) {
  margin: 0.4em 0 0.6em;
  padding-inline-start: 1.3em;
}
.answer :deep(li) {
  margin: 0.15em 0;
}
.answer :deep(h1),
.answer :deep(h2),
.answer :deep(h3),
.answer :deep(h4) {
  margin: 0.7em 0 0.35em;
  font-size: 1em;
  font-weight: 650;
}
.answer :deep(h1:first-child),
.answer :deep(h2:first-child),
.answer :deep(h3:first-child),
.answer :deep(h4:first-child) {
  margin-top: 0;
}
.answer :deep(code) {
  padding: 0.1em 0.35em;
  border-radius: 4px;
  background: #eef2f8;
  font-size: 0.92em;
}
.answer :deep(pre) {
  margin: 0.5em 0;
  padding: 10px 12px;
  overflow: auto;
  border-radius: 10px;
  background: #f4f7fb;
  font-size: 0.88em;
  line-height: 1.5;
}
.answer :deep(pre code) {
  padding: 0;
  background: none;
}
.answer :deep(blockquote) {
  margin: 0.5em 0;
  padding-inline-start: 0.8em;
  border-inline-start: 3px solid #c5d4ee;
  color: var(--muted);
}
.answer :deep(hr) {
  margin: 0.7em 0;
  border: 0;
  border-top: 1px solid var(--line);
}
.answer :deep(table) {
  display: block;
  width: 100%;
  margin: 0.5em 0;
  overflow: auto;
  border-collapse: collapse;
  font-size: 0.92em;
}
.answer :deep(th),
.answer :deep(td) {
  padding: 6px 8px;
  border: 1px solid var(--line);
  text-align: start;
}
.answer :deep(a) {
  color: var(--accent);
}
.answer :deep(img) {
  max-width: 100%;
  height: auto;
}
</style>
