<script setup lang="ts">
/**
 * Mind-map toolbar「专业内容」picker — extracted from CanvasToolbarMindMap.
 */
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'

import { storeToRefs } from 'pinia'

import { ElPopover } from 'element-plus'

import { ChevronDown, X } from '@lucide/vue'

import ProfessionalContentLevelMenu from '@/components/canvas/ProfessionalContentLevelMenu.vue'
import I18nText from '@/components/common/I18nText.vue'
import { useCollabGuestAiGate } from '@/composables/collab/useCollabGuestAiGate'
import { useLanguage } from '@/composables/core/useLanguage'
import { useProfessionalContentLevelOptions } from '@/composables/mindMap/audience/useProfessionalContentLevelOptions'
import { useAiContentLevelStore } from '@/stores'
import { flexRowSparePx, nextProLevelTagExpanded } from '@/utils/proLevelTagFit'

const props = withDefaults(
  defineProps<{
    compact?: boolean
    /** top = toolbar below the control; bottom = control sits on the canvas bottom bar */
    anchor?: 'top' | 'bottom'
    /** Status-bar clone: skip the first-run callout (toolbar instance owns it). */
    hideGuide?: boolean
  }>(),
  { compact: false, anchor: 'top', hideGuide: false }
)

const popoverPlacement = computed(() => (props.anchor === 'bottom' ? 'top-start' : 'bottom-start'))

const { t } = useLanguage()
const { aiBlockedByCollab, notifyCollabGuestAiBlocked } = useCollabGuestAiGate()
const aiContentLevelStore = useAiContentLevelStore()
const { userSet: proContentUserSet, showFirstRunGuide } = storeToRefs(aiContentLevelStore)

const proContentPanelOpen = ref(false)
const proContentGuideReady = ref(false)
const proContentAnchor = ref<HTMLElement | null>(null)
const proContentAnchorRect = ref<DOMRect | null>(null)
/** Status bar has room for the unclipped level name (General, not Gen…). */
const proLevelTagFull = ref(false)
let proLevelFitObserver: ResizeObserver | null = null

const { activeOption: proContentActiveOption } = useProfessionalContentLevelOptions()

const showProContentHintLabel = computed(() => !props.compact && !proContentUserSet.value)

const proContentButtonTitle = computed(
  () => `${t('canvas.toolbar.professionalContent.label')} · ${proContentActiveOption.value.title}`
)

const proContentTriggerTitle = computed(() =>
  aiBlockedByCollab.value ? t('canvas.toolbar.collabAiBlocked') : proContentButtonTitle.value
)

const showProContentGuide = computed(
  () =>
    !props.hideGuide &&
    showFirstRunGuide.value &&
    proContentGuideReady.value &&
    !aiBlockedByCollab.value &&
    !proContentPanelOpen.value
)

const proContentGuideStyle = computed(() => {
  const rect = proContentAnchorRect.value
  if (!rect) {
    if (props.anchor === 'bottom') {
      return {
        bottom: '72px',
        left: '50%',
        transform: 'translateX(-50%)',
      }
    }
    return {
      top: '56px',
      left: '50%',
      transform: 'translateX(-50%)',
    }
  }
  const viewportWidth = typeof window === 'undefined' ? 304 : window.innerWidth
  const guideWidth = Math.min(220, viewportWidth - 24)
  const halfWidth = guideWidth / 2
  const anchorCenter = rect.left + rect.width / 2
  const clampedCenter = Math.max(
    halfWidth + 12,
    Math.min(viewportWidth - halfWidth - 12, anchorCenter)
  )
  if (props.anchor === 'bottom') {
    return {
      top: `${rect.top - 10}px`,
      left: `${clampedCenter}px`,
      transform: 'translate(-50%, -100%)',
    }
  }
  return {
    top: `${rect.bottom + 10}px`,
    left: `${clampedCenter}px`,
    transform: 'translateX(-50%)',
  }
})

let proContentGuideTimer: number | undefined
let proContentGuideRaf = 0

