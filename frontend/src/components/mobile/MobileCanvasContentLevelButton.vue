<script setup lang="ts">
/**
 * Mobile canvas「专业内容」— person button that opens the desktop level dropdown.
 * Shown on the same canvases as the desktop status-bar control.
 */
import { computed, ref, watch } from 'vue'

import { ElPopover } from 'element-plus'

import { User } from '@lucide/vue'

import ProfessionalContentLevelMenu from '@/components/canvas/ProfessionalContentLevelMenu.vue'
import { useCollabGuestAiGate } from '@/composables/collab/useCollabGuestAiGate'
import { useLanguage } from '@/composables/core/useLanguage'
import { useProfessionalContentLevelOptions } from '@/composables/mindMap/audience/useProfessionalContentLevelOptions'
import { useAiContentLevelStore } from '@/stores'

const open = ref(false)
const anchor = ref<HTMLElement | null>(null)

const { t } = useLanguage()
const { aiBlockedByCollab, notifyCollabGuestAiBlocked } = useCollabGuestAiGate()
const aiContentLevelStore = useAiContentLevelStore()
const { activeOption } = useProfessionalContentLevelOptions()

const buttonLabel = computed(
  () => `${t('canvas.toolbar.professionalContent.label')} · ${activeOption.value.title}`
)

const buttonAriaLabel = computed(() =>
  aiBlockedByCollab.value ? t('canvas.toolbar.collabAiBlocked') : buttonLabel.value
)

function onClick(event: MouseEvent): void {
  if (!aiBlockedByCollab.value) return
  event.preventDefault()
  event.stopPropagation()
  open.value = false
  notifyCollabGuestAiBlocked()
}

function onMenuClose(reason?: 'escape'): void {
  open.value = false
  if (reason === 'escape') {
    anchor.value?.focus()
  }
}

watch(open, (isOpen) => {
  if (isOpen && aiBlockedByCollab.value) {
    open.value = false
    return
  }
  if (isOpen && aiContentLevelStore.showFirstRunGuide) {
    aiContentLevelStore.dismissGuide()
  }
})
</script>

<template>
  <ElPopover
    v-model:visible="open"
    placement="top-end"
    :width="220"
    trigger="click"
    teleported
    popper-class="mm-toolbar-popper mm-toolbar-popper--pro-content"
  >
    <template #reference>
      <button
        ref="anchor"
        type="button"
        class="mobile-zoom-btn"
        data-testid="mobile-canvas-content-level"
        :class="{ 'is-open': open, 'is-dimmed': aiBlockedByCollab }"
        :title="buttonAriaLabel"
        :aria-label="buttonAriaLabel"
        :aria-disabled="aiBlockedByCollab"
        :aria-expanded="open"
        @click.capture="onClick"
      >
        <User
          :size="18"
          :style="{ color: activeOption.color }"
        />
      </button>
    </template>

    <ProfessionalContentLevelMenu @close="onMenuClose" />
  </ElPopover>
</template>

<style src="../canvas/canvasToolbarMindMapPopper.css"></style>
