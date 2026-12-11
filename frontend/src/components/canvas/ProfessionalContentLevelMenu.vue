<script setup lang="ts">
/**
 * 「专业内容」level list shared by the desktop dropdown and the mobile canvas button.
 */
import { Check } from '@lucide/vue'

import I18nText from '@/components/common/I18nText.vue'
import { useCollabGuestAiGate } from '@/composables/collab/useCollabGuestAiGate'
import { useLanguage } from '@/composables/core/useLanguage'
import { useNotifications } from '@/composables/core/useNotifications'
import { useProfessionalContentLevelOptions } from '@/composables/mindMap/audience/useProfessionalContentLevelOptions'
import {
  AI_CONTENT_LEVEL_IDS,
  type AiContentLevelId,
  DEFAULT_AI_CONTENT_LEVEL,
} from '@/config/aiContentLevels'
import { useAiContentLevelStore, useSavedDiagramsStore } from '@/stores'

const emit = defineEmits<{
  close: [reason?: 'escape']
}>()

const { t } = useLanguage()
const notify = useNotifications()
const { aiBlockedByCollab, notifyCollabGuestAiBlocked } = useCollabGuestAiGate()
const savedDiagramsStore = useSavedDiagramsStore()
const aiContentLevelStore = useAiContentLevelStore()
const { options, level } = useProfessionalContentLevelOptions()

function levelTitle(id: AiContentLevelId): string {
  return t(`canvas.toolbar.professionalContent.level.${id}.title`)
}

async function handlePick(id: AiContentLevelId): Promise<void> {
  if (aiBlockedByCollab.value) {
    notifyCollabGuestAiBlocked()
    emit('close')
    return
  }
  if (id === level.value && aiContentLevelStore.userSet) {
    emit('close')
    return
  }

  const diagramKey = aiContentLevelStore.diagramKey(savedDiagramsStore.activeDiagramId)
  const generatedAt = aiContentLevelStore.getGeneratedLevel(diagramKey)
  const saved = await aiContentLevelStore.setLevel(id)
  emit('close')
  if (!saved) {
    return
  }

  if (generatedAt && generatedAt !== id) {
    notify.infoKey('canvas.toolbar.professionalContent.notify.afterGenerated', {
      current: levelTitle(generatedAt),
      next: levelTitle(id),
    })
    return
  }

  if (id === DEFAULT_AI_CONTENT_LEVEL) {
    notify.infoKey('canvas.toolbar.professionalContent.notify.preferenceGeneral')
    return
  }

  notify.infoKey('canvas.toolbar.professionalContent.notify.preference', {
    level: levelTitle(id),
  })
}

function handleKeydown(event: KeyboardEvent, id: AiContentLevelId): void {
  if (event.key === 'Escape') {
    event.preventDefault()
    emit('close', 'escape')
    return
  }
  const currentIndex = AI_CONTENT_LEVEL_IDS.indexOf(id)
  let nextIndex: number | null = null
  if (event.key === 'ArrowDown' || event.key === 'ArrowRight') {
    nextIndex = (currentIndex + 1) % AI_CONTENT_LEVEL_IDS.length
  } else if (event.key === 'ArrowUp' || event.key === 'ArrowLeft') {
    nextIndex = (currentIndex - 1 + AI_CONTENT_LEVEL_IDS.length) % AI_CONTENT_LEVEL_IDS.length
  } else if (event.key === 'Home') {
    nextIndex = 0
  } else if (event.key === 'End') {
    nextIndex = AI_CONTENT_LEVEL_IDS.length - 1
  }
  if (nextIndex === null) return
  event.preventDefault()
  const listbox = (event.currentTarget as HTMLElement).closest('[role="listbox"]')
  listbox?.querySelectorAll<HTMLElement>('[role="option"]')[nextIndex]?.focus()
}
</script>

<template>
  <div
    class="mm-pro-panel"
    role="listbox"
    :aria-label="t('canvas.toolbar.professionalContent.panelTitle')"
  >
    <div class="mm-pro-panel__eyebrow">
      <I18nText k="canvas.toolbar.professionalContent.panelTitle" />
    </div>
    <div class="mm-pro-panel__list">
      <button
        v-for="option in options"
        :key="option.id"
        type="button"
        class="mm-pro-level"
        :class="{ 'is-active': option.id === level }"
        role="option"
        :aria-selected="option.id === level"
        :tabindex="option.id === level ? 0 : -1"
        @click="handlePick(option.id)"
        @keydown="handleKeydown($event, option.id)"
      >
        <span
          class="mm-pro-icon"
          :style="{
            color: option.color,
            backgroundColor: `color-mix(in srgb, ${option.color} 16%, transparent)`,
          }"
          aria-hidden="true"
        >
          <component
            :is="option.icon"
            class="mm-pro-icon__svg"
          />
        </span>
        <span class="mm-pro-level__title">{{ option.title }}</span>
        <span class="mm-pro-level__hint">{{ option.description }}</span>
        <Check
          v-if="option.id === level"
          class="mm-pro-level__check"
          aria-hidden="true"
        />
      </button>
    </div>
  </div>
</template>

<style scoped>
.mm-pro-icon {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 22px;
  height: 22px;
  border-radius: 7px;
  flex-shrink: 0;
}

.mm-pro-icon__svg {
  width: 13px;
  height: 13px;
}

.mm-pro-panel__eyebrow {
  padding: 2px 8px 8px;
  font-size: 12px;
  font-weight: 500;
  color: #9ca3af;
}

.mm-pro-panel__list {
  display: flex;
  flex-direction: column;
  gap: 2px;
}

.mm-pro-level {
  display: grid;
  grid-template-columns: 22px minmax(0, auto) minmax(0, 1fr) 16px;
  align-items: center;
  gap: 10px;
  width: 100%;
  min-height: 36px;
  padding: 8px 10px;
  border: none;
  border-radius: 10px;
  background: transparent;
  text-align: left;
  cursor: pointer;
}

.mm-pro-level:hover {
  background: #f3f4f6;
}

.mm-pro-level.is-active {
  background: #f8fafc;
}

.mm-pro-level__title {
  font-size: 14px;
  font-weight: 600;
  color: #111827;
  white-space: nowrap;
}

.mm-pro-level__hint {
  font-size: 12px;
  color: #9ca3af;
  text-align: right;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.mm-pro-level__check {
  width: 16px;
  height: 16px;
  color: #2563eb;
  justify-self: end;
}

:global(.dark) .mm-pro-panel__eyebrow {
  color: #6b7280;
}

:global(.dark) .mm-pro-level:hover,
:global(.dark) .mm-pro-level.is-active {
  background: #1f2937;
}

:global(.dark) .mm-pro-level__title {
  color: #f9fafb;
}

:global(.dark) .mm-pro-level__hint {
  color: #6b7280;
}
</style>