function updateProContentAnchorRect(): void {
  proContentAnchorRect.value = proContentAnchor.value?.getBoundingClientRect() ?? null
}

function scheduleProContentAnchorUpdate(): void {
  cancelAnimationFrame(proContentGuideRaf)
  proContentGuideRaf = requestAnimationFrame(updateProContentAnchorRect)
}

function bindProContentGuideListeners(): void {
  window.addEventListener('resize', scheduleProContentAnchorUpdate)
  window.addEventListener('scroll', scheduleProContentAnchorUpdate, true)
}

function unbindProContentGuideListeners(): void {
  window.removeEventListener('resize', scheduleProContentAnchorUpdate)
  window.removeEventListener('scroll', scheduleProContentAnchorUpdate, true)
  cancelAnimationFrame(proContentGuideRaf)
}

function dismissProContentGuide(): void {
  aiContentLevelStore.dismissGuide()
  proContentGuideReady.value = false
}

function openProContentFromGuide(): void {
  updateProContentAnchorRect()
  dismissProContentGuide()
  void nextTick(() => {
    proContentPanelOpen.value = true
  })
}

watch(showProContentGuide, (visible) => {
  if (visible) {
    bindProContentGuideListeners()
    scheduleProContentAnchorUpdate()
    return
  }
  unbindProContentGuideListeners()
})

watch(proContentPanelOpen, (open) => {
  if (open && aiBlockedByCollab.value) {
    proContentPanelOpen.value = false
    return
  }
  if (open && showFirstRunGuide.value) {
    aiContentLevelStore.dismissGuide()
  }
})

function unbindProLevelTagFit(): void {
  proLevelFitObserver?.disconnect()
  proLevelFitObserver = null
}

function syncProLevelTagWidth(): void {
  const anchor = proContentAnchor.value
  const bar = anchor?.closest('.mm-status')
  const slot = bar?.querySelector('.mm-status__center')
  if (!anchor || !(bar instanceof HTMLElement) || !(slot instanceof HTMLElement) || props.compact) {
    proLevelTagFull.value = false
    return
  }
  if (proLevelFitObserver) {
    proLevelFitObserver.observe(bar)
    for (const kid of slot.children) proLevelFitObserver.observe(kid)
  }
  if (slot.clientWidth <= 0) return
  const tag = anchor.querySelector('.mm-pro-level-tag')
  if (!(tag instanceof HTMLElement)) {
    proLevelTagFull.value = false
    return
  }
  proLevelTagFull.value = nextProLevelTagExpanded(
    proLevelTagFull.value,
    Math.floor(flexRowSparePx(slot)),
    Math.ceil(tag.scrollWidth - tag.clientWidth)
  )
}

function bindProLevelTagFit(): void {
  unbindProLevelTagFit()
  const anchor = proContentAnchor.value
  const bar = anchor?.closest('.mm-status')
  if (!anchor || !bar || props.compact) {
    proLevelTagFull.value = false
    return
  }
  proLevelFitObserver = new ResizeObserver(() => {
    syncProLevelTagWidth()
  })
  syncProLevelTagWidth()
}

function onProContentMenuClose(reason?: 'escape'): void {
  proContentPanelOpen.value = false
  if (reason === 'escape') {
    proContentAnchor.value?.focus()
  }
}

function onProContentClick(event: MouseEvent): void {
  if (!aiBlockedByCollab.value) return
  event.preventDefault()
  event.stopPropagation()
  proContentPanelOpen.value = false
  notifyCollabGuestAiBlocked()
}

onMounted(() => {
  void nextTick(bindProLevelTagFit)
  if (props.hideGuide || !showFirstRunGuide.value || aiBlockedByCollab.value) return
  proContentGuideTimer = window.setTimeout(() => {
    updateProContentAnchorRect()
    if (proContentAnchor.value) {
      proContentGuideReady.value = true
    }
  }, 700)
})

watch(
  () => [proContentActiveOption.value.title, showProContentHintLabel.value, props.compact] as const,
  () => {
    void nextTick(syncProLevelTagWidth)
  }
)

