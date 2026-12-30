<script setup lang="ts">
/**
 * Map each live speaker slot to a seminar participant, or type a guest name.
 */
import { computed, nextTick, onBeforeUnmount, ref, watch } from 'vue'

import { useEventListener } from '@vueuse/core'

import { ChevronDown, UserPen } from '@lucide/vue'

import I18nText from '@/components/common/I18nText.vue'
import { useLanguage } from '@/composables/core/useLanguage'
import { seminarGroupMembers } from '@/composables/mindmate/seminarGroupRoster'
import { useVoiceNotesStore } from '@/stores/voiceNotes'
import {
  collectTurnSpeakerIds,
  faceChatGuestNames,
  faceChatPersonNamesMatch,
  faceChatRosterNames,
  mergeAppearedSpeakerIds,
  normalizeFaceChatPersonName,
  uniqueFaceChatPersonNames,
} from '@/utils/faceChatSpeakerMap'
import {
  VOICE_NOTES_POPOVER_Z_INDEX,
  placePopoverNearTrigger,
  popoverPlacementStyle,
  visualViewportClip,
} from '@/utils/voiceNotesPopoverFit'
import { speakerDisplayName } from '@/utils/voiceNotesTranscript'

const { t } = useLanguage()
const voiceNotes = useVoiceNotesStore()
const rootRef = ref<HTMLElement | null>(null)
const triggerRef = ref<HTMLElement | null>(null)
const panelRef = ref<HTMLElement | null>(null)
const open = ref(false)
const openSelectId = ref<number | null>(null)
const addedGuests = ref<string[]>([])
const guestDraft = ref('')
const seenSpeakerIds = ref<number[]>([])
const clickOutsideArmed = ref(false)
const hiddenPlace = {
  position: 'fixed',
  visibility: 'hidden',
  top: '0',
  left: '0',
  zIndex: VOICE_NOTES_POPOVER_Z_INDEX,
}
const panelStyle = ref<Record<string, string>>({ ...hiddenPlace })

function defaultLabel(speakerId: number): string {
  return speakerDisplayName(String(t('auth.voiceNotes.speakerLabel', { n: speakerId + 1 })))
}

function currentName(speakerId: number): string {
  return speakerDisplayName(voiceNotes.speakerNames[speakerId] ?? '')
}

const rosterNames = computed(() => faceChatRosterNames(seminarGroupMembers.value))
const appearedSpeakerIds = computed(() =>
  mergeAppearedSpeakerIds(seenSpeakerIds.value, voiceNotes.turns)
)
const assignedNames = computed(() =>
  appearedSpeakerIds.value
    .map((speakerId) => currentName(speakerId))
    .filter((name) => name.length > 0)
)
const guestNames = computed(() =>
  uniqueFaceChatPersonNames([
    ...faceChatGuestNames(assignedNames.value, rosterNames.value),
    ...addedGuests.value,
  ])
)
const guestReady = computed(() => Boolean(normalizeFaceChatPersonName(guestDraft.value)))

watch(
  () => collectTurnSpeakerIds(voiceNotes.turns),
  (ids) => {
    seenSpeakerIds.value = mergeAppearedSpeakerIds(
      seenSpeakerIds.value,
      ids.map((speakerId) => ({ speakerId }))
    )
  },
  { immediate: true }
)

watch(
  () => voiceNotes.turns.length,
  (length) => {
    if (length === 0) seenSpeakerIds.value = []
  }
)

async function layoutPanel(): Promise<void> {
  await nextTick()
  const trigger = triggerRef.value
  const panel = panelRef.value
  if (!open.value || !trigger || !panel) return
  const placed = placePopoverNearTrigger(
    trigger.getBoundingClientRect(),
    { width: panel.offsetWidth, height: panel.scrollHeight },
    'below',
    visualViewportClip()
  )
  panelStyle.value = { ...popoverPlacementStyle(placed), visibility: 'visible' }
}

