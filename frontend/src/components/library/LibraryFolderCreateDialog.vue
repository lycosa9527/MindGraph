<script setup lang="ts">
/**
 * Create a diagram folder: name plus one of the five design colors.
 * Blue is selected until the user picks another style.
 */
import { computed, nextTick, ref, watch } from 'vue'

import { ElButton, ElDialog, ElInput } from 'element-plus'

import LibraryFolderIcon from '@/components/library/LibraryFolderIcon.vue'
import { useLanguage } from '@/composables'
import {
  DEFAULT_LIBRARY_FOLDER_STYLE,
  LIBRARY_FOLDER_STYLES,
  LIBRARY_FOLDER_STYLE_LABEL_KEYS,
  type LibraryFolderArtwork,
  type LibraryFolderStyle,
} from '@/utils/libraryFolderStyle'

const FOLDER_NAME_MAX_LENGTH = 100

const visible = defineModel<boolean>({ required: true })

const props = withDefaults(
  defineProps<{
    mode?: 'create' | 'style'
    initialStyle?: LibraryFolderStyle
    overlayLabel?: string
    overlayBrand?: string
    artwork?: LibraryFolderArtwork
  }>(),
  {
    mode: 'create',
    initialStyle: DEFAULT_LIBRARY_FOLDER_STYLE,
    overlayLabel: 'Document',
    overlayBrand: 'MindGraph',
    artwork: 'diagram',
  }
)

const emit = defineEmits<{
  confirm: [payload: { name: string; style: LibraryFolderStyle }]
}>()

const { t } = useLanguage()
const draftName = ref('')
const draftStyle = ref<LibraryFolderStyle>(DEFAULT_LIBRARY_FOLDER_STYLE)
const error = ref('')
const inputEl = ref<{ focus: () => void } | null>(null)
const styleOnly = computed(() => props.mode === 'style')
const dialogTitle = computed(() =>
  styleOnly.value
    ? t('sidebar.diagramHistory.folderChangeStyle')
    : t('sidebar.diagramHistory.folderCreateTitle')
)

watch(visible, (open) => {
  if (!open) {
    return
  }
  draftName.value = ''
  draftStyle.value = props.initialStyle
  error.value = ''
  if (!styleOnly.value) {
    void focusInput()
  }
})

async function focusInput(): Promise<void> {
  await nextTick()
  await nextTick()
  inputEl.value?.focus()
}

function close(): void {
  visible.value = false
}

function onConfirm(): void {
  if (styleOnly.value) {
    emit('confirm', { name: '', style: draftStyle.value })
    visible.value = false
    return
  }
  const name = draftName.value.trim()
  if (!name) {
    error.value = t('sidebar.diagramHistory.nameRequired')
    return
  }
  emit('confirm', { name, style: draftStyle.value })
  visible.value = false
}
</script>

<template>
  <ElDialog
    v-model="visible"
    :title="dialogTitle"
    width="480px"
    append-to-body
    :close-on-click-modal="false"
    @close="close"
  >
    <ElInput
      v-if="!styleOnly"
      ref="inputEl"
      v-model="draftName"
      :placeholder="t('sidebar.diagramHistory.folderCreatePrompt')"
      :maxlength="FOLDER_NAME_MAX_LENGTH"
      :aria-label="t('sidebar.diagramHistory.folderCreatePrompt')"
      @input="error = ''"
      @keydown.enter.prevent="onConfirm"
    />
    <p
      v-if="error"
      class="library-folder-dialog-error"
    >
      {{ error }}
    </p>
    <p class="library-folder-style-label">
      <I18nText k="sidebar.diagramHistory.folderStyle" />
    </p>
    <div
      class="library-folder-style-grid"
      role="radiogroup"
      :aria-label="t('sidebar.diagramHistory.folderStyle')"
    >
      <button
        v-for="style in LIBRARY_FOLDER_STYLES"
        :key="style"
        type="button"
        class="library-folder-style-option"
        :class="{ 'is-selected': draftStyle === style }"
        role="radio"
        :aria-checked="draftStyle === style"
        @click="draftStyle = style"
      >
        <LibraryFolderIcon
          :folder-style="style"
          :artwork="artwork"
          :size="56"
          :interactive="false"
          :label="overlayLabel"
          :brand="overlayBrand"
        />
        <span><I18nText :k="LIBRARY_FOLDER_STYLE_LABEL_KEYS[style]" /></span>
      </button>
    </div>
    <template #footer>
      <ElButton @click="close">
        <I18nText k="common.cancel" />
      </ElButton>
      <ElButton
        type="primary"
        @click="onConfirm"
      >
        <I18nText k="common.ok" />
      </ElButton>
    </template>
  </ElDialog>
</template>

<style scoped>
.library-folder-dialog-error {
  margin: 8px 0 0;
  color: #dc2626;
  font-size: 12px;
}

.library-folder-style-label {
  margin: 14px 0 8px;
  color: #4b5563;
  font-size: 13px;
  font-weight: 600;
}

.library-folder-style-grid {
  display: grid;
  grid-template-columns: repeat(5, minmax(0, 1fr));
  gap: 8px;
}

.library-folder-style-option {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 6px;
  padding: 8px 4px 10px;
  border: 1px solid transparent;
  border-radius: 14px;
  background: transparent;
  color: #4b5563;
  font-size: 12px;
  cursor: pointer;
}

.library-folder-style-option.is-selected {
  border-color: #93c5fd;
  background: #eff6ff;
  color: #1d4ed8;
}
</style>
