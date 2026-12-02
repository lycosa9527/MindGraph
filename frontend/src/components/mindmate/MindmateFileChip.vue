<script setup lang="ts">
/**
 * Shared MindMate file chip: folded-corner type icon, name + size, optional image thumb.
 */
import { computed } from 'vue'

import { ElIcon } from 'element-plus'

import { Close } from '@element-plus/icons-vue'

import { useLanguage } from '@/composables'
import type { MindMateFile } from '@/stores/mindmateActiveThread'
import {
  decodeMindMateFilename,
  mindMateFileBadgeLabel,
  mindMateFileChipTone,
  mindMateFileMetaLine,
} from '@/utils/mindmateComposerUpload'

const props = withDefaults(
  defineProps<{
    name: string
    size?: number
    type?: MindMateFile['type']
    previewUrl?: string
    contentType?: string
    fileId?: string
    diagramId?: string | null
    metaExtra?: string
    removable?: boolean
    removeLabel?: string
    clickable?: boolean
  }>(),
  {
    size: 0,
    type: 'document',
    previewUrl: '',
    contentType: '',
    fileId: '',
    diagramId: null,
    metaExtra: '',
    removable: false,
    removeLabel: '',
    clickable: false,
  }
)

const emit = defineEmits<{
  (e: 'remove'): void
  (e: 'activate'): void
}>()

const { t } = useLanguage()
const removeAriaLabel = computed(() => props.removeLabel || t('common.delete'))

const toneHints = computed(() => ({
  contentType: props.contentType,
  fileId: props.fileId,
  diagramId: props.diagramId,
}))

const displayName = computed(() => decodeMindMateFilename(props.name) || props.name)
const tone = computed(() => mindMateFileChipTone(props.name, props.type, toneHints.value))
const badge = computed(() => mindMateFileBadgeLabel(props.name, props.type, toneHints.value))
const thumbOnly = computed(
  () =>
    tone.value !== 'mg' &&
    (props.type === 'image' || tone.value === 'image') &&
    Boolean(props.previewUrl)
)
const metaLine = computed(() => {
  if (thumbOnly.value) {
    return ''
  }
  const base = mindMateFileMetaLine(props.name, props.size, props.type, toneHints.value)
  if (!props.metaExtra) {
    return base
  }
  return base ? `${base} · ${props.metaExtra}` : props.metaExtra
})

function onActivate(): void {
  if (!props.clickable) {
    return
  }
  emit('activate')
}
</script>

<template>
  <div
    class="mm-file-chip"
    :class="[`mm-file-chip--${tone}`, { 'mm-file-chip--thumb-only': thumbOnly }]"
  >
    <component
      :is="clickable ? 'button' : 'div'"
      class="mm-file-chip__main"
      :type="clickable ? 'button' : undefined"
      @click="onActivate"
    >
      <img
        v-if="thumbOnly"
        :src="previewUrl"
        :alt="displayName"
        class="mm-file-chip__thumb"
      />
      <template v-else>
        <span
          class="mm-file-chip__glyph"
          aria-hidden="true"
        >
          <svg
            class="mm-file-chip__doc"
            viewBox="0 0 36 42"
            width="36"
            height="42"
            focusable="false"
          >
            <path
              class="mm-file-chip__sheet"
              d="M6 1.5h16.2L34.5 13.8V36a4.5 4.5 0 0 1-4.5 4.5H6A4.5 4.5 0 0 1 1.5 36V6A4.5 4.5 0 0 1 6 1.5z"
            />
            <path
              class="mm-file-chip__fold"
              d="M22.2 1.5v7.3c0 2.7 2.2 4.9 4.9 4.9h7.4L22.2 1.5z"
            />
          </svg>
          <span class="mm-file-chip__glyph-label">{{ badge }}</span>
        </span>
        <span class="mm-file-chip__text">
          <span
            class="mm-file-chip__name"
            :title="displayName"
          >
            {{ displayName }}
          </span>
          <span
            v-if="metaLine"
            class="mm-file-chip__meta"
          >
            {{ metaLine }}
          </span>
        </span>
      </template>
    </component>

    <div
      v-if="$slots.actions"
      class="mm-file-chip__actions"
    >
      <slot name="actions" />
    </div>

    <button
      v-if="removable"
      type="button"
      class="mm-file-chip__remove"
      :aria-label="removeAriaLabel"
      @click.stop="emit('remove')"
    >
      <ElIcon :size="12"><Close /></ElIcon>
    </button>
  </div>