function closePanel(): void {
  open.value = false
  openSelectId.value = null
}

function toggleOpen(): void {
  if (voiceNotes.ingesting && !voiceNotes.recording && !voiceNotes.paused) return
  open.value = !open.value
  openSelectId.value = null
  clickOutsideArmed.value = false
  if (open.value) {
    void layoutPanel()
    void nextTick(() => {
      clickOutsideArmed.value = true
    })
  }
}

watch([open, openSelectId, appearedSpeakerIds, rosterNames, guestNames], () => {
  if (open.value) void layoutPanel()
})

onBeforeUnmount(closePanel)

useEventListener(
  window,
  'pointerdown',
  (event) => {
    if (!open.value || !clickOutsideArmed.value) return
    const path = event.composedPath()
    if (panelRef.value && path.includes(panelRef.value)) return
    if (rootRef.value && path.includes(rootRef.value)) return
    closePanel()
  },
  true
)

useEventListener(window, 'resize', () => {
  if (open.value) void layoutPanel()
})
useEventListener(
  window,
  'scroll',
  () => {
    if (open.value) void layoutPanel()
  },
  true
)
const visualView = typeof window !== 'undefined' ? window.visualViewport : null
if (visualView) {
  useEventListener(visualView, 'resize', () => {
    if (open.value) void layoutPanel()
  })
}

function selectLabel(speakerId: number): string {
  return currentName(speakerId) || String(t('mindmate.faceChat.selectParticipant'))
}

function isMappedTo(speakerId: number, personName: string): boolean {
  return faceChatPersonNamesMatch(currentName(speakerId), personName)
}

function toggleSelect(speakerId: number): void {
  openSelectId.value = openSelectId.value === speakerId ? null : speakerId
}

function assignPerson(speakerId: number, personName: string): void {
  const name = normalizeFaceChatPersonName(personName)
  if (!name) return
  voiceNotes.assignSpeakerName(speakerId, name, { replaceAll: true })
  openSelectId.value = null
}

function onGuestInput(event: Event): void {
  const target = event.target
  if (!(target instanceof HTMLInputElement)) return
  guestDraft.value = target.value
}

function addGuest(): void {
  const name = normalizeFaceChatPersonName(guestDraft.value)
  if (!name) return
  addedGuests.value = uniqueFaceChatPersonNames([...addedGuests.value, name])
  guestDraft.value = ''
}

function onReset(speakerId: number): void {
  voiceNotes.resetSpeaker(speakerId)
  openSelectId.value = null
}
</script>

