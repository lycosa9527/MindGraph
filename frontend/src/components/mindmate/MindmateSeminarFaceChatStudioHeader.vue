<script setup lang="ts">
/**
 * Studio title, download menu, share, and close.
 */
import { onBeforeUnmount, onMounted, ref } from 'vue'

import { ArrowLeft, ChevronDown, Download, Share2, X } from '@lucide/vue'

import I18nText from '@/components/common/I18nText.vue'
import { useLanguage } from '@/composables/core/useLanguage'

defineProps<{
  titleLine: string
  metaLine: string
  canRename: boolean
  editingTitle: boolean
  titleDraft: string
  showShare: boolean
  minutesReady: boolean
  mindmapReady: boolean
}>()

const emit = defineEmits<{
  back: []
  close: []
  startRename: []
  saveRename: []
  cancelRename: []
  'update:titleDraft': [value: string]
  downloadAudio: []
  exportMinutes: []
  downloadTimeline: []
  downloadMindmap: []
  share: []
}>()

const { t } = useLanguage()
const downloadOpen = ref(false)
const downloadRoot = ref<HTMLElement | null>(null)
const titleInput = ref<HTMLInputElement | null>(null)

function onDocPointer(event: PointerEvent): void {
  const target = event.target
  if (!(target instanceof Node)) return
  if (downloadOpen.value && downloadRoot.value && !downloadRoot.value.contains(target)) {
    downloadOpen.value = false
  }
}

function onTitleInput(event: Event): void {
  const target = event.target
  if (!(target instanceof HTMLInputElement)) return
  emit('update:titleDraft', target.value)
}

function downloadAudio(): void {
  downloadOpen.value = false
  emit('downloadAudio')
}

function exportMinutes(): void {
  downloadOpen.value = false
  emit('exportMinutes')
}

function downloadTimeline(): void {
  downloadOpen.value = false
  emit('downloadTimeline')
}

function downloadMindmap(): void {
  downloadOpen.value = false
  emit('downloadMindmap')
}

onMounted(() => {
  document.addEventListener('pointerdown', onDocPointer)
})

onBeforeUnmount(() => {
  document.removeEventListener('pointerdown', onDocPointer)
})

defineExpose({ titleInput })
</script>

<template>
  <header class="mm-face-studio__top">
    <button
      type="button"
      class="mm-face-studio__icon"
      :aria-label="t('mindmate.faceChat.backLive')"
      @click="emit('back')"
    >
      <ArrowLeft
        :size="18"
        :stroke-width="2"
      />
    </button>
    <div class="mm-face-studio__heading">
      <input
        v-if="editingTitle"
        ref="titleInput"
        class="mm-face-studio__title-input"
        maxlength="40"
        :value="titleDraft"
        :aria-label="t('mindmate.faceChat.renameTitle')"
        @input="onTitleInput"
        @keydown.enter.prevent="emit('saveRename')"
        @keydown.esc.prevent="emit('cancelRename')"
        @blur="emit('saveRename')"
      />
      <button
        v-else-if="canRename"
        type="button"
        class="mm-face-studio__title-btn"
        :aria-label="t('mindmate.faceChat.renameTitle')"
        :title="t('mindmate.faceChat.renameTitle')"
        @click="emit('startRename')"
      >
        {{ titleLine }}
      </button>
      <h2 v-else>{{ titleLine }}</h2>
      <p>{{ metaLine }}</p>
    </div>
    <div class="mm-face-studio__top-actions">
      <div
        ref="downloadRoot"
        class="mm-face-studio__download"
        @mouseenter="downloadOpen = true"
        @mouseleave="downloadOpen = false"
      >
        <button
          type="button"
          class="mm-face-studio__primary"
          :aria-expanded="downloadOpen"
          @click="downloadOpen = !downloadOpen"
        >
          <Download
            :size="15"
            :stroke-width="2"
          />
          <I18nText
            k="mindmate.faceChat.download"
            primary-only
            dense
          />
          <ChevronDown
            :size="14"
            :stroke-width="2.2"
          />
        </button>
        <div
          v-if="downloadOpen"
          class="mm-face-studio__menu is-right"
        >
          <button
            type="button"
            @click="downloadAudio"
          >
            <I18nText k="mindmate.faceChat.downloadAudio" />
          </button>
          <button
            type="button"
            :disabled="!minutesReady"
            @click="exportMinutes"
          >
            <I18nText k="mindmate.faceChat.downloadMinutesText" />
          </button>
          <button
            type="button"
            @click="downloadTimeline"
          >
            <I18nText k="mindmate.faceChat.downloadTimelineText" />
          </button>
          <button
            type="button"
            :disabled="!mindmapReady"
            @click="downloadMindmap"
          >
            <I18nText k="mindmate.faceChat.downloadMindmapImage" />
          </button>
        </div>
      </div>
      <button
        v-if="showShare"
        type="button"
        class="mm-face-studio__ghost"
        @click="emit('share')"
      >
        <Share2
          :size="14"
          :stroke-width="2"
        />
        <I18nText
          k="mindmate.faceChat.shareToSeminar"
          primary-only
          dense
        />
      </button>
      <button
        type="button"
        class="mm-face-studio__icon"
        :aria-label="t('common.close')"
        @click="emit('close')"
      >
        <X
          :size="18"
          :stroke-width="2"
        />
      </button>
    </div>
  </header>
</template>