</template>

<style scoped>
.mm-file-chip {
  position: relative;
  display: flex;
  align-items: center;
  gap: 8px;
  width: 200px;
  max-width: 100%;
  min-width: 0;
  padding: 8px 28px 8px 8px;
  background: #fff;
  border: 1px solid #e5e7eb;
  border-radius: 14px;
}

.mm-file-chip--thumb-only {
  width: 56px;
  padding: 6px;
  justify-content: center;
}

.mm-file-chip__main {
  display: flex;
  align-items: center;
  gap: 10px;
  min-width: 0;
  flex: 1;
  padding: 0;
  border: none;
  background: transparent;
  text-align: left;
  color: inherit;
}

button.mm-file-chip__main {
  cursor: pointer;
}

.mm-file-chip__thumb {
  width: 44px;
  height: 44px;
  flex: 0 0 auto;
  object-fit: cover;
  border-radius: 8px;
  background: #f3f4f6;
}

.mm-file-chip__glyph {
  --chip-fill: #e2e8f0;
  --chip-stroke: #cbd5e1;
  --chip-accent: #475569;
  position: relative;
  display: block;
  width: 36px;
  height: 42px;
  flex: 0 0 auto;
  color: var(--chip-accent);
}

.mm-file-chip__doc {
  display: block;
  width: 36px;
  height: 42px;
  overflow: visible;
}

.mm-file-chip__sheet {
  fill: var(--chip-fill);
  stroke: var(--chip-stroke);
  stroke-width: 1.25;
  stroke-linejoin: round;
}

.mm-file-chip__fold {
  fill: var(--chip-accent);
}

.mm-file-chip__glyph-label {
  position: absolute;
  left: 0;
  right: 0;
  bottom: 7px;
  z-index: 1;
  text-align: center;
  font-size: 8px;
  font-weight: 800;
  letter-spacing: 0.01em;
  line-height: 1;
  color: var(--chip-accent);
  pointer-events: none;
}

.mm-file-chip--pdf .mm-file-chip__glyph {
  --chip-fill: #ffd6db;
  --chip-stroke: #f3b4bc;
  --chip-accent: #e53935;
}

.mm-file-chip--pptx .mm-file-chip__glyph {
  --chip-fill: #ffe0c2;
  --chip-stroke: #f5c089;
  --chip-accent: #f2711c;
}

.mm-file-chip--docx .mm-file-chip__glyph {
  --chip-fill: #d6e6ff;
  --chip-stroke: #b7cff8;
  --chip-accent: #3b82f6;
}

.mm-file-chip--mg .mm-file-chip__glyph {
  --chip-fill: #ede9fe;
  --chip-stroke: #ddd6fe;
  --chip-accent: #7c3aed;
}

.mm-file-chip--file .mm-file-chip__glyph,
.mm-file-chip--image .mm-file-chip__glyph {
  --chip-fill: #e2e8f0;
  --chip-stroke: #cbd5e1;
  --chip-accent: #64748b;
}

.mm-file-chip__text {
  display: flex;
  min-width: 0;
  flex: 1;
  flex-direction: column;
  gap: 2px;
}

.mm-file-chip__name {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  color: #111827;
  font-size: 13px;
  font-weight: 600;
  line-height: 1.25;
}

.mm-file-chip__meta {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  color: #9ca3af;
  font-size: 11px;
  font-weight: 500;
  line-height: 1.2;
}

.mm-file-chip__actions {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  flex: 0 0 auto;
  margin-right: -12px;
}

.mm-file-chip--thumb-only .mm-file-chip__actions {
  display: none;
}

.mm-file-chip__remove {
  position: absolute;
  top: 4px;
  right: 4px;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 18px;
  height: 18px;
  padding: 0;
  border: none;
  border-radius: 999px;
  background: #d1d5db;
  color: #fff;
  cursor: pointer;
  transition:
    background 0.12s ease,
    transform 0.12s ease;
}

.mm-file-chip__remove:hover {
  background: #9ca3af;
}

.mm-file-chip:not(.mm-file-chip--thumb-only):has(.mm-file-chip__actions) {
  padding-right: 10px;
  width: auto;
  min-width: 200px;
  max-width: min(22rem, 100%);
}
</style>