<template>
  <div
    ref="rootRef"
    class="mm-face-speaker"
  >
    <button
      ref="triggerRef"
      type="button"
      class="mm-face-speaker__trigger"
      :aria-expanded="open"
      aria-controls="mm-face-speaker-panel"
      :aria-label="t('mindmate.faceChat.editSpeakers')"
      :title="t('mindmate.faceChat.editSpeakers')"
      :disabled="voiceNotes.ingesting && !voiceNotes.recording && !voiceNotes.paused"
      @click.stop="toggleOpen"
    >
      <UserPen
        :size="16"
        :stroke-width="2"
      />
    </button>
    <Teleport to="body">
      <div
        v-if="open"
        id="mm-face-speaker-panel"
        ref="panelRef"
        class="mm-face-speaker__panel"
        role="group"
        :aria-label="t('mindmate.faceChat.editSpeakers')"
        :style="panelStyle"
        @pointerdown.stop
        @click.stop
      >
        <p class="mm-face-speaker__title">
          <I18nText k="mindmate.faceChat.editSpeakers" />
        </p>
        <p class="mm-face-speaker__hint">
          <I18nText k="mindmate.faceChat.editSpeakersHint" />
        </p>
        <p
          v-if="appearedSpeakerIds.length === 0"
          class="mm-face-speaker__empty"
        >
          <I18nText k="mindmate.faceChat.noSpeakersYet" />
        </p>
        <div
          v-for="speakerId in appearedSpeakerIds"
          :key="speakerId"
          class="mm-face-speaker__row"
        >
          <div class="mm-face-speaker__line">
            <span class="mm-face-speaker__slot">{{ defaultLabel(speakerId) }}</span>
            <button
              type="button"
              class="mm-face-speaker__select"
              :class="{
                'is-open': openSelectId === speakerId,
                'is-mapped': Boolean(currentName(speakerId)),
              }"
              :aria-expanded="openSelectId === speakerId"
              :aria-label="t('mindmate.faceChat.pickParticipant')"
              @click="toggleSelect(speakerId)"
            >
              <span class="mm-face-speaker__select-text">{{ selectLabel(speakerId) }}</span>
              <ChevronDown
                :size="14"
                :stroke-width="2.2"
              />
            </button>
            <button
              type="button"
              class="mm-face-speaker__reset"
              :disabled="!currentName(speakerId)"
              @click="onReset(speakerId)"
            >
              <I18nText k="auth.voiceNotes.resetTalker" />
            </button>
          </div>
          <div
            v-if="openSelectId === speakerId"
            class="mm-face-speaker__menu"
            role="listbox"
          >
            <button
              v-for="name in rosterNames"
              :key="`roster-${speakerId}-${name}`"
              type="button"
              class="mm-face-speaker__option"
              :class="{ 'is-on': isMappedTo(speakerId, name) }"
              role="option"
              :aria-selected="isMappedTo(speakerId, name)"
              @pointerdown.prevent="assignPerson(speakerId, name)"
            >
              {{ name }}
            </button>
            <p
              v-if="rosterNames.length === 0"
              class="mm-face-speaker__empty"
            >
              <I18nText k="mindmate.faceChat.rosterEmpty" />
            </p>
            <p
              v-if="guestNames.length > 0"
              class="mm-face-speaker__group"
            >
              <I18nText k="mindmate.faceChat.guestPeople" />
            </p>
            <button
              v-for="name in guestNames"
              :key="`guest-${speakerId}-${name}`"
              type="button"
              class="mm-face-speaker__option"
              :class="{ 'is-on': isMappedTo(speakerId, name) }"
              role="option"
              :aria-selected="isMappedTo(speakerId, name)"
              @pointerdown.prevent="assignPerson(speakerId, name)"
            >
              {{ name }}
            </button>
          </div>
        </div>
        <div class="mm-face-speaker__guest">
          <input
            class="mm-face-speaker__input"
            type="text"
            maxlength="32"
            :value="guestDraft"
            :placeholder="t('mindmate.faceChat.addGuestPlaceholder')"
            @input="onGuestInput"
            @keydown.enter.prevent="addGuest"
          />
          <button
            type="button"
            class="mm-face-speaker__add"
            :disabled="!guestReady"
            @click="addGuest"
          >
            <I18nText k="mindmate.faceChat.addGuest" />
          </button>
        </div>
      </div>
    </Teleport>
  </div>
</template>

<style scoped>
.mm-face-speaker {
  position: relative;
}

.mm-face-speaker__trigger {
  display: grid;
  place-items: center;
  width: 1.75rem;
  height: 1.75rem;
  padding: 0;
  border: 0;
  border-radius: 0.4rem;
  background: transparent;
  color: #6b7280;
  cursor: pointer;
}

.mm-face-speaker__trigger:hover:not(:disabled) {
  background: #f3f4f6;
  color: #111827;
}

.mm-face-speaker__panel {
  display: flex;
  flex-direction: column;
  gap: 0.45rem;
  box-sizing: border-box;
  width: 22rem;
  padding: 0.7rem 0.75rem;
  overflow-x: hidden;
  overflow-y: auto;
  border: 1px solid #e7e5e4;
  border-radius: 0.75rem;
  background: #ffffff;
  box-shadow: 0 10px 15px -3px rgba(0, 0, 0, 0.08);
  z-index: 10200;
}

