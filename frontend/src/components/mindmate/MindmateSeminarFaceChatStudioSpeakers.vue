<script setup lang="ts">
/**
 * Filter chips for the minutes studio. A selected speaker can be renamed in place.
 */
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'

import { Pencil } from '@lucide/vue'

import I18nText from '@/components/common/I18nText.vue'
import { useLanguage } from '@/composables/core/useLanguage'
import { seminarGroupMembers } from '@/composables/mindmate/seminarGroupRoster'
import { faceChatRosterNames, normalizeFaceChatPersonName } from '@/utils/faceChatSpeakerMap'

const props = defineProps<{
  speakers: Array<{ speakerId: number; label: string }>
  speakerFilter: number | null
  utteranceTotal: number
}>()

const emit = defineEmits<{
  filter: [speakerId: number | null]
  rename: [speakerId: number, name: string]
}>()

const { t } = useLanguage()
const editorId = ref<number | null>(null)
const nameDraft = ref('')
const rootEl = ref<HTMLElement | null>(null)
const inputEl = ref<HTMLInputElement | null>(null)
const rosterNames = computed(() => faceChatRosterNames(seminarGroupMembers.value))

function onChip(speakerId: number): void {
  if (props.speakerFilter === speakerId) {
    openEditor(speakerId)
    return
  }
  editorId.value = null
  emit('filter', speakerId)
}

function openEditor(speakerId: number): void {
  const current = props.speakers.find((item) => item.speakerId === speakerId)
  editorId.value = speakerId
  nameDraft.value = current?.label ?? ''
  emit('filter', speakerId)
  void nextTick(() => inputEl.value?.focus())
}

function closeEditor(): void {
  editorId.value = null
}

function saveName(): void {
  const speakerId = editorId.value
  const name = normalizeFaceChatPersonName(nameDraft.value)
  if (speakerId == null || !name) return
  emit('rename', speakerId, name)
  closeEditor()
}

function pickName(name: string): void {
  nameDraft.value = name
  saveName()
}

function onDocPointer(event: PointerEvent): void {
  const target = event.target
  if (!(target instanceof Node)) return
  if (editorId.value != null && rootEl.value && !rootEl.value.contains(target)) closeEditor()
}

watch(
  () => props.speakers,
  () => {
    if (editorId.value == null) return
    if (!props.speakers.some((item) => item.speakerId === editorId.value)) closeEditor()
  }
)

onMounted(() => {
  document.addEventListener('pointerdown', onDocPointer)
})

onBeforeUnmount(() => {
  document.removeEventListener('pointerdown', onDocPointer)
})

defineExpose({ openEditor })
</script>

<template>
  <div
    ref="rootEl"
    class="mm-face-studio__filters"
  >
    <button
      type="button"
      class="mm-face-studio__chip"
      :class="{ 'is-on': speakerFilter === null }"
      @click="emit('filter', null)"
    >
      <I18nText k="mindmate.faceChat.allSpeakers" />
    </button>
    <button
      v-for="speaker in speakers"
      :key="speaker.speakerId"
      type="button"
      class="mm-face-studio__chip"
      :class="{ 'is-on': speakerFilter === speaker.speakerId }"
      :title="t('mindmate.faceChat.renameSpeaker')"
      @click="onChip(speaker.speakerId)"
      @dblclick.prevent="openEditor(speaker.speakerId)"
    >
      {{ speaker.label }}
      <Pencil
        v-if="speakerFilter === speaker.speakerId"
        class="mm-face-studio__chip-edit"
        :size="11"
        :stroke-width="2.2"
      />
    </button>
    <span class="mm-face-studio__count"><I18nText k="mindmate.faceChat.utteranceTotal" :params="{ n: utteranceTotal }" /></span>
    <form
      v-if="editorId != null"
      class="mm-face-studio__rename"
      @submit.prevent="saveName"
    >
      <strong><I18nText k="mindmate.faceChat.renameSpeaker" /></strong>
      <input
        ref="inputEl"
        v-model="nameDraft"
        type="text"
        maxlength="24"
        :placeholder="t('mindmate.faceChat.addGuestPlaceholder')"
      />
      <div
        v-if="rosterNames.length"
        class="mm-face-studio__rename-roster"
      >
        <button
          v-for="name in rosterNames"
          :key="name"
          type="button"
          class="mm-face-studio__chip"
          @click="pickName(name)"
        >
          {{ name }}
        </button>
      </div>
      <div class="mm-face-studio__rename-actions">
        <button
          type="button"
          class="mm-face-studio__ghost"
          @click="closeEditor"
        >
          <I18nText k="common.cancel" />
        </button>
        <button
          type="submit"
          class="mm-face-studio__primary"
        >
          <I18nText k="common.save" />
        </button>
      </div>
    </form>
  </div>
</template>
