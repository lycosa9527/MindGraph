<script setup lang="ts">
/**
 * Teacher learning-space bulk student import (same admin import API, no /admin redirect).
 */
import { computed, ref, watch } from 'vue'

import AdminLearningSpaceModal from '@/components/admin/AdminLearningSpaceModal.vue'
import { useLanguage, useNotifications } from '@/composables'
import { parseStudentNameLines } from '@/composables/learningSpace/classAdminForm'
import type { ImportPreviewRow } from '@/utils/learningSpaceApi'
import { previewAdminImport, runAdminImport } from '@/utils/learningSpaceApi'

const props = defineProps<{
  classId: number | null
  className?: string
}>()

const visible = defineModel<boolean>({ required: true })

const emit = defineEmits<{
  imported: []
}>()

const { t } = useLanguage()
const notify = useNotifications()

const namesText = ref('')
const importPreview = ref<ImportPreviewRow[]>([])
const lastPasswords = ref('')
const previewing = ref(false)
const importing = ref(false)

const namesReady = computed(() => Boolean(namesText.value.trim()))
const actionsDisabled = computed(() => previewing.value || importing.value)

function resetState(): void {
  namesText.value = ''
  importPreview.value = []
  lastPasswords.value = ''
}

function parsedNames(): string[] {
  return parseStudentNameLines(namesText.value)
}

function onClose(): void {
  visible.value = false
}

watch(
  visible,
  (open) => {
    if (open) {
      resetState()
    }
  },
  { immediate: true }
)

async function onPreviewImport(): Promise<void> {
  if (props.classId == null) {
    notify.warningKey('learningSpace.importStudentsNeedClass')
    return
  }
  const names = parsedNames()
  if (names.length === 0) {
    notify.warningKey('learningSpace.enterImportNames')
    return
  }
  previewing.value = true
  lastPasswords.value = ''
  try {
    const res = await previewAdminImport(props.classId, names)
    importPreview.value = res.items
  } catch {
    notify.errorKey('learningSpace.importStudentsFailed')
  } finally {
    previewing.value = false
  }
}

async function onRunImport(): Promise<void> {
  if (props.classId == null) {
    notify.warningKey('learningSpace.importStudentsNeedClass')
    return
  }
  const names = parsedNames()
  if (names.length === 0) {
    notify.warningKey('learningSpace.enterImportNames')
    return
  }
  importing.value = true
  try {
    const res = await runAdminImport(props.classId, names)
    lastPasswords.value = res.created
      .map((row) => `${row.name}\t${row.initial_password}`)
      .join('\n')
    notify.successKey('learningSpace.importStudentsDone', {
      ok: res.created.length,
      fail: res.failed.length,
    })
    namesText.value = ''
    importPreview.value = []
    emit('imported')
  } catch {
    notify.errorKey('learningSpace.importStudentsFailed')
  } finally {
    importing.value = false
  }
}

async function onCopyPasswords(): Promise<void> {
  if (!lastPasswords.value) return
  try {
    await navigator.clipboard.writeText(lastPasswords.value)
    notify.successKey('learningSpace.passwordsCopied')
  } catch {
    notify.errorKey('learningSpace.importStudentsFailed')
  }
}
</script>

<template>
  <AdminLearningSpaceModal
    v-model="visible"
    wide
    :title="t('learningSpace.importStudentsTitle')"
    :eyebrow="className || ''"
    :hint="t('learningSpace.importStudentsHint')"
    @close="onClose"
  >
    <div
      data-testid="learning-import-students-modal"
      class="ls-form-grid"
    >
      <label class="ls-field">
        <I18nText k="learningSpace.importStudentsNamesLabel" />
        <textarea
          v-model="namesText"
          data-testid="learning-import-students-names"
          class="ls-control"
          rows="6"
          :placeholder="t('learningSpace.importStudentsPlaceholder')"
          :disabled="actionsDisabled"
        />
      </label>

      <table
        v-if="importPreview.length"
        data-testid="learning-import-students-preview-table"
        class="ls-table"
      >
        <thead>
          <tr>
            <th><I18nText k="auth.name" /></th>
            <th><I18nText k="learningSpace.initialPassword" /></th>
            <th><I18nText k="learningSpace.importPreviewStatus" /></th>
          </tr>
        </thead>
        <tbody>
          <tr
            v-for="(row, idx) in importPreview"
            :key="idx"
          >
            <td>{{ row.name }}</td>
            <td>{{ row.initial_password }}</td>
            <td>{{ row.ok ? 'OK' : row.error }}</td>
          </tr>
        </tbody>
      </table>

      <div
        v-if="lastPasswords"
        data-testid="learning-import-students-passwords"
        class="ls-passwords"
      >
        <div class="ls-toolbar">
          <h4 class="ls-subh"><I18nText k="learningSpace.passwordsOnce" /></h4>
          <button
            type="button"
            class="ls-btn ls-btn--ghost ls-btn--sm"
            data-testid="learning-import-students-copy-passwords"
            @click="onCopyPasswords"
          >
            <I18nText k="learningSpace.copyPasswords" />
          </button>
        </div>
        <pre>{{ lastPasswords }}</pre>
      </div>

      <footer class="ls-modal__foot">
        <button
          type="button"
          class="ls-btn ls-btn--ghost"
          :disabled="actionsDisabled"
          @click="onClose"
        >
          <I18nText k="common.cancel" />
        </button>
        <button
          type="button"
          class="ls-btn ls-btn--ghost"
          data-testid="learning-import-students-preview"
          :disabled="!namesReady || actionsDisabled"
          @click="onPreviewImport"
        >
          <I18nText k="learningSpace.importPreview" />
        </button>
        <button
          type="button"
          class="ls-btn ls-btn--primary"
          data-testid="learning-import-students-run"
          :disabled="!namesReady || actionsDisabled"
          @click="onRunImport"
        >
          <I18nText k="learningSpace.runImport" />
        </button>
      </footer>
    </div>
  </AdminLearningSpaceModal>
</template>