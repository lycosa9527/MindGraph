<script setup lang="ts">
/**
 * Rename one live speaker from a transcript tag. Members replace the color picker.
 */
import { computed, nextTick, onMounted, ref, watch } from 'vue'

import { useEventListener } from '@vueuse/core'

import { ChevronDown } from '@lucide/vue'

import I18nText from '@/components/common/I18nText.vue'
import { useLanguage } from '@/composables/core/useLanguage'
import { seminarGroupMembers } from '@/composables/mindmate/seminarGroupRoster'
import { useVoiceNotesStore } from '@/stores/voiceNotes'
import {
  faceChatGuestNames,
  faceChatRosterNames,
  normalizeFaceChatPersonName,
  uniqueFaceChatPersonNames,
} from '@/utils/faceChatSpeakerMap'
import {
  VOICE_NOTES_POPOVER_Z_INDEX,
  type VoiceNotesRectBox,
  placePopoverNearTrigger,
  popoverPlacementStyle,
  visualViewportClip,
} from '@/utils/voiceNotesPopoverFit'
import { speakerDisplayName } from '@/utils/voiceNotesTranscript'

const props = defineProps<{
  speakerId: number
  turnIndex: number
  startTime: number
  anchor: HTMLElement | null
  anchorRect: VoiceNotesRectBox | null
}>()

const emit = defineEmits<{
  close: []
}>()

const { t } = useLanguage()
const voiceNotes = useVoiceNotesStore()
const panelRef = ref<HTMLElement | null>(null)
const nameDraft = ref('')
const replaceAll = ref(true)
const memberMenuOpen = ref(false)
const hiddenPlace = {
  position: 'fixed',
  visibility: 'hidden',
  top: '0',
  left: '0',
  zIndex: VOICE_NOTES_POPOVER_Z_INDEX,
}
const panelStyle = ref<Record<string, string>>({ ...hiddenPlace })
const clickOutsideArmed = ref(false)

const rosterNames = computed(() => faceChatRosterNames(seminarGroupMembers.value))
const currentName = computed(() =>
  speakerDisplayName(voiceNotes.speakerNames[props.speakerId] ?? '')
)
const displayLabel = computed(() =>
  speakerDisplayName(voiceNotes.labelForSpeakerId(props.speakerId))
)
const utteranceCount = computed(() => {
  if (!replaceAll.value) return 1
  return voiceNotes.turns.filter((turn) => turn.speakerId === props.speakerId && turn.text.trim())
    .length
})
const guestNames = computed(() =>
  uniqueFaceChatPersonNames([
    ...faceChatGuestNames(
      voiceNotes.speakerIds.map((speakerId) =>
        speakerDisplayName(voiceNotes.speakerNames[speakerId] ?? '')
      ),
      rosterNames.value
    ),
    currentName.value,
  ])
)
const canSave = computed(() => Boolean(normalizeFaceChatPersonName(nameDraft.value)))

function anchorBox(): VoiceNotesRectBox | null {
  const anchor = props.anchor
  if (anchor?.isConnected) {
    const rect = anchor.getBoundingClientRect()
    if (rect.width > 0 || rect.height > 0) {
      return { left: rect.left, top: rect.top, right: rect.right, bottom: rect.bottom }
    }
  }
  return props.anchorRect
}

async function layoutPanel(): Promise<void> {
  await nextTick()
  const panel = panelRef.value
  const box = anchorBox()
  if (!panel || !box) return
  const placed = placePopoverNearTrigger(
    box,
    { width: panel.offsetWidth, height: panel.scrollHeight },
    'below',
    visualViewportClip()
  )
  panelStyle.value = { ...popoverPlacementStyle(placed), visibility: 'visible' }
}

watch(
  () => [props.speakerId, props.startTime] as const,
  () => {
    nameDraft.value = currentName.value || displayLabel.value
    replaceAll.value = true
    memberMenuOpen.value = false
    void layoutPanel()
  },
  { immediate: true }
)

watch(
  () => [props.anchor, props.anchorRect, memberMenuOpen.value] as const,
  () => {
    void layoutPanel()
  }
)

onMounted(() => {
  void nextTick(() => {
    clickOutsideArmed.value = true
  })
})

useEventListener(
  window,
  'pointerdown',
  (event) => {
    if (!clickOutsideArmed.value) return
    const panel = panelRef.value
    if (panel && event.composedPath().includes(panel)) return
    const anchor = props.anchor
    if (anchor && event.composedPath().includes(anchor)) return
    emit('close')
  },
  true
)

useEventListener(window, 'resize', () => {
  void layoutPanel()
})
useEventListener(
  window,
  'scroll',
  () => {
    void layoutPanel()
  },
  true
)

function onNameInput(event: Event): void {
  const target = event.target
  if (!(target instanceof HTMLInputElement)) return
  nameDraft.value = target.value
}

function pickMember(name: string): void {
  nameDraft.value = name
  memberMenuOpen.value = false
}

function onSave(): void {
  const name = normalizeFaceChatPersonName(nameDraft.value)
  if (!name) return
  voiceNotes.assignSpeakerName(props.speakerId, name, {
    turnIndex: props.turnIndex,
    startTime: props.startTime,
    replaceAll: replaceAll.value,
  })
  emit('close')
}
</script>

