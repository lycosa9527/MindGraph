<script setup lang="ts">
/**
 * Pick local diagrams to import into My library.
 * `.mg`, mind-diagram files, and photos all become saved diagrams.
 */
import { computed, ref } from 'vue'

import { ElDialog } from 'element-plus'

import { GitFork, Image } from '@lucide/vue'

import { useLanguage } from '@/composables'
import { useLibraryFileImport } from '@/composables/sidebar/useLibraryFileImport'
import { type LibraryImportKind, libraryImportAccept } from '@/utils/libraryFileImport'

const visible = defineModel<boolean>({ required: true })

const props = defineProps<{
  folderId?: string | null
}>()

const { t } = useLanguage()
const { busy, importLibraryFiles } = useLibraryFileImport()
const fileInput = ref<HTMLInputElement | null>(null)
const activeKind = ref<LibraryImportKind>('mg')

const cards = computed(() => [
  {
    kind: 'mg' as const,
    title: t('sidebar.libraryImport.mgTitle'),
    hint: t('sidebar.libraryImport.mgHint'),
    icon: 'mg' as const,
  },
  {
    kind: 'mindmap' as const,
    title: t('sidebar.libraryImport.mindmapTitle'),
    hint: t('sidebar.libraryImport.mindmapHint'),
    icon: GitFork,
  },
  {
    kind: 'sketch' as const,
    title: t('sidebar.libraryImport.sketchTitle'),
    hint: t('sidebar.libraryImport.sketchHint'),
    icon: Image,
  },
])

const accept = computed(() => libraryImportAccept(activeKind.value))

function close(): void {
  if (busy.value) return
  visible.value = false
}

function pickKind(kind: LibraryImportKind): void {
  if (busy.value) return
  activeKind.value = kind
  const input = fileInput.value
  if (!input) return
  input.value = ''
  input.click()
}

async function onFileChange(event: Event): Promise<void> {
  const input = event.target
  if (!(input instanceof HTMLInputElement)) return
  const files = input.files ? Array.from(input.files) : []
  input.value = ''
  if (files.length === 0) return
  const ok = await importLibraryFiles(files, activeKind.value, props.folderId ?? null)
  if (ok) {
    visible.value = false
  }
}
</script>

<template>
  <ElDialog
    v-model="visible"
    :title="t('sidebar.libraryImport.title')"
    width="720px"
    append-to-body
    class="library-file-import-dialog"
    :close-on-click-modal="!busy"
    :close-on-press-escape="!busy"
    @close="close"
  >
    <input
      ref="fileInput"
      class="library-file-import-input"
      type="file"
      multiple
      :accept="accept"
      @change="onFileChange"
    />
    <div class="library-file-import-grid">
      <button
        v-for="card in cards"
        :key="card.kind"
        type="button"
        class="library-file-import-card"
        :class="`is-${card.kind}`"
        :disabled="busy"
        @click="pickKind(card.kind)"
      >
        <span class="library-file-import-icon">
          <span
            v-if="card.icon === 'mg'"
            class="library-file-import-letter"
            >M</span
          >
          <component
            :is="card.icon"
            v-else
            :size="18"
          />
        </span>
        <span class="library-file-import-copy">
          <span class="library-file-import-name">{{ card.title }}</span>
          <span class="library-file-import-hint">{{ card.hint }}</span>
        </span>
      </button>
    </div>
    <p
      v-if="busy"
      class="library-file-import-busy"
    >
      <I18nText k="sidebar.libraryImport.importing" />
    </p>
  </ElDialog>
</template>

<style scoped>
.library-file-import-input {
  display: none;
}

.library-file-import-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 12px;
}

.library-file-import-card {
  display: flex;
  align-items: center;
  gap: 12px;
  min-height: 76px;
  padding: 14px 16px;
  border: 1px solid #ececec;
  border-radius: 12px;
  background: #fff;
  text-align: left;
  cursor: pointer;
}

.library-file-import-card:hover:not(:disabled) {
  border-color: #d1d5db;
  background: #fafafa;
}

.library-file-import-card:disabled {
  cursor: wait;
  opacity: 0.7;
}

.library-file-import-icon {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 36px;
  height: 36px;
  border-radius: 8px;
  color: #fff;
  flex-shrink: 0;
}

.library-file-import-letter {
  font-size: 18px;
  font-weight: 700;
  line-height: 1;
}

.library-file-import-card.is-mg .library-file-import-icon {
  background: #ec4899;
}

.library-file-import-card.is-mindmap .library-file-import-icon {
  background: #f43f5e;
}

.library-file-import-card.is-sketch .library-file-import-icon {
  background: #22c55e;
}

.library-file-import-copy {
  display: flex;
  min-width: 0;
  flex-direction: column;
  gap: 4px;
}

.library-file-import-name {
  color: #111827;
  font-size: 15px;
  font-weight: 600;
  line-height: 1.3;
}

.library-file-import-hint {
  color: #9ca3af;
  font-size: 13px;
  line-height: 1.3;
}

.library-file-import-busy {
  margin: 12px 0 0;
  color: #6b7280;
  font-size: 13px;
}

@media (max-width: 640px) {
  .library-file-import-grid {
    grid-template-columns: minmax(0, 1fr);
  }
}
</style>