.mm-face-speaker__title {
  margin: 0;
  font-size: 0.8125rem;
  font-weight: 650;
  color: #1c1917;
}

.mm-face-speaker__hint,
.mm-face-speaker__empty,
.mm-face-speaker__group {
  margin: 0;
  font-size: 0.72rem;
  line-height: 1.45;
  color: #78716c;
}

.mm-face-speaker__row {
  display: flex;
  flex-direction: column;
  gap: 0.3rem;
}

.mm-face-speaker__line {
  display: flex;
  align-items: center;
  gap: 0.4rem;
}

.mm-face-speaker__slot {
  flex-shrink: 0;
  width: 4.4rem;
  color: #1c1917;
  font-size: 0.75rem;
  font-weight: 650;
}

.mm-face-speaker__select {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 0.35rem;
  flex: 1;
  min-width: 0;
  height: 1.85rem;
  padding: 0 0.5rem;
  border: 1px solid #e7e5e4;
  border-radius: 0.45rem;
  background: #fafaf9;
  color: #78716c;
  font: inherit;
  font-size: 0.75rem;
  cursor: pointer;
}

.mm-face-speaker__select.is-mapped,
.mm-face-speaker__select.is-open {
  color: #1c1917;
  background: #ffffff;
}

.mm-face-speaker__select.is-open {
  border-color: #2563eb;
}

.mm-face-speaker__select-text {
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.mm-face-speaker__reset {
  flex-shrink: 0;
  padding: 0;
  border: 0;
  background: transparent;
  color: #78716c;
  font: inherit;
  font-size: 0.7rem;
  cursor: pointer;
}

.mm-face-speaker__reset:disabled {
  opacity: 0.35;
  cursor: not-allowed;
}

.mm-face-speaker__menu {
  display: flex;
  flex-direction: column;
  gap: 0.1rem;
  max-height: 9.5rem;
  margin-left: 4.8rem;
  padding: 0.25rem;
  overflow-x: hidden;
  overflow-y: auto;
  border: 1px solid #e7e5e4;
  border-radius: 0.5rem;
  background: #ffffff;
}

.mm-face-speaker__option {
  display: block;
  width: 100%;
  padding: 0.32rem 0.45rem;
  overflow: hidden;
  border: 0;
  border-radius: 0.35rem;
  background: transparent;
  color: #1c1917;
  font: inherit;
  font-size: 0.75rem;
  text-align: left;
  text-overflow: ellipsis;
  white-space: nowrap;
  cursor: pointer;
}

.mm-face-speaker__option:hover,
.mm-face-speaker__option.is-on {
  background: #eff6ff;
  color: #1d4ed8;
}

.mm-face-speaker__group,
.mm-face-speaker__empty {
  padding: 0.25rem 0.45rem 0.1rem;
}

.mm-face-speaker__guest {
  display: flex;
  align-items: center;
  gap: 0.35rem;
  padding-top: 0.2rem;
  border-top: 1px solid #f5f5f4;
}

.mm-face-speaker__input {
  flex: 1;
  min-width: 0;
  height: 1.85rem;
  padding: 0 0.5rem;
  border: 1px solid #e7e5e4;
  border-radius: 0.45rem;
  background: #fafaf9;
  color: #1c1917;
  font: inherit;
  font-size: 0.75rem;
  outline: none;
}

.mm-face-speaker__input:focus {
  border-color: #2563eb;
  background: #ffffff;
}

.mm-face-speaker__add {
  flex-shrink: 0;
  height: 1.85rem;
  padding: 0 0.55rem;
  border: 0;
  border-radius: 0.45rem;
  background: #2563eb;
  color: #ffffff;
  font: inherit;
  font-size: 0.72rem;
  font-weight: 650;
  cursor: pointer;
}

.mm-face-speaker__add:disabled {
  opacity: 0.4;
  cursor: not-allowed;
}
</style>