<template>
  <Teleport to="body">
    <div
      ref="panelRef"
      class="mm-face-rename"
      role="dialog"
      :aria-label="t('mindmate.faceChat.renameSpeaker')"
      :style="panelStyle"
      @pointerdown.stop
      @click.stop
    >
      <div class="mm-face-rename__head">
        <strong><I18nText k="mindmate.faceChat.renameSpeaker" /></strong>
        <span><I18nText k="mindmate.faceChat.utteranceCount" :params="{ n: utteranceCount }" /></span>
      </div>
      <input
        class="mm-face-rename__input"
        type="text"
        maxlength="32"
        :value="nameDraft"
        @input="onNameInput"
        @keydown.enter.prevent="onSave"
      />
      <p class="mm-face-rename__label">
        <I18nText k="mindmate.faceChat.seminarMembers" />
      </p>
      <button
        type="button"
        class="mm-face-rename__select"
        :aria-expanded="memberMenuOpen"
        @click="memberMenuOpen = !memberMenuOpen"
      >
        <span><I18nText k="mindmate.faceChat.selectParticipant" /></span>
        <ChevronDown
          :size="14"
          :stroke-width="2.2"
        />
      </button>
      <div
        v-if="memberMenuOpen"
        class="mm-face-rename__menu"
        role="listbox"
      >
        <button
          v-for="name in rosterNames"
          :key="`roster-${name}`"
          type="button"
          class="mm-face-rename__option"
          role="option"
          @click="pickMember(name)"
        >
          {{ name }}
        </button>
        <p
          v-if="rosterNames.length === 0"
          class="mm-face-rename__empty"
        >
          <I18nText k="mindmate.faceChat.rosterEmpty" />
        </p>
        <p
          v-if="guestNames.length > 0"
          class="mm-face-rename__empty"
        >
          <I18nText k="mindmate.faceChat.guestPeople" />
        </p>
        <button
          v-for="name in guestNames"
          :key="`guest-${name}`"
          type="button"
          class="mm-face-rename__option"
          role="option"
          @click="pickMember(name)"
        >
          {{ name }}
        </button>
      </div>
      <label class="mm-face-rename__replace">
        <input
          v-model="replaceAll"
          type="checkbox"
        />
        <span><I18nText k="mindmate.faceChat.replaceAllUtterances" :params="{ name: displayLabel }" /></span>
      </label>
      <div class="mm-face-rename__actions">
        <button
          type="button"
          class="mm-face-rename__cancel"
          @click="emit('close')"
        >
          <I18nText k="common.cancel" />
        </button>
        <button
          type="button"
          class="mm-face-rename__save"
          :disabled="!canSave"
          @click="onSave"
        >
          <I18nText k="common.save" />
        </button>
      </div>
    </div>
  </Teleport>
</template>

<style scoped>
.mm-face-rename {
  display: flex;
  flex-direction: column;
  gap: 0.55rem;
  box-sizing: border-box;
  width: 20.5rem;
  padding: 0.85rem 0.9rem 0.8rem;
  border: 1px solid #e7e5e4;
  border-radius: 0.85rem;
  background: #ffffff;
  box-shadow: 0 12px 24px -8px rgba(15, 23, 42, 0.18);
  z-index: 10200;
}

.mm-face-rename__head {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  gap: 0.75rem;
  color: #1c1917;
  font-size: 0.875rem;
}

.mm-face-rename__head span {
  color: #a8a29e;
  font-size: 0.72rem;
}

.mm-face-rename__input,
.mm-face-rename__select {
  box-sizing: border-box;
  width: 100%;
  height: 2.15rem;
  padding: 0 0.7rem;
  border: 1px solid #93c5fd;
  border-radius: 0.5rem;
  background: #ffffff;
  color: #1c1917;
  font: inherit;
  font-size: 0.875rem;
  outline: none;
}

.mm-face-rename__select {
  display: flex;
  align-items: center;
  justify-content: space-between;
  border-color: #e7e5e4;
  color: #57534e;
  cursor: pointer;
}

.mm-face-rename__label,
.mm-face-rename__empty {
  margin: 0;
  color: #78716c;
  font-size: 0.72rem;
}

.mm-face-rename__menu {
  display: flex;
  flex-direction: column;
  max-height: 9rem;
  overflow-x: hidden;
  overflow-y: auto;
  border: 1px solid #e7e5e4;
  border-radius: 0.5rem;
}

.mm-face-rename__option {
  padding: 0.4rem 0.65rem;
  border: 0;
  background: transparent;
  color: #1c1917;
  font: inherit;
  font-size: 0.8125rem;
  text-align: left;
  cursor: pointer;
}

.mm-face-rename__option:hover {
  background: #eff6ff;
}

.mm-face-rename__replace {
  display: flex;
  align-items: flex-start;
  gap: 0.4rem;
  color: #44403c;
  font-size: 0.75rem;
  line-height: 1.4;
}

.mm-face-rename__actions {
  display: flex;
  justify-content: flex-end;
  gap: 0.45rem;
}

.mm-face-rename__cancel,
.mm-face-rename__save {
  min-width: 4.2rem;
  height: 2rem;
  padding: 0 0.85rem;
  border: 0;
  border-radius: 9999px;
  font: inherit;
  font-size: 0.8125rem;
  font-weight: 650;
  cursor: pointer;
}

.mm-face-rename__cancel {
  background: #f5f5f4;
  color: #44403c;
}

.mm-face-rename__save {
  background: #2563eb;
  color: #ffffff;
}

.mm-face-rename__save:disabled {
  opacity: 0.4;
  cursor: not-allowed;
}
</style>
