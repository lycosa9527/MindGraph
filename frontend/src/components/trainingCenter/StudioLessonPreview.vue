<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'

import { Download, X } from '@lucide/vue'

import I18nText from '@/components/common/I18nText.vue'
import StudioVideoPreview from '@/components/trainingCenter/StudioVideoPreview.vue'
import { useLanguage } from '@/composables/core/useLanguage'
import type { CenterLesson } from '@/utils/trainingCenterApi'
import { videoTime } from '@/utils/trainingCenterProgress'
import { type LessonStudy, fetchLessonStudy } from '@/utils/trainingCenterStudy'

const props = defineProps<{ lesson: CenterLesson; poster?: string }>()
const emit = defineEmits<{ close: [] }>()
const { t } = useLanguage()
const dialog = ref<HTMLDialogElement>()
const player = ref<InstanceType<typeof StudioVideoPreview>>()
const study = ref<LessonStudy>()
const loading = ref(true)
const query = ref('')
const captions = computed(() => {
  const text = query.value.trim().toLocaleLowerCase()
  return study.value?.cues.filter((cue) => cue.text.toLocaleLowerCase().includes(text)) ?? []
})
let request: AbortController | undefined

async function load() {
  const controller = new AbortController()
  request = controller
  loading.value = true
  try {
    study.value = await fetchLessonStudy(
      props.lesson.id,
      AbortSignal.any([controller.signal, AbortSignal.timeout(20000)])
    )
  } catch {
    study.value = undefined
  } finally {
    loading.value = false
  }
}

function timestamp(ms: number) {
  return new Date(ms).toISOString().slice(11, 23)
}
function download() {
  if (!study.value) return
  const lines = study.value.cues.map((cue) => {
    const text = cue.text.replaceAll('&', '&amp;').replaceAll('<', '&lt;').replaceAll('>', '&gt;')
    return `${timestamp(cue.start_ms)} --> ${timestamp(cue.end_ms)}\n${text}\n`
  })
  const link = document.createElement('a')
  link.href = URL.createObjectURL(
    new Blob(['WEBVTT\n\n', lines.join('\n')], { type: 'text/vtt;charset=utf-8' })
  )
  link.download = `${props.lesson.title}.vtt`
  link.click()
  window.setTimeout(() => URL.revokeObjectURL(link.href), 1000)
}

onMounted(() => {
  dialog.value?.showModal()
  void load()
})
onBeforeUnmount(() => {
  request?.abort()
  dialog.value?.close()
})
</script>

<template>
  <dialog
    ref="dialog"
    class="lesson-preview"
    aria-labelledby="preview-title"
    @close="emit('close')"
  >
    <div class="top">
      <h2 id="preview-title">{{ lesson.title }}</h2>
      <button
        class="secondary"
        type="button"
        :aria-label="t('common.close')"
        @click="dialog?.close()"
      >
        <X :size="19" />
      </button>
    </div>
    <div class="layout">
      <div>
        <StudioVideoPreview
          ref="player"
          source="lessons"
          :poster="poster"
          :video="lesson"
          :cues="study?.cues ?? null"
        />
        <p class="form-hint"><I18nText k="trainingCenter.library.noCredit" /></p>
        <p v-if="study?.summary">{{ study.summary }}</p>
      </div>
      <section>
        <div class="top">
          <h3><I18nText k="trainingCenter.study.transcript" /></h3>
          <button
            v-if="study?.cues.length"
            class="secondary"
            type="button"
            @click="download"
          >
            <Download :size="16" /><I18nText k="trainingCenter.library.download" />
          </button>
        </div>
        <p
          v-if="loading"
          role="status"
        >
          <I18nText k="certification.loading" />
        </p>
        <div
          v-else-if="!study?.cues.length"
          role="alert"
        >
          <p><I18nText k="trainingCenter.study.unavailable" /></p>
          <button
            type="button"
            class="secondary"
            @click="load"
          >
            <I18nText k="trainingCenter.retry" />
          </button>
        </div>
        <template v-else>
          <input
            v-model="query"
            type="search"
            class="course-input"
            :placeholder="t('trainingCenter.library.searchCues')"
            :aria-label="t('trainingCenter.library.searchCues')"
          />
          <div class="cues">
            <button
              v-for="cue in captions"
              :key="cue.id"
              type="button"
              @click="player?.seek(cue.start_ms)"
            >
              <span dir="ltr">{{ videoTime(cue.start_ms) }}</span>{{ cue.text }}
            </button>
            <p v-if="!captions.length"><I18nText k="trainingCenter.desk.noMatches" /></p>
          </div>
        </template>
      </section>
    </div>
  </dialog>
</template>

<style scoped>
dialog {
  margin: auto;
  border: 0;
  border-radius: 18px;
  width: min(1100px, 94vw);
  max-height: 92dvh;
  padding: clamp(16px, 2.4vw, 28px);
  background: white;
  color: #152440;
  overflow: auto;
}
dialog::backdrop {
  background: #0d1c38a8;
}
.top {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  margin-bottom: 14px;
}
h2,
h3 {
  margin: 0;
  font-size: 18px;
}
h3 {
  font-size: 16px;
}
.layout {
  display: grid;
  grid-template-columns: minmax(0, 1.55fr) minmax(300px, 1fr);
  gap: 22px;
}
.layout .form-hint {
  margin-block: 12px;
}
.cues {
  max-height: 48dvh;
  overflow: auto;
  margin-top: 10px;
  overscroll-behavior: contain;
}
.cues button {
  display: flex;
  gap: 12px;
  width: 100%;
  text-align: start;
  line-height: 1.7;
  padding: 10px;
  border-bottom: 1px solid var(--line);
}
.cues button:hover {
  background: #f2f6fe;
}
.cues button:focus-visible {
  outline-offset: -3px;
}
.cues span {
  color: var(--accent);
  font-variant-numeric: tabular-nums;
}
@media (max-width: 760px) {
  .layout {
    grid-template-columns: 1fr;
    gap: 12px;
  }
  .cues {
    max-height: 31dvh;
  }
}
</style>
