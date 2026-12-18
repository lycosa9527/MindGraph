<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'

import { LocateFixed, LockKeyhole, Search } from '@lucide/vue'

import I18nText from '@/components/common/I18nText.vue'
import { useLanguage } from '@/composables/core/useLanguage'
import { videoTime } from '@/utils/trainingCenterProgress'
import { seekWithinWatched } from '@/utils/trainingCenterSeek'
import type { LessonCue } from '@/utils/trainingCenterStudy'

const props = defineProps<{
  cues: LessonCue[]
  activeId?: number
  visible: boolean
  searchLabel?: string
  furthestMs: number
  ranges?: [number, number][]
}>()
const emit = defineEmits<{ seek: [ms: number]; select: [cue: LessonCue] }>()
const { t } = useLanguage()
const search = ref('')
const follow = ref(true)
const list = ref<HTMLElement>()
const filtered = computed(() => {
  const query = search.value.trim().toLowerCase()
  return query ? props.cues.filter((cue) => cue.text.toLowerCase().includes(query)) : props.cues
})

function locked(ms: number) {
  return seekWithinWatched(ms, props.furthestMs, props.ranges) == null
}

function resume() {
  search.value = ''
  follow.value = true
}

function select(cue: LessonCue) {
  emit('seek', cue.start_ms)
  emit('select', cue)
}

function followCurrent() {
  const box = list.value
  if (!box || !props.visible || !follow.value || search.value) return
  const row = box.querySelector<HTMLElement>('[aria-current="true"]')
  if (row) box.scrollTop = row.offsetTop - (box.clientHeight - row.offsetHeight) / 2
}

onMounted(followCurrent)
watch(() => [props.activeId, props.visible, follow.value, search.value], followCurrent, {
  flush: 'post',
})
</script>

<template>
  <div class="captions">
    <div class="tools">
      <label>
        <Search :size="16" />
        <input
          v-model="search"
          type="search"
          :aria-label="searchLabel || t('trainingCenter.study.search')"
          :placeholder="searchLabel || t('trainingCenter.study.search')"
          @input="follow = false"
        />
      </label>
      <button
        v-if="!follow || search"
        type="button"
        @click="resume"
      >
        <LocateFixed :size="16" /><I18nText k="trainingCenter.study.follow" />
      </button>
    </div>
    <div
      ref="list"
      class="lines"
      tabindex="0"
      @wheel.passive="follow = false"
      @touchmove.passive="follow = false"
      @pointerdown.self="follow = false"
      @keydown="follow = false"
    >
      <button
        v-for="cue in filtered"
        :key="cue.id"
        type="button"
        :disabled="locked(cue.start_ms)"
        :aria-current="cue.id === activeId ? 'true' : undefined"
        @click="select(cue)"
      >
        <time>{{ videoTime(cue.start_ms) }}</time>
        <span
          ><slot
            name="line"
            :cue="cue"
            >{{ cue.text }}</slot
          ></span
        >
        <LockKeyhole
          v-if="locked(cue.start_ms)"
          :size="13"
        />
      </button>
      <p v-if="!filtered.length"><I18nText k="trainingCenter.study.noMatches" /></p>
    </div>
  </div>
</template>

<style scoped>
.captions {
  padding: 14px;
}
.tools,
label,
button {
  display: flex;
  align-items: center;
  gap: 8px;
}
.tools {
  flex-wrap: wrap;
  margin-bottom: 10px;
}
label {
  flex: 1 1 155px;
  color: var(--muted);
  padding: 8px 12px;
  background: #f5f7fb;
  border-radius: 9px;
}
label:focus-within {
  outline: 2px solid var(--accent);
}
input,
button {
  font: inherit;
  border: 0;
  background: transparent;
  color: inherit;
}
input {
  width: 100%;
  min-width: 0;
  outline: none;
}
.tools button {
  border: 1px solid var(--line);
  border-radius: 9px;
  font-size: 13px;
  padding: 8px 10px;
}
.tools button:hover {
  color: var(--accent);
  border-color: #a9c1ff;
  background: #eef4ff;
}
.lines {
  position: relative;
  overflow-y: auto;
  max-height: min(42vh, 370px);
  overscroll-behavior: contain;
}
.lines button {
  width: 100%;
  text-align: start;
  padding: 10px;
  line-height: 1.7;
  border-radius: 9px;
  gap: 14px;
}
.lines span {
  flex: 1;
}
.lines button:disabled,
p {
  color: var(--muted);
}
.lines button:enabled:hover {
  background: #f4f7fc;
}
.lines button[aria-current] {
  color: var(--accent);
  background: #eaf1ff;
  font-weight: 600;
}
time {
  font-size: 13px;
  font-variant-numeric: tabular-nums;
  align-self: flex-start;
}
</style>