onBeforeUnmount(() => {
  if (proContentGuideTimer !== undefined) window.clearTimeout(proContentGuideTimer)
  unbindProContentGuideListeners()
  unbindProLevelTagFit()
})
</script>

<template>
  <ElPopover
    v-model:visible="proContentPanelOpen"
    :placement="popoverPlacement"
    :width="220"
    trigger="click"
    popper-class="mm-toolbar-popper mm-toolbar-popper--pro-content"
  >
    <template #reference>
      <button
        ref="proContentAnchor"
        type="button"
        class="mm-btn mm-btn--pro-content"
        :class="{
          'mm-btn--icon': props.compact,
          'mm-btn--pro-content-compact': !showProContentHintLabel && !props.compact,
          'mm-btn--pro-level-full': proLevelTagFull,
          'mm-btn--pro-content-guide': showProContentGuide,
          'is-open': proContentPanelOpen,
          'is-dimmed': aiBlockedByCollab,
        }"
        :title="proContentTriggerTitle"
        :aria-label="proContentTriggerTitle"
        :aria-disabled="aiBlockedByCollab"
        :aria-expanded="proContentPanelOpen"
        @click.capture="onProContentClick"
      >
        <span
          class="mm-pro-icon"
          :style="{
            color: proContentActiveOption.color,
            backgroundColor: `color-mix(in srgb, ${proContentActiveOption.color} 16%, transparent)`,
          }"
          aria-hidden="true"
        >
          <component
            :is="proContentActiveOption.icon"
            class="mm-pro-icon__svg"
          />
        </span>
        <span
          v-if="showProContentHintLabel"
          class="mm-btn__label"
        >
          <I18nText k="canvas.toolbar.professionalContent.label" />
        </span>
        <span
          v-if="!props.compact"
          class="mm-pro-level-tag"
          :style="{ color: proContentActiveOption.color }"
          >{{ proContentActiveOption.title }}</span
        >
        <ChevronDown
          :size="12"
          class="mm-btn__chevron"
          :class="{ 'mm-btn__chevron--open': proContentPanelOpen }"
        />
      </button>
    </template>

    <ProfessionalContentLevelMenu @close="onProContentMenuClose" />
  </ElPopover>

  <Teleport to="body">
    <Transition name="mm-pro-guide">
      <div
        v-if="showProContentGuide"
        class="mm-pro-guide"
        :class="{ 'mm-pro-guide--above': props.anchor === 'bottom' }"
        role="dialog"
        :aria-label="t('canvas.toolbar.professionalContent.guideTitle')"
        :style="proContentGuideStyle"
      >
        <div
          class="mm-pro-guide__arrow"
          aria-hidden="true"
        />
        <div class="mm-pro-guide__card">
          <button
            type="button"
            class="mm-pro-guide__close"
            :aria-label="t('canvas.toolbar.professionalContent.guideDismiss')"
            @click="dismissProContentGuide"
          >
            <X
              class="h-3.5 w-3.5"
              :stroke-width="2.5"
            />
          </button>
          <p class="mm-pro-guide__title">
            <I18nText k="canvas.toolbar.professionalContent.guideTitle" />
          </p>
          <p class="mm-pro-guide__body">
            <I18nText k="canvas.toolbar.professionalContent.guideBody" />
          </p>
          <div class="mm-pro-guide__actions">
            <button
              type="button"
              class="mm-pro-guide__dismiss"
              @click="dismissProContentGuide"
            >
              <I18nText k="canvas.toolbar.professionalContent.guideDismiss" />
            </button>
            <button
              type="button"
              class="mm-pro-guide__action"
              @click="openProContentFromGuide"
            >
              <I18nText k="canvas.toolbar.professionalContent.guideAction" />
            </button>
          </div>
        </div>
      </div>
    </Transition>
  </Teleport>
</template>

<style src="./mindMapToolbarButtons.css"></style>
<style scoped src="./canvasToolbarMindMapAudiencePicker.css"></style>
<style src="./canvasToolbarMindMapPopper.css"></style>
