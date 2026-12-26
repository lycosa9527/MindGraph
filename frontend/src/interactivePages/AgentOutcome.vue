<script setup lang="ts">
import { onScopeDispose, ref } from 'vue'

import { Check, ChevronRight, Copy, Download, Share2 } from '@lucide/vue'

import I18nText from '@/components/common/I18nText.vue'
import { useLanguage } from '@/composables/core/useLanguage'

import WorkspaceTokenUsage from './WorkspaceTokenUsage.vue'

const props = defineProps<{
  html: string
  title: string
  current: boolean
  disabled: boolean
  count: number
  model: string
  tokens?: number
  canShare: boolean
}>()
const copied = ref(false)
const emit = defineEmits<{
  open: []
  outputs: []
  copyFailed: []
  share: []
  download: []
}>()
const { t } = useLanguage()

let reset: number | undefined
onScopeDispose(() => window.clearTimeout(reset))

async function copy() {
  try {
    await navigator.clipboard.writeText(props.html)
    window.clearTimeout(reset)
    copied.value = true
    reset = window.setTimeout(() => {
      copied.value = false
    }, 1200)
  } catch {
    copied.value = false
    emit('copyFailed')
  }
}
</script>

<template>
  <div class="outcome">
    <button
      type="button"
      class="revision thumb"
      :aria-current="current"
      :disabled="disabled"
      :aria-label="title"
      @click="emit('open')"
    >
      <span class="thumb-title">{{ title }}</span>
      <iframe
        class="thumb-frame"
        sandbox="allow-scripts"
        tabindex="-1"
        :srcdoc="html"
        :title="title"
      />
    </button>
    <button
      type="button"
      class="outputs-link"
      :disabled="disabled"
      @click="emit('outputs')"
    >
      <I18nText
        k="canvas.web.viewOutputs"
        :params="{ n: count }"
      />
      <ChevronRight :size="15" />
    </button>
    <div class="outcome-bar">
      <button
        type="button"
        :disabled="disabled"
        :aria-label="t('canvas.web.copyPage')"
        :title="t('canvas.web.copyPage')"
        @click="copy"
      >
        <Check
          v-if="copied"
          :size="16"
        />
        <Copy
          v-else
          :size="16"
        />
      </button>
      <button
        type="button"
        :disabled="disabled"
        :aria-label="t('canvas.web.download')"
        :title="t('canvas.web.download')"
        @click="emit('download')"
      >
        <Download :size="16" />
      </button>
      <span class="share-usage">
        <button
          v-if="canShare"
          type="button"
          :disabled="disabled"
          :aria-label="t('canvas.web.sharePage')"
          :title="t('canvas.web.sharePage')"
          @click="emit('share')"
        >
          <Share2 :size="16" />
        </button>
        <WorkspaceTokenUsage :tokens="tokens" />
      </span>
      <span
        v-if="model"
        class="outcome-model"
        >{{ model }}</span
      >
    </div>
  </div>
</template>

<style scoped>
.outcome {
  display: flex;
  flex-direction: column;
  width: min(100%, clamp(380px, 38cqi, 560px));
  border-radius: 14px;
  border: 1px solid var(--line);
  background: white;
  box-shadow: var(--panel-shadow);
  padding: 8px;
  gap: 4px;
}
.outcome:has(.thumb[aria-current='true']) {
  border-color: var(--focus);
}
button {
  cursor: pointer;
  border: 0;
  background: transparent;
  border-radius: 8px;
}
button:disabled {
  cursor: default;
  opacity: 0.55;
}
button:focus-visible {
  outline: 3px solid var(--ring);
  outline-offset: 1px;
}
.thumb {
  position: relative;
  width: 100%;
  aspect-ratio: 16 / 9;
  overflow: hidden;
  padding: 0;
  border: 1px solid var(--line);
  background: var(--surface);
}
.thumb:hover:not(:disabled) {
  border-color: var(--focus);
}
.thumb-title {
  position: absolute;
  inset-inline: 0;
  bottom: 0;
  z-index: 1;
  padding: 20px 10px 8px;
  background: linear-gradient(transparent, #152440ed);
  color: white;
  font-size: 14px;
  font-weight: 600;
  text-align: start;
  text-overflow: ellipsis;
  white-space: nowrap;
  overflow: hidden;
}
.thumb-frame {
  position: absolute;
  top: 0;
  left: 0;
  width: 400%;
  max-width: none;
  height: 400%;
  border: 0;
  pointer-events: none;
  transform: scale(0.25);
  transform-origin: top left;
  background: white;
}
.outputs-link {
  display: inline-flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  padding: 8px;
  color: var(--focus);
  font-size: 14px;
  font-weight: 600;
}
.outputs-link:hover:not(:disabled) {
  color: var(--hover);
  background: var(--wash);
}
.outcome-bar {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  border-top: 1px solid var(--line);
  padding-top: 6px;
  gap: 4px;
  color: var(--muted);
}
.outcome-bar button {
  display: grid;
  place-items: center;
  width: 36px;
  height: 36px;
  padding: 0;
  color: inherit;
}
.outcome-bar button:hover:not(:disabled) {
  background: var(--wash);
  color: var(--focus);
}
.share-usage {
  display: inline-flex;
  align-items: center;
  gap: 4px;
}
.outcome-model {
  margin-inline-start: auto;
  font-size: 13px;
  padding-inline: 4px;
}
</style>
