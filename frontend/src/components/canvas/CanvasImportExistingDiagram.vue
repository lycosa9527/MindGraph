<script setup lang="ts">
/**
 * Shared canvas import menu: sketch/photo, `.mg`, or another app's diagram file.
 */
import { computed, ref } from 'vue'

import { ElDropdown } from 'element-plus'

import { ChevronDown, Upload } from '@lucide/vue'

import MmToolbarLabel from '@/components/canvas/MmToolbarLabel.vue'
import I18nText from '@/components/common/I18nText.vue'
import I18nTooltip from '@/components/common/I18nTooltip.vue'
import { useCollabGuestAiGate } from '@/composables/collab/useCollabGuestAiGate'
import { useLanguage } from '@/composables/core/useLanguage'
import { useDiagramSession } from '@/composables/diagram/useDiagramSession'
import { useDiagramImport } from '@/composables/editor/useDiagramImport'
import { isTeacherOffline } from '@/teacher/runtime'

const props = withDefaults(
  defineProps<{
    compact?: boolean
    shortLabels?: boolean
    labelKey?: string
  }>(),
  {
    compact: false,
    shortLabels: false,
    labelKey: 'canvas.toolbar.importExisting',
  }
)

const { t } = useLanguage()
const { aiBlockedByCollab, notifyCollabGuestAiBlocked } = useCollabGuestAiGate()
const teacherOffline = isTeacherOffline()
const diagramStore = useDiagramSession()
const {
  handdrawnImportBusy,
  triggerHanddrawnImportInPlace,
  triggerMgImportInPlace,
  triggerOtherSoftwareImportInPlace,
} = useDiagramImport()
const importDropdownRef = ref<{ handleClose?: () => void } | null>(null)
const buttonLabel = computed(() => t(props.labelKey))

function closeImportMenu(): void {
  importDropdownRef.value?.handleClose?.()
}

function onImportHanddrawn(): void {
  closeImportMenu()
  if (aiBlockedByCollab.value) {
    notifyCollabGuestAiBlocked()
    return
  }
  triggerHanddrawnImportInPlace()
}

function onImportMg(): void {
  closeImportMenu()
  triggerMgImportInPlace()
}

function onImportOther(): void {
  closeImportMenu()
  triggerOtherSoftwareImportInPlace(diagramStore.type === 'concept_map')
}
</script>

<template>
  <I18nTooltip
    :k="props.labelKey"
    placement="bottom"
    :disabled="props.shortLabels || !props.compact"
  >
    <span class="inline-flex">
      <ElDropdown
        ref="importDropdownRef"
        trigger="click"
        placement="bottom-start"
        popper-class="mm-toolbar-popper"
      >
        <button
          type="button"
          class="mm-btn"
          data-testid="mindmap-ribbon-import-existing"
          :aria-busy="handdrawnImportBusy"
          :aria-label="buttonLabel"
        >
          <Upload class="w-4 h-4" />
          <MmToolbarLabel
            class="mm-btn__label"
            :k="props.labelKey"
          />
          <ChevronDown
            :size="12"
            class="mm-btn__chevron"
          />
        </button>
        <template #dropdown>
          <div class="mm-panel mm-panel--list">
            <button
              v-if="!teacherOffline"
              type="button"
              class="mm-list-item"
              data-testid="mindmap-ribbon-import-handdrawn"
              :disabled="handdrawnImportBusy"
              @click="onImportHanddrawn"
            >
              <I18nText k="canvas.toolbar.importExistingHanddrawn" />
            </button>
            <button
              type="button"
              class="mm-list-item"
              data-testid="mindmap-ribbon-import-mg"
              @click="onImportMg"
            >
              <I18nText k="canvas.toolbar.importExistingMg" />
            </button>
            <button
              type="button"
              class="mm-list-item"
              data-testid="mindmap-ribbon-import-other"
              @click="onImportOther"
            >
              <I18nText k="canvas.toolbar.importExistingOther" />
            </button>
          </div>
        </template>
      </ElDropdown>
    </span>
  </I18nTooltip>
</template>
